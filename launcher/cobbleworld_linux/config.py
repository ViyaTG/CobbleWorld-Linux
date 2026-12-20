"""Launcher settings, JVM argument validation, and anti-rollback sequence store."""

from __future__ import annotations

import json
import shlex
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .constants import (
    ALLOWED_XX_BOOL_FLAGS,
    ALLOWED_XX_VALUE_FLAGS,
    DEFAULT_MS_CLIENT_ID,
    DEFAULT_RAM_MB,
    MAX_EXTRA_JVM_ARGS,
    MAX_RAM_MB,
    MIN_RAM_MB,
)
from .lowmem import should_auto_enable_low_memory


@dataclass
class LauncherSettings:
    ram_mb: int = DEFAULT_RAM_MB
    extra_jvm_args: str = ""
    custom_java_path: str = ""
    close_on_play: bool = False
    auto_join_server: bool = True
    language: str = "es"
    account_mode: str = "microsoft"  # "microsoft" | "offline"
    offline_username: str = ""
    ms_client_id: str = DEFAULT_MS_CLIENT_ID
    wayland_mode: str = "auto"  # "auto" | "xwayland" | "wayland"
    gpu_mode: str = "dedicated"  # "dedicated" | "auto" | "integrated"
    low_memory: bool | None = None  # None = auto (<=8 GB RAM)
    extra_metadata: dict[str, str] = field(default_factory=dict)

    def effective_low_memory(self) -> bool:
        if self.low_memory is None:
            return should_auto_enable_low_memory()
        return bool(self.low_memory)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["closeOnPlay"] = self.close_on_play
        data["lowMemory"] = self.effective_low_memory()
        return data

    @classmethod
    def from_dict(cls, raw: dict) -> "LauncherSettings":
        close_on_play = raw.get("close_on_play", raw.get("closeOnPlay", False))
        ram = int(raw.get("ram_mb", DEFAULT_RAM_MB))
        ram = max(MIN_RAM_MB, min(MAX_RAM_MB, ram))
        low_mem_raw = raw.get("low_memory", raw.get("lowMemory", None))
        low_mem = None if low_mem_raw is None else bool(low_mem_raw)
        return cls(
            ram_mb=ram,
            extra_jvm_args=str(raw.get("extra_jvm_args", "")),
            custom_java_path=str(raw.get("custom_java_path", "")),
            close_on_play=bool(close_on_play),
            auto_join_server=bool(raw.get("auto_join_server", True)),
            language=str(raw.get("language", "es")),
            account_mode=str(raw.get("account_mode", "microsoft")),
            offline_username=str(raw.get("offline_username", "")),
            ms_client_id=str(raw.get("ms_client_id", DEFAULT_MS_CLIENT_ID)) or DEFAULT_MS_CLIENT_ID,
            wayland_mode=str(raw.get("wayland_mode", "auto")),
            gpu_mode=str(raw.get("gpu_mode", "dedicated")),
            low_memory=low_mem,
            extra_metadata=dict(raw.get("extra_metadata", {})),
        )


def load_settings(path: Path) -> LauncherSettings:
    if not path.is_file():
        return LauncherSettings()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return LauncherSettings.from_dict(raw)
    except Exception:
        pass
    return LauncherSettings()


def save_settings(path: Path, settings: LauncherSettings) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(settings.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def validate_extra_jvm_args(raw_args: str) -> list[str]:
    """Validate user JVM arguments mirroring CobbleWorld's security rules."""
    text = raw_args.strip()
    if not text:
        return []
    try:
        tokens = shlex.split(text)
    except ValueError as exc:
        raise ValueError(f"Argumentos de Java mal formados: {exc}") from exc

    if len(tokens) > MAX_EXTRA_JVM_ARGS:
        raise ValueError(f"Demasiadas opciones de Java (máximo {MAX_EXTRA_JVM_ARGS}).")

    validated: list[str] = []
    for tok in tokens:
        if tok.startswith(("-Xmx", "-Xms", "-Xmn", "-Xss")):
            raise ValueError(
                "La memoria (-Xmx, -Xms, -Xmn, -Xss) se configura con el control de memoria RAM, no en argumentos extra."
            )
        if tok.startswith(("-javaagent:", "-agentlib:", "-agentpath:", "-Xbootclasspath", "-cp", "-classpath")):
            raise ValueError(f"Argumento de Java rechazado por seguridad: {tok}")

        if tok.startswith("-XX:+") or tok.startswith("-XX:-"):
            flag = tok[5:]
            if flag not in ALLOWED_XX_BOOL_FLAGS:
                raise ValueError(f"Opción -XX no permitida: {tok}")
            validated.append(tok)
        elif tok.startswith("-XX:") and "=" in tok:
            flag, val = tok[4:].split("=", 1)
            if flag not in ALLOWED_XX_VALUE_FLAGS:
                raise ValueError(f"Opción -XX con valor no permitida: {tok}")
            if not val or not all(c.isalnum() for c in val):
                raise ValueError(f"Valor inválido para {tok}")
            validated.append(tok)
        else:
            raise ValueError(
                f"Argumento de Java no reconocido o no permitido: {tok}. "
                "Usa opciones GC válidas como -XX:+UseZGC o -XX:+UseG1GC."
            )
    return validated


def read_accepted_sequence(path: Path) -> int:
    if not path.is_file():
        return 0
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except Exception:
        return 0


def write_accepted_sequence(path: Path, seq: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(f"{int(seq)}\n", encoding="utf-8")
    tmp.replace(path)
