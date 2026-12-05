from __future__ import annotations

import asyncio
import re
import time
from collections import OrderedDict
from typing import Any
from urllib.parse import urlparse

import httpx
import yt_dlp

from app.config import get_ffmpeg_path, settings
from app.models import AudioFormat, MediaAnalysisResponse, ThumbnailFormat, VideoFormat
from app.platforms.base import PlatformAdapter
from app.security import (
    SecurityError,
    assert_host_is_public,
    create_download_token,
    validate_url_syntax,
)


class _TTLCache:
    def __init__(self, ttl_seconds: int, max_entries: int) -> None:
        self._ttl = ttl_seconds
        self._max = max_entries
        self._store: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()

    def get(self, key: str) -> dict[str, Any] | None:
        item = self._store.get(key)
        if not item:
            return None
        expires_at, value = item
        if time.monotonic() > expires_at:
            self._store.pop(key, None)
            return None
        self._store.move_to_end(key)
        return value

    def set(self, key: str, value: dict[str, Any]) -> None:
        self._store[key] = (time.monotonic() + self._ttl, value)
        self._store.move_to_end(key)
        while len(self._store) > self._max:
            self._store.popitem(last=False)


_metadata_cache = _TTLCache(
    ttl_seconds=settings.metadata_cache_ttl_seconds,
    max_entries=settings.metadata_cache_max_entries,
)


def _format_duration(seconds: int | float | None) -> str | None:
    if seconds is None:
        return None
    total = int(round(seconds))
    if total < 0:
        return None
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def _estimate_size(fmt: dict[str, Any], duration: float | None) -> tuple[int | None, bool]:
    exact = fmt.get("filesize")
    if isinstance(exact, (int, float)) and exact > 0:
        return int(exact), True
    approx = fmt.get("filesize_approx")
    if isinstance(approx, (int, float)) and approx > 0:
        return int(approx), False
    tbr = fmt.get("tbr") or fmt.get("vbr") or fmt.get("abr")
    if isinstance(tbr, (int, float)) and tbr > 0 and duration and duration > 0:
        # tbr is in kbps -> bytes = kbps * 1000 / 8 * seconds
        return int((tbr * 125) * duration), False
    return None, False


def _quality_label(height: int | None, fps: float | None = None) -> str:
    if not height:
        return "Standard"
    base = f"{height}p"
    if height >= 4320:
        base = "4320p (8K)"
    elif height >= 2160:
        base = "2160p (4K)"
    elif height >= 1440:
        base = "1440p (2K)"
    elif height >= 1080:
        base = "1080p (HD)"
    elif height >= 720:
        base = "720p (HD)"
    if fps and fps >= 50:
        return f"{base} {int(round(fps))}fps"
    return base


def _classify_ydl_error(err_msg: str) -> SecurityError:
    low = err_msg.lower()
    if any(k in low for k in ("drm", "widevine", "encrypted", "protected")):
        return SecurityError(
            "DRM_PROTECTED",
            "This media is DRM-protected and cannot be downloaded.",
            status_code=403,
        )
        if any(k in low for k in ("not a bot", "confirm you're not a bot", "confirm you’re not a bot", "too many requests", "http error 429", "rate-limit", "rate limit")):
        return SecurityError(
            "PLATFORM_BLOCKED",
            "The platform temporarily blocked this request from our cloud server IP (anti-bot or rate-limit check). Public servers like Render are often restricted by platforms such as YouTube; please try another public platform or run locally.",
            status_code=503,
            retryable=True,
        )
    if any(k in low for k in ("unavailable", "removed", "deleted", "does not exist", "404", "not found", "terminated")):
        return SecurityError(
            "VIDEO_UNAVAILABLE",
            "This media is unavailable or has been removed.",
            status_code=404,
        )
    if any(k in low for k in ("timed out", "timeout", "connection", "network", "unable to download webpage", "502", "503", "504")):
        return SecurityError(
            "NETWORK_ERROR",
            "A network error occurred while contacting the platform. Please try again.",
            status_code=502,
            retryable=True,
        )
    return SecurityError(
        "EXTRACTION_FAILED",
        "Could not extract media metadata from this URL. Make sure it is a public, supported video or image link.",
        status_code=422,
        retryable=True,
    )


