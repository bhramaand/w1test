"""HF Video agent — generates real motion video via FrameAI4687/Omni-Video-Factory.

This replaces the Gemini (image) + Grok (animate) two-step with a single
direct text-to-video call.  Supports up to 4 scene prompts per call;
batches automatically for longer stories and returns individual clip paths.

Model: Wan 2.1 T2V on ZeroGPU (~75s per 4-scene batch at 512p 16:9).
"""
import shutil
import time
from pathlib import Path

from gradio_client import Client
from moviepy import VideoFileClip, concatenate_videoclips

_SPACE = "FrameAI4687/Omni-Video-Factory"
_BATCH = 4          # max scenes per API call
_SEC   = 5          # seconds per scene
_RES   = 512        # 384 or 512
_RATIO = "16:9"


def _pad_scenes(scenes: list[str], size: int) -> list[str]:
    """Pad scene list to exactly `size` entries (repeat last prompt)."""
    result = list(scenes)
    while len(result) < size:
        result.append(result[-1])
    return result


def _split_video_into_clips(
    video_path: Path,
    num_scenes: int,
    sec_per_scene: int,
    out_dir: Path,
    batch_offset: int,
) -> list[Path]:
    """
    Cut a multi-scene video into individual clips by time.
    Returns list of clip Paths.
    """
    clips = []
    with VideoFileClip(str(video_path)) as v:
        total = v.duration
        # Actual duration per scene may differ slightly; derive it
        actual_sec = total / num_scenes
        for i in range(num_scenes):
            start = i * actual_sec
            end = min(start + actual_sec, total)
            scene_num = batch_offset + i + 1
            out = out_dir / f"clip_{scene_num:02d}.mp4"
            sub = v.subclipped(start, end)
            sub.write_videofile(str(out), codec="libx264", audio=False, logger=None)
            sub.close()
            clips.append(out)
    return clips


def generate_scene_videos(
    scenes: list[dict],
    out_dir: Path,
    style: str = "3D animated Pixar style, vibrant colors, cinematic lighting",
) -> list[Path | None]:
    """
    Generate real motion video clips for each scene using Wan 2.1 T2V.

    Processes scenes in batches of 4 (API limit).
    Returns a list of mp4 Paths matching scene order (None on failure).
    """
    client = Client(_SPACE)
    all_clips: list[Path | None] = []

    batches = [scenes[i:i + _BATCH] for i in range(0, len(scenes), _BATCH)]

    for batch_idx, batch in enumerate(batches):
        offset = batch_idx * _BATCH
        batch_size = len(batch)

        prompts = [
            f"{s.get('image_prompt', s.get('setting', ''))}, {style}"
            for s in batch
        ]

        # Pad to exactly 4 entries (API requires all 4 s1–s4 params)
        padded = _pad_scenes(prompts, _BATCH)

        print(f"  [hf_video] Batch {batch_idx + 1}/{len(batches)}: "
              f"scenes {offset+1}–{offset+batch_size} → calling {_SPACE}...")

        try:
            result = client.predict(
                scene_count=batch_size,
                seconds_per_scene=_SEC,
                resolution=_RES,
                aspect_ratio=_RATIO,
                base_prompt=style,
                s1=padded[0],
                s2=padded[1],
                s3=padded[2],
                s4=padded[3],
                api_name="/_submit_t2v",
            )

            raw_video = result[1]
            src_path = Path(
                raw_video["video"] if isinstance(raw_video, dict) else raw_video
            )

            # Copy to our task directory
            batch_file = out_dir / f"batch_{batch_idx + 1:02d}.mp4"
            shutil.copy2(str(src_path), str(batch_file))

            print(f"  [hf_video] Batch {batch_idx + 1} done "
                  f"({batch_file.stat().st_size / 1e6:.2f} MB)")

            # Split into per-scene clips
            clips = _split_video_into_clips(
                batch_file, batch_size, _SEC, out_dir, offset
            )
            all_clips.extend(clips)

        except Exception as exc:
            print(f"  [hf_video] Batch {batch_idx + 1} failed: {exc}")
            all_clips.extend([None] * batch_size)

        # Brief pause between batches to avoid hammering the queue
        if batch_idx < len(batches) - 1:
            time.sleep(3)

    return all_clips
