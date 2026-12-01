# MediaFetch

Production-ready public media analyzer and downloader built with React + Vite + TypeScript and Python FastAPI, packaged as a single Docker Web Service for [Render.com](https://render.com).

## Features

- Same-origin React + Vite frontend served directly by FastAPI (single `onrender.com` URL).
- Modular platform adapters for publicly accessible links from YouTube, TikTok, Facebook, Instagram, Snapchat, and Pinterest.
- Bounded background job queue (`POST /api/jobs`, `GET /api/jobs/{id}`, `DELETE /api/jobs/{id}`) with deduplication, cancellation, and progress tracking.
- Lossless FFmpeg stream merging (configurable thread cap) and FFprobe output verification.
- Strict domain allowlisting, SSRF/private-IP/redirect protection, sliding-window rate limiting, HMAC-signed short-lived download tokens, and automatic temporary file cleanup.

## Local Development

```bash
# 1. Build frontend
cd frontend
npm install
npm run build

# 2. Run backend (serves both API and compiled frontend on http://127.0.0.1:8000)
cd ../backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r ../requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

For hot-reloading frontend development, run `npm run dev` in `frontend/` (proxies `/api` and `/health` to `http://127.0.0.1:8000`).

## Deploy to Render

1. Push this repository to GitHub.
2. In the Render dashboard, select **New +** -> **Blueprint** and connect your GitHub repository (`render.yaml` is detected automatically).
3. Render builds the multi-stage `Dockerfile` (compiling the Vite frontend and installing FFmpeg/FFprobe + FastAPI) and exposes the complete app on your `https://<service>.onrender.com` URL with `/health` configured as the health check.
