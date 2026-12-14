from __future__ import annotations

import os
import tempfile

# Base SQLite isolée pour les tests : défini AVANT tout import de l'application.
os.environ["AMINA_DATA_DIR"] = tempfile.mkdtemp(prefix="amina-tests-")
# Sécurité : aucun test ne doit jamais télécharger depuis Internet. Le port 9 (discard) refuse la connexion.
os.environ["AMINA_HF_ENDPOINT"] = "http://127.0.0.1:9"
os.environ.pop("AMINA_MODELS_DIR", None)
# Aucun test ne démarre le vrai ComfyUI : le moteur est considéré comme absent, sauf test qui le simule.
os.environ["AMINA_ENGINE_DIR"] = os.path.join(os.environ["AMINA_DATA_DIR"], "no-engine")

from datetime import datetime, timezone  # noqa: E402

import pytest  # noqa: E402

from app.hardware.profiles import build_warnings, classify_profile, pick_primary_gpu
from app.schemas.hardware import CpuInfo, CudaInfo, DiskInfo, GpuInfo, HardwareReport, MemoryInfo, OsInfo


def make_report(*, vram_gb: float | None, ram_gb: float, disk_free_gb: float, nvidia: bool = True) -> HardwareReport:
    gpus: list[GpuInfo] = [GpuInfo(name="Intel(R) UHD Graphics", vendor="intel")]
    if nvidia and vram_gb is not None:
        gpus.insert(0, GpuInfo(name="NVIDIA Test GPU", vendor="nvidia", vram_gb=vram_gb, cuda_capable=True))
    primary = pick_primary_gpu(gpus)
    return HardwareReport(
        os=OsInfo(system="Windows", name="Windows 11", version="10.0.26300", machine="AMD64"),
        cpu=CpuInfo(name="Test CPU", physical_cores=8, logical_cores=12),
        memory=MemoryInfo(total_gb=ram_gb, available_gb=ram_gb / 2),
        gpus=gpus,
        primary_gpu=primary,
        cuda=CudaInfo(),
        disk=DiskInfo(path="C:\\AMINA", total_gb=500, free_gb=disk_free_gb),
        profile=classify_profile(primary.vram_gb if primary else None, ram_gb),
        warnings=build_warnings(
            gpus=gpus,
            primary_gpu=primary,
            ram_total_gb=ram_gb,
            ram_available_gb=ram_gb / 2,
            disk_free_gb=disk_free_gb,
            torch_installed=False,
        ),
        detected_at=datetime.now(timezone.utc),
    )


@pytest.fixture
def dev_machine() -> HardwareReport:
    """La machine de développement : RTX 2050 4 Go, 11,7 Go de RAM visibles, 26 Go libres (Phase 4)."""
    return make_report(vram_gb=4.0, ram_gb=11.7, disk_free_gb=26)
