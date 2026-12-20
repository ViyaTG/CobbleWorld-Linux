"""Fetch, cryptographically verify (Minisign + SHA-256), and parse CobbleWorld manifests."""

from __future__ import annotations

import hashlib
import json
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .config import read_accepted_sequence, write_accepted_sequence
from .constants import (
    DEFAULT_NEWS_URL,
    EXPECTED_LAUNCHER_TRUSTED_COMMENT,
    HTTP_USER_AGENT,
    LAUNCHER_MANIFEST_SIG_URL,
    LAUNCHER_MANIFEST_URL,
    MINISIGN_PUBLIC_KEYS,
    PACK_BASE_URL,
)
from .crypto import verify_minisign
from .paths import LauncherPaths


@dataclass
class LauncherManifest:
    format_version: int
    sequence: int
    expires: int
    pack_version: str
    pack_url: str
    pack_sha256: str
    min_launcher: str
    server: str
    recommended_ram_mb: int
    news_url: str
    features: dict[str, bool]
    links: dict[str, str]
    java: dict[str, dict]
    update: dict
    raw: dict

    @classmethod
    def from_dict(cls, data: dict) -> "LauncherManifest":
        pack_rel = str(data["packUrl"])
        pack_url = urllib.parse.urljoin(PACK_BASE_URL, pack_rel)
        return cls(
            format_version=int(data.get("formatVersion", 1)),
            sequence=int(data.get("sequence", 0)),
            expires=int(data.get("expires", 0)),
            pack_version=str(data.get("packVersion", "")),
            pack_url=pack_url,
            pack_sha256=str(data.get("packSha256", "")),
            min_launcher=str(data.get("minLauncher", "0.1.0")),
            server=str(data.get("server", "cobbleworld.net")),
            recommended_ram_mb=int(data.get("recommendedRamMb", 6144)),
            news_url=str(data.get("newsUrl", "") or DEFAULT_NEWS_URL),
            features=dict(data.get("features", {})),
            links=dict(data.get("links", {})),
            java=dict(data.get("java", {})),
            update=dict(data.get("update", {})),
            raw=data,
        )


@dataclass
class PackFile:
    path: str
    hashes: dict[str, str]
    downloads: list[str]
    file_size: int
    client_env: str  # "required" | "optional" | "unsupported"
    server_env: str
    policy: str = "replace"  # "replace" | "keep-edits" | "once"
    optional_id: str = ""
    optional_name: str = ""
    optional_perf: str = ""  # "light" | "heavy" | ""
    optional_default_on: bool = True

    @property
    def is_optional(self) -> bool:
        return self.client_env == "optional"

    @property
    def is_heavy_optional(self) -> bool:
        return self.is_optional and self.optional_perf.lower() == "heavy"

    @property
    def is_client_supported(self) -> bool:
        return self.client_env != "unsupported"


@dataclass
class PackManifest:
    format_version: int
    game: str
    version_id: str
    name: str
    summary: str
    minecraft_version: str
    fabric_loader_version: str
    files: list[PackFile]
    raw: dict

    @classmethod
    def from_dict(cls, data: dict) -> "PackManifest":
        deps = data.get("dependencies", {})
        files: list[PackFile] = []
        for entry in data.get("files", []):
            env = entry.get("env") or {}
            opt = entry.get("optional") if isinstance(entry.get("optional"), dict) else {}
            files.append(
                PackFile(
                    path=str(entry["path"]),
                    hashes={k: str(v) for k, v in (entry.get("hashes") or {}).items()},
                    downloads=[str(u) for u in (entry.get("downloads") or [])],
                    file_size=int(entry.get("fileSize", entry.get("size", 0))),
                    client_env=str(env.get("client", "required")),
                    server_env=str(env.get("server", "required")),
                    policy=str(entry.get("policy", "replace") or "replace"),
                    optional_id=str(opt.get("id", "") or ""),
                    optional_name=str(opt.get("name", "") or ""),
                    optional_perf=str(opt.get("perf", "") or ""),
                    optional_default_on=bool(opt.get("defaultOn", True)),
                )
            )
        return cls(
            format_version=int(data.get("formatVersion", 1)),
            game=str(data.get("game", "minecraft")),
            version_id=str(data.get("versionId", "")),
            name=str(data.get("name", "CobbleWorld")),
            summary=str(data.get("summary", "")),
            minecraft_version=str(deps.get("minecraft", "")),
            fabric_loader_version=str(deps.get("fabric-loader", "")),
            files=files,
            raw=data,
        )


