"""CapCut agent — assembles clips into a final polished video.

Two-phase approach:
  1. MoviePy fallback: stitch clips + burn captions locally (always works).
  2. CapCut web (capcut.com): upload clips and open the project so the user
     can add music, apply effects, and export at higher quality.

The function always returns a locally assembled MP4 so the pipeline never
stalls waiting for CapCut.  CapCut is opened in the background for the
user's optional polish pass.
"""
import asyncio
from pathlib import Path

import numpy as np
from moviepy import (
    CompositeVideoClip,
    ImageClip,
    TextClip,
    VideoFileClip,
    concatenate_videoclips,
)
from PIL import Image
from playwright.async_api import BrowserContext

CAPCUT_URL = "https://www.capcut.com/create"
VIDEO_SIZE = (1280, 720)
FPS = 24


# ---------------------------------------------------------------------------
# Local assembly via MoviePy (primary, always runs)
# ---------------------------------------------------------------------------

def _resize_clip(clip, target_w: int, target_h: int):
    """Letterbox / pillarbox a clip to fit target dimensions."""
    cw, ch = clip.size
    scale = min(target_w / cw, target_h / ch)
    new_w, new_h = int(cw * scale), int(ch * scale)
    resized = clip.resized((new_w, new_h))
    # Center on black background
    bg = ImageClip(
        np.zeros((target_h, target_w, 3), dtype=np.uint8),
        duration=clip.duration,
    )
    x_offset = (target_w - new_w) // 2
    y_offset = (target_h - new_h) // 2
    return CompositeVideoClip(
        [bg, resized.with_position((x_offset, y_offset))],
        size=(target_w, target_h),
    )


def _build_caption_clip(text: str, duration: float, size: tuple[int, int]) -> TextClip:
    w, h = size
    return (
        TextClip(
            text=text,
            font_size=36,
            color="white",
            stroke_color="black",
            stroke_width=2,
            method="caption",
            size=(w - 80, None),
            duration=duration,
        )
        .with_position(("center", h - 100))
    )


def assemble_locally(
    scenes: list[dict],
    video_paths: list[Path | None],
    image_paths: list[Path | None],
    output_path: Path,
) -> Path:
    """
    Stitch video clips (or fallback static images) into a single MP4.
    Captions are burned from scene dialogue.
    """
    clips = []

    for scene, vpath, ipath in zip(scenes, video_paths, image_paths):
        duration = scene.get("duration_seconds", 5)
        dialogue = scene.get("dialogue", "")

        base_clip = None

        if vpath and vpath.exists():
            try:
                base_clip = VideoFileClip(str(vpath)).subclipped(0, min(duration, VideoFileClip(str(vpath)).duration))
            except Exception:
                base_clip = None

        if base_clip is None and ipath and ipath.exists():
            # Static image fallback with gentle zoom
            img = Image.open(str(ipath)).resize(VIDEO_SIZE, Image.LANCZOS)
            arr = np.array(img)
            base_clip = ImageClip(arr, duration=duration).resized(
                lambda t: 1 + 0.05 * (t / duration)
            )

        if base_clip is None:
            # Pure black placeholder
            arr = np.zeros((VIDEO_SIZE[1], VIDEO_SIZE[0], 3), dtype=np.uint8)
            base_clip = ImageClip(arr, duration=duration)

        base_clip = _resize_clip(base_clip, *VIDEO_SIZE)

        if dialogue:
            caption = _build_caption_clip(dialogue, duration, VIDEO_SIZE)
            composite = CompositeVideoClip([base_clip, caption], size=VIDEO_SIZE)
            clips.append(composite)
        else:
            clips.append(base_clip)

    if not clips:
        raise RuntimeError("No clips to assemble — all scenes failed.")

    final = concatenate_videoclips(clips, method="compose")
    final.write_videofile(
        str(output_path),
        fps=FPS,
        codec="libx264",
        audio=False,
        logger=None,
    )
    for c in clips:
        c.close()
    final.close()
    return output_path


# ---------------------------------------------------------------------------
# CapCut web upload (background polish pass)
# ---------------------------------------------------------------------------

async def open_capcut_with_clips(
    context: BrowserContext,
    video_paths: list[Path],
) -> None:
    """
    Open CapCut in the browser and upload clips for the user's polish pass.
    Runs fire-and-forget; errors are silently swallowed.
    """
    valid_clips = [p for p in video_paths if p and p.exists()]
    if not valid_clips:
        return

    try:
        page = await context.new_page()
        await page.goto(CAPCUT_URL, wait_until="domcontentloaded")

        # Wait for "Import" or "Upload" button
        await page.wait_for_selector(
            "button:has-text('Import'), button:has-text('Upload'), "
            "[data-testid='import-btn']",
            timeout=20_000,
        )

        async with page.expect_file_chooser(timeout=15_000) as fc_info:
            await page.locator(
                "button:has-text('Import'), button:has-text('Upload')"
            ).first.click()
        chooser = await fc_info.value
        await chooser.set_files([str(p) for p in valid_clips])

        # Bring page to front for user
        await page.bring_to_front()

    except Exception:
        # Non-fatal — local assembly already produced a result
        pass
