"""Shared browser context management.

Uses a persistent Chromium profile so the user stays logged in to
ChatGPT across runs.

Headless mode is controlled by the PLAYWRIGHT_HEADLESS env var:
  - false (default locally) → headed browser, user can see it and log in
  - true  (default in Docker) → headless, uses pre-saved profile volume
"""
import os
import tempfile
from pathlib import Path

from playwright.async_api import BrowserContext, Playwright

# Where the persistent login session is stored.
# Mount this as a Docker volume to survive container restarts.
PROFILE_DIR = Path(os.environ.get(
    "BROWSER_PROFILE_DIR",
    str(Path.home() / ".inn_automation" / "browser_profile")
))
PROFILE_DIR.mkdir(parents=True, exist_ok=True)

# Where generated files land.
# Mount this as a Docker volume to expose outputs to the host.
DOWNLOADS_DIR = Path(os.environ.get(
    "DOWNLOADS_DIR",
    str(Path(tempfile.gettempdir()) / "inn_automation")
))
DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)

# true in Docker, false locally (user can override either way)
_HEADLESS = os.environ.get("PLAYWRIGHT_HEADLESS", "false").lower() == "true"


async def create_context(playwright: Playwright) -> BrowserContext:
    """Return a persistent browser context that preserves login sessions."""
    launch_args = ["--no-sandbox", "--disable-dev-shm-usage"]

    if not _HEADLESS:
        # Prevent sites from detecting automation
        launch_args += ["--disable-blink-features=AutomationControlled"]

    return await playwright.chromium.launch_persistent_context(
        str(PROFILE_DIR),
        headless=_HEADLESS,
        viewport={"width": 1280, "height": 800},
        accept_downloads=True,
        args=launch_args,
        ignore_default_args=["--enable-automation"] if not _HEADLESS else [],
    )
