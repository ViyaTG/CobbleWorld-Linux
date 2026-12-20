"""Optional mods management (mods/ <-> optional-off/) and user extra mods detection."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from .lowmem import mark_heavy_mod_user_override
from .manifest import PackManifest
from .paths import LauncherPaths, safe_join


@dataclass
class OptionalModStatus:
    filename: str
    rel_path: str
    enabled: bool
    installed: bool
    hashes: dict[str, str]
    optional_id: str = ""
    optional_perf: str = ""


@dataclass
class ModsOverview:
    required_count: int
    optional_mods: list[OptionalModStatus]
    user_extra_mods: list[str]


def list_mods_overview(paths: LauncherPaths, pack: PackManifest) -> ModsOverview:
    """List required modpack mods, optional mods (enabled/disabled), and user-added extra mods."""
    known_mod_names: set[str] = set()
    required_count = 0
    optional_mods: list[OptionalModStatus] = []

    for pf in pack.files:
        if not pf.is_client_supported:
            continue
        norm = pf.path.replace("\\", "/")
        if not norm.startswith("mods/") or not norm.endswith(".jar"):
            continue
        fname = Path(norm).name
        known_mod_names.add(fname)
        if pf.is_optional:
            active_path = paths.mods_dir / fname
            parked_path = paths.optional_off_dir / fname
            enabled = active_path.is_file()
            installed = enabled or parked_path.is_file()
            optional_mods.append(
                OptionalModStatus(
                    filename=fname,
                    rel_path=norm,
                    enabled=enabled,
                    installed=installed,
                    hashes=pf.hashes,
                    optional_id=pf.optional_id,
                    optional_perf=pf.optional_perf,
                )
            )
        else:
            required_count += 1

    user_extra: list[str] = []
    if paths.mods_dir.is_dir():
        for entry in sorted(paths.mods_dir.iterdir()):
            if entry.is_file() and entry.suffix == ".jar" and entry.name not in known_mod_names:
                user_extra.append(entry.name)

    optional_mods.sort(key=lambda m: m.filename.lower())
    return ModsOverview(
        required_count=required_count,
        optional_mods=optional_mods,
        user_extra_mods=user_extra,
    )


def set_optional_mod_enabled(
    paths: LauncherPaths,
    pack: PackManifest,
    filename: str,
    enabled: bool,
) -> tuple[bool, str]:
    """Enable or disable an optional mod by moving it between mods/ and optional-off/."""
    overview = list_mods_overview(paths, pack)
    target = next((m for m in overview.optional_mods if m.filename == filename), None)
    if target is None:
        raise ValueError(f"'{filename}' no es un mod opcional declarado en pack.json.")

    paths.mods_dir.mkdir(parents=True, exist_ok=True)
    paths.optional_off_dir.mkdir(parents=True, exist_ok=True)

    active = safe_join(paths.mods_dir, target.filename)
    parked = safe_join(paths.optional_off_dir, target.filename)

    if enabled:
        if target.optional_perf.lower() == "heavy":
            mark_heavy_mod_user_override(paths, target.optional_id or target.filename)
        if active.is_file():
            return True, f"Opcional {target.filename} ya estaba activado."
        if parked.is_file():
            shutil.move(str(parked), str(active))
            return True, f"Opcional {target.filename} activado."
        return False, f"Opcional {target.filename} no está descargado todavía (ejecuta actualizar/reparar)."
    else:
        if parked.is_file() and not active.is_file():
            return True, f"Opcional {target.filename} ya estaba desactivado."
        if active.is_file():
            if parked.exists():
                parked.unlink()
            shutil.move(str(active), str(parked))
            return True, f"Opcional {target.filename} desactivado."
        return True, f"Opcional {target.filename} desactivado (no presente en mods/)."
