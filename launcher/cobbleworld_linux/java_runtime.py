"""Automatic Adoptium Temurin 21 JRE installation for Linux and custom Java validation."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import tarfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .constants import ADOPTIUM_API_TEMPLATE, HTTP_USER_AGENT
from .crypto import file_hash
from .paths import LauncherPaths

ProgressCallback = Callable[[str, float], None]


@dataclass(frozen=True)
class JavaInfo:
    executable: Path
    major_version: int
    version_line: str
    source: str  # "custom" | "managed" | "system"


def detect_linux_arch() -> str:
    m = platform.machine().lower()
    if m in ("x86_64", "amd64"):
        return "x64"
    if m in ("aarch64", "arm64"):
        return "aarch64"
    raise RuntimeError(f"Arquitectura Linux no soportada para Java 21 automático: {m}")


def probe_java_executable(java_path: Path) -> JavaInfo | None:
    """Run `java -version` and parse the major version."""
    if not java_path.is_file() or not os.access(java_path, os.X_OK):
        return None
    try:
        proc = subprocess.run(
            [str(java_path), "-version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        output = (proc.stderr or "") + "\n" + (proc.stdout or "")
        match = re.search(r'version "(\d+)(?:\.(\d+))?', output)
        if not match:
            return None
        major = int(match.group(1))
        if major == 1 and match.group(2):
            major = int(match.group(2))
        first_line = next((ln.strip() for ln in output.splitlines() if ln.strip()), "")
        return JavaInfo(executable=java_path.resolve(), major_version=major, version_line=first_line, source="probe")
    except Exception:
        return None


def find_managed_java21(paths: LauncherPaths) -> JavaInfo | None:
    meta_file = paths.runtime_dir / ".cw-java.json"
    if meta_file.is_file():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            exe = Path(meta.get("executable", ""))
            info = probe_java_executable(exe)
            if info and info.major_version == 21:
                return JavaInfo(info.executable, info.major_version, info.version_line, "managed")
        except Exception:
            pass

    if paths.runtime_dir.is_dir():
        for candidate in paths.runtime_dir.glob("java-21*/bin/java"):
            info = probe_java_executable(candidate)
            if info and info.major_version == 21:
                return JavaInfo(info.executable, info.major_version, info.version_line, "managed")
    return None


def find_system_java21() -> JavaInfo | None:
    candidates: list[Path] = []
    which_java = shutil.which("java")
    if which_java:
        candidates.append(Path(which_java))
    for jvm_root in (Path("/usr/lib/jvm"), Path("/usr/lib64/jvm")):
        if jvm_root.is_dir():
            for entry in sorted(jvm_root.iterdir()):
                if "21" in entry.name:
                    candidates.append(entry / "bin" / "java")
    seen: set[Path] = set()
    for cand in candidates:
        try:
            resolved = cand.resolve()
        except Exception:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        info = probe_java_executable(resolved)
        if info and info.major_version == 21:
            return JavaInfo(info.executable, info.major_version, info.version_line, "system")
    return None


def fetch_adoptium_linux_jre21_metadata() -> dict:
    arch = detect_linux_arch()
    url = ADOPTIUM_API_TEMPLATE.format(arch=arch)
    req = urllib.request.Request(url, headers={"User-Agent": HTTP_USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        items = json.loads(resp.read().decode("utf-8"))
    if not items:
        raise RuntimeError(f"Adoptium API no devolvió ningún paquete JRE 21 para linux-{arch}.")
    asset = items[0]
    pkg = asset["binary"]["package"]
    return {
        "arch": arch,
        "release": asset.get("release_name", "jdk-21"),
        "url": pkg["link"],
        "sha256": pkg["checksum"],
        "size": int(pkg["size"]),
        "name": pkg["name"],
    }


def _safe_extract_tar_gz(archive_path: Path, dest_dir: Path, max_total_bytes: int = 512 * 1024 * 1024) -> None:
    dest_resolved = dest_dir.resolve()
    total_size = 0
    with tarfile.open(archive_path, "r:gz") as tf:
        for member in tf.getmembers():
            member_path = (dest_resolved / member.name).resolve()
            if member_path != dest_resolved and dest_resolved not in member_path.parents:
                raise ValueError(f"Ruta insegura en archivo Java: {member.name!r}")
            if member.issym() or member.islnk():
                link_target = (member_path.parent / member.linkname).resolve()
                if link_target != dest_resolved and dest_resolved not in link_target.parents:
                    raise ValueError(f"Enlace simbólico fuera del destino en archivo Java: {member.name!r}")
            total_size += member.size
            if total_size > max_total_bytes:
                raise ValueError("El archivo Java descomprimido excede el límite de tamaño esperado.")
        tf.extractall(dest_resolved)


def install_managed_java21(
    paths: LauncherPaths,
    on_progress: ProgressCallback | None = None,
) -> JavaInfo:
    """Download, verify SHA-256, and safely extract Adoptium Temurin 21 Linux JRE."""
    paths.runtime_dir.mkdir(parents=True, exist_ok=True)
    if on_progress:
        on_progress("Consultando Adoptium Temurin 21 (Linux)...", 0.05)

    meta = fetch_adoptium_linux_jre21_metadata()
    release_slug = re.sub(r"[^A-Za-z0-9._+-]", "_", meta["release"])
    target_dir = paths.runtime_dir / f"java-21-{release_slug}"
    tmp_archive = paths.cache_dir / meta["name"]
    paths.cache_dir.mkdir(parents=True, exist_ok=True)

    # Download with streaming progress
    if not (tmp_archive.is_file() and file_hash(tmp_archive, "sha256").lower() == meta["sha256"].lower()):
        part_file = tmp_archive.with_suffix(".part")
        req = urllib.request.Request(meta["url"], headers={"User-Agent": HTTP_USER_AGENT})
        downloaded = 0
        total = meta["size"]
        with urllib.request.urlopen(req, timeout=120) as resp, part_file.open("wb") as out:
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                downloaded += len(chunk)
                if on_progress and total > 0:
                    on_progress(
                        f"Descargando Java 21 ({downloaded // (1024 * 1024)}/{total // (1024 * 1024)} MiB)...",
                        0.1 + 0.7 * min(1.0, downloaded / total),
                    )
        part_file.replace(tmp_archive)

    if on_progress:
        on_progress("Verificando SHA-256 de Java 21...", 0.82)
    actual_sha = file_hash(tmp_archive, "sha256").lower()
    if actual_sha != meta["sha256"].lower():
        tmp_archive.unlink(missing_ok=True)
        raise RuntimeError(f"Checksum SHA-256 de Java 21 inválido: esperado {meta['sha256']}, obtenido {actual_sha}")

    if on_progress:
        on_progress("Extrayendo Java 21...", 0.88)
    staging = paths.runtime_dir / f".staging-{release_slug}"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True, exist_ok=True)
    _safe_extract_tar_gz(tmp_archive, staging)

    # Unwrap single top-level directory from Temurin tarball
    subdirs = [p for p in staging.iterdir() if p.is_dir()]
    extracted_root = subdirs[0] if len(subdirs) == 1 else staging
    if target_dir.exists():
        shutil.rmtree(target_dir)
    shutil.move(str(extracted_root), str(target_dir))
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)

    java_exe = target_dir / "bin" / "java"
    info = probe_java_executable(java_exe)
    if not info or info.major_version != 21:
        raise RuntimeError(f"El runtime extraído en {target_dir} no contiene un Java 21 válido.")

    (paths.runtime_dir / ".cw-java.json").write_text(
        json.dumps(
            {
                "release": meta["release"],
                "arch": meta["arch"],
                "sha256": meta["sha256"],
                "executable": str(info.executable),
                "version": info.version_line,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    if on_progress:
        on_progress(f"Java 21 listo ({meta['release']}).", 1.0)
    return JavaInfo(info.executable, info.major_version, info.version_line, "managed")


def ensure_java21(
    paths: LauncherPaths,
    custom_java_path: str = "",
    allow_system_java21: bool = True,
    on_progress: ProgressCallback | None = None,
) -> JavaInfo:
    """Resolve Java 21: custom path -> managed Temurin 21 -> system Java 21 -> auto-download."""
    if custom_java_path.strip():
        custom_exe = Path(custom_java_path.strip()).expanduser()
        info = probe_java_executable(custom_exe)
        if not info:
            raise RuntimeError(f"El ejecutable Java personalizado no es válido: {custom_exe}")
        if info.major_version != 21:
            raise RuntimeError(
                f"CobbleWorld requiere Java 21, pero el Java seleccionado es versión {info.major_version} ({info.version_line})."
            )
        return JavaInfo(info.executable, info.major_version, info.version_line, "custom")

    managed = find_managed_java21(paths)
    if managed:
        return managed

    if allow_system_java21:
        sys_java = find_system_java21()
        if sys_java:
            return sys_java

    return install_managed_java21(paths, on_progress=on_progress)
