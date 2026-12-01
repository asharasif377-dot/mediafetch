from __future__ import annotations

import asyncio
import mimetypes
import shutil
import time
import uuid
from pathlib import Path
from typing import AsyncIterator
from urllib.parse import quote, urlparse

import httpx
import yt_dlp
from fastapi.responses import StreamingResponse

from app.config import get_ffmpeg_path, settings
from app.platforms.registry import detect_platform
from app.security import SecurityError, assert_host_is_public, sanitize_filename

_download_semaphore = asyncio.Semaphore(settings.max_concurrent_downloads)

MIME_MAP = {
    "mp4": "video/mp4",
    "webm": "video/webm",
    "mkv": "video/x-matroska",
    "mp3": "audio/mpeg",
    "m4a": "audio/mp4",
    "opus": "audio/opus",
    "ogg": "audio/ogg",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
}

CHUNK_SIZE = 256 * 1024  # 256 KB streaming chunks


def _content_disposition(filename: str) -> str:
    ascii_fallback = filename.encode("ascii", "ignore").decode("ascii") or "download"
    encoded = quote(filename)
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{encoded}"


def _mime_for_ext(ext: str) -> str:
    clean = (ext or "").lower().lstrip(".")
    if clean in MIME_MAP:
        return MIME_MAP[clean]
    guessed, _ = mimetypes.guess_type(f"file.{clean}")
    return guessed or "application/octet-stream"


def cleanup_stale_temp_dirs(max_age_seconds: int = 3600) -> None:
    """Remove any leftover temporary job directories older than max_age_seconds."""
    base = settings.resolved_temp_dir
    now = time.time()
    for child in base.iterdir():
        if child.is_dir():
            try:
                if now - child.stat().st_mtime > max_age_seconds:
                    shutil.rmtree(child, ignore_errors=True)
            except OSError:
                pass


async def stream_thumbnail(payload: dict, as_attachment: bool) -> StreamingResponse:
    target_url = payload.get("url", "")
    parsed = urlparse(target_url)
    if not parsed.hostname:
        raise SecurityError("INVALID_URL", "Invalid thumbnail URL.")
    assert_host_is_public(parsed.hostname)

    ext = payload.get("ext", "jpg")
    filename = sanitize_filename(payload.get("title", "thumbnail"), ext, payload.get("quality_label", ""))

    client = httpx.AsyncClient(
        follow_redirects=True,
        timeout=httpx.Timeout(20.0),
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
    )
    try:
        req = client.build_request("GET", target_url)
        upstream = await client.send(req, stream=True)
        if upstream.status_code >= 400:
            await upstream.aclose()
            await client.aclose()
            raise SecurityError("EXTRACTION_FAILED", "Thumbnail could not be retrieved.", status_code=502, retryable=True)
    except SecurityError:
        raise
    except httpx.HTTPError as exc:
        await client.aclose()
        raise SecurityError("NETWORK_ERROR", "Failed to fetch thumbnail.", status_code=502, retryable=True) from exc

    content_type = upstream.headers.get("content-type") or _mime_for_ext(ext)
    headers: dict[str, str] = {"Cache-Control": "public, max-age=300"}
    if as_attachment:
        headers["Content-Disposition"] = _content_disposition(filename)
    if upstream.headers.get("content-length"):
        headers["Content-Length"] = upstream.headers["content-length"]

    async def _iter_bytes() -> AsyncIterator[bytes]:
        try:
            async for chunk in upstream.aiter_bytes(CHUNK_SIZE):
                yield chunk
        finally:
            await upstream.aclose()
            await client.aclose()

    return StreamingResponse(_iter_bytes(), media_type=content_type, headers=headers)


