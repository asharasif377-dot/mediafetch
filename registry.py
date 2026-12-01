from __future__ import annotations

from urllib.parse import urlparse

from app.platforms.base import PlatformAdapter

YOUTUBE_ADAPTER = PlatformAdapter(
    name="youtube",
    display_name="YouTube",
    allowed_domains=("youtube.com", "youtu.be", "m.youtube.com", "music.youtube.com"),
    short_link_domains=("youtu.be",),
)

TIKTOK_ADAPTER = PlatformAdapter(
    name="tiktok",
    display_name="TikTok",
    allowed_domains=("tiktok.com", "vm.tiktok.com", "vt.tiktok.com"),
    short_link_domains=("vm.tiktok.com", "vt.tiktok.com"),
)

FACEBOOK_ADAPTER = PlatformAdapter(
    name="facebook",
    display_name="Facebook",
    allowed_domains=("facebook.com", "fb.watch", "fb.com", "m.facebook.com", "web.facebook.com"),
    short_link_domains=("fb.watch", "fb.com"),
)

INSTAGRAM_ADAPTER = PlatformAdapter(
    name="instagram",
    display_name="Instagram",
    allowed_domains=("instagram.com", "instagr.am"),
    short_link_domains=("instagr.am",),
)

SNAPCHAT_ADAPTER = PlatformAdapter(
    name="snapchat",
    display_name="Snapchat",
    allowed_domains=("snapchat.com", "t.snapchat.com", "story.snapchat.com"),
    short_link_domains=("t.snapchat.com",),
)

PINTEREST_ADAPTER = PlatformAdapter(
    name="pinterest",
    display_name="Pinterest",
    allowed_domains=(
        "pinterest.com",
        "pin.it",
        "pinterest.co.uk",
        "pinterest.ca",
        "pinterest.de",
        "pinterest.fr",
        "pinterest.jp",
        "pinterest.es",
        "pinterest.it",
        "pinterest.com.au",
    ),
    short_link_domains=("pin.it",),
)

ALL_ADAPTERS: tuple[PlatformAdapter, ...] = (
    YOUTUBE_ADAPTER,
    TIKTOK_ADAPTER,
    FACEBOOK_ADAPTER,
    INSTAGRAM_ADAPTER,
    SNAPCHAT_ADAPTER,
    PINTEREST_ADAPTER,
)


def detect_platform(url: str) -> PlatformAdapter | None:
    host = (urlparse(url).hostname or "").lower()
    if not host:
        return None
    for adapter in ALL_ADAPTERS:
        if adapter.matches_host(host):
            return adapter
    return None


def is_allowed_host(hostname: str) -> bool:
    return any(adapter.matches_host(hostname) for adapter in ALL_ADAPTERS)
