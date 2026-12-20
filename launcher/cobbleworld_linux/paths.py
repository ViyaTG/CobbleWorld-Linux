"""Filesystem layout resolution for Installed (XDG) and Portable modes."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class LauncherPaths:
    mode: str  # "installed" or "portable"
    base_dir: Path
    game_dir: Path
    config_file: Path
    cache_dir: Path
    runtime_dir: Path
    versions_dir: Path
    libraries_dir: Path
    assets_dir: Path
    natives_dir: Path
    mods_dir: Path
    optional_off_dir: Path
    logs_dir: Path
    crash_reports_dir: Path
    game_log_file: Path
    sequence_file: Path
    sync_state_file: Path
    news_cache_file: Path
    news_seen_file: Path
    optimizer_dir: Path

    def ensure_dirs(self) -> None:
        for d in (
            self.game_dir,
            self.cache_dir,
            self.runtime_dir,
            self.versions_dir,
            self.libraries_dir,
            self.assets_dir / "indexes",
            self.assets_dir / "objects",
            self.natives_dir,
            self.mods_dir,
            self.optional_off_dir,
            self.logs_dir,
            self.crash_reports_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)


def resolve_paths(
    portable: bool = False,
    portable_root: Path | None = None,
    game_dir_override: Path | None = None,
) -> LauncherPaths:
    """Resolve all launcher directories cleanly for installed or portable mode."""
    env_portable = os.environ.get("COBBLEWORLD_PORTABLE", "").strip().lower() in ("1", "true", "yes")
    is_portable = portable or env_portable

    if is_portable:
        root = portable_root or Path(os.environ.get("COBBLEWORLD_PORTABLE_DIR", Path.cwd()))
        root = root.expanduser().resolve()
        game_dir = game_dir_override.expanduser().resolve() if game_dir_override else (root / "data")
        mode = "portable"
        base_dir = root
    else:
        xdg_data = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")).expanduser()
        base_dir = (xdg_data / "cobbleworld-linux").resolve()
        env_game = os.environ.get("COBBLEWORLD_GAME_DIR")
        if game_dir_override:
            game_dir = game_dir_override.expanduser().resolve()
        elif env_game:
            game_dir = Path(env_game).expanduser().resolve()
        else:
            game_dir = (xdg_data / "cobbleworld").resolve()
        mode = "installed"

    return LauncherPaths(
        mode=mode,
        base_dir=base_dir,
        game_dir=game_dir,
        config_file=game_dir / "launcher-settings.json",
        cache_dir=game_dir / "launcher-cache",
        runtime_dir=game_dir / "runtime",
        versions_dir=game_dir / "versions",
        libraries_dir=game_dir / "libraries",
        assets_dir=game_dir / "assets",
        natives_dir=game_dir / "natives",
        mods_dir=game_dir / "mods",
        optional_off_dir=game_dir / "optional-off",
        logs_dir=game_dir / "logs",
        crash_reports_dir=game_dir / "crash-reports",
        game_log_file=game_dir / "launcher-game.log",
        sequence_file=game_dir / "launcher-cache" / "accepted-sequence",
        sync_state_file=game_dir / "launcher-cache" / "sync-state.json",
        news_cache_file=game_dir / "launcher-cache" / "news.json",
        news_seen_file=game_dir / "launcher-cache" / "news-seen",
        optimizer_dir=game_dir / "optimizer-profiles",
    )


def safe_join(base: Path, rel_path: str) -> Path:
    """Safely join a relative path preventing path traversal outside base."""
    rel = rel_path.replace("\\", "/").lstrip("/")
    if not rel or rel.startswith("..") or "/../" in f"/{rel}/":
        raise ValueError(f"Unsafe relative path: {rel_path!r}")
    target = (base / rel).resolve()
    base_resolved = base.resolve()
    if target != base_resolved and base_resolved not in target.parents:
        raise ValueError(f"Path traversal blocked: {rel_path!r}")
    return target
