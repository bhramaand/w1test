"""ChatGPT agent — generates an animated story script.

Navigates to chat.openai.com, submits a structured prompt, and parses
the JSON response into scene/character data.
"""
import json
import re

from playwright.async_api import BrowserContext, Page

LOGIN_URL = "https://chatgpt.com"
CHAT_URL = "https://chatgpt.com/"

SYSTEM_PROMPT_TEMPLATE = """\
You are a professional animation scriptwriter.

Given the concept: "{concept}"

Return ONLY a valid JSON object (no markdown, no explanation) with this structure:
{{
  "title": "Short catchy title",
  "art_style": "{style}",
  "characters": [
    {{
      "name": "CharacterName",
      "visual": "Detailed visual description for image generation (3D animated look, specific colors, features)"
    }}
  ],
  "scenes": [
    {{
      "scene_number": 1,
      "setting": "Where and when the scene takes place",
      "action": "What physically happens in the scene",
      "image_prompt": "Highly detailed image-generation prompt for this exact scene including character appearance, setting, lighting, camera angle, {style}",
      "speaker": "CharacterName",
      "dialogue": "The exact words the character speaks aloud in this scene",
      "duration_seconds": 5
    }}
  ]
}}

Rules:
- Exactly {num_scenes} scenes
- Each scene must have one speaking character
- image_prompt must be self-contained (assume reader has no prior context)
- Keep dialogue under 20 words per scene
- Return pure JSON only
"""


async def _wait_for_page_ready(page: Page) -> None:
    """Wait until ChatGPT's compose box is visible."""
    await page.wait_for_selector(
        "div#prompt-textarea, textarea[data-id='prompt-textarea'], "
        "div[contenteditable='true'][data-placeholder]",
        timeout=30_000,
    )


async def _get_or_create_page(context: BrowserContext) -> Page:
    pages = context.pages
    for p in pages:
        if "chatgpt.com" in p.url or "openai.com" in p.url:
            await p.bring_to_front()
            return p
    page = await context.new_page()
    await page.goto(CHAT_URL, wait_until="domcontentloaded")
    return page


async def generate_script(
    context: BrowserContext,
    concept: str,
    num_scenes: int = 5,
    style: str = "3D animated Pixar style, vibrant colors, cinematic",
) -> dict:
    """
    Opens ChatGPT, submits a structured prompt, returns parsed script dict.

    Raises RuntimeError if parsing fails after retries.
    """
    page = await _get_or_create_page(context)

    # Check for login wall
    if "login" in page.url or "auth" in page.url:
        raise RuntimeError(
            "Not logged in to ChatGPT. Please log in via the browser window, then retry."
        )

    # Navigate to a fresh chat
    await page.goto(CHAT_URL, wait_until="domcontentloaded")
    await _wait_for_page_ready(page)

    prompt_text = SYSTEM_PROMPT_TEMPLATE.format(
        concept=concept,
        style=style,
        num_scenes=num_scenes,
    )

    # Find and fill the compose area (handles both textarea and contenteditable)
    compose = page.locator(
        "div#prompt-textarea, textarea[data-id='prompt-textarea'], "
        "div[contenteditable='true'][data-placeholder]"
    ).first
    await compose.click()
    await compose.fill(prompt_text)

    # Submit
    send_btn = page.locator("button[data-testid='send-button'], button[aria-label='Send message']").first
    await send_btn.click()

    # Wait for the response to finish streaming (send button re-enables)
    await page.wait_for_selector(
        "button[data-testid='send-button']:not([disabled]), "
        "button[aria-label='Send message']:not([disabled])",
        timeout=120_000,
        state="visible",
    )
    # Brief extra wait for any trailing stream tokens
    await page.wait_for_timeout(1_500)

    # Extract assistant message text
    messages = await page.locator(
        "[data-message-author-role='assistant'], .markdown.prose"
    ).all_text_contents()

    raw_text = "\n".join(messages).strip()

    # Extract JSON block
    json_match = re.search(r"\{[\s\S]*\}", raw_text)
    if not json_match:
        raise RuntimeError(
            f"ChatGPT did not return valid JSON. Raw response:\n{raw_text[:500]}"
        )

    try:
        script = json.loads(json_match.group())
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Failed to parse ChatGPT JSON: {exc}\nRaw: {raw_text[:500]}") from exc

    if "scenes" not in script or not script["scenes"]:
        raise RuntimeError("Script JSON missing 'scenes' key.")

    return script
