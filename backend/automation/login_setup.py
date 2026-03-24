"""One-time login helper.

Run this ONCE to save your ChatGPT (and optionally Gemini/Grok/CapCut)
session cookies into the persistent browser profile volume.

Usage
─────
Local:
    cd backend && python automation/login_setup.py

Docker (first time only):
    docker compose run --rm -e PLAYWRIGHT_HEADLESS=false backend \
        python automation/login_setup.py

The script opens a real browser window.  Log in to each site when prompted,
then press Enter in the terminal to save and close.

The saved profile is stored in $BROWSER_PROFILE_DIR (default:
~/.inn_automation/browser_profile) and is reused on every pipeline run.
"""
import asyncio
import os

from playwright.async_api import async_playwright
from automation.browser import PROFILE_DIR

SITES = [
    ("ChatGPT",  "https://chatgpt.com"),
    ("Gemini",   "https://gemini.google.com"),
    ("Grok",     "https://grok.com"),
    ("CapCut",   "https://www.capcut.com"),
]


async def main() -> None:
    # Force headed mode regardless of env var — login requires a visible browser
    os.environ["PLAYWRIGHT_HEADLESS"] = "false"
    # Re-import after env change so the flag is picked up
    import importlib
    import automation.browser as bmod
    importlib.reload(bmod)

    print(f"\n📁  Profile directory: {PROFILE_DIR}\n")

    async with async_playwright() as pw:
        ctx = await bmod.create_context(pw)
        page = await ctx.new_page()

        for name, url in SITES:
            print(f"🌐  Opening {name} ({url})...")
            await page.goto(url, wait_until="domcontentloaded")
            input(f"   → Log in to {name} in the browser, then press Enter here... ")
            print(f"   ✅  {name} session saved.\n")

        await ctx.close()

    print("✅  All sessions saved to profile.")
    print("   You can now start the full stack:\n")
    print("   docker compose up --build\n")


if __name__ == "__main__":
    asyncio.run(main())
