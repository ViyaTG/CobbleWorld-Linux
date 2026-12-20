"""Modpack sync, Minecraft 1.21.1 + Fabric 0.18.4 Linux installation, assets, and repair."""

from __future__ import annotations

import json
import platform
import shutil
import time
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .constants import ALLOWED_HTTPS_HOSTS, HTTP_USER_AGENT, MC_RESOURCES_BASE_URL
from .crypto import file_hash, verify_file_hashes
from .manifest import LauncherManifest, PackFile, PackManifest
from .paths import LauncherPaths, safe_join

ProgressCallback = Callable[[str, float], None]


@dataclass
class SyncReport:
    downloaded: int = 0
    verified: int = 0
    skipped_optional: int = 0
    repaired: int = 0
    kept_edits: int = 0
    backed_up_edits: int = 0
    kept_once: int = 0
    removed: int = 0
    failed: list[str] | None = None

    def __post_init__(self) -> None:
        if self.failed is None:
            self.failed = []


def _backup_user_edited_file(dest: Path) -> Path:
    """Create a sibling .bak copy of a player-edited keep-edits file before applying a pack update."""
    bak = dest.with_name(f"{dest.name}.bak")
    if bak.exists():
        bak = dest.with_name(f"{dest.name}.{int(time.time())}.bak")
    shutil.copy2(dest, bak)
    return bak


def _load_pack_optional_ids(pack_json_path: Path) -> dict[str, str]:
    """Read path -> optional.id mapping from a pack.json file if present."""
    if not pack_json_path.is_file():
        return {}
    try:
        raw = json.loads(pack_json_path.read_text(encoding="utf-8"))
        mapping: dict[str, str] = {}
        for entry in raw.get("files", []):
            rel = str(entry.get("path", "")).replace("\\", "/")
            opt = entry.get("optional") if isinstance(entry.get("optional"), dict) else {}
            opt_id = str(opt.get("id", "") or "").strip()
            if rel and opt_id:
                mapping[rel] = opt_id
        return mapping
    except Exception:
        return {}


def _load_sync_state(paths: LauncherPaths) -> dict[str, dict]:
    """Load previous managed file state from sync-state.json (or bootstrap from pack.prev.json)."""
    prev_pack = paths.cache_dir / "pack.prev.json"
    if paths.sync_state_file.is_file():
        try:
            raw = json.loads(paths.sync_state_file.read_text(encoding="utf-8"))
            files = raw.get("files")
            if isinstance(files, dict):
                # Backfill optionalId for older sync-state.json files using pack.prev.json
                missing_opt = any(
                    rel.startswith("mods/") and not (isinstance(info, dict) and info.get("optionalId"))
                    for rel, info in files.items()
                )
                if missing_opt and prev_pack.is_file():
                    opt_ids = _load_pack_optional_ids(prev_pack)
                    for rel, info in files.items():
                        if isinstance(info, dict) and not info.get("optionalId") and rel in opt_ids:
                            info["optionalId"] = opt_ids[rel]
                return files
        except Exception:
            pass

    if prev_pack.is_file():
        try:
            raw = json.loads(prev_pack.read_text(encoding="utf-8"))
            seeded: dict[str, dict] = {}
            for entry in raw.get("files", []):
                rel = str(entry.get("path", "")).replace("\\", "/")
                if not rel:
                    continue
                hashes = entry.get("hashes") or {}
                opt = entry.get("optional") if isinstance(entry.get("optional"), dict) else {}
                item: dict[str, object] = {
                    "policy": str(entry.get("policy", "replace") or "replace"),
                    "packSha1": str(hashes.get("sha1", "")).lower(),
                }
                opt_id = str(opt.get("id", "") or "").strip()
                if opt_id:
                    item["optionalId"] = opt_id
                seeded[rel] = item
            return seeded
        except Exception:
            pass
    return {}