def _run_ydl_download(
    url: str,
    job_dir: Path,
    format_id: str,
    kind: str,
    ext: str,
    needs_merge: bool,
    convert_mp3: bool,
) -> Path:
    ffmpeg_path = get_ffmpeg_path()
    out_template = str(job_dir / "media.%(ext)s")

    ydl_opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "outtmpl": out_template,
        "socket_timeout": 30,
        "retries": 3,
        "max_filesize": settings.max_file_size_bytes,
    }
    if ffmpeg_path:
        ydl_opts["ffmpeg_location"] = ffmpeg_path

    if kind == "audio":
        ydl_opts["format"] = format_id
        if convert_mp3:
            if not ffmpeg_path:
                raise SecurityError("EXTRACTION_FAILED", "FFmpeg is not available for MP3 conversion.", status_code=500)
            ydl_opts["postprocessors"] = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ]
    else:
        if needs_merge:
            if not ffmpeg_path:
                raise SecurityError("EXTRACTION_FAILED", "FFmpeg is required to merge this high-resolution stream.", status_code=500)
            # Prefer compatible audio container for lossless stream copy (-c copy)
            if ext == "mp4":
                ydl_opts["format"] = f"{format_id}+bestaudio[ext=m4a]/bestaudio"
                ydl_opts["merge_output_format"] = "mp4"
            else:
                ydl_opts["format"] = f"{format_id}+bestaudio[ext=webm]/bestaudio"
                ydl_opts["merge_output_format"] = "webm"
            # yt-dlp uses lossless stream copy by default when containers/codecs are compatible
        else:
            ydl_opts["format"] = format_id

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])

    files = [p for p in job_dir.iterdir() if p.is_file() and not p.name.endswith(".part")]
    if not files:
        raise SecurityError(
            "EXTRACTION_FAILED",
            "The requested resolution or format could not be downloaded.",
            status_code=422,
            retryable=True,
        )
    # Pick the largest finalized output file (the merged result)
    files.sort(key=lambda p: p.stat().st_size, reverse=True)
    return files[0]


async def stream_media_download(payload: dict) -> StreamingResponse:
    kind = payload.get("kind", "video")
    if kind == "thumbnail":
        return await stream_thumbnail(payload, as_attachment=True)

    url = payload.get("url", "")
    adapter = detect_platform(url)
    if not adapter:
        raise SecurityError("UNSUPPORTED_PLATFORM", "Unsupported platform URL.", status_code=400)
    parsed = urlparse(url)
    if not parsed.hostname:
        raise SecurityError("INVALID_URL", "Invalid URL.", status_code=400)
    assert_host_is_public(parsed.hostname)

    # Acquire concurrency slot with short wait so server overload is reported clearly
    try:
        await asyncio.wait_for(_download_semaphore.acquire(), timeout=3.0)
    except asyncio.TimeoutError as exc:
        raise SecurityError(
            "SERVER_OVERLOAD",
            "The download server is currently busy. Please try again in a few moments.",
            status_code=503,
            retryable=True,
        ) from exc

    job_dir = settings.resolved_temp_dir / f"job_{uuid.uuid4().hex}"
    job_dir.mkdir(parents=True, exist_ok=True)
    released = False

    def _release() -> None:
        nonlocal released
        if not released:
            released = True
            _download_semaphore.release()

    try:
        output_file = await asyncio.wait_for(
            asyncio.to_thread(
                _run_ydl_download,
                url,
                job_dir,
                str(payload.get("format_id", "")),
                kind,
                str(payload.get("ext", "mp4")),
                bool(payload.get("needs_merge", False)),
                bool(payload.get("convert_mp3", False)),
            ),
            timeout=settings.download_timeout_seconds,
        )
    except asyncio.TimeoutError as exc:
        shutil.rmtree(job_dir, ignore_errors=True)
        _release()
        raise SecurityError(
            "DOWNLOAD_TIMEOUT",
            "The media download timed out. Try a smaller resolution or try again.",
            status_code=504,
            retryable=True,
        ) from exc
    except SecurityError:
        shutil.rmtree(job_dir, ignore_errors=True)
        _release()
        raise
    except Exception as exc:
        shutil.rmtree(job_dir, ignore_errors=True)
        _release()
        raise SecurityError(
            "EXTRACTION_FAILED",
            "Failed to prepare the selected format for download. Please try another format or retry.",
            status_code=502,
            retryable=True,
        ) from exc

    file_size = output_file.stat().st_size
    if file_size > settings.max_file_size_bytes:
        shutil.rmtree(job_dir, ignore_errors=True)
        _release()
        raise SecurityError(
            "FILE_TOO_LARGE",
            f"The selected file exceeds the {settings.max_file_size_mb} MB size limit.",
            status_code=413,
        )

    actual_ext = output_file.suffix.lstrip(".") or payload.get("ext", "mp4")
    filename = sanitize_filename(
        payload.get("title", "mediafetch_download"),
        actual_ext,
        payload.get("quality_label", ""),
    )

    async def _file_stream() -> AsyncIterator[bytes]:
        try:
            with open(output_file, "rb") as f:
                while True:
                    chunk = await asyncio.to_thread(f.read, CHUNK_SIZE)
                    if not chunk:
                        break
                    yield chunk
        finally:
            shutil.rmtree(job_dir, ignore_errors=True)
            _release()

    headers = {
        "Content-Disposition": _content_disposition(filename),
        "Content-Length": str(file_size),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-store",
    }
    return StreamingResponse(
        _file_stream(),
        media_type=_mime_for_ext(actual_ext),
        headers=headers,
    )
