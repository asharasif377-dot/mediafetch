from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


class AnalyzeRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=2048, description="Public media URL to analyze")


class CreateJobRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=4096, description="Signed format token from /api/analyze")


class VideoFormat(BaseModel):
    format_id: str
    quality_label: str
    height: Optional[int] = None
    width: Optional[int] = None
    ext: str
    fps: Optional[float] = None
    filesize: Optional[int] = None
    filesize_exact: bool = False
    has_audio: bool = True
    needs_merge: bool = False
    vcodec: Optional[str] = None
    acodec: Optional[str] = None
    download_token: str


class AudioFormat(BaseModel):
    format_id: str
    quality_label: str
    bitrate_kbps: Optional[int] = None
    ext: str
    filesize: Optional[int] = None
    filesize_exact: bool = False
    is_converted_mp3: bool = False
    download_token: str


class ThumbnailFormat(BaseModel):
    id: str
    resolution_label: str
    width: Optional[int] = None
    height: Optional[int] = None
    ext: str
    preview_url: str
    download_token: str


class MediaAnalysisResponse(BaseModel):
    platform: str
    platform_display_name: str
    title: str
    creator: Optional[str] = None
    duration_seconds: Optional[int] = None
    duration_formatted: Optional[str] = None
    thumbnail_url: Optional[str] = None
    original_url: str
    media_type: Literal["video", "image"] = "video"
    video_formats: list[VideoFormat] = Field(default_factory=list)
    audio_formats: list[AudioFormat] = Field(default_factory=list)
    thumbnails: list[ThumbnailFormat] = Field(default_factory=list)


JobStatusLiteral = Literal[
    "queued",
    "downloading",
    "merging",
    "verifying",
    "completed",
    "failed",
    "cancelled",
]


class JobStatusResponse(BaseModel):
    job_id: str
    status: JobStatusLiteral
    progress: int = Field(0, ge=0, le=100)
    stage_message: str
    queue_position: Optional[int] = None
    verified_width: Optional[int] = None
    verified_height: Optional[int] = None
    verified_has_audio: Optional[bool] = None
    filename: Optional[str] = None
    filesize: Optional[int] = None
    download_token: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None


class ErrorResponse(BaseModel):
    code: str
    message: str
    retryable: bool = False
