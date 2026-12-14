"""Évaluation de la compatibilité des modèles du catalogue avec le matériel détecté."""

from __future__ import annotations

from collections.abc import Collection, Iterable

from app.hardware.profiles import meets
from app.schemas.audio import AudioModelSpec
from app.schemas.hardware import HardwareReport
from app.schemas.models import (
    CompatibilityReason,
    CompatibilityResponse,
    CompatibilityStatus,
    ModelCompatibility,
    ModelSpec,
)

# Marge pour les vidéos produites et les fichiers temporaires.
OUTPUT_MARGIN_GB = 2.0
# PyTorch CUDA + ComfyUI et leurs dépendances (~4 Go), puis la marge ci-dessus.
RUNTIME_OVERHEAD_GB = 4.0 + OUTPUT_MARGIN_GB


def runtime_overhead_gb(engine_installed: bool) -> float:
    return OUTPUT_MARGIN_GB if engine_installed else RUNTIME_OVERHEAD_GB


def evaluate_model(
    model: ModelSpec, hardware: HardwareReport, *, installed: bool = False, engine_installed: bool = False
) -> ModelCompatibility:
    """`installed` : fichiers du modèle déjà sur le disque ; `engine_installed` : PyTorch et ComfyUI aussi."""
    blocking: list[CompatibilityReason] = []
    advisory: list[CompatibilityReason] = []

    gpu = hardware.primary_gpu
    vram = gpu.vram_gb if gpu else None
    ram = hardware.memory.total_gb
    disk_required = round((0.0 if installed else model.disk_gb) + runtime_overhead_gb(engine_installed), 1)

    if gpu is None:
        blocking.append(CompatibilityReason(code="NO_CUDA_GPU"))
    elif not meets(vram, model.min_vram_gb):
        blocking.append(
            CompatibilityReason(code="VRAM_TOO_LOW", params={"required_gb": model.min_vram_gb, "available_gb": vram or 0.0})
        )
    elif not meets(vram, model.recommended_vram_gb):
        advisory.append(
            CompatibilityReason(
                code="BELOW_RECOMMENDED_VRAM", params={"recommended_gb": model.recommended_vram_gb, "available_gb": vram or 0.0}
            )
        )

    if not meets(ram, model.min_ram_gb):
        blocking.append(CompatibilityReason(code="RAM_TOO_LOW", params={"required_gb": model.min_ram_gb, "available_gb": ram}))
    elif not meets(ram, model.recommended_ram_gb):
        advisory.append(
            CompatibilityReason(code="BELOW_RECOMMENDED_RAM", params={"recommended_gb": model.recommended_ram_gb, "available_gb": ram})
        )

    disk_short = hardware.disk.free_gb < disk_required
    if disk_short:
        blocking.append(
            CompatibilityReason(code="DISK_TOO_LOW", params={"required_gb": disk_required, "free_gb": hardware.disk.free_gb})
        )

    status: CompatibilityStatus
    if blocking:
        hardware_blocked = any(reason.code != "DISK_TOO_LOW" for reason in blocking)
        status = "incompatible" if hardware_blocked else "disk_space_needed"
    elif advisory:
        status = "limited"
    else:
        status = "compatible"

    if model.license_status == "to_verify":
        advisory.append(CompatibilityReason(code="LICENSE_TO_VERIFY"))

    return ModelCompatibility(
        model=model, status=status, reasons=[*blocking, *advisory], disk_required_gb=disk_required, installed=installed
    )


def audio_compatibility(model: AudioModelSpec, hardware: HardwareReport) -> CompatibilityStatus:
    """La voix tourne sur le processeur. Les bruitages passent par ComfyUI, qui demande ici une carte NVIDIA."""
    if model.min_vram_gb is None:
        return "compatible"
    gpu = hardware.primary_gpu
    return "compatible" if gpu is not None and meets(gpu.vram_gb, model.min_vram_gb) else "incompatible"


def evaluate_catalog(
    models: Iterable[ModelSpec],
    hardware: HardwareReport,
    *,
    installed_ids: Collection[str] = (),
    engine_installed: bool = False,
) -> CompatibilityResponse:
    items = [
        evaluate_model(model, hardware, installed=model.id in installed_ids, engine_installed=engine_installed)
        for model in models
    ]

    # Recommandation : le modèle de meilleure qualité que le MATÉRIEL peut faire tourner, licence vérifiée.
    # Un manque d'espace disque ne change pas la recommandation (il se corrige) : il reste signalé par le statut.
    runnable = [
        item
        for item in items
        if item.status in ("compatible", "limited", "disk_space_needed") and item.model.license_status != "to_verify"
    ]
    if runnable:
        best = max(runnable, key=lambda item: item.model.quality_rank)
        best.recommended = True

    return CompatibilityResponse(profile=hardware.profile, runtime_overhead_gb=runtime_overhead_gb(engine_installed), items=items)
