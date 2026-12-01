from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, AsyncIterator
from urllib.parse import quote, urlparse

import yt_dlp
from fastapi.responses import StreamingResponse

from app.config import get_ffmpeg_path, get_ffprobe_path, settings
from app.models import JobStatusLiteral, JobStatusResponse
from app.platforms.registry import detect_platform
from app.security import (
    SecurityError,
    assert_host_is_public,
    create_download_token,
    sanitize_filename,
)
from app.services.downloader import CHUNK_SIZE, _content_disposition, _mime_for_ext


class _JobCancelledError(Exception):
    pass


@dataclass
class MediaJob:
    job_id: str
    dedup_key: str
    payload: dict[str, Any]
    job_dir: Path
    status: JobStatusLiteral = "queued"
    progress: int = 0
    stage_message: str = "Waiting in queue..."
    verified_width: int | None = None
    verified_height: int | None = None
    verified_has_audio: bool | None = None
    output_file: Path | None = None
    filename: str | None = None
    filesize: int | None = None
    download_token: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: float = field(default_factory=time.time)
    completed_at: float | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event)

    def to_response(self, queue_position: int | None = None) -> JobStatusResponse:
        return JobStatusResponse(
            job_id=self.job_id,
            status=self.status,
            progress=self.progress,
            stage_message=self.stage_message,
            queue_position=queue_position,
            verified_width=self.verified_width,
            verified_height=self.verified_height,
            verified_has_audio=self.verified_has_audio,
            filename=self.filename,
            filesize=self.filesize,
            download_token=self.download_token,
            error_code=self.error_code,
            error_message=self.error_message,
        )


