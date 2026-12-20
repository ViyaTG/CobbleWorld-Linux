"""Low-memory mode (official Launcher 1.1.4 + 1.1.5 parity) for Linux."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from .constants import LOW_MEMORY_STRIPPED_G1_FLAGS, LOW_MEMORY_THRESHOLD_MB
from .paths import LauncherPaths, safe_join

if TYPE_CHECKING:
    from .manifest import PackManifest

LOW_MEM_MAX_RENDER_DISTANCE = 5
LOW_MEM_MAX_SIM_DISTANCE = 5
LOW_MEM_MAX_XAERO_REGIONS = 120
LOW_MEM_STATE_FILENAME = "lowmem-state.json"


def get_system_ram_mb() -> int:
    """Return total system RAM in MiB from /proc/meminfo (0 if unavailable)."""
    meminfo = Path("/proc/meminfo")
    if not meminfo.is_file():
        return 0
    try:
        for line in meminfo.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("MemTotal:"):
                parts = line.split()
                if len(parts) >= 2:
                    return int(parts[1]) // 1024
    except Exception:
        return 0
    return 0


def should_auto_enable_low_memory() -> bool:
    """Return True on systems with 8 GB RAM or less (matches official 1.1.4+ auto-enable)."""
    total_mb = get_system_ram_mb()
    return 0 < total_mb <= LOW_MEMORY_THRESHOLD_MB


def filter_low_memory_jvm_args(extra_jvm: list[str], low_memory: bool) -> list[str]:
    """Strip stutter-inducing periodic G1 heap-shrinking flags in low-memory mode (Launcher 1.1.5)."""
    if not low_memory:
        return list(extra_jvm)
    return [arg for arg in extra_jvm if arg not in LOW_MEMORY_STRIPPED_G1_FLAGS]


def _state_file(paths: LauncherPaths) -> Path:
    return paths.cache_dir / LOW_MEM_STATE_FILENAME


def _load_handled_heavy(paths: LauncherPaths) -> set[str]:
    sf = _state_file(paths)
    if not sf.is_file():
        return set()
    try:
        data = json.loads(sf.read_text(encoding="utf-8"))
        items = data.get("handled_heavy")
        if isinstance(items, list):
            return {str(x) for x in items if x}
    except Exception:
        pass
    return set()


def _save_handled_heavy(paths: LauncherPaths, handled: set[str]) -> None:
    paths.cache_dir.mkdir(parents=True, exist_ok=True)
    sf = _state_file(paths)
    tmp = sf.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"handled_heavy": sorted(handled)}, indent=2) + "\n", encoding="utf-8")
    tmp.replace(sf)


def mark_heavy_mod_user_override(paths: LauncherPaths, mod_key: str) -> None:
    """Record that the player explicitly re-enabled a heavy optional mod so low-memory mode respects it."""
    if not mod_key:
        return
    handled = _load_handled_heavy(paths)
    if mod_key not in handled:
        handled.add(mod_key)
        _save_handled_heavy(paths, handled)


def reset_low_memory_heavy_overrides(paths: LauncherPaths) -> None:
    """Clear previously handled heavy-mod markers (called when low-memory mode is newly enabled)."""
    _state_file(paths).unlink(missing_ok=True)


def _cap_options_txt(options_path: Path) -> list[str]:
    if not options_path.is_file():
        return []
    lines = options_path.read_text(encoding="utf-8", errors="replace").splitlines()
    changed: list[str] = []
    caps = {
        "renderDistance": LOW_MEM_MAX_RENDER_DISTANCE,
        "simulationDistance": LOW_MEM_MAX_SIM_DISTANCE,
    }
    new_lines: list[str] = []
    for ln in lines:
        updated = False
        for key, cap in caps.items():
            prefix = f"{key}:"
            if ln.startswith(prefix):
                raw_val = ln[len(prefix):].strip()
                try:
                    cur = int(raw_val)
                    if cur > cap:
                        new_lines.append(f"{key}:{cap}")
                        changed.append(f"options.txt: {key} {cur} -> {cap}")
                        updated = True
                except ValueError:
                    pass
                break
        if not updated:
            new_lines.append(ln)
    if changed:
        options_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    return changed


def _ensure_modernfix_dynamic_resources(cfg_path: Path) -> list[str]:
    if not cfg_path.is_file():
        return []
    text = cfg_path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    found = False
    modified = False
    new_lines: list[str] = []
    for ln in lines:
        stripped = ln.strip()
        if stripped.startswith("mixin.perf.dynamic_resources="):
            found = True
            if stripped != "mixin.perf.dynamic_resources=true":
                new_lines.append("mixin.perf.dynamic_resources=true")
                modified = True
            else:
                new_lines.append(ln)
        else:
            new_lines.append(ln)
    if not found:
        new_lines.append("mixin.perf.dynamic_resources=true")
        modified = True
    if modified:
        cfg_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        return ["modernfix-mixins.properties: mixin.perf.dynamic_resources=true"]
    return []


def _cap_xaero_worldmap_regions(cfg_path: Path) -> list[str]:
    if not cfg_path.is_file():
        return []
    lines = cfg_path.read_text(encoding="utf-8", errors="replace").splitlines()
    modified = False
    old_val: int | None = None
    new_lines: list[str] = []
    pattern = re.compile(r"^(\s*max_loaded_regions\s*=\s*)(\d+)(\s*)$")
    for ln in lines:
        m = pattern.match(ln)
        if m:
            cur = int(m.group(2))
            if cur > LOW_MEM_MAX_XAERO_REGIONS:
                old_val = cur
                new_lines.append(f"max_loaded_regions = {LOW_MEM_MAX_XAERO_REGIONS}")
                modified = True
                continue
        new_lines.append(ln)
    if modified:
        cfg_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        return [f"xaero/world-map/client.cfg: max_loaded_regions {old_val} -> {LOW_MEM_MAX_XAERO_REGIONS}"]
    return []


def _park_heavy_optional_mods(paths: LauncherPaths, pack: PackManifest | None) -> list[str]:
    """Park mods declared as optional with optional.perf == 'heavy' in pack.json, once per mod.

    If a heavy optional mod was already handled by low-memory mode and the player explicitly
    re-enabled it, it is left active to respect the player's choice.
    """
    if pack is None:
        from .manifest import load_cached_pack_manifest

        resolved_pack = load_cached_pack_manifest(paths)
    else:
        resolved_pack = pack
    if resolved_pack is None or not paths.mods_dir.is_dir():
        return []

    handled = _load_handled_heavy(paths)
    handled_changed = False
    changes: list[str] = []
    paths.optional_off_dir.mkdir(parents=True, exist_ok=True)

    for pf in resolved_pack.files:
        if not pf.is_heavy_optional:
            continue
        norm = pf.path.replace("\\", "/")
        if not norm.startswith("mods/") or not norm.endswith(".jar"):
            continue
        fname = Path(norm).name
        mod_key = pf.optional_id or fname
        if mod_key in handled:
            # Already handled once; respect if the player moved it back to mods/
            continue

        active = safe_join(paths.mods_dir, fname)
        parked = safe_join(paths.optional_off_dir, fname)
        if active.is_file():
            if parked.exists():
                parked.unlink()
            shutil.move(str(active), str(parked))
            label = pf.optional_name or fname
            changes.append(f"Mod pesado desactivado ({label}: {fname} -> optional-off/)")
        handled.add(mod_key)
        handled_changed = True

    if handled_changed:
        _save_handled_heavy(paths, handled)
    return changes


def apply_low_memory_mode(paths: LauncherPaths, pack: PackManifest | None = None) -> list[str]:
    """Apply all official Launcher 1.1.4 + 1.1.5 low-memory tweaks before game launch."""
    changes: list[str] = []
    changes.extend(_cap_options_txt(paths.game_dir / "options.txt"))
    changes.extend(_park_heavy_optional_mods(paths, pack))
    changes.extend(_ensure_modernfix_dynamic_resources(paths.game_dir / "config" / "modernfix-mixins.properties"))
    changes.extend(_cap_xaero_worldmap_regions(paths.game_dir / "config" / "xaero" / "world-map" / "client.cfg"))
    return changes
