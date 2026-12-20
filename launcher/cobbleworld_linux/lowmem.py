"""Low-memory mode (official Launcher 1.1.4 + 1.1.5 parity) for Linux."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from .constants import LOW_MEMORY_STRIPPED_G1_FLAGS, LOW_MEMORY_THRESHOLD_MB
from .paths import LauncherPaths

LOW_MEM_MAX_RENDER_DISTANCE = 5
LOW_MEM_MAX_SIM_DISTANCE = 5
LOW_MEM_MAX_XAERO_REGIONS = 120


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


def _park_distant_horizons(paths: LauncherPaths) -> list[str]:
    if not paths.mods_dir.is_dir():
        return []
    paths.optional_off_dir.mkdir(parents=True, exist_ok=True)
    changes: list[str] = []
    for jar in sorted(paths.mods_dir.glob("*.jar")):
        if "distanthorizons" in jar.name.lower():
            dest = paths.optional_off_dir / jar.name
            if dest.exists():
                dest.unlink()
            shutil.move(str(jar), str(dest))
            changes.append(f"Distant Horizons desactivado ({jar.name} -> optional-off/)")
    return changes


def apply_low_memory_mode(paths: LauncherPaths) -> list[str]:
    """Apply all official Launcher 1.1.4 + 1.1.5 low-memory tweaks before game launch."""
    changes: list[str] = []
    changes.extend(_cap_options_txt(paths.game_dir / "options.txt"))
    changes.extend(_park_distant_horizons(paths))
    changes.extend(_ensure_modernfix_dynamic_resources(paths.game_dir / "config" / "modernfix-mixins.properties"))
    changes.extend(_cap_xaero_worldmap_regions(paths.game_dir / "config" / "xaero" / "world-map" / "client.cfg"))
    return changes