def _save_sync_state(paths: LauncherPaths, pack_version: str, files_state: dict[str, dict]) -> None:
    paths.cache_dir.mkdir(parents=True, exist_ok=True)
    tmp = paths.sync_state_file.with_suffix(".json.tmp")
    payload = {"formatVersion": 1, "packVersion": pack_version, "files": files_state}
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(paths.sync_state_file)


def _validate_download_url(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"URL de descarga rechazada (requiere HTTPS): {url}")
    if parsed.hostname not in ALLOWED_HTTPS_HOSTS:
        raise ValueError(f"Host de descarga no autorizado: {parsed.hostname} ({url})")


def download_file_verified(
    urls: list[str],
    dest: Path,
    hashes: dict[str, str] | None = None,
    expected_size: int = 0,
    retries: int = 2,
) -> None:
    """Atomically download a file from allowed HTTPS URLs and verify its cryptographic hashes."""
    if not urls:
        raise ValueError(f"No hay URLs de descarga para {dest.name}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    last_err: Exception | None = None

    for url in urls:
        _validate_download_url(url)
        for _ in range(retries + 1):
            part = dest.with_name(dest.name + ".part")
            try:
                req = urllib.request.Request(url, headers={"User-Agent": HTTP_USER_AGENT})
                written = 0
                with urllib.request.urlopen(req, timeout=60) as resp, part.open("wb") as out:
                    while True:
                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        out.write(chunk)
                        written += len(chunk)
                        if expected_size > 0 and written > expected_size + 1024:
                            raise ValueError(
                                f"Archivo {dest.name} excede el tamaño declarado ({written} > {expected_size})"
                            )
                if expected_size > 0 and written != expected_size:
                    raise ValueError(
                        f"Tamaño incorrecto para {dest.name}: esperado {expected_size}, obtenido {written}"
                    )
                if hashes and not verify_file_hashes(part, hashes):
                    raise ValueError(f"Checksum inválido para {dest.name}")
                part.replace(dest)
                return
            except Exception as exc:
                last_err = exc
                part.unlink(missing_ok=True)
    raise RuntimeError(f"Error descargando {dest.name}: {last_err}")


def _is_linux_rule_allowed(rules: list[dict] | None) -> bool:
    """Evaluate Mojang OS rules for current Linux system."""
    if not rules:
        return True
    arch_raw = platform.machine().lower()
    arch_key = "x86" if arch_raw in ("i386", "i686") else arch_raw
    allowed = False
    for rule in rules:
        action = rule.get("action", "allow")
        os_rule = rule.get("os")
        features = rule.get("features")
        if features:
            # Feature-gated args (demo, custom resolution, quick play) are handled explicitly at launch time
            continue
        matched = True
        if os_rule:
            if "name" in os_rule and os_rule["name"] != "linux":
                matched = False
            if "arch" in os_rule and os_rule["arch"] != arch_key:
                matched = False
        if matched:
            allowed = action == "allow"
    return allowed


def maven_coordinate_to_relpath(coord: str) -> str:
    """Convert Maven coordinate group:artifact:version[:classifier] to repository relative path."""
    parts = coord.split(":")
    if len(parts) < 3 or len(parts) > 4:
        raise ValueError(f"Coordenada Maven inválida: {coord!r}")
    group, artifact, version = parts[0], parts[1], parts[2]
    classifier = f"-{parts[3]}" if len(parts) == 4 else ""
    group_path = group.replace(".", "/")
    return f"{group_path}/{artifact}/{version}/{artifact}-{version}{classifier}.jar"


def sync_modpack(
    paths: LauncherPaths,
    pack: PackManifest,
    repair: bool = False,
    max_workers: int = 8,
    on_progress: ProgressCallback | None = None,
) -> SyncReport:
    """Synchronize client-supported files from pack.json respecting replace/keep-edits/once policies."""
    paths.ensure_dirs()
    report = SyncReport()
    tasks: list[tuple[PackFile, Path, str]] = []

    prev_state = _load_sync_state(paths)
    next_state: dict[str, dict] = {}

    # Detect which optional.id mods are currently parked on disk in optional-off/
    # so versioned .jar renames stay disabled across pack updates (while honoring
    # manual moves back into mods/).
    prev_parked_ids: set[str] = set()
    for prev_rel, prev_info in prev_state.items():
        if not prev_rel.startswith("mods/") or not prev_rel.endswith(".jar"):
            continue
        opt_id = str((prev_info or {}).get("optionalId", "") or "").strip()
        if not opt_id:
            continue
        prev_name = Path(prev_rel).name
        try:
            old_active = safe_join(paths.mods_dir, prev_name)
            old_parked = safe_join(paths.optional_off_dir, prev_name)
        except ValueError:
            continue
        if old_parked.is_file() and not old_active.is_file():
            prev_parked_ids.add(opt_id)

    client_files = [pf for pf in pack.files if pf.is_client_supported]
    current_paths: set[str] = set()
    total = len(client_files)

    def _state_entry(pf: PackFile, policy: str, pack_sha1: str, **extra: object) -> dict[str, object]:
        entry: dict[str, object] = {"policy": policy, "packSha1": pack_sha1}
        if pf.optional_id:
            entry["optionalId"] = pf.optional_id
        entry.update(extra)
        return entry

    for idx, pf in enumerate(client_files):
        norm = pf.path.replace("\\", "/")
        current_paths.add(norm)
        dest = safe_join(paths.game_dir, norm)
        policy = pf.policy if pf.policy in ("replace", "keep-edits", "once") else "replace"
        pack_sha1 = (pf.hashes.get("sha1") or "").lower()
        prev_entry = prev_state.get(norm) or {}
        prev_pack_sha1 = str(prev_entry.get("packSha1", "")).lower()

        # If an optional mod was parked in optional-off/ (same filename OR renamed .jar
        # sharing the same optional.id), keep it parked in optional-off/.
        if pf.is_optional and norm.startswith("mods/"):
            parked = safe_join(paths.optional_off_dir, Path(norm).name)
            if parked.is_file() and not dest.is_file():
                if verify_file_hashes(parked, pf.hashes):
                    report.skipped_optional += 1
                    report.verified += 1
                    next_state[norm] = _state_entry(pf, policy, pack_sha1, parked=True)
                    continue
                else:
                    # Corrupted parked copy: re-download into optional-off/ so it stays disabled
                    dest = parked
            elif not dest.is_file() and pf.optional_id and pf.optional_id in prev_parked_ids:
                # Renamed/updated .jar for a previously disabled optional mod: keep disabled
                dest = parked
        elif not pf.is_optional and norm.startswith("mods/"):
            # If a mod was promoted from optional to required with the same filename,
            # clean up any stale copy left in optional-off/.
            stale_parked = safe_join(paths.optional_off_dir, Path(norm).name)
            if stale_parked.is_file():
                try:
                    stale_parked.unlink()
                except OSError:
                    pass

        needs_download = False
        if not dest.is_file():
            needs_download = True
        elif policy == "once":
            # Never overwrite an existing 'once' file (e.g. servers.dat), even on repair
            report.kept_once += 1
            report.verified += 1
            next_state[norm] = _state_entry(pf, policy, pack_sha1)
        elif policy == "keep-edits" and not repair:
            if pf.hashes and verify_file_hashes(dest, pf.hashes):
                # Already matches the new pack version
                report.verified += 1
                next_state[norm] = _state_entry(pf, policy, pack_sha1)
            elif prev_pack_sha1 and pack_sha1 and pack_sha1 == prev_pack_sha1:
                # Pack's copy has NOT changed since the last install: keep the player's local edits.
                report.kept_edits += 1
                report.verified += 1
                next_state[norm] = _state_entry(pf, policy, pack_sha1, userEdited=True)
            else:
                # Pack's copy changed since the last install (or file was newly introduced in the pack).
                # If the player had local edits, back them up first and install the new pack copy so
                # official config fixes always reach Linux players.
                disk_sha1 = file_hash(dest, "sha1").lower()
                if not prev_pack_sha1 or disk_sha1 != prev_pack_sha1:
                    _backup_user_edited_file(dest)
                    report.backed_up_edits += 1
                needs_download = True
        elif repair or pf.hashes:
            if not verify_file_hashes(dest, pf.hashes):
                needs_download = True
                report.repaired += 1
            else:
                report.verified += 1
                next_state[norm] = _state_entry(pf, policy, pack_sha1)
        else:
            report.verified += 1
            next_state[norm] = _state_entry(pf, policy, pack_sha1)

        if needs_download:
            tasks.append((pf, dest, norm))

        if on_progress and (idx % 25 == 0 or idx == total - 1):
            on_progress(f"Comprobando archivos del modpack ({idx + 1}/{total})...", 0.05 + 0.25 * (idx + 1) / max(1, total))

    if tasks:
        done = 0
        total_dl = len(tasks)
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {
                pool.submit(download_file_verified, pf.downloads, dest, pf.hashes, pf.file_size): (pf, dest, norm)
                for pf, dest, norm in tasks
            }
            for fut in as_completed(futures):
                pf, dest, norm = futures[fut]
                try:
                    fut.result()
                    report.downloaded += 1
                    # Keep optimizer backup baseline current if a pack update replaced a file
                    # while an optimization profile was active.
                    opt_bak_copy = paths.optimizer_dir / ".backup-original" / "game" / norm
                    if opt_bak_copy.is_file() and dest.is_file():
                        try:
                            shutil.copy2(dest, opt_bak_copy)
                        except OSError:
                            pass
                    next_state[norm] = _state_entry(
                        pf,
                        pf.policy if pf.policy in ("replace", "keep-edits", "once") else "replace",
                        (pf.hashes.get("sha1") or "").lower(),
                        parked=(dest.parent == paths.optional_off_dir),
                    )
                except Exception as exc:
                    report.failed.append(f"{norm}: {exc}")
                done += 1
                if on_progress:
                    on_progress(
                        f"Descargando modpack ({done}/{total_dl}): {Path(norm).name}",
                        0.30 + 0.35 * (done / max(1, total_dl)),
                    )

        if report.failed:
            raise RuntimeError(f"Fallaron {len(report.failed)} archivos del modpack. Ejemplo: {report.failed[0]}")

    # Clean up files that were previously managed by the pack and removed in the new version
    obsolete = sorted(set(prev_state.keys()) - current_paths)
    for rel in obsolete:
        old_info = prev_state.get(rel) or {}
        old_policy = str(old_info.get("policy", "replace"))
        old_sha1 = str(old_info.get("packSha1", "")).lower()
        if old_policy == "once":
            continue
        try:
            target = safe_join(paths.game_dir, rel)
        except ValueError:
            continue
        candidates = [target]
        if rel.startswith("mods/"):
            candidates.append(safe_join(paths.optional_off_dir, Path(rel).name))
        for cand in candidates:
            if not cand.is_file():
                continue
            if old_policy == "keep-edits" and old_sha1:
                if file_hash(cand, "sha1").lower() != old_sha1:
                    # Keep user-edited config even if dropped from pack
                    continue
            try:
                cand.unlink()
                report.removed += 1
            except OSError:
                pass

    _save_sync_state(paths, pack.version_id, next_state)
    if not tasks and on_progress:
        on_progress("Modpack verificado y al día.", 0.35)
    return report


def load_version_profiles(paths: LauncherPaths, pack: PackManifest) -> tuple[dict, dict]:
    """Load Minecraft and Fabric profile JSONs provided by pack.json."""
    mc_ver = pack.minecraft_version
    fabric_ver = pack.fabric_loader_version
    if not mc_ver or not fabric_ver:
        raise RuntimeError("pack.json no especifica versiones de minecraft y fabric-loader.")

    mc_json_path = paths.versions_dir / mc_ver / f"{mc_ver}.json"
    fabric_id = f"fabric-loader-{fabric_ver}-{mc_ver}"
    fabric_json_path = paths.versions_dir / fabric_id / f"{fabric_id}.json"

    if not mc_json_path.is_file():
        raise RuntimeError(f"Falta el perfil de Minecraft en el pack: {mc_json_path}")
    if not fabric_json_path.is_file():
        raise RuntimeError(f"Falta el perfil de Fabric en el pack: {fabric_json_path}")

    mc_profile = json.loads(mc_json_path.read_text(encoding="utf-8"))
    fabric_profile = json.loads(fabric_json_path.read_text(encoding="utf-8"))

    if mc_profile.get("id") != mc_ver:
        raise RuntimeError(f"El JSON de Minecraft declara versión {mc_profile.get('id')}, no {mc_ver}.")
    if fabric_profile.get("inheritsFrom") != mc_ver:
        raise RuntimeError(
            f"El perfil Fabric hereda de {fabric_profile.get('inheritsFrom')}, esperado {mc_ver}."
        )
    return mc_profile, fabric_profile


def _extract_linux_natives_from_jar(jar_path: Path, natives_dir: Path) -> None:
    """Extract .so libraries from Linux native jars into natives/ safely."""
    natives_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(jar_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename
            if name.startswith("META-INF/"):
                continue
            if not (name.endswith(".so") or ".so." in Path(name).name):
                continue
            out_path = safe_join(natives_dir, Path(name).name)
            with zf.open(info, "r") as src, out_path.open("wb") as dst:
                dst.write(src.read())


def sync_minecraft_and_fabric(
    paths: LauncherPaths,
    pack: PackManifest,
    repair: bool = False,
    max_workers: int = 8,
    on_progress: ProgressCallback | None = None,
) -> SyncReport:
    """Install/verify Minecraft client JAR, Linux libraries, Fabric libraries, natives, and assets."""
    mc_profile, fabric_profile = load_version_profiles(paths, pack)
    mc_ver = pack.minecraft_version
    report = SyncReport()
    dl_tasks: list[tuple[list[str], Path, dict[str, str], int, bool]] = []

    # 1. Minecraft client.jar
    client_dl = mc_profile["downloads"]["client"]
    client_jar = paths.versions_dir / mc_ver / f"{mc_ver}.jar"
    client_hashes = {"sha1": client_dl["sha1"]}
    if repair or not verify_file_hashes(client_jar, client_hashes):
        dl_tasks.append(([client_dl["url"]], client_jar, client_hashes, int(client_dl.get("size", 0)), False))
    else:
        report.verified += 1

    # 2. Minecraft Linux libraries
    linux_native_jars: list[Path] = []
    for lib in mc_profile.get("libraries", []):
        if not _is_linux_rule_allowed(lib.get("rules")):
            continue
        artifact = (lib.get("downloads") or {}).get("artifact")
        if not artifact:
            continue
        rel = artifact["path"]
        dest = safe_join(paths.libraries_dir, rel)
        hashes = {"sha1": artifact["sha1"]} if artifact.get("sha1") else {}
        is_native = "natives-linux" in lib.get("name", "") or "natives-linux" in rel
        if is_native:
            linux_native_jars.append(dest)
        if repair or not verify_file_hashes(dest, hashes):
            dl_tasks.append(([artifact["url"]], dest, hashes, int(artifact.get("size", 0)), is_native))
        else:
            report.verified += 1

    # 3. Fabric Loader libraries (require SHA-512 matching CobbleWorld launcher security)
    for flib in fabric_profile.get("libraries", []):
        coord = flib["name"]
        base_url = flib.get("url", "https://maven.fabricmc.net/")
        if not base_url.startswith("https://"):
            raise RuntimeError(f"Librería Fabric sin repositorio HTTPS: {coord}")
        sha512 = flib.get("sha512")
        if not sha512:
            raise RuntimeError(f"Librería Fabric sin SHA-512 en el perfil: {coord}")
        rel = maven_coordinate_to_relpath(coord)
        dest = safe_join(paths.libraries_dir, rel)
        url = base_url.rstrip("/") + "/" + rel
        hashes = {"sha512": sha512}
        if flib.get("sha1"):
            hashes["sha1"] = flib["sha1"]
        if repair or not verify_file_hashes(dest, hashes):
            dl_tasks.append(([url], dest, hashes, int(flib.get("size", 0)), False))
        else:
            report.verified += 1

    # Download client + libraries
    if dl_tasks:
        total_libs = len(dl_tasks)
        done = 0
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = {
                pool.submit(download_file_verified, urls, dest, hashes, size): dest
                for urls, dest, hashes, size, _ in dl_tasks
            }
            for fut in as_completed(futs):
                dest = futs[fut]
                try:
                    fut.result()
                    report.downloaded += 1
                except Exception as exc:
                    report.failed.append(f"{dest.name}: {exc}")
                done += 1
                if on_progress:
                    on_progress(
                        f"Descargando Minecraft y librerías ({done}/{total_libs})...",
                        0.65 + 0.15 * (done / max(1, total_libs)),
                    )

    if report.failed:
        raise RuntimeError(f"Error descargando Minecraft/Fabric: {report.failed[0]}")

    # Extract Linux .so natives into natives/
    for njar in linux_native_jars:
        if njar.is_file():
            _extract_linux_natives_from_jar(njar, paths.natives_dir)

    # 4. Assets (assets/indexes/<id>.json)
    asset_ref = mc_profile["assetIndex"]
    asset_index_path = paths.assets_dir / "indexes" / f"{asset_ref['id']}.json"
    if repair or not verify_file_hashes(asset_index_path, {"sha1": asset_ref["sha1"]}):
        download_file_verified(
            [asset_ref["url"]],
            asset_index_path,
            {"sha1": asset_ref["sha1"]},
            int(asset_ref.get("size", 0)),
        )

    asset_index = json.loads(asset_index_path.read_text(encoding="utf-8"))
    objects = asset_index.get("objects", {})
    asset_tasks: list[tuple[list[str], Path, dict[str, str], int]] = []
    for obj in objects.values():
        h = obj["hash"]
        sz = int(obj.get("size", 0))
        dest = paths.assets_dir / "objects" / h[:2] / h
        if not dest.is_file() or (repair and not verify_file_hashes(dest, {"sha1": h})) or dest.stat().st_size != sz:
            url = f"{MC_RESOURCES_BASE_URL}/{h[:2]}/{h}"
            asset_tasks.append(([url], dest, {"sha1": h}, sz))
        else:
            report.verified += 1

    if asset_tasks:
        total_assets = len(asset_tasks)
        done_assets = 0
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = {
                pool.submit(download_file_verified, urls, dest, hashes, sz): dest.name
                for urls, dest, hashes, sz in asset_tasks
            }
            for fut in as_completed(futs):
                name = futs[fut]
                try:
                    fut.result()
                    report.downloaded += 1
                except Exception as exc:
                    report.failed.append(f"asset {name}: {exc}")
                done_assets += 1
                if on_progress and (done_assets % 20 == 0 or done_assets == total_assets):
                    on_progress(
                        f"Descargando recursos de Minecraft ({done_assets}/{total_assets})...",
                        0.80 + 0.18 * (done_assets / max(1, total_assets)),
                    )

    if report.failed:
        raise RuntimeError(f"Error descargando assets: {report.failed[0]}")

    if on_progress:
        on_progress("Instalación de Minecraft y modpack completada.", 1.0)
    return report


def prepare_full_installation(
    paths: LauncherPaths,
    launcher_manifest: LauncherManifest,
    pack: PackManifest,
    repair: bool = False,
    on_progress: ProgressCallback | None = None,
) -> tuple[SyncReport, SyncReport]:
    """Run modpack sync + Minecraft/Fabric/Assets install or full repair."""
    pack_rep = sync_modpack(paths, pack, repair=repair, on_progress=on_progress)
    mc_rep = sync_minecraft_and_fabric(paths, pack, repair=repair, on_progress=on_progress)
    return pack_rep, mc_rep
