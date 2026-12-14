"""Schémas des programmes installés depuis AMINA : montage et son, Blender, voix, moteur de génération."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.models import CompatibilityReason

ComponentId = Literal["media", "blender", "voice", "engine"]
ComponentStatus = Literal["installed", "included", "partial", "not_installed"]
ComponentJobState = Literal["downloading", "extracting", "installing", "verifying", "completed", "failed", "cancelled"]


class ComponentInfo(BaseModel):
    id: ComponentId
    name: str
    version: str
    license: str
    source_url: str
    hosts: list[str] = Field(description="Sites d'où viennent les fichiers")
    download_bytes: int
    installed_bytes: int = Field(description="Place occupée une fois installé")
    status: ComponentStatus = Field(
        description="included : fourni par le moteur de génération déjà installé ; partial : téléchargement interrompu, à reprendre"
    )
    partial_bytes: int = Field(default=0, description="Octets déjà reçus d'un téléchargement interrompu")
    block_reason: CompatibilityReason | None = Field(default=None, description="Pourquoi l'installation est impossible ici")


class ComponentJob(BaseModel):
    """`step` et `total_steps` : octets de l'étape en cours. `total_steps` vaut 0 quand l'étape ne peut pas être mesurée."""

    id: str
    component_id: ComponentId
    component_name: str
    state: ComponentJobState
    cancelling: bool = False
    step: int = 0
    total_steps: int = 0
    speed_bps: float | None = None
    elapsed_s: float = 0
    started_at: datetime
    finished_at: datetime | None = None
    error: CompatibilityReason | None = None


class ComponentsResponse(BaseModel):
    items: list[ComponentInfo]
    job: ComponentJob | None
    folder: str
    free_bytes: int
