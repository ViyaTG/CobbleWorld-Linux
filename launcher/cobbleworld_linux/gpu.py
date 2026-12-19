"""Linux GPU detection and dedicated GPU (NVIDIA PRIME / DRI_PRIME) offload helpers."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

VENDOR_NVIDIA = "0x10de"
VENDOR_AMD = "0x1002"
VENDOR_INTEL = "0x8086"

PRIME_ENV_KEYS = (
    "__NV_PRIME_RENDER_OFFLOAD",
    "__GLX_VENDOR_LIBRARY_NAME",
    "__VK_LAYER_NV_optimus",
    "DRI_PRIME",
)


@dataclass(frozen=True)
class GpuEnvironmentInfo:
    vendors: tuple[str, ...]
    has_nvidia: bool
    is_hybrid: bool
    descriptions: tuple[str, ...]

    @property
    def summary(self) -> str:
        if self.descriptions:
            return " | ".join(self.descriptions)
        if not self.vendors:
            return "No detectada en /sys/class/drm"
        names = []
        for v in self.vendors:
            if v == VENDOR_NVIDIA:
                names.append("NVIDIA")
            elif v == VENDOR_AMD:
                names.append("AMD")
            elif v == VENDOR_INTEL:
                names.append("Intel")
            else:
                names.append(v)
        return ", ".join(names)


def detect_gpus(drm_root: Path = Path("/sys/class/drm")) -> GpuEnvironmentInfo:
    """Inspect sysfs DRM cards (and lspci when available) to detect dedicated/hybrid GPUs."""
    vendors: list[str] = []
    if drm_root.is_dir():
        for vendor_file in sorted(drm_root.glob("card[0-9]*/device/vendor")):
            # Ignore connector symlinks like card0-HDMI-A-1
            if "-" in vendor_file.parents[1].name:
                continue
            try:
                val = vendor_file.read_text(encoding="utf-8").strip().lower()
                if val:
                    vendors.append(val)
            except Exception:
                pass

    has_nvidia = VENDOR_NVIDIA in vendors or shutil.which("nvidia-smi") is not None
    is_hybrid = len(vendors) >= 2

    descriptions: list[str] = []
    lspci = shutil.which("lspci")
    if lspci:
        try:
            proc = subprocess.run([lspci], capture_output=True, text=True, timeout=5)
            for line in proc.stdout.splitlines():
                low = line.lower()
                if any(k in low for k in ("vga compatible controller", "3d controller", "display controller")):
                    desc = line.split(":", 2)[-1].strip()
                    if desc:
                        descriptions.append(desc)
        except Exception:
            pass

    return GpuEnvironmentInfo(
        vendors=tuple(vendors),
        has_nvidia=has_nvidia,
        is_hybrid=is_hybrid,
        descriptions=tuple(descriptions),
    )


def apply_gpu_env(
    env: dict[str, str],
    gpu_mode: str = "dedicated",
    gpu_info: GpuEnvironmentInfo | None = None,
) -> tuple[dict[str, str], str]:
    """Apply or clear Linux PRIME offload variables according to gpu_mode.

    Modes:
      - "dedicated": Prefer discrete GPU (NVIDIA PRIME Render Offload or DRI_PRIME=1).
      - "auto": Use dedicated GPU automatically when a hybrid GPU system is detected.
      - "integrated": Clear offload variables to run on the default/integrated GPU.
    """
    updated = dict(env)
    mode = (gpu_mode or "dedicated").strip().lower()
    info = gpu_info or detect_gpus()

    if mode == "integrated":
        for k in PRIME_ENV_KEYS:
            updated.pop(k, None)
        return updated, "integrated (gráficos integrados / por defecto)"

    if mode == "dedicated" or (mode == "auto" and info.is_hybrid):
        if info.has_nvidia:
            updated["__NV_PRIME_RENDER_OFFLOAD"] = "1"
            updated["__GLX_VENDOR_LIBRARY_NAME"] = "nvidia"
            updated["__VK_LAYER_NV_optimus"] = "NVIDIA_only"
            updated.pop("DRI_PRIME", None)
            return updated, "NVIDIA PRIME Render Offload (gráfica dedicada)"
        if info.is_hybrid:
            updated["DRI_PRIME"] = "1"
            return updated, "DRI_PRIME=1 (gráfica dedicada)"
        return updated, "GPU única del sistema"

    return updated, "auto (GPU por defecto del sistema)"
