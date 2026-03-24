#!/usr/bin/env bash
# start.sh — AI Video Generator launcher
#
# • Finds docker / docker compose regardless of install location
# • If containers are already running → print URLs and exit (no browser open)
# • Otherwise builds (layer-cache makes this fast), starts, and opens browser once

set -euo pipefail

BACKEND_HEALTH="http://localhost:8000/api/health"
FRONTEND_URL="http://localhost:5173"

# ── Locate docker ─────────────────────────────────────────────────────────────
DOCKER=""
for candidate in docker /usr/local/bin/docker /opt/homebrew/bin/docker; do
    if command -v "$candidate" &>/dev/null; then
        DOCKER="$candidate"
        break
    fi
done

if [ -z "$DOCKER" ]; then
    echo "❌  Docker not found. Install Docker Desktop: https://docs.docker.com/get-docker/"
    exit 1
fi

# Prefer `docker compose` (v2 plugin) over standalone `docker-compose`
if "$DOCKER" compose version &>/dev/null 2>&1; then
    DC="$DOCKER compose"
elif command -v docker-compose &>/dev/null; then
    DC="docker-compose"
else
    echo "❌  docker compose plugin not found. Update Docker Desktop to v2+."
    exit 1
fi

# ── Move to repo root (wherever this script lives) ───────────────────────────
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Open browser helper ───────────────────────────────────────────────────────
open_browser() {
    if command -v open &>/dev/null; then
        open "$FRONTEND_URL"          # macOS
    elif command -v xdg-open &>/dev/null; then
        xdg-open "$FRONTEND_URL"      # Linux
    elif command -v start &>/dev/null; then
        start "$FRONTEND_URL"         # Windows Git Bash
    fi
}

# ── Container state check via docker compose ps ──────────────────────────────
# More reliable than an HTTP ping: works even when the server is still warming
# up after a restart (restart: unless-stopped brings containers back before
# uvicorn is ready, which would fool a bare HTTP check into thinking it's a
# cold start and open a second browser window).
containers_running() {
    $DC ps backend 2>/dev/null | grep -q "Up"
}

# HTTP check used only in the wait-loop below (not for already-running gate)
server_up() {
    curl -s --connect-timeout 2 -o /dev/null "$BACKEND_HEALTH" 2>/dev/null
}

# ── Already running? Skip build + start entirely ─────────────────────────────
if containers_running; then
    echo "✅  Stack is already running."
    echo "   Backend  → http://localhost:8000"
    echo "   Frontend → $FRONTEND_URL"
    exit 0
fi

# ── Build (fast when cache is warm) ──────────────────────────────────────────
echo "🔨  Building images..."
$DC build

# ── Start ─────────────────────────────────────────────────────────────────────
echo ""
echo "🚀  Starting containers..."
$DC up -d

# ── Wait for backend (up to 60 s) ────────────────────────────────────────────
echo ""
echo -n "⏳  Waiting for backend"
MAX=60
COUNT=0
until server_up; do
    sleep 1
    COUNT=$((COUNT + 1))
    echo -n "."
    if [ "$COUNT" -ge "$MAX" ]; then
        echo ""
        echo "❌  Backend did not respond after ${MAX}s."
        echo "   Check logs:  $DC logs backend"
        exit 1
    fi
done
echo " ready!"

# ── Done ─────────────────────────────────────────────────────────────────────
echo ""
echo "✅  Stack is up!"
echo "   Backend  → http://localhost:8000"
echo "   Frontend → $FRONTEND_URL"
echo ""
open_browser
echo "To stop:  $DC down"
