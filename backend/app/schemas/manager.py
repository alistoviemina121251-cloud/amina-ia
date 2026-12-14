"""Schémas du gestionnaire de modèles : emplacement, état des fichiers, téléchargements."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.models import CompatibilityReason, CompatibilityStatus, FileRole, LicenseStatus

InstallStatus = Literal["installed", "partial", "not_installed", "unavailable"]
JobState = Literal["preparing", "downloading", "verifying", "completed", "failed", "cancelled"]
FileState = Literal["pending", "checking", "downloading", "verifying", "done", "already_present"]


class StorageInfo(BaseModel):
    models_dir: str
    default_models_dir: str
    source: Literal["env", "custom", "default"] = Field(
        description="env : variable AMINA_MODELS_DIR ; custom : choisi dans l'interface ; default : dossier data/models"
    )
    free_bytes: int
    total_bytes: int
    reserve_bytes: int = Field(description="Espace toujours laissé libre pour Windows")


class StorageUpdate(BaseModel):
    models_dir: str | None = Field(default=None, max_length=240, description="null = revenir au dossier par défaut")


class FileStatus(BaseModel):
    role: FileRole
    filename: str
    folder: str
    repo: str
    size_bytes: int
    installed: bool
    partial_bytes: int = Field(default=0, description="Octets déjà reçus d'un téléchargement interrompu")


class ManagedModel(BaseModel):
    model_id: str
    kind: Literal["video", "voice", "sound"] = "video"
    language: str | None = Field(default=None, description="Langue d'un modèle de voix")
    tested: bool = Field(default=True, description="Essayé réellement avec AMINA")
    notes: dict[str, str] = Field(default_factory=dict)
    name: str
    license: str
    license_status: LicenseStatus
    license_url: str | None
    source_url: str
    compatibility: CompatibilityStatus
    recommended: bool
    status: InstallStatus
    files: list[FileStatus]
    total_bytes: int
    installed_bytes: int
    missing_bytes: int = Field(description="Octets restant à télécharger (téléchargements partiels déduits)")
    block_reason: CompatibilityReason | None = Field(
        default=None, description="Raison pour laquelle le téléchargement est impossible pour l'instant"
    )
    needs_license_acceptance: bool
    needs_incompatible_confirmation: bool


class DownloadRequest(BaseModel):
    accept_license: bool = Field(default=False, description="Requis pour une licence conditionnelle (ex. OpenRAIL-M)")
    accept_incompatible: bool = Field(default=False, description="Requis si le modèle est incompatible avec la machine")


class DownloadFileProgress(BaseModel):
    filename: str
    role: FileRole
    size_bytes: int
    done_bytes: int
    state: FileState


class DownloadJobInfo(BaseModel):
    model_id: str
    model_name: str
    state: JobState
    files: list[DownloadFileProgress]
    done_bytes: int
    total_bytes: int
    speed_bps: float | None = Field(default=None, description="Débit réseau mesuré (octets par seconde)")
    eta_s: float | None = None
    current_file: str | None = None
    error: CompatibilityReason | None = None
    started_at: datetime
    finished_at: datetime | None = None


class ModelManagerResponse(BaseModel):
    storage: StorageInfo
    items: list[ManagedModel]
    audio: list[ManagedModel] = Field(default_factory=list, description="Voix et bruitages")
    job: DownloadJobInfo | None