def _fetch_bytes(url: str, max_bytes: int = 16 * 1024 * 1024) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": HTTP_USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError(f"Respuesta demasiado grande desde {url}")
        return data


def fetch_and_verify_launcher_manifest(
    paths: LauncherPaths,
    verify_signature: bool = True,
    allow_cached_fallback: bool = True,
) -> LauncherManifest:
    """Download launcher.json + launcher.json.minisig, verify Ed25519 + anti-rollback + expiry."""
    cached_json = paths.cache_dir / "launcher.json"
    try:
        raw_bytes = _fetch_bytes(LAUNCHER_MANIFEST_URL, max_bytes=2 * 1024 * 1024)
        if verify_signature:
            sig_text = _fetch_bytes(LAUNCHER_MANIFEST_SIG_URL, max_bytes=64 * 1024).decode("utf-8")
            ok, reason = verify_minisign(
                raw_bytes,
                sig_text,
                MINISIGN_PUBLIC_KEYS,
                expected_trusted_comment=EXPECTED_LAUNCHER_TRUSTED_COMMENT,
            )
            if not ok:
                raise RuntimeError(f"Fallo de verificación Minisign de launcher.json: {reason}")

        data = json.loads(raw_bytes.decode("utf-8"))
        manifest = LauncherManifest.from_dict(data)

        now = int(time.time())
        if manifest.expires and now > manifest.expires:
            raise RuntimeError(
                f"launcher.json ha expirado (válido hasta {manifest.expires}, hora actual {now}). "
                "Comprueba la fecha y hora de tu sistema."
            )

        accepted_seq = read_accepted_sequence(paths.sequence_file)
        if manifest.sequence and accepted_seq and manifest.sequence < accepted_seq:
            raise RuntimeError(
                f"Posible rollback detectado en launcher.json (secuencia {manifest.sequence} < aceptada {accepted_seq})."
            )

        paths.cache_dir.mkdir(parents=True, exist_ok=True)
        cached_json.write_bytes(raw_bytes)
        if manifest.sequence > accepted_seq:
            write_accepted_sequence(paths.sequence_file, manifest.sequence)
        return manifest
    except Exception:
        if allow_cached_fallback and cached_json.is_file():
            data = json.loads(cached_json.read_text(encoding="utf-8"))
            return LauncherManifest.from_dict(data)
        raise


def fetch_and_verify_pack_manifest(
    paths: LauncherPaths,
    launcher_manifest: LauncherManifest,
) -> PackManifest:
    """Fetch pack.json (or reuse verified cache) and verify its SHA-256 against launcher.json."""
    cached_pack = paths.cache_dir / "pack.json"
    expected_sha = launcher_manifest.pack_sha256.lower()

    if cached_pack.is_file() and expected_sha:
        cached_bytes = cached_pack.read_bytes()
        if hashlib.sha256(cached_bytes).hexdigest().lower() == expected_sha:
            return PackManifest.from_dict(json.loads(cached_bytes.decode("utf-8")))

    raw_bytes = _fetch_bytes(launcher_manifest.pack_url, max_bytes=16 * 1024 * 1024)
    actual_sha = hashlib.sha256(raw_bytes).hexdigest().lower()
    if expected_sha and actual_sha != expected_sha:
        raise RuntimeError(
            f"Hash SHA-256 de pack.json no coincide: esperado {expected_sha}, obtenido {actual_sha}"
        )

    paths.cache_dir.mkdir(parents=True, exist_ok=True)
    # Preserve the previous pack.json before replacing so sync can detect
    # unmodified keep-edits files and removed obsolete entries.
    if cached_pack.is_file():
        prev_pack = paths.cache_dir / "pack.prev.json"
        try:
            prev_pack.write_bytes(cached_pack.read_bytes())
        except Exception:
            pass
    cached_pack.write_bytes(raw_bytes)
    return PackManifest.from_dict(json.loads(raw_bytes.decode("utf-8")))


def load_cached_pack_manifest(paths: LauncherPaths) -> PackManifest | None:
    """Load the cached pack.json from launcher-cache if available."""
    cached_pack = paths.cache_dir / "pack.json"
    if not cached_pack.is_file():
        return None
    try:
        return PackManifest.from_dict(json.loads(cached_pack.read_text(encoding="utf-8")))
    except Exception:
        return None