def _extract_sync(url: str, adapter: PlatformAdapter) -> dict[str, Any]:
    ydl_opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "socket_timeout": 20,
        "retries": 2,
        "extract_flat": False,
        "geo_bypass": False,
    }
    ydl_opts.update(adapter.get_ydl_opts())
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)
        if not info:
            raise SecurityError("EXTRACTION_FAILED", "No media information returned.", status_code=422, retryable=True)
        # If a single-item playlist wrapper is returned, unwrap the first entry
        if info.get("_type") == "playlist" and info.get("entries"):
            entries = [e for e in info["entries"] if e]
            if not entries:
                raise SecurityError("VIDEO_UNAVAILABLE", "No downloadable media found at this URL.", status_code=404)
            info = entries[0]
        return info


async def _try_pinterest_image_fallback(url: str) -> dict[str, Any] | None:
    """Safely extract public image pin metadata for Pinterest image-only pins."""
    parsed = urlparse(url)
    if not parsed.hostname:
        return None
    assert_host_is_public(parsed.hostname)
    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=httpx.Timeout(12.0),
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
        ) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                return None
            html = resp.text[:300_000]
    except httpx.HTTPError:
        return None

    img_match = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', html, re.I)
    if not img_match:
        img_match = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', html, re.I)
    if not img_match:
        return None

    img_url = img_match.group(1).strip()
    title_match = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', html, re.I)
    title = title_match.group(1).strip() if title_match else "Pinterest Image Pin"
    return {
        "title": title,
        "uploader": None,
        "duration": None,
        "thumbnail": img_url,
        "thumbnails": [{"id": "original", "url": img_url}],
        "formats": [],
        "_mediafetch_image_only": True,
    }


