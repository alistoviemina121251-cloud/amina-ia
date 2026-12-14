from __future__ import annotations

import pytest

from app.hardware.detector import merge_gpus, parse_cuda_version, parse_nvidia_smi_csv, vendor_from_name
from app.hardware.profiles import classify_profile
from app.schemas.hardware import GpuInfo

from .conftest import make_report


@pytest.mark.parametrize(
    ("vram", "ram", "expected"),
    [
        (None, 64, "STARTER"),  # pas de GPU CUDA
        (4.0, 11.7, "STARTER"),  # machine de développement
        (6.0, 32, "STARTER"),
        (7.8, 16, "CREATOR"),  # carte « 8 Go » qui expose 7,8 Go
        (8.0, 12, "STARTER"),  # VRAM CREATOR mais RAM insuffisante -> rétrogradé
        (12.0, 31.8, "CREATOR"),
        (16.0, 32, "STUDIO"),
        (24.0, 16, "CREATOR"),  # VRAM STUDIO, RAM CREATOR -> rétrogradé d'un niveau
        (24.0, 8, "CREATOR"),  # rétrogradé d'un seul niveau maximum
    ],
)
def test_classify_profile(vram: float | None, ram: float, expected: str) -> None:
    assert classify_profile(vram, ram) == expected


def test_parse_nvidia_smi_csv_real_output() -> None:
    gpus = parse_nvidia_smi_csv("NVIDIA GeForce RTX 2050, 4096, 610.62, 8.6\n")
    assert len(gpus) == 1
    gpu = gpus[0]
    assert gpu.name == "NVIDIA GeForce RTX 2050"
    assert gpu.vram_gb == 4.0
    assert gpu.driver_version == "610.62"
    assert gpu.compute_capability == "8.6"
    assert gpu.cuda_capable is True


def test_parse_nvidia_smi_csv_ignores_garbage() -> None:
    assert parse_nvidia_smi_csv("\nNo devices were found\n") == []


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("| NVIDIA-SMI 610.62    KMD Version: 610.62    CUDA UMD Version: 13.3 |", "13.3"),
        ("| NVIDIA-SMI 551.86    Driver Version: 551.86    CUDA Version: 12.4 |", "12.4"),
        ("aucune information", None),
    ],
)
def test_parse_cuda_version(header: str, expected: str | None) -> None:
    assert parse_cuda_version(header) == expected


def test_merge_gpus_prefers_nvidia_smi() -> None:
    from_smi = [GpuInfo(name="NVIDIA GeForce RTX 2050", vendor="nvidia", vram_gb=4.0, cuda_capable=True)]
    from_registry = [
        GpuInfo(name="NVIDIA GeForce RTX 2050", vendor="nvidia", vram_gb=4.0),
        GpuInfo(name="Intel(R) UHD Graphics", vendor="intel"),
    ]
    merged = merge_gpus(from_smi, from_registry)
    assert [gpu.name for gpu in merged] == ["NVIDIA GeForce RTX 2050", "Intel(R) UHD Graphics"]
    assert merged[0].cuda_capable is True


def test_vendor_from_name() -> None:
    assert vendor_from_name("NVIDIA GeForce RTX 2050") == "nvidia"
    assert vendor_from_name("AMD Radeon RX 7600") == "amd"
    assert vendor_from_name("Intel(R) UHD Graphics") == "intel"
    assert vendor_from_name("Matrox G200") == "other"


def test_dev_machine_warnings(dev_machine) -> None:
    # La même machine avant le nettoyage du disque : 14,6 Go libres.
    report = make_report(vram_gb=4.0, ram_gb=11.7, disk_free_gb=14.6)
    codes = {warning.code: warning.severity for warning in report.warnings}
    assert codes["LOW_VRAM"] == "warning"
    assert codes["LOW_RAM"] == "warning"
    assert codes["DISK_CRITICAL"] == "critical"
    assert codes["TORCH_NOT_INSTALLED"] == "info"
    assert dev_machine.profile == "STARTER"
