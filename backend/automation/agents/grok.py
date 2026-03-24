"""Grok agent — animates character images with dialogue (lip-sync).

Uses grok.com (xAI Aurora image-to-video model).
Each scene image + dialogue text is submitted as a video generation request.
The resulting video is downloaded locally.
"""
from pathlib import Path

from playwright.async_api import BrowserContext, Download, Page

GROK_URL = "https://grok.com"

_ANIMATION_PROMPT_TEMPLATE = (
    "Animate this character so they are speaking the following dialogue naturally "
    "with realistic lip sync and expressive facial animation:\n\n"
    "\"{dialogue}\"\n\n"
    "Keep the background consistent with the image. Smooth, cinematic animation. "
    "Duration: {duration} seconds."
)


async def _get_or_create_page(context: BrowserContext) -> Page:
    for p in context.pages:
        if "grok.com" in p.url or "x.com/i/grok" in p.url:
            await p.bring_to_front()
            return p
    page = await context.new_page()
    await page.goto(GROK_URL, wait_until="domcontentloaded")
    return page


async def _wait_for_compose(page: Page) -> None:
    await page.wait_for_selector(
        "textarea[placeholder], div[contenteditable='true'][aria-label]",
        timeout=30_000,
    )


async def _attach_image_and_submit(
    page: Page, image_path: Path, prompt_text: str
) -> None:
    """Attach image via file picker then submit the prompt."""
    # Open file attachment
    file_input = page.locator("input[type='file']").first
    # If the file input is hidden we trigger it via the attachment button
    attach_btn = page.locator(
        "button[aria-label*='attach' i], button[aria-label*='upload' i], "
        "label[for*='file'], button[data-testid*='attach']"
    ).first
    async with page.expect_file_chooser() as fc_info:
        await attach_btn.click()
    file_chooser = await fc_info.value
    await file_chooser.set_files(str(image_path))

    # Fill prompt
    compose = page.locator(
        "textarea[placeholder], div[contenteditable='true']"
    ).first
    await compose.click()
    await compose.fill(prompt_text)

    # Submit
    send = page.locator(
        "button[aria-label*='send' i], button[type='submit'], "
        "button[data-testid*='send']"
    ).first
    await send.click()


async def _wait_and_download_video(
    page: Page, downloads_dir: Path, filename: str
) -> Path | None:
    """Wait for a video element or download link and save the clip."""
    try:
        # Strategy 1: a download is triggered automatically
        async with page.expect_download(timeout=180_000) as dl_info:
            # Click a download button if it appears
            try:
                await page.locator(
                    "button[aria-label*='download' i], a[download]"
                ).first.click(timeout=90_000)
            except Exception:
                pass
        download: Download = await dl_info.value
        dest = downloads_dir / filename
        await download.save_as(str(dest))
        return dest

    except Exception:
        pass

    # Strategy 2: extract <video src> and fetch it
    try:
        await page.wait_for_selector("video[src]", timeout=180_000)
        video_src = await page.eval_on_selector("video[src]", "el => el.src")
        if video_src and video_src.startswith("http"):
            resp = await page.request.get(video_src)
            if resp.ok:
                dest = downloads_dir / filename
                dest.write_bytes(await resp.body())
                return dest
    except Exception:
        pass

    return None


async def animate_scenes(
    context: BrowserContext,
    scenes: list[dict],
    image_paths: list[Path | None],
    downloads_dir: Path,
) -> list[Path | None]:
    """
    For each scene with a valid image, submit to Grok for animation.
    Returns list of video Paths (None on failure/missing image).
    """
    page = await _get_or_create_page(context)

    if "login" in page.url or "signin" in page.url:
        raise RuntimeError(
            "Not logged in to Grok. Please log in via the browser, then retry."
        )

    video_paths: list[Path | None] = []

    for scene, img_path in zip(scenes, image_paths):
        num = scene.get("scene_number", len(video_paths) + 1)

        if img_path is None or not img_path.exists():
            video_paths.append(None)
            continue

        dialogue = scene.get("dialogue", "")
        duration = scene.get("duration_seconds", 5)
        prompt_text = _ANIMATION_PROMPT_TEMPLATE.format(
            dialogue=dialogue, duration=duration
        )

        # Navigate to a fresh Grok chat for each scene
        await page.goto(GROK_URL, wait_until="domcontentloaded")
        await _wait_for_compose(page)

        await _attach_image_and_submit(page, img_path, prompt_text)

        video_path = await _wait_and_download_video(
            page, downloads_dir, f"clip_{num:02d}.mp4"
        )
        video_paths.append(video_path)

        await page.wait_for_timeout(2_000)

    return video_paths
