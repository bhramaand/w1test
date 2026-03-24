#!/usr/bin/env bash
# Backend container entrypoint.
#
# Responsibilities:
#   1. Ensure required directories exist on the mounted volumes
#   2. Detect first-run (no browser profile saved) and print login instructions
#   3. Start uvicorn — skip if it is already listening on :8000

set -euo pipefail

PROFILE_DIR="${BROWSER_PROFILE_DIR:-/data/browser_profile}"
DOWNLOADS_DIR="${DOWNLOADS_DIR:-/data/downloads}"
PORT=8000

# ── 1. Ensure volume directories exist ───────────────────────────────────────
mkdir -p "$PROFILE_DIR" "$DOWNLOADS_DIR"

# ── 2. First-run detection ───────────────────────────────────────────────────
# The profile is considered "empty" when it has no subdirectories — Chromium
# creates them after the first successful login.
PROFILE_READY=false
if [ -d "$PROFILE_DIR" ] && [ "$(find "$PROFILE_DIR" -mindepth 1 -maxdepth 1 -type d | wc -l)" -gt 0 ]; then
    PROFILE_READY=true
fi

if [ "$PROFILE_READY" = "false" ]; then
    echo ""
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║  ⚠️   FIRST RUN — Browser sessions not yet saved             ║"
    echo "║                                                              ║"
    echo "║  The Animation Studio pipeline needs you to be logged in     ║"
    echo "║  to ChatGPT, Gemini, Grok, and CapCut.                      ║"
    echo "║                                                              ║"
    echo "║  Run the one-time login helper (from the HOST):              ║"
    echo "║                                                              ║"
    echo "║  docker compose run --rm \\                                  ║"
    echo "║    -e PLAYWRIGHT_HEADLESS=false backend \\                   ║"
    echo "║    python automation/login_setup.py                         ║"
    echo "║                                                              ║"
    echo "║  Quick Video (Ken Burns) and HF Video work without login.   ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
    echo ""
fi

# ── 3. Skip startup if server is already listening ───────────────────────────
# Handles the edge case of the container being exec'd a second time or
# a process supervisor restarting the entrypoint while uvicorn is alive.
if curl -sf "http://localhost:${PORT}/api/health" > /dev/null 2>&1; then
    echo "✅  Server already running on :${PORT} — nothing to do."
    exit 0
fi

# ── 4. Start uvicorn ─────────────────────────────────────────────────────────
echo "🚀  Starting AI Video Generator on :${PORT} ..."
exec uvicorn main:app --host 0.0.0.0 --port "$PORT"
