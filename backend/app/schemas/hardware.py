"""Schémas Pydantic du diagnostic matériel."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Profile = Literal["STARTER", "CREATOR", "STUDIO"]
Severity = Literal["info", "warning", "critical"]
GpuVendor = Literal["nvidia", "amd", "intel", "other"]


class OsInfo(BaseModel):
    system: str = Field(description="Famille du système : Windows, Linux, Darwin")
    name: str = Field(description="Nom lisible, ex. 'Windows 11'")
    edition: str | None = None
    version: str
    machine: str


class CpuInfo(BaseModel):
    name: str
    physical_cores: int | None = None
    logical_cores: int | None = None


class MemoryInfo(BaseModel):
    total_gb: float
    available_gb: float


class GpuInfo(BaseModel):
    name: str
    vendor: GpuVendor
    vram_gb: float | None = Field(default=None, description="Mémoire dédiée ; None si partagée ou inconnue")
    driver_version: str | None = None
    compute_capability: str | None = None
    cuda_capable: bool = False


class CudaInfo(BaseModel):
    driver_cuda_version: str | None = Field(default=None, description="Version CUDA maximale prise en charge par le pilote")
    nvidia_driver_version: str | None = None
    torch_installed: bool = False
    torch_version: str | None = None


class DiskInfo(BaseModel):
    path: str = Field(description="Dossier mesuré (AMINA_DATA_DIR)")
    total_gb: float
    free_gb: float


class HardwareWarning(BaseModel):
    code: str = Field(description="Code stable, traduit par l'interface")
    severity: Severity
    params: dict[str, float | str] = Field(default_factory=dict)


class HardwareReport(BaseModel):
    os: OsInfo
    cpu: CpuInfo
    memory: MemoryInfo
    gpus: list[GpuInfo]
    primary_gpu: GpuInfo | None = Field(default=None, description="GPU CUDA le plus puissant, utilisé pour la génération")
    cuda: CudaInfo
    disk: DiskInfo
    profile: Profile
    warnings: list[HardwareWarning]
    detected_at: datetime
