FROM python:3.13-slim

# ffmpeg for editing, the X/GL libraries are what headless Blender (bpy) links to.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg fontconfig curl ca-certificates \
       libx11-6 libxrender1 libxfixes3 libxi6 libxkbcommon0 libxext6 libsm6 libice6 libgl1 libgomp1 \
    && apt-get clean

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Free narrator voice (LibriTTS, CC BY 4.0), used when no ElevenLabs key is set.
RUN mkdir -p voices \
    && curl -fsSL https://github.com/rhasspy/piper/releases/download/v0.0.2/voice-en-us-libritts-high.tar.gz \
       | tar xz -C voices

# Remotion text overlay (optional, OVERLAY_MODE / dashboard; see docs/remotion-overlay.md):
# Node from the official image, the libraries Chrome Headless Shell needs, then the
# Remotion project and its browser, so nothing is downloaded at render time.
COPY --from=node:22-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=node:22-slim /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -sf ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -sf ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && apt-get update \
    && pkgs="" && for p in libstdc++6 libnss3 libdbus-1-3 libatk1.0-0 libatk-bridge2.0-0 libgbm1 libxrandr2 libxcomposite1 \
       libxdamage1 libpango-1.0-0 libcairo2 libcups2 libasound2; do \
         if apt-cache show "${p}t64" >/dev/null 2>&1; then pkgs="$pkgs ${p}t64"; else pkgs="$pkgs $p"; fi; done \
    && apt-get install -y --no-install-recommends $pkgs \
    && apt-get clean
COPY remotion/package.json remotion/package-lock.json remotion/
RUN cd remotion && npm ci --no-audit --no-fund && npx remotion browser ensure

COPY . .

ENV DATA_DIR=/data PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s --retries=5 CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["uvicorn", "b2a.server:app", "--host", "0.0.0.0", "--port", "8000"]
