"""Native Linux Minecraft 1.21.1 + Fabric 0.18.4 launch orchestration and log/crash helpers."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from .auth import GameAccount
from .config import LauncherSettings, validate_extra_jvm_args
from .constants import (
    BLOCKED_JAVA_ENV_VARS,
    COMPAT_LAUNCHER_VERSION,
    DEFAULT_SERVER,
    LAUNCHER_BRAND,
)
from .gpu import apply_gpu_env
from .installer_core import _is_linux_rule_allowed, load_version_profiles, maven_coordinate_to_relpath
from .java_runtime import JavaInfo
from .lowmem import apply_low_memory_mode, filter_low_memory_jvm_args
from .manifest import LauncherManifest, PackManifest
from .paths import LauncherPaths, safe_join


def ensure_default_language_option(paths: LauncherPaths, lang: str = "es") -> None:
    """Initialize options.txt from config/defaultoptions/options.txt if not present yet."""
    options_txt = paths.game_dir / "options.txt"
    if options_txt.is_file():
        return
    default_opt = paths.game_dir / "config" / "defaultoptions" / "options.txt"
    mc_lang = "es_es" if lang.lower().startswith("es") else "en_us"
    if default_opt.is_file():
        lines = default_opt.read_text(encoding="utf-8", errors="replace").splitlines()
        replaced = False
        new_lines = []
        for ln in lines:
            if ln.startswith("lang:"):
                new_lines.append(f"lang:{mc_lang}")
                replaced = True
            else:
                new_lines.append(ln)
        if not replaced:
            new_lines.append(f"lang:{mc_lang}")
        options_txt.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    else:
        options_txt.write_text(f"lang:{mc_lang}\n", encoding="utf-8")


def _build_classpath(paths: LauncherPaths, pack: PackManifest, mc_profile: dict, fabric_profile: dict) -> str:
    """Assemble deduplicated Linux classpath (Fabric libs take precedence over vanilla libs)."""
    entries: list[str] = []
    seen_coords: set[str] = set()

    def coord_key(coord: str) -> str:
        parts = coord.split(":")
        # group:artifact[:classifier]
        if len(parts) == 4:
            return f"{parts[0]}:{parts[1]}:{parts[3]}"
        return f"{parts[0]}:{parts[1]}"

    # 1. Fabric libraries first (higher priority, e.g. newer ASM)
    for flib in fabric_profile.get("libraries", []):
        coord = flib["name"]
        seen_coords.add(coord_key(coord))
        rel = maven_coordinate_to_relpath(coord)
        jar = safe_join(paths.libraries_dir, rel)
        entries.append(str(jar))

    # 2. Minecraft Linux libraries
    for lib in mc_profile.get("libraries", []):
        if not _is_linux_rule_allowed(lib.get("rules")):
            continue
        artifact = (lib.get("downloads") or {}).get("artifact")
        if not artifact:
            continue
        ck = coord_key(lib["name"])
        if ck in seen_coords:
            continue
        seen_coords.add(ck)
        jar = safe_join(paths.libraries_dir, artifact["path"])
        entries.append(str(jar))

    # 3. Minecraft client.jar
    mc_ver = pack.minecraft_version
    entries.append(str(paths.versions_dir / mc_ver / f"{mc_ver}.jar"))
    return os.pathsep.join(entries)


def _expand_arg_list(raw_args: list, variables: dict[str, str]) -> list[str]:
    result: list[str] = []

    def sub(token: str) -> str:
        out = token
        for k, v in variables.items():
            out = out.replace(f"${{{k}}}", v)
        return out

    for item in raw_args:
        if isinstance(item, str):
            result.append(sub(item))
        elif isinstance(item, dict):
            rules = item.get("rules")
            # Skip feature-only rules (demo, custom resolution, quickPlay handled separately)
            if rules and any("features" in r for r in rules):
                continue
            if not _is_linux_rule_allowed(rules):
                continue
            val = item.get("value")
            if isinstance(val, str):
                result.append(sub(val))
            elif isinstance(val, list):
                for v in val:
                    result.append(sub(str(v)))
    return result


def build_launch_command(
    paths: LauncherPaths,
    settings: LauncherSettings,
    java_info: JavaInfo,
    account: GameAccount,
    pack: PackManifest,
    launcher_manifest: LauncherManifest | None = None,
) -> tuple[list[str], dict[str, str]]:
    """Construct the exact native Linux JVM command line and sanitized environment."""
    mc_profile, fabric_profile = load_version_profiles(paths, pack)
    classpath = _build_classpath(paths, pack, mc_profile, fabric_profile)
    mc_ver = pack.minecraft_version
    fabric_id = fabric_profile["id"]
    asset_index_id = mc_profile["assetIndex"]["id"]

    variables = {
        "auth_player_name": account.username,
        "version_name": fabric_id,
        "game_directory": str(paths.game_dir),
        "assets_root": str(paths.assets_dir),
        "assets_index_name": asset_index_id,
        "auth_uuid": account.uuid_hex.replace("-", ""),
        "auth_access_token": account.access_token,
        "user_type": "msa" if account.kind == "msa" else "legacy",
        "version_type": "release",
        "clientid": "",
        "auth_xuid": "",
        "natives_directory": str(paths.natives_dir),
        "launcher_name": LAUNCHER_BRAND,
        "launcher_version": COMPAT_LAUNCHER_VERSION,
        "classpath": classpath,
    }

    extra_jvm = filter_low_memory_jvm_args(
        validate_extra_jvm_args(settings.extra_jvm_args),
        low_memory=settings.effective_low_memory(),
    )
    ram_mb = int(settings.ram_mb)
    min_ram_mb = min(ram_mb, max(1024, ram_mb // 2))

    cmd: list[str] = [
        str(java_info.executable),
        f"-Xms{min_ram_mb}M",
        f"-Xmx{ram_mb}M",
    ]
    # Add G1GC default if user did not specify another GC
    if not any("GC" in arg for arg in extra_jvm):
        cmd.append("-XX:+UseG1GC")
    cmd.extend(extra_jvm)

    # Profile JVM arguments (Fabric + Vanilla)
    cmd.extend(_expand_arg_list((fabric_profile.get("arguments") or {}).get("jvm", []), variables))
    cmd.extend(_expand_arg_list((mc_profile.get("arguments") or {}).get("jvm", []), variables))

    # Main class (Fabric KnotClient)
    cmd.append(fabric_profile["mainClass"])

    # Game arguments
    cmd.extend(_expand_arg_list((mc_profile.get("arguments") or {}).get("game", []), variables))
    cmd.extend(_expand_arg_list((fabric_profile.get("arguments") or {}).get("game", []), variables))

    # Optional Quick Play direct server join (Minecraft 1.21.1 native flag)
    if settings.auto_join_server:
        server_host = launcher_manifest.server if launcher_manifest else DEFAULT_SERVER
        if server_host:
            cmd.extend(["--quickPlayMultiplayer", server_host])

    # Sanitized environment (strip Java override env vars before launch)
    env = dict(os.environ)
    for var in BLOCKED_JAVA_ENV_VARS:
        env.pop(var, None)

    # Linux Wayland / XWayland compatibility handling for LWJGL 3.3.3
    if settings.wayland_mode == "xwayland":
        env.pop("WAYLAND_DISPLAY", None)
    elif settings.wayland_mode == "wayland":
        env.setdefault("SDL_VIDEODRIVER", "wayland")

    # Dedicated GPU / PRIME Render Offload support (NVIDIA / DRI_PRIME)
    env, _gpu_label = apply_gpu_env(env, gpu_mode=settings.gpu_mode)

    return cmd, env


def launch_game(
    paths: LauncherPaths,
    settings: LauncherSettings,
    java_info: JavaInfo,
    account: GameAccount,
    pack: PackManifest,
    launcher_manifest: LauncherManifest | None = None,
    wait: bool = False,
) -> subprocess.Popen:
    """Launch Minecraft natively on Linux, capturing stdout/stderr into launcher-game.log."""
    paths.ensure_dirs()
    ensure_default_language_option(paths, settings.language)
    low_mem_changes: list[str] = []
    if settings.effective_low_memory():
        low_mem_changes = apply_low_memory_mode(paths, pack=pack)
    cmd, env = build_launch_command(paths, settings, java_info, account, pack, launcher_manifest)

    # Open log file with sanitized header (never log accessToken!)
    log_fh = paths.game_log_file.open("w", encoding="utf-8", errors="replace")
    redacted_cmd = []
    redact_next = False
    for tok in cmd:
        if redact_next:
            redacted_cmd.append("<REDACTED>")
            redact_next = False
        elif tok == "--accessToken":
            redacted_cmd.append(tok)
            redact_next = True
        else:
            redacted_cmd.append(tok)
    log_fh.write(f"# CobbleWorld-Linux GPU Mode: {settings.gpu_mode}\n")
    log_fh.write(f"# CobbleWorld-Linux Low Memory Mode: {settings.effective_low_memory()}\n")
    for chg in low_mem_changes:
        log_fh.write(f"# Low Memory tweak applied: {chg}\n")
    if env.get("__NV_PRIME_RENDER_OFFLOAD") == "1":
        log_fh.write("# GPU Offload: NVIDIA PRIME (__NV_PRIME_RENDER_OFFLOAD=1, __GLX_VENDOR_LIBRARY_NAME=nvidia)\n")
    elif env.get("DRI_PRIME") == "1":
        log_fh.write("# GPU Offload: DRI_PRIME=1\n")
    log_fh.write(f"# CobbleWorld-Linux Launch Command:\n# {' '.join(redacted_cmd)}\n\n")
    log_fh.flush()

    proc = subprocess.Popen(
        cmd,
        cwd=str(paths.game_dir),
        env=env,
        stdout=log_fh,
        stderr=subprocess.STDOUT,
    )
    if wait:
        proc.wait()
        log_fh.close()
    return proc


def find_latest_crash_report(paths: LauncherPaths) -> Path | None:
    """Return the most recent crash report in crash-reports/ or hs_err_pid* in game_dir."""
    candidates: list[Path] = []
    if paths.crash_reports_dir.is_dir():
        candidates.extend(p for p in paths.crash_reports_dir.glob("crash-*.txt") if p.is_file())
    if paths.game_dir.is_dir():
        candidates.extend(p for p in paths.game_dir.glob("hs_err_pid*.log") if p.is_file())
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0]


def open_path_in_desktop(target: Path) -> bool:
    opener = shutil.which("xdg-open")
    if not opener:
        return False
    subprocess.Popen([opener, str(target)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True
