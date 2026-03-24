"""Gemini agent — generates consistent character images scene-by-scene.

Uses gemini.google.com (Gemini 2.0 with Imagen 3 image generation).
Images are captured via network response interception.
"""
import base64
import re
from pathlib import Path

from playwright.async_api import BrowserContext, Page, Response

GEMINI_URL = "https://gemini.google.com/app"

# Capture both Imagen CDN patterns and inline base64
_IMAGE_URL_PATTERNS = [
    re.compile(r"generativelanguage\.googleapis\.com.*alt=media"),
    re.compile(r"uc\?export=download.*googleusercontent"),
]


async def _get_or_create_page(context: BrowserContext) -> Page:
    for p in context.pages:
        if "gemini.google.com" in p.url:
            await p.bring_to_front()
            return p
    page = await context.new_page()
    await page.goto(GEMINI_URL, wait_until="domcontentloaded")
    return page


async def _wait_for_compose(page: Page) -> None:
    await page.wait_for_selector(
        "rich-textarea div[contenteditable='true'], "
        "div.ql-editor[contenteditable='true'], "
        "textarea[aria-label]",
        timeout=30_000,
    )


async def _submit_prompt(page: Page, prompt: str) -> None:
    compose = page.locator(
        "rich-textarea div[contenteditable='true'], "
        "div.ql-editor[contenteditable='true']"
    ).first
    await compose.click()
    await compose.fill(prompt)

    send = page.locator(
        "button[aria-label='Send message'], button.send-button, mat-icon-button[aria-label*='send' i]"
    ).first
    await send.click()


async def _capture_first_image(page: Page, downloads_dir: Path) -> Path | None:
    """
    Wait for Gemini to generate an image and save it locally.
    Strategy: intercept image responses, also check <img> tags in response.
    """
    captured: list[bytes] = []

    async def handle_response(response: Response) -> None:
        url = response.url
        ct = response.headers.get("content-type", "")
        if "image" in ct and any(p.search(url) for p in _IMAGE_URL_PATTERNS):
            try:
                body = await response.body()
                captured.append(body)
            except Exception:
                pass

    page.on("response", handle_response)

    # Wait for the response bubble to stop generating
    await page.wait_for_selector(
        "model-response .response-content img, "
        "message-content img[src*='generativelanguage'], "
        "img[alt*='Generated image']",
        timeout=90_000,
    )
    await page.wait_for_timeout(1_000)

    page.remove_listener("response", handle_response)

    # Method 1: bytes intercepted via network
    if captured:
        img_path = downloads_dir / f"scene_{id(captured)}.png"
        img_path.write_bytes(captured[0])
        return img_path

    # Method 2: extract src of first generated <img>
    img_srcs = await page.eval_on_selector_all(
        "model-response img, message-content img",
        "els => els.map(e => e.src)",
    )
    for src in img_srcs:
        if src.startswith("data:image"):
            _, b64 = src.split(",", 1)
            img_path = downloads_dir / f"scene_{abs(hash(src))}.png"
            img_path.write_bytes(base64.b64decode(b64))
            return img_path
        if src.startswith("http"):
            resp = await page.request.get(src)
            if resp.ok:
                img_path = downloads_dir / f"scene_{abs(hash(src))}.png"
                img_path.write_bytes(await resp.body())
                return img_path

    return None


async def generate_images(
    context: BrowserContext,
    scenes: list[dict],
    downloads_dir: Path,
) -> list[Path | None]:
    """
    For each scene, send the image_prompt to Gemini and save the result.
    Returns a list of Paths (or None for failures) matching scene order.
    """
    page = await _get_or_create_page(context)

    if "accounts.google.com" in page.url or "/signin" in page.url:
        raise RuntimeError(
            "Not logged in to Google. Please sign in via the browser window, then retry."
        )

    await page.goto(GEMINI_URL, wait_until="domcontentloaded")
    await _wait_for_compose(page)

    image_paths: list[Path | None] = []

    for scene in scenes:
        num = scene.get("scene_number", len(image_paths) + 1)
        raw_prompt = scene.get("image_prompt", scene.get("setting", ""))
        # Prefix to force image generation
        full_prompt = f"Generate an image: {raw_prompt}"

        await _submit_prompt(page, full_prompt)

        try:
            img_path = await _capture_first_image(page, downloads_dir)
            if img_path:
                # Rename with scene number for clarity
                named = downloads_dir / f"scene_{num:02d}.png"
                img_path.rename(named)
                image_paths.append(named)
            else:
                image_paths.append(None)
        except Exception:
            image_paths.append(None)

        # Short pause before next scene to avoid rate-limiting
        await page.wait_for_timeout(2_000)

    return image_paths
