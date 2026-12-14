"""Schémas du studio : options proposées, requête de génération et pré-vol."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.models import CompatibilityStatus

Universe = Literal["realistic", "animation3d", "free"]
AspectRatio = Literal["16:9", "9:16", "1:1"]
ResolutionPreset = Literal["360p", "480p", "576p", "720p"]
CheckSeverity = Literal["info", "warning", "critical"]

PROMPT_MAX_LENGTH = 2000
NEGATIVE_PROMPT_MAX_LENGTH = 1000


class StyleOption(BaseModel):
    id: str
    universe: Literal["realistic", "animation3d"]


class Dimensions(BaseModel):
    preset: ResolutionPreset
    width: int
    height: int


class ModelStudioOptions(BaseModel):
    id: str
    fps: int
    min_duration_s: float
    max_duration_s: float
    default_steps: int
    default_guidance: float
    default_negative_prompt: str
    resolutions: dict[AspectRatio, list[Dimensions]]


class StudioOptions(BaseModel):
    aspect_ratios: list[AspectRatio]
    resolutions: list[ResolutionPreset]
    styles: list[StyleOption]
    camera_moves: list[str]
    prompt_max_length: int
    negative_prompt_max_length: int
    models: list[ModelStudioOptions]


class GenerationRequest(BaseModel):
    """Paramètres d'une génération. Enregistrés dans les projets et validés par le pré-vol."""

    universe: Universe = "free"
    model_id: str = Field(min_length=1, max_length=64)
    prompt: str = Field(default="", max_length=PROMPT_MAX_LENGTH)
    negative_prompt: str = Field(default="", max_length=NEGATIVE_PROMPT_MAX_LENGTH)
    style: str | None = Field(default=None, max_length=32)
    camera: str = Field(default="static", max_length=32)
    duration_s: float = Field(default=3.0, ge=0.5, le=30)
    aspect_ratio: AspectRatio = "16:9"
    resolution: ResolutionPreset = "480p"
    steps: int | None = Field(default=None, ge=1, le=100, description="None = valeur conseillée du modèle")
    guidance: float | None = Field(default=None, ge=0, le=20, description="None = valeur conseillée du modèle")
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1, description="None = graine aléatoire")


class PreflightCheck(BaseModel):
    code: str
    severity: CheckSeverity
    params: dict[str, float | str] = Field(default_factory=dict)


class PreflightResponse(BaseModel):
    valid: bool = Field(description="Aucune vérification critique : la requête est cohérente avec le modèle et la machine")
    engine_ready: bool = Field(description="Le moteur de génération (ComfyUI + PyTorch) est installé")
    can_generate: bool
    model_status: CompatibilityStatus | None = None
    width: int | None = None
    height: int | None = None
    frames: int | None = None
    fps: int | None = None
    effective_duration_s: float | None = None
    steps: int | None = None
    guidance: float | None = None
    final_prompt: str
    final_negative_prompt: str
    checks: list[PreflightCheck]
