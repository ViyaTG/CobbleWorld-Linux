"""Secure credential storage using Linux Secret Service (secret-tool / libsecret).

Never writes tokens or credentials in plaintext to disk.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass

KEYRING_APP = "cobbleworld-linux"
KEYRING_SCHEMA_VERSION = "cw1"


class KeyringUnavailableError(RuntimeError):
    """Raised when no secure Linux Secret Service keyring is available."""


@dataclass(frozen=True)
class KeyringStatus:
    available: bool
    backend: str
    detail: str


def detect_keyring() -> KeyringStatus:
    tool = shutil.which("secret-tool")
    if not tool:
        return KeyringStatus(
            available=False,
            backend="none",
            detail="secret-tool (libsecret) no está instalado. Instala libsecret para guardar sesiones de forma segura.",
        )
    try:
        # Non-destructive lookup check to verify Secret Service daemon responds
        proc = subprocess.run(
            [tool, "lookup", "application", KEYRING_APP, "account", "__probe__"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        # Exit code 0 (found) or 1 (not found) both mean the Secret Service D-Bus daemon is reachable
        if proc.returncode in (0, 1):
            return KeyringStatus(
                available=True,
                backend="secret-tool (Secret Service)",
                detail="Keyring del sistema operativo disponible (libsecret / Secret Service).",
            )
        err = (proc.stderr or proc.stdout).strip()
        return KeyringStatus(
            available=False,
            backend="secret-tool (error)",
            detail=f"Secret Service no respondió correctamente: {err or f'exit {proc.returncode}'}",
        )
    except Exception as exc:
        return KeyringStatus(
            available=False,
            backend="secret-tool (error)",
            detail=f"No se pudo contactar con el keyring del sistema: {exc}",
        )


def _require_secret_tool() -> str:
    tool = shutil.which("secret-tool")
    if not tool:
        raise KeyringUnavailableError(
            "No se encontró 'secret-tool' (libsecret). Por seguridad no se guardan credenciales en texto plano."
        )
    return tool


def store_secret(account_key: str, payload: dict) -> None:
    """Store a JSON secret payload inside Linux Secret Service."""
    tool = _require_secret_tool()
    encoded = f"{KEYRING_SCHEMA_VERSION}:{json.dumps(payload, separators=(',', ':'))}"
    proc = subprocess.run(
        [
            tool,
            "store",
            f"--label=CobbleWorld Launcher ({account_key})",
            "application",
            KEYRING_APP,
            "account",
            account_key,
        ],
        input=encoded,
        capture_output=True,
        text=True,
        timeout=10,
    )
    if proc.returncode != 0:
        raise KeyringUnavailableError(
            f"No se pudo guardar la sesión en el keyring del sistema: {(proc.stderr or proc.stdout).strip()}"
        )


def read_secret(account_key: str) -> dict | None:
    """Read a JSON secret payload from Linux Secret Service."""
    tool = shutil.which("secret-tool")
    if not tool:
        return None
    proc = subprocess.run(
        [tool, "lookup", "application", KEYRING_APP, "account", account_key],
        capture_output=True,
        text=True,
        timeout=10,
    )
    if proc.returncode != 0 or not proc.stdout:
        return None
    raw = proc.stdout.strip()
    prefix = f"{KEYRING_SCHEMA_VERSION}:"
    if not raw.startswith(prefix):
        return None
    try:
        data = json.loads(raw[len(prefix):])
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def delete_secret(account_key: str) -> bool:
    """Remove a single credential entry from Linux Secret Service."""
    tool = shutil.which("secret-tool")
    if not tool:
        return False
    proc = subprocess.run(
        [tool, "clear", "application", KEYRING_APP, "account", account_key],
        capture_output=True,
        text=True,
        timeout=10,
    )
    return proc.returncode == 0


def forget_all_accounts() -> int:
    """Remove all CobbleWorld Launcher entries stored in Secret Service (--forget-accounts)."""
    tool = shutil.which("secret-tool")
    if not tool:
        return 0
    proc = subprocess.run(
        [tool, "clear", "application", KEYRING_APP],
        capture_output=True,
        text=True,
        timeout=10,
    )
    return 1 if proc.returncode == 0 else 0
