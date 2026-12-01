from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class PlatformAdapter:
    name: str
    display_name: str
    allowed_domains: tuple[str, ...]
    short_link_domains: tuple[str, ...] = field(default_factory=tuple)

    def matches_host(self, hostname: str) -> bool:
        host = hostname.lower().rstrip(".")
        for domain in self.allowed_domains:
            if host == domain or host.endswith(f".{domain}"):
                return True
        return False

    def is_short_link(self, hostname: str) -> bool:
        host = hostname.lower().rstrip(".")
        for domain in self.short_link_domains:
            if host == domain or host.endswith(f".{domain}"):
                return True
        return False

    def normalize_url(self, url: str) -> str:
        return url

    def get_ydl_opts(self) -> dict[str, Any]:
        return {}
