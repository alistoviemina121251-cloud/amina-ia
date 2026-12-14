"""Classement du matériel en profils AMINA et avertissements associés.

Ces fonctions sont pures (aucun accès système) pour être testées facilement.
"""

from __future__ import annotations

from app.schemas.hardware import GpuInfo, HardwareWarning, Profile

# Tolérance : une carte « 8 Go » expose parfois 7,8 Go, 12 Go de RAM apparaissent comme 11,7 Go.
TOLERANCE = 0.95

CREATOR_MIN_VRAM_GB = 8.0
STUDIO_MIN_VRAM_GB = 16.0
CREATOR_MIN_RAM_GB = 16.0
STUDIO_MIN_RAM_GB = 32.0

DISK_CRITICAL_GB = 20.0
DISK_RECOMMENDED_GB = 40.0
LOW_AVAILABLE_RAM_GB = 4.0

_LEVELS: tuple[Profile, ...] = ("STARTER", "CREATOR", "STUDIO")
_RAM_REQUIRED_BY_LEVEL = {1: CREATOR_MIN_RAM_GB, 2: STUDIO_MIN_RAM_GB}


def meets(value: float | None, threshold: float) -> bool:
    """Vrai si `value` atteint `threshold` à la tolérance près."""
    return value is not None and value >= threshold * TOLERANCE


def classify_profile(vram_gb: float | None, ram_gb: float) -> Profile:
    """STARTER / CREATOR / STUDIO selon la VRAM CUDA, rétrogradé d'un niveau si la RAM est insuffisante."""
    if meets(vram_gb, STUDIO_MIN_VRAM_GB):
        level = 2
    elif meets(vram_gb, CREATOR_MIN_VRAM_GB):
        level = 1
    else:
        level = 0

    if level > 0 and not meets(ram_gb, _RAM_REQUIRED_BY_LEVEL[level]):
        level -= 1
    return _LEVELS[level]


def pick_primary_gpu(gpus: list[GpuInfo]) -> GpuInfo | None:
    """Le GPU CUDA avec le plus de VRAM, ou None s'il n'y en a pas."""
    cuda_gpus = [gpu for gpu in gpus if gpu.cuda_capable]
    if not cuda_gpus:
        return None
    return max(cuda_gpus, key=lambda gpu: gpu.vram_gb or 0.0)


def build_warnings(
    *,
    gpus: list[GpuInfo],
    primary_gpu: GpuInfo | None,
    ram_total_gb: float,
    ram_available_gb: float,
    disk_free_gb: float,
    torch_installed: bool,
) -> list[HardwareWarning]:
    warnings: list[HardwareWarning] = []

    if primary_gpu is None:
        nvidia_without_driver = any(gpu.vendor == "nvidia" for gpu in gpus)
        warnings.append(
            HardwareWarning(
                code="NVIDIA_DRIVER_MISSING" if nvidia_without_driver else "NO_CUDA_GPU",
                severity="critical",
            )
        )
    elif not meets(primary_gpu.vram_gb, CREATOR_MIN_VRAM_GB):
        warnings.append(
            HardwareWarning(
                code="LOW_VRAM",
                severity="warning",
                params={"vram_gb": primary_gpu.vram_gb or 0.0, "recommended_gb": CREATOR_MIN_VRAM_GB},
            )
        )

    if not meets(ram_total_gb, CREATOR_MIN_RAM_GB):
        warnings.append(
            HardwareWarning(
                code="LOW_RAM",
                severity="warning",
                params={"ram_gb": ram_total_gb, "recommended_gb": CREATOR_MIN_RAM_GB},
            )
        )

    if ram_available_gb < LOW_AVAILABLE_RAM_GB:
        warnings.append(
            HardwareWarning(
                code="LOW_AVAILABLE_RAM",
                severity="warning",
                params={"available_gb": ram_available_gb, "recommended_gb": LOW_AVAILABLE_RAM_GB},
            )
        )

    if disk_free_gb < DISK_CRITICAL_GB:
        warnings.append(
            HardwareWarning(
                code="DISK_CRITICAL",
                severity="critical",
                params={"free_gb": disk_free_gb, "recommended_gb": DISK_RECOMMENDED_GB},
            )
        )
    elif disk_free_gb < DISK_RECOMMENDED_GB:
        warnings.append(
            HardwareWarning(
                code="DISK_LOW",
                severity="warning",
                params={"free_gb": disk_free_gb, "recommended_gb": DISK_RECOMMENDED_GB},
            )
        )

    if not torch_installed:
        warnings.append(HardwareWarning(code="TORCH_NOT_INSTALLED", severity="info"))

    return warnings
