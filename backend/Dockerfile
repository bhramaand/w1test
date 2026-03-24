FROM python:3.11-slim

# ── System deps ──────────────────────────────────────────────────────────────
# ffmpeg  : video encoding (MoviePy)
# Playwright installs Chromium deps itself via `--with-deps`
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        ffmpeg \
        # Fonts needed for MoviePy TextClip captions
        fonts-liberation \
        fonts-dejavu-core \
        # Required by `playwright install --with-deps` in slim images
        ca-certificates \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# ── Python deps (including playwright) ───────────────────────────────────────
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ── Install Chromium + all of its system libraries in one step ────────────────
# --with-deps handles libatk, libnss3, libgbm, libasound2, xvfb, etc.
RUN playwright install chromium --with-deps

# ── Application code ──────────────────────────────────────────────────────────
COPY main.py .
COPY automation/ ./automation/
COPY entrypoint.sh .
RUN chmod +x entrypoint.sh

# ── Runtime defaults ─────────────────────────────────────────────────────────
# In Docker the browser must be headless (no display server).
# Set PLAYWRIGHT_HEADLESS=false only when running locally with a real desktop.
ENV PLAYWRIGHT_HEADLESS=true \
    PYTHONUNBUFFERED=1

EXPOSE 8000

ENTRYPOINT ["./entrypoint.sh"]