def probe_media_file(file_path: Path) -> tuple[int | None, int | None, bool]:
    """
    Verify actual output resolution and audio presence using FFprobe (preferred)
    or FFmpeg stderr fallback when ffprobe is not installed locally.
    """
    ffprobe = get_ffprobe_path()
    if ffprobe:
        try:
            proc = subprocess.run(
                [
                    ffprobe,
                    "-v",
                    "error",
                    "-print_format",
                    "json",
                    "-show_streams",
                    str(file_path),
                ],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if proc.returncode == 0 and proc.stdout:
                data = json.loads(proc.stdout)
                width = height = None
                has_audio = False
                for stream in data.get("streams", []):
                    ctype = stream.get("codec_type")
                    if ctype == "video" and width is None:
                        w = stream.get("width")
                        h = stream.get("height")
                        if isinstance(w, int) and isinstance(h, int) and w > 0 and h > 0:
                            width, height = w, h
                    elif ctype == "audio":
                        has_audio = True
                return width, height, has_audio
        except Exception:
            pass

    ffmpeg = get_ffmpeg_path()
    if ffmpeg:
        try:
            proc = subprocess.run(
                [ffmpeg, "-hide_banner", "-i", str(file_path)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            stderr = proc.stderr or ""
            width = height = None
            has_audio = "Audio:" in stderr
            for line in stderr.splitlines():
                if "Video:" in line:
                    m = re.search(r"(\d{2,5})x(\d{2,5})", line)
                    if m:
                        width, height = int(m.group(1)), int(m.group(2))
                        break
            return width, height, has_audio
        except Exception:
            pass

    return None, None, False


class JobManager:
    """Bounded background job queue optimized for low-memory Render instances."""

    def __init__(self) -> None:
        self._jobs: dict[str, MediaJob] = {}
        self._dedup_map: dict[str, str] = {}
        self._queue: asyncio.Queue[str] = asyncio.Queue(maxsize=settings.max_queue_size)
        self._pending_order: list[str] = []
        self._workers: list[asyncio.Task] = []
        self._sweeper_task: asyncio.Task | None = None
        self._active_count: int = 0
        self._started: bool = False

    @property
    def active_count(self) -> int:
        return self._active_count

    @property
    def queued_count(self) -> int:
        return self._queue.qsize()

    def start(self) -> None:
        if self._started:
            return
        self._started = True
        worker_count = max(1, settings.max_concurrent_downloads)
        for i in range(worker_count):
            self._workers.append(asyncio.create_task(self._worker_loop(i)))
        self._sweeper_task = asyncio.create_task(self._sweeper_loop())

    async def shutdown(self) -> None:
        for job in list(self._jobs.values()):
            job.cancel_event.set()
        for w in self._workers:
            w.cancel()
        if self._sweeper_task:
            self._sweeper_task.cancel()
        self._workers.clear()
        self._sweeper_task = None
        self._started = False
        # Clean up all temporary job folders on shutdown
        for job in list(self._jobs.values()):
            shutil.rmtree(job.job_dir, ignore_errors=True)
        self._jobs.clear()
        self._dedup_map.clear()

    def _make_dedup_key(self, payload: dict[str, Any]) -> str:
        return "|".join(
            [
                str(payload.get("kind", "")),
                str(payload.get("url", "")),
                str(payload.get("format_id", "")),
                str(payload.get("ext", "")),
                str(bool(payload.get("needs_merge", False))),
                str(bool(payload.get("convert_mp3", False))),
            ]
        )

    def create_job(self, payload: dict[str, Any]) -> JobStatusResponse:
        if not self._started:
            self.start()

        kind = payload.get("kind", "video")
        if kind not in {"video", "audio"}:
            raise SecurityError("INVALID_TOKEN", "Only video and audio formats require background jobs.", status_code=400)

        url = payload.get("url", "")
        adapter = detect_platform(url)
        if not adapter:
            raise SecurityError("UNSUPPORTED_PLATFORM", "Unsupported platform URL.", status_code=400)
        parsed = urlparse(url)
        if not parsed.hostname:
            raise SecurityError("INVALID_URL", "Invalid URL.", status_code=400)
        assert_host_is_public(parsed.hostname)

        # Prevent duplicate processing for identical active or freshly completed jobs
        dedup_key = self._make_dedup_key(payload)
        existing_id = self._dedup_map.get(dedup_key)
        if existing_id:
            existing = self._jobs.get(existing_id)
            if existing and existing.status in {"queued", "downloading", "merging", "verifying"}:
                return existing.to_response(self._queue_pos(existing.job_id))
            if (
                existing
                and existing.status == "completed"
                and existing.output_file
                and existing.output_file.is_file()
                and existing.completed_at
                and (time.time() - existing.completed_at) < settings.job_file_ttl_seconds
            ):
                return existing.to_response(None)

        if self._queue.full():
            raise SecurityError(
                "SERVER_OVERLOAD",
                "The server is currently at capacity. Please wait a moment and try again.",
                status_code=503,
                retryable=True,
            )

        job_id = uuid.uuid4().hex[:16]
        job_dir = settings.resolved_temp_dir / f"job_{job_id}"
        job_dir.mkdir(parents=True, exist_ok=True)

        job = MediaJob(
            job_id=job_id,
            dedup_key=dedup_key,
            payload=payload,
            job_dir=job_dir,
        )
        self._jobs[job_id] = job
        self._dedup_map[dedup_key] = job_id
        self._pending_order.append(job_id)

        try:
            self._queue.put_nowait(job_id)
        except asyncio.QueueFull as exc:
            self._jobs.pop(job_id, None)
            self._dedup_map.pop(dedup_key, None)
            if job_id in self._pending_order:
                self._pending_order.remove(job_id)
            shutil.rmtree(job_dir, ignore_errors=True)
            raise SecurityError(
                "SERVER_OVERLOAD",
                "The download queue is full. Please try again shortly.",
                status_code=503,
                retryable=True,
            ) from exc

        return job.to_response(self._queue_pos(job_id))

    def _queue_pos(self, job_id: str) -> int | None:
        try:
            return self._pending_order.index(job_id) + 1
        except ValueError:
            return None

    def get_job(self, job_id: str) -> JobStatusResponse:
        job = self._jobs.get(job_id)
        if not job:
            raise SecurityError("JOB_NOT_FOUND", "Download job not found or has expired.", status_code=404)
        pos = self._queue_pos(job_id) if job.status == "queued" else None
        return job.to_response(pos)

    def cancel_job(self, job_id: str) -> JobStatusResponse:
        job = self._jobs.get(job_id)
        if not job:
            raise SecurityError("JOB_NOT_FOUND", "Download job not found or has expired.", status_code=404)

        job.cancel_event.set()
        if job.status in {"queued", "downloading", "merging", "verifying"}:
            job.status = "cancelled"
            job.stage_message = "Download cancelled."
            if job_id in self._pending_order:
                self._pending_order.remove(job_id)
            self._dedup_map.pop(job.dedup_key, None)
            shutil.rmtree(job.job_dir, ignore_errors=True)
        return job.to_response(None)

    def stream_completed_job(self, job_id: str) -> StreamingResponse:
        job = self._jobs.get(job_id)
        if not job or job.status != "completed" or not job.output_file or not job.output_file.is_file():
            raise SecurityError(
                "FILE_EXPIRED",
                "This file is no longer available or has expired. Please analyze and download again.",
                status_code=410,
                retryable=True,
            )

        output_file = job.output_file
        file_size = output_file.stat().st_size
        actual_ext = output_file.suffix.lstrip(".") or job.payload.get("ext", "mp4")
        filename = job.filename or sanitize_filename("mediafetch_download", actual_ext)

        async def _iter_file() -> AsyncIterator[bytes]:
            with open(output_file, "rb") as f:
                while True:
                    chunk = await asyncio.to_thread(f.read, CHUNK_SIZE)
                    if not chunk:
                        break
                    yield chunk

        headers = {
            "Content-Disposition": _content_disposition(filename),
            "Content-Length": str(file_size),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        }
        return StreamingResponse(_iter_file(), media_type=_mime_for_ext(actual_ext), headers=headers)

    async def _worker_loop(self, _worker_idx: int) -> None:
        while True:
            job_id = await self._queue.get()
            job = self._jobs.get(job_id)
            if job_id in self._pending_order:
                self._pending_order.remove(job_id)

            if not job or job.cancel_event.is_set() or job.status == "cancelled":
                self._queue.task_done()
                continue

            self._active_count += 1
            try:
                await asyncio.wait_for(
                    asyncio.to_thread(self._execute_job_sync, job),
                    timeout=settings.download_timeout_seconds,
                )
            except asyncio.TimeoutError:
                job.cancel_event.set()
                job.status = "failed"
                job.error_code = "DOWNLOAD_TIMEOUT"
                job.error_message = "The media download timed out. Try a smaller resolution or retry."
                job.stage_message = "Timed out."
                self._dedup_map.pop(job.dedup_key, None)
                shutil.rmtree(job.job_dir, ignore_errors=True)
            except Exception as exc:
                if job.cancel_event.is_set():
                    job.status = "cancelled"
                    job.stage_message = "Download cancelled."
                else:
                    job.status = "failed"
                    job.error_code = getattr(exc, "code", "EXTRACTION_FAILED")
                    job.error_message = getattr(
                        exc,
                        "message",
                        "Failed to process the selected format. Please try another format or retry.",
                    )
                    job.stage_message = "Processing failed."
                self._dedup_map.pop(job.dedup_key, None)
                shutil.rmtree(job.job_dir, ignore_errors=True)
            finally:
                self._active_count -= 1
                self._queue.task_done()

    def _execute_job_sync(self, job: MediaJob) -> None:
        payload = job.payload
        url = str(payload["url"])
        format_id = str(payload["format_id"])
        kind = str(payload.get("kind", "video"))
        ext = str(payload.get("ext", "mp4"))
        needs_merge = bool(payload.get("needs_merge", False))
        convert_mp3 = bool(payload.get("convert_mp3", False))

        ffmpeg_path = get_ffmpeg_path()
        out_template = str(job.job_dir / "media.%(ext)s")

        job.status = "downloading"
        job.progress = 2
        job.stage_message = "Starting download..."

        def _progress_hook(d: dict[str, Any]) -> None:
            if job.cancel_event.is_set():
                raise _JobCancelledError("Cancelled by user")
            st = d.get("status")
            if st == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes") or 0
                if total > 0:
                    pct = int(min(82, max(2, (downloaded / total) * 82)))
                    job.progress = pct
                job.stage_message = "Downloading media stream..."
            elif st == "finished":
                if needs_merge or convert_mp3:
                    job.status = "merging"
                    job.progress = 86
                    job.stage_message = (
                        "Converting audio to MP3..." if convert_mp3 else "Merging video and audio..."
                    )
                else:
                    job.progress = 90
                    job.stage_message = "Finalizing file..."

        def _postprocessor_hook(d: dict[str, Any]) -> None:
            if job.cancel_event.is_set():
                raise _JobCancelledError("Cancelled by user")
            if d.get("status") == "started":
                job.status = "merging"
                job.progress = 90
                job.stage_message = "Processing with FFmpeg..."

        ydl_opts: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "outtmpl": out_template,
            "socket_timeout": 30,
            "retries": 3,
            "max_filesize": settings.max_file_size_bytes,
            "progress_hooks": [_progress_hook],
            "postprocessor_hooks": [_postprocessor_hook],
            "postprocessor_args": {
                "ffmpeg": ["-threads", str(max(1, settings.ffmpeg_threads))],
            },
        }
        if ffmpeg_path:
            ydl_opts["ffmpeg_location"] = ffmpeg_path

        if kind == "audio":
            ydl_opts["format"] = format_id
            if convert_mp3:
                if not ffmpeg_path:
                    raise SecurityError("EXTRACTION_FAILED", "FFmpeg is unavailable for MP3 conversion.", status_code=500)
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
                    raise SecurityError("EXTRACTION_FAILED", "FFmpeg is required to merge this stream.", status_code=500)
                if ext == "mp4":
                    ydl_opts["format"] = f"{format_id}+bestaudio[ext=m4a]/bestaudio"
                    ydl_opts["merge_output_format"] = "mp4"
                else:
                    ydl_opts["format"] = f"{format_id}+bestaudio[ext=webm]/bestaudio"
                    ydl_opts["merge_output_format"] = "webm"
            else:
                ydl_opts["format"] = format_id

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
        except _JobCancelledError:
            job.status = "cancelled"
            job.stage_message = "Download cancelled."
            shutil.rmtree(job.job_dir, ignore_errors=True)
            return

        if job.cancel_event.is_set():
            job.status = "cancelled"
            job.stage_message = "Download cancelled."
            shutil.rmtree(job.job_dir, ignore_errors=True)
            return

        files = [p for p in job.job_dir.iterdir() if p.is_file() and not p.name.endswith(".part")]
        if not files:
            raise SecurityError(
                "EXTRACTION_FAILED",
                "The requested resolution or format could not be downloaded.",
                status_code=422,
                retryable=True,
            )
        files.sort(key=lambda p: p.stat().st_size, reverse=True)
        output_file = files[0]

        file_size = output_file.stat().st_size
        if file_size > settings.max_file_size_bytes:
            shutil.rmtree(job.job_dir, ignore_errors=True)
            raise SecurityError(
                "FILE_TOO_LARGE",
                f"The selected file exceeds the {settings.max_file_size_mb} MB size limit.",
                status_code=413,
            )

        # Verify output streams with FFprobe
        job.status = "verifying"
        job.progress = 96
        job.stage_message = "Verifying media output..."
        w, h, has_audio = probe_media_file(output_file)
        job.verified_width = w
        job.verified_height = h
        job.verified_has_audio = has_audio

        actual_ext = output_file.suffix.lstrip(".") or ext
        job.output_file = output_file
        job.filesize = file_size
        job.filename = sanitize_filename(
            payload.get("title", "mediafetch_download"),
            actual_ext,
            payload.get("quality_label", ""),
        )
        job.download_token = create_download_token({"kind": "job_file", "job_id": job.job_id})
        job.progress = 100
        job.status = "completed"
        job.stage_message = "Ready to download."
        job.completed_at = time.time()

    async def _sweeper_loop(self) -> None:
        while True:
            await asyncio.sleep(60)
            now = time.time()
            for job_id, job in list(self._jobs.items()):
                expired_done = (
                    job.completed_at is not None
                    and (now - job.completed_at) > settings.job_file_ttl_seconds
                )
                expired_stale = (
                    job.status in {"failed", "cancelled"}
                    and (now - job.created_at) > settings.job_file_ttl_seconds
                )
                if expired_done or expired_stale:
                    shutil.rmtree(job.job_dir, ignore_errors=True)
                    self._jobs.pop(job_id, None)
                    if self._dedup_map.get(job.dedup_key) == job_id:
                        self._dedup_map.pop(job.dedup_key, None)


job_manager = JobManager()
