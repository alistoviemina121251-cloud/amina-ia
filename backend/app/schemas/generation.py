"""Schémas de la génération : tâche en cours, moteur et vidéos produites."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, computed_field

from app.schemas.models import CompatibilityReason
from app.schemas.studio import GenerationRequest, Universe

GenerationState = Literal[
    "starting_engine",  # ComfyUI démarre
    "loading",  # lecture du modèle et du texte
    "sampling",  # calcul des images, étape par étape
    "decoding",  # images et fichier vidéo
    "completed",
    "failed",
    "cancelled",
]


class GenerationStart(BaseModel):
    request: GenerationRequest
    project_id: str | None = Field(default=None, max_length=64)


class VideoTrack(BaseModel):
    """Un son posé sur une vidéo, avec ses réglages exacts."""

    audio_id: str
    title: str
    kind: Literal["voice", "sound"]
    start_s: float
    volume: float
    loop: bool
    fade_in_s: float
    fade_out_s: float


class VideoSound(BaseModel):
    """Sonorisation : la vidéo d'origine (gardée intacte) et les sons ajoutés."""

    source_video_id: str
    fit: Literal["video", "freeze", "loop"]
    tracks: list[VideoTrack]


class VideoMontage(BaseModel):
    """Assemblage fait dans le Video Editor. Le montage lui-même reste modifiable tant qu'il n'est pas supprimé."""

    montage_id: str
    clips: int
    has_audio: bool
    burned_subtitles: bool


class Video(BaseModel):
    """Une vidéo réellement produite, avec les paramètres exacts qui permettent de la refaire.

    `source` : « ai » (modèle IA, avec sa requête), « blender » (scène 3D, avec son nom et sa qualité) ou « montage ».
    """

    id: str
    source: Literal["ai", "blender", "montage"] = "ai"
    project_id: str | None = None
    scene_id: str | None = None
    title: str = Field(default="", description="Nom de la scène 3D ou du montage")
    quality: str | None = Field(default=None, description="Qualité du rendu 3D")
    model_id: str
    model_name: str
    request: GenerationRequest | None = None
    final_prompt: str = ""
    width: int
    height: int
    frames: int
    fps: int
    steps: int
    guidance: float | None = None
    seed: int | None = None
    size_bytes: int
    generation_s: float = Field(description="Durée réelle du calcul, démarrage du moteur compris")
    created_at: datetime
    sound: VideoSound | None = Field(default=None, description="Renseigné quand la vidéo a été sonorisée dans AMINA")
    montage: VideoMontage | None = Field(default=None, description="Renseigné quand la vidéo vient du Video Editor")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def has_audio(self) -> bool:
        """Le fichier contient une piste sonore."""
        return self.sound is not None or (self.montage is not None and self.montage.has_audio)


class GenerationJob(BaseModel):
    id: str
    project_id: str | None = None
    model_id: str
    model_name: str
    universe: Universe
    prompt: str
    state: GenerationState
    step: int = 0
    total_steps: int
    eta_s: float | None = Field(default=None, description="Temps restant du calcul, d'après la durée mesurée des étapes")
    elapsed_s: float = Field(default=0.0, description="Temps écoulé depuis le lancement")
    cancelling: bool = False
    width: int
    height: int
    frames: int
    fps: int
    seed: int
    error: CompatibilityReason | None = None
    video: Video | None = None
    started_at: datetime
    finished_at: datetime | None = None


class EngineStatus(BaseModel):
    installed: bool
    running: bool
    comfyui_version: str | None = None
    torch_version: str | None = None
    supported_models: list[str]
