from __future__ import annotations

import os
import secrets
import shutil
import tempfile
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "MediaFetch"
    environment: str = "development"
    site_url: str = ""
    cors_origins: str = ""
    token_secret: str = ""
    token_ttl_seconds: int = 900
    metadata_cache_ttl_seconds: int = 300
    metadata_cache_max_entries: int = 128

    # Render-friendly resource limits (override via env vars on larger instances)
    max_file_size_mb: int = 512
    max_duration_seconds: int = 3600
    max_concurrent_downloads: int = 1
    max_queue_size: int = 10
    ffmpeg_threads: int = 2
    job_file_ttl_seconds: int = 600
    download_timeout_seconds: int = 300
    extract_timeout_seconds: int = 45

    rate_limit_analyze_per_min: int = 20
    rate_limit_jobs_per_min: int = 12
    rate_limit_download_per_min: int = 20
    trust_proxy_headers: bool = True
    temp_dir: str = ""
    static_dir: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        if not self.cors_origins:
            return []
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def resolved_token_secret(self) -> bytes:
        if not self.token_secret:
            self.token_secret = secrets.token_urlsafe(32)
        return self.token_secret.encode("utf-8")

    @property
    def resolved_temp_dir(self) -> Path:
        base = Path(self.temp_dir) if self.temp_dir else Path(tempfile.gettempdir()) / "mediafetch_tmp"
        base.mkdir(parents=True, exist_ok=True)
        return base

    @property
    def resolved_static_dir(self) -> Path | None:
        candidates = []
        if self.static_dir:
            candidates.append(Path(self.static_dir))
        candidates.append(Path(__file__).resolve().parent.parent / "static")
        candidates.append(Path(__file__).resolve().parent.parent.parent / "frontend" / "dist")
        for candidate in candidates:
            if candidate.is_dir() and (candidate / "index.html").is_file():
                return candidate
        return None

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024


settings = Settings()


def get_ffmpeg_path() -> str | None:
    """Return path to ffmpeg executable, preferring system PATH and falling back to imageio-ffmpeg."""
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.isfile(exe):
            return exe
    except Exception:
        pass
    return None


def get_ffprobe_path() -> str | None:
    """Return path to ffprobe executable when installed on the system."""
    return shutil.which("ffprobe")
