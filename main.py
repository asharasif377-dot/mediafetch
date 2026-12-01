from __future__ import annotations

from contextlib import asynccontextmanager
from urllib.parse import urlparse

import yt_dlp
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from app.config import get_ffmpeg_path, get_ffprobe_path, settings
from app.models import (
    AnalyzeRequest,
    CreateJobRequest,
    ErrorResponse,
    JobStatusResponse,
    MediaAnalysisResponse,
)
from app.platforms.registry import detect_platform, is_allowed_host
from app.security import (
    SecurityError,
    assert_host_is_public,
    rate_limiter,
    resolve_safe_redirects,
    validate_url_syntax,
    verify_download_token,
)
from app.services.downloader import cleanup_stale_temp_dirs, stream_thumbnail
from app.services.extractor import analyze_media
from app.services.job_manager import job_manager


@asynccontextmanager
async def lifespan(_app: FastAPI):
    cleanup_stale_temp_dirs(max_age_seconds=0)
    job_manager.start()
    yield
    await job_manager.shutdown()
    cleanup_stale_temp_dirs(max_age_seconds=0)


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    docs_url="/docs" if settings.environment != "production" else None,
    redoc_url=None,
    lifespan=lifespan,
)

if settings.cors_origin_list:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
        expose_headers=["Content-Disposition", "Content-Length"],
    )


def _client_ip(request: Request) -> str:
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _base_site_url(request: Request) -> str:
    if settings.site_url:
        return settings.site_url.rstrip("/")
    return str(request.base_url).rstrip("/")


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.exception_handler(SecurityError)
async def security_error_handler(_request: Request, exc: SecurityError):
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(code=exc.code, message=exc.message, retryable=exc.retryable).model_dump(),
    )


@app.exception_handler(Exception)
async def generic_error_handler(_request: Request, _exc: Exception):
    return JSONResponse(
        status_code=500,
        content=ErrorResponse(
            code="INTERNAL_ERROR",
            message="An unexpected server error occurred. Please try again later.",
            retryable=True,
        ).model_dump(),
    )


@app.get("/health")
async def health_check():
    return {
        "status": "ok",
        "service": settings.app_name,
        "ffmpeg_available": get_ffmpeg_path() is not None,
        "ffprobe_available": get_ffprobe_path() is not None,
        "yt_dlp_version": yt_dlp.version.__version__,
        "active_jobs": job_manager.active_count,
        "queued_jobs": job_manager.queued_count,
        "max_concurrent_downloads": settings.max_concurrent_downloads,
    }


@app.post("/api/analyze", response_model=MediaAnalysisResponse)
async def analyze_endpoint(body: AnalyzeRequest, request: Request):
    ip = _client_ip(request)
    rate_limiter.check(f"analyze:{ip}", limit=settings.rate_limit_analyze_per_min)

    normalized_url = validate_url_syntax(body.url)
    host = urlparse(normalized_url).hostname or ""
    assert_host_is_public(host)

    adapter = detect_platform(normalized_url)
    if not adapter:
        raise SecurityError(
            "UNSUPPORTED_PLATFORM",
            "This platform is not supported. MediaFetch supports public links from YouTube, TikTok, Facebook, Instagram, Snapchat, and Pinterest.",
            status_code=400,
        )

    if adapter.is_short_link(host):
        normalized_url = await resolve_safe_redirects(normalized_url, is_allowed_host)
        adapter = detect_platform(normalized_url)
        if not adapter:
            raise SecurityError(
                "UNSUPPORTED_PLATFORM",
                "The resolved destination is not on a supported platform.",
                status_code=400,
            )

    normalized_url = adapter.normalize_url(normalized_url)
    return await analyze_media(normalized_url, adapter)


@app.post("/api/jobs", response_model=JobStatusResponse, status_code=202)
async def create_job_endpoint(body: CreateJobRequest, request: Request):
    ip = _client_ip(request)
    rate_limiter.check(f"jobs:{ip}", limit=settings.rate_limit_jobs_per_min)
    payload = verify_download_token(body.token)
    return job_manager.create_job(payload)


@app.get("/api/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_endpoint(job_id: str):
    return job_manager.get_job(job_id)


@app.delete("/api/jobs/{job_id}", response_model=JobStatusResponse)
async def delete_job_endpoint(job_id: str):
    return job_manager.cancel_job(job_id)


@app.get("/api/download/{token}")
async def download_endpoint(token: str, request: Request):
    ip = _client_ip(request)
    rate_limiter.check(f"download:{ip}", limit=settings.rate_limit_download_per_min)
    payload = verify_download_token(token)
    kind = payload.get("kind")
    if kind == "job_file":
        return job_manager.stream_completed_job(str(payload.get("job_id", "")))
    if kind == "thumbnail":
        return await stream_thumbnail(payload, as_attachment=True)
    raise SecurityError("INVALID_TOKEN", "Invalid download token type.", status_code=400)


@app.get("/api/thumbnail/{token}")
async def thumbnail_endpoint(token: str):
    payload = verify_download_token(token)
    if payload.get("kind") != "thumbnail":
        raise SecurityError("INVALID_TOKEN", "Invalid thumbnail token.", status_code=400)
    return await stream_thumbnail(payload, as_attachment=False)


@app.get("/robots.txt", response_class=PlainTextResponse)
async def robots_txt(request: Request):
    base = _base_site_url(request)
    return f"User-agent: *\nAllow: /\nDisallow: /api/\nSitemap: {base}/sitemap.xml\n"


@app.get("/sitemap.xml")
async def sitemap_xml(request: Request):
    base = _base_site_url(request)
    urls = ["/", "/privacy", "/terms", "/copyright"]
    items = "".join(
        f"<url><loc>{base}{path}</loc><changefreq>{'weekly' if path == '/' else 'monthly'}</changefreq></url>"
        for path in urls
    )
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{items}</urlset>'
    return Response(content=xml, media_type="application/xml")


# Mount compiled React + Vite frontend on the same origin when present
_static_dir = settings.resolved_static_dir
if _static_dir is not None:
    assets_dir = _static_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(
                status_code=404,
                content=ErrorResponse(code="NOT_FOUND", message="API endpoint not found.", retryable=False).model_dump(),
            )
        candidate = (_static_dir / full_path).resolve()
        if full_path and candidate.is_file() and _static_dir.resolve() in candidate.parents:
            return FileResponse(str(candidate))
        return FileResponse(str(_static_dir / "index.html"))
