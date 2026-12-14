"""Préférences de l'utilisateur (valeurs par défaut du studio) et informations système."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.studio import NEGATIVE_PROMPT_MAX_LENGTH, AspectRatio, ResolutionPreset


class Preferences(BaseModel):
    default_model: str = Field(default="auto", max_length=64, description="'auto' = modèle recommandé pour la machine")
    default_aspect_ratio: AspectRatio = "16:9"
    default_resolution: ResolutionPreset = "480p"
    default_duration_s: float = Field(default=3.0, ge=0.5, le=30)
    default_negative_prompt: str = Field(default="", max_length=NEGATIVE_PROMPT_MAX_LENGTH)


class ToolStatus(BaseModel):
    id: str
    found: bool
    version: str | None = None
    detail: str | None = None


class SystemInfo(BaseModel):
    app_version: str
    python_version: str
    data_dir: str
    database_path: str
    models_dir: str
    comfyui_url: str
    tools: list[ToolStatus]