def _build_response(info: dict[str, Any], url: str, adapter: PlatformAdapter) -> MediaAnalysisResponse:
    title = (info.get("title") or "Untitled Media").strip()
    creator = info.get("uploader") or info.get("channel") or info.get("creator") or info.get("artist")
    duration = info.get("duration")
    if isinstance(duration, (int, float)) and duration > settings.max_duration_seconds:
        raise SecurityError(
            "DURATION_LIMIT_EXCEEDED",
            f"Media exceeds the maximum supported duration of {settings.max_duration_seconds // 60} minutes.",
            status_code=400,
        )

    ffmpeg_available = get_ffmpeg_path() is not None
    raw_formats: list[dict[str, Any]] = info.get("formats") or []

    # Identify best audio stream for size estimation and MP3 conversion
    audio_candidates: list[dict[str, Any]] = []
    for f in raw_formats:
        vcodec = f.get("vcodec") or "none"
        acodec = f.get("acodec") or "none"
        if vcodec == "none" and acodec != "none" and f.get("format_id"):
            audio_candidates.append(f)

    def _audio_sort_key(f: dict[str, Any]) -> tuple[int, float, int]:
        proto = (f.get("protocol") or "").lower()
        direct_pref = 1 if proto in {"http", "https"} else 0
        abr = float(f.get("abr") or f.get("tbr") or 0)
        ext_pref = 1 if (f.get("ext") in {"m4a", "mp4"}) else 0
        return (direct_pref, abr, ext_pref)

    audio_candidates.sort(key=_audio_sort_key, reverse=True)
    best_audio = audio_candidates[0] if audio_candidates else None
    best_audio_size = _estimate_size(best_audio, duration)[0] if best_audio else None

    # Build video formats (deduplicated by height + container, preserving genuine resolutions only)
    video_buckets: dict[tuple[int, str], dict[str, Any]] = {}
    for f in raw_formats:
        fmt_id = f.get("format_id")
        vcodec = f.get("vcodec") or "none"
        acodec = f.get("acodec") or "none"
        ext = (f.get("ext") or "").lower()
        protocol = (f.get("protocol") or "").lower()

        if not fmt_id or vcodec == "none":
            continue
        if ext not in {"mp4", "webm", "mkv", "mov"}:
            continue
        # Skip storyboard/mhtml formats
        if "mhtml" in ext or "storyboard" in str(fmt_id).lower():
            continue
        # Skip raw DRM/unmergeable manifests if no height
        height = f.get("height")
        width = f.get("width")
        if not isinstance(height, int) or height <= 0:
            # Some platforms omit height on single combined mp4; allow fallback if it's a direct http stream
            if protocol.startswith("http") and acodec != "none":
                height = 0
            else:
                continue

        is_video_only = acodec == "none"
        if is_video_only and not (ffmpeg_available and best_audio):
            # If we cannot merge audio, skip video-only unless no muxed formats exist
            continue

        target_ext = "mp4" if ext in {"mp4", "mov"} else "webm"
        size_val, is_exact = _estimate_size(f, duration)
        if is_video_only and size_val and best_audio_size:
            size_val = size_val + best_audio_size
            is_exact = False

        if size_val and size_val > settings.max_file_size_bytes:
            continue

        fps = f.get("fps")
        tbr = float(f.get("tbr") or f.get("vbr") or 0)
        # Prefer muxed over video-only at same height/ext if quality matches, and higher tbr/fps
        score = (
            1 if not is_video_only else 0,
            float(fps or 0),
            tbr,
        )

        key = (height, target_ext)
        existing = video_buckets.get(key)
        if not existing or score > existing["_score"]:
            video_buckets[key] = {
                "_score": score,
                "format_id": str(fmt_id),
                "height": height if height > 0 else None,
                "width": width if isinstance(width, int) and width > 0 else None,
                "ext": target_ext,
                "fps": float(fps) if isinstance(fps, (int, float)) and fps > 0 else None,
                "filesize": size_val,
                "filesize_exact": is_exact,
                "has_audio": (not is_video_only) or (ffmpeg_available and best_audio is not None),
                "needs_merge": is_video_only,
                "vcodec": vcodec,
                "acodec": acodec if not is_video_only else (best_audio.get("acodec") if best_audio else None),
            }

    sorted_videos = sorted(
        video_buckets.values(),
        key=lambda x: (x["height"] or 0, 1 if x["ext"] == "mp4" else 0, x["fps"] or 0),
        reverse=True,
    )

    video_formats: list[VideoFormat] = []
    for v in sorted_videos:
        q_label = _quality_label(v["height"], v["fps"])
        token = create_download_token({
            "kind": "video",
            "url": url,
            "format_id": v["format_id"],
            "ext": v["ext"],
            "title": title,
            "quality_label": q_label,
            "needs_merge": v["needs_merge"],
            "platform": adapter.name,
        })
        video_formats.append(
            VideoFormat(
                format_id=v["format_id"],
                quality_label=q_label,
                height=v["height"],
                width=v["width"],
                ext=v["ext"],
                fps=v["fps"],
                filesize=v["filesize"],
                filesize_exact=v["filesize_exact"],
                has_audio=v["has_audio"],
                needs_merge=v["needs_merge"],
                vcodec=v["vcodec"],
                acodec=v["acodec"],
                download_token=token,
            )
        )

    # Build audio formats (genuine audio streams + MP3 conversion when FFmpeg available)
    audio_formats: list[AudioFormat] = []
    seen_audio_keys: set[tuple[str, int]] = set()
    for a in audio_candidates:
        ext = (a.get("ext") or "").lower()
        if ext not in {"m4a", "webm", "opus", "mp3", "ogg", "aac", "mp4"}:
            continue
        out_ext = "m4a" if ext in {"m4a", "mp4", "aac"} else ext
        abr = int(round(float(a.get("abr") or a.get("tbr") or 0)))
        dedup_key = (out_ext, (abr // 16) * 16)
        if dedup_key in seen_audio_keys:
            continue
        seen_audio_keys.add(dedup_key)

        size_val, is_exact = _estimate_size(a, duration)
        if size_val and size_val > settings.max_file_size_bytes:
            continue
        q_label = f"{abr} kbps" if abr > 0 else "Original Audio"
        token = create_download_token({
            "kind": "audio",
            "url": url,
            "format_id": str(a["format_id"]),
            "ext": out_ext,
            "title": title,
            "quality_label": q_label,
            "convert_mp3": False,
            "platform": adapter.name,
        })
        audio_formats.append(
            AudioFormat(
                format_id=str(a["format_id"]),
                quality_label=q_label,
                bitrate_kbps=abr if abr > 0 else None,
                ext=out_ext,
                filesize=size_val,
                filesize_exact=is_exact,
                is_converted_mp3=False,
                download_token=token,
            )
        )
        if len(audio_formats) >= 4:
            break

    # Add MP3 conversion option if FFmpeg is installed and we have any audio or video source
    if ffmpeg_available and (best_audio or video_formats):
        source_fmt = str(best_audio["format_id"]) if best_audio else video_formats[0].format_id
        est_mp3_size = int((192 * 125) * duration) if isinstance(duration, (int, float)) and duration > 0 else None
        mp3_token = create_download_token({
            "kind": "audio",
            "url": url,
            "format_id": source_fmt,
            "ext": "mp3",
            "title": title,
            "quality_label": "192 kbps MP3",
            "convert_mp3": True,
            "platform": adapter.name,
        })
        audio_formats.insert(
            0,
            AudioFormat(
                format_id=f"{source_fmt}:mp3",
                quality_label="192 kbps (Converted MP3)",
                bitrate_kbps=192,
                ext="mp3",
                filesize=est_mp3_size,
                filesize_exact=False,
                is_converted_mp3=True,
                download_token=mp3_token,
            ),
        )

    # Build thumbnails (deduplicated by resolution/URL)
    raw_thumbs: list[dict[str, Any]] = list(info.get("thumbnails") or [])
    if info.get("thumbnail") and not any(t.get("url") == info.get("thumbnail") for t in raw_thumbs):
        raw_thumbs.append({"id": "default", "url": info["thumbnail"]})

    thumb_seen: set[tuple[int | None, int | None, str]] = set()
    parsed_thumbs: list[tuple[int, ThumbnailFormat]] = []
    for idx, t in enumerate(raw_thumbs):
        t_url = t.get("url")
        if not t_url or not isinstance(t_url, str):
            continue
        try:
            validated_t_url = validate_url_syntax(t_url)
        except SecurityError:
            continue
        w = t.get("width") if isinstance(t.get("width"), int) else None
        h = t.get("height") if isinstance(t.get("height"), int) else None
        path_lower = urlparse(validated_t_url).path.lower()
        if path_lower.endswith(".webp"):
            ext = "webp"
        elif path_lower.endswith(".png"):
            ext = "png"
        else:
            ext = "jpg"

        res_key = (w, h, ext) if (w and h) else (None, None, validated_t_url)
        if res_key in thumb_seen:
            continue
        thumb_seen.add(res_key)

        res_label = f"{w}×{h}" if (w and h) else ("Original Image" if info.get("_mediafetch_image_only") else f"Thumbnail {idx + 1}")
        area = (w or 0) * (h or 0)
        t_token = create_download_token({
            "kind": "thumbnail",
            "url": validated_t_url,
            "ext": ext,
            "title": title,
            "quality_label": res_label,
            "platform": adapter.name,
        })
        parsed_thumbs.append(
            (
                area,
                ThumbnailFormat(
                    id=str(t.get("id") or f"thumb-{idx}"),
                    resolution_label=res_label,
                    width=w,
                    height=h,
                    ext=ext,
                    preview_url=f"/api/thumbnail/{t_token}",
                    download_token=t_token,
                ),
            )
        )

    parsed_thumbs.sort(key=lambda item: item[0], reverse=True)
    thumbnails = [item[1] for item in parsed_thumbs[:8]]
    primary_thumb = thumbnails[0].preview_url if thumbnails else None

    is_image_only = bool(info.get("_mediafetch_image_only")) or (not video_formats and not audio_formats and bool(thumbnails))

    return MediaAnalysisResponse(
        platform=adapter.name,
        platform_display_name=adapter.display_name,
        title=title,
        creator=str(creator).strip() if creator else None,
        duration_seconds=int(round(duration)) if isinstance(duration, (int, float)) else None,
        duration_formatted=_format_duration(duration),
        thumbnail_url=primary_thumb,
        original_url=url,
        media_type="image" if is_image_only else "video",
        video_formats=video_formats,
        audio_formats=audio_formats,
        thumbnails=thumbnails,
    )


async def analyze_media(url: str, adapter: PlatformAdapter) -> MediaAnalysisResponse:
    cached_info = _metadata_cache.get(url)
    if cached_info is not None:
        return _build_response(cached_info, url, adapter)

    try:
        info = await asyncio.wait_for(
            asyncio.to_thread(_extract_sync, url, adapter),
            timeout=settings.extract_timeout_seconds,
        )
    except asyncio.TimeoutError as exc:
        raise SecurityError(
            "DOWNLOAD_TIMEOUT",
            "Analyzing this URL took too long. Please try again.",
            status_code=504,
            retryable=True,
        ) from exc
    except SecurityError:
        raise
    except yt_dlp.utils.DownloadError as exc:
        # Pinterest image-only pins may not have video formats in yt-dlp
        if adapter.name == "pinterest":
            pin_info = await _try_pinterest_image_fallback(url)
            if pin_info:
                _metadata_cache.set(url, pin_info)
                return _build_response(pin_info, url, adapter)
        raise _classify_ydl_error(str(exc)) from exc
    except Exception as exc:
        raise _classify_ydl_error(str(exc)) from exc

    _metadata_cache.set(url, info)
    return _build_response(info, url, adapter)
