"""Official CobbleWorld news.json feed with Minisign verification and HTTPS-only link filtering."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass

from .constants import (
    ALLOWED_HTTPS_HOSTS,
    DEFAULT_NEWS_URL,
    EXPECTED_NEWS_TRUSTED_COMMENT,
    HTTP_USER_AGENT,
    MINISIGN_PUBLIC_KEYS,
)
from .crypto import verify_minisign
from .paths import LauncherPaths


def is_safe_https_url(url: str) -> bool:
    """Return True only for well-formed https:// URLs with a non-empty host."""
    text = str(url or "").strip()
    if not text or any(ch.isspace() for ch in text):
        return False
    parsed = urllib.parse.urlparse(text)
    return parsed.scheme == "https" and bool(parsed.netloc)


def _validate_news_endpoint(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HTTPS_HOSTS:
        raise ValueError(f"URL de noticias no autorizada: {url}")


@dataclass
class NewsItem:
    date: str
    title: str
    body: str
    title_en: str = ""
    body_en: str = ""
    url: str = ""

    def localized_title(self, lang: str = "es") -> str:
        if lang.lower().startswith("en") and self.title_en:
            return self.title_en
        return self.title

    def localized_body(self, lang: str = "es") -> str:
        if lang.lower().startswith("en") and self.body_en:
            return self.body_en
        return self.body


@dataclass
class NewsFeed:
    format_version: int
    published: int
    items: list[NewsItem]

    @classmethod
    def from_dict(cls, data: dict) -> "NewsFeed":
        items: list[NewsItem] = []
        for raw in data.get("items", []):
            if not isinstance(raw, dict):
                continue
            raw_url = str(raw.get("url", "") or "").strip()
            safe_url = raw_url if is_safe_https_url(raw_url) else ""
            items.append(
                NewsItem(
                    date=str(raw.get("date", "")),
                    title=str(raw.get("title", "")),
                    body=str(raw.get("body", "")),
                    title_en=str(raw.get("titleEn", "")),
                    body_en=str(raw.get("bodyEn", "")),
                    url=safe_url,
                )
            )
        return cls(
            format_version=int(data.get("formatVersion", 1)),
            published=int(data.get("published", 0)),
            items=items,
        )


def _fetch_bytes(url: str, max_bytes: int) -> bytes:
    _validate_news_endpoint(url)
    req = urllib.request.Request(url, headers={"User-Agent": HTTP_USER_AGENT})
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw_bytes = resp.read(max_bytes + 1)
        if len(raw_bytes) > max_bytes:
            raise ValueError(f"Respuesta demasiado grande desde {url}")
        return raw_bytes


def _read_cached_feed(paths: LauncherPaths) -> NewsFeed | None:
    if not paths.news_cache_file.is_file():
        return None
    try:
        return NewsFeed.from_dict(json.loads(paths.news_cache_file.read_text(encoding="utf-8")))
    except Exception:
        return None


def fetch_news_feed(
    paths: LauncherPaths,
    news_url: str = DEFAULT_NEWS_URL,
    verify_signature: bool = True,
    allow_cached_fallback: bool = True,
) -> NewsFeed:
    """Fetch news.json + news.json.minisig, verify Minisign signature and anti-rollback, and cache."""
    url = news_url or DEFAULT_NEWS_URL
    cached = _read_cached_feed(paths)
    try:
        raw_bytes = _fetch_bytes(url, max_bytes=2 * 1024 * 1024)
        if verify_signature:
            sig_url = f"{url}.minisig"
            sig_text = _fetch_bytes(sig_url, max_bytes=64 * 1024).decode("utf-8")
            ok, reason = verify_minisign(
                raw_bytes,
                sig_text,
                MINISIGN_PUBLIC_KEYS,
                expected_trusted_comment=EXPECTED_NEWS_TRUSTED_COMMENT,
            )
            if not ok:
                raise RuntimeError(f"Fallo de verificación Minisign de news.json: {reason}")

        feed = NewsFeed.from_dict(json.loads(raw_bytes.decode("utf-8")))
        if cached and feed.published and cached.published and feed.published < cached.published:
            return cached
        paths.cache_dir.mkdir(parents=True, exist_ok=True)
        paths.news_cache_file.write_bytes(raw_bytes)
        return feed
    except Exception:
        if allow_cached_fallback and cached is not None:
            return cached
        raise


def read_seen_news_timestamp(paths: LauncherPaths) -> int:
    if not paths.news_seen_file.is_file():
        return 0
    try:
        return int(paths.news_seen_file.read_text(encoding="utf-8").strip())
    except Exception:
        return 0


def has_unread_news(paths: LauncherPaths, feed: NewsFeed) -> bool:
    if not feed.items:
        return False
    return feed.published > read_seen_news_timestamp(paths)


def mark_news_seen(paths: LauncherPaths, feed: NewsFeed) -> None:
    if feed.published <= 0:
        return
    paths.cache_dir.mkdir(parents=True, exist_ok=True)
    tmp = paths.news_seen_file.with_suffix(".tmp")
    tmp.write_text(f"{feed.published}\n", encoding="utf-8")
    tmp.replace(paths.news_seen_file)
