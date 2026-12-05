# Stage 1: Build React + Vite + TypeScript frontend
FROM node:22-alpine AS frontend-builder

WORKDIR /src
COPY . ./

RUN mkdir -p /build/frontend/src/components /build/frontend/src/lib /build/frontend/src/types /build/frontend/public && \
    if [ -d /src/frontend ]; then \
      cp -r /src/frontend/. /build/frontend/; \
    else \
      cp /src/package.json /src/index.html /src/vite.config.ts /src/tsconfig*.json /build/frontend/ && \
      (cp /src/package-lock.json /build/frontend/ 2>/dev/null || true) && \
      cp /src/main.tsx /src/App.tsx /src/index.css /build/frontend/src/ && \
      cp /src/api.ts /build/frontend/src/lib/ && \
      cp /src/media.ts /build/frontend/src/types/ && \
      cp /src/ThemeProvider.tsx /src/PlatformIcons.tsx /src/Header.tsx /src/Footer.tsx \
         /src/HowItWorks.tsx /src/FaqSection.tsx /src/LegalPages.tsx /src/MediaResults.tsx \
         /src/UrlAnalyzer.tsx /build/frontend/src/components/ && \
      (cp /src/favicon.svg /src/icons.svg /build/frontend/public/ 2>/dev/null || true); \
    fi

WORKDIR /build/frontend
RUN npm install --no-audit --no-fund && npm run build

# Stage 2: Python FastAPI backend + FFmpeg/FFprobe + compiled frontend
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    ENVIRONMENT=production \
    STATIC_DIR=/app/static \
    TEMP_DIR=/tmp/mediafetch_tmp

RUN apt-get update && \
    apt-get install -y --no-install-recommends ffmpeg ca-certificates && \
    rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --shell /bin/bash appuser

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . /tmp/repo_src
RUN mkdir -p /app/app/platforms /app/app/services && \
    if [ -d /tmp/repo_src/backend/app ]; then \
      cp -r /tmp/repo_src/backend/app/. /app/app/; \
    else \
      touch /app/app/__init__.py /app/app/platforms/__init__.py /app/app/services/__init__.py && \
      cp /tmp/repo_src/main.py /tmp/repo_src/config.py /tmp/repo_src/models.py /tmp/repo_src/security.py /app/app/ && \
      cp /tmp/repo_src/base.py /tmp/repo_src/registry.py /app/app/platforms/ && \
      cp /tmp/repo_src/extractor.py /tmp/repo_src/downloader.py /tmp/repo_src/job_manager.py /app/app/services/; \
    fi && \
    rm -rf /tmp/repo_src

COPY --from=frontend-builder /build/frontend/dist ./static

RUN mkdir -p /tmp/mediafetch_tmp && chown -R appuser:appuser /app /tmp/mediafetch_tmp
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; port = os.environ.get('PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=3)" || exit 1

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers"]
