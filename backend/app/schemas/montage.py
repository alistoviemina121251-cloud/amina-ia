"""Schémas du montage : clips, sons, sous-titres, plan calculé et export."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.schemas.audio import MixTrack
from app.schemas.generation import Video
from app.schemas.models import CompatibilityReason
from app.schemas.studio import AspectRatio, PreflightCheck

Transition = Literal["cut", "fade", "black", "white", "wipe", "slide", "circle"]
ClipFit = Literal["blur", "cover", "contain"]
MontageResolution = Literal["480p", "720p", "1080p"]
SubtitleStyle = Literal["outline", "box", "yellow"]
SubtitleSize = Literal["small", "medium", "large"]
SubtitlePosition = Literal["bottom", "middle", "top"]

CLIPS_MAX = 40
MONTAGE_TRACKS_MAX = 12
CUES_MAX = 400
CUE_TEXT_MAX = 200
MONTAGE_MAX_S = 600.0
TRANSITION_MIN_S, TRANSITION_MAX_S = 0.2, 2.0
OPENING_MAX_S = 3.0


class MontageClip(BaseModel):
    """Une vidéo de la bibliothèque, ou un extrait. La transition relie ce clip au suivant."""

    video_id: str = Field(max_length=64)
    start_s: float = Field(default=0, ge=0, le=MONTAGE_MAX_S, description="Début de l'extrait dans la vidéo")
    end_s: float | None = Field(default=None, gt=0, le=MONTAGE_MAX_S, description="Fin de l'extrait. Null : jusqu'au bout")
    fit: ClipFit = Field(default="blur", description="Vidéo d'un autre format : fond flou, recadrage ou bandes noires")
    focus: float = Field(default=0.5, ge=0, le=1, description="Partie gardée par le recadrage : 0 = gauche ou haut, 1 = droite ou bas")
    volume: float = Field(default=1, ge=0, le=2, description="Volume du son propre à la vidéo")
    transition: Transition = "cut"
    transition_s: float = Field(default=0.5, ge=TRANSITION_MIN_S, le=TRANSITION_MAX_S)

    @model_validator(mode="after")
    def _not_empty(self) -> MontageClip:
        if self.end_s is not None and self.end_s <= self.start_s:
            raise ValueError("la fin de l'extrait doit suivre son début")
        return self


class SubtitleCue(BaseModel):
    start_s: float = Field(ge=0, le=MONTAGE_MAX_S)
    end_s: float = Field(gt=0, le=MONTAGE_MAX_S)
    text: Annotated[str, StringConstraints(max_length=CUE_TEXT_MAX)]

    @model_validator(mode="after")
    def _not_empty(self) -> SubtitleCue:
        if self.end_s <= self.start_s:
            raise ValueError("la fin du sous-titre doit suivre son début")
        return self


class Subtitles(BaseModel):
    burned: bool = Field(default=True, description="Écrits dans l'image. Sinon, ils peuvent être exportés dans un fichier .srt")
    style: SubtitleStyle = "outline"
    size: SubtitleSize = "medium"
    position: SubtitlePosition = "bottom"
    cues: list[SubtitleCue] = Field(default_factory=list, max_length=CUES_MAX)


class MontageSpec(BaseModel):
    aspect_ratio: AspectRatio = "16:9"
    resolution: MontageResolution = "720p"
    fps: Literal[24, 30] = 24
    clips: list[MontageClip] = Field(default_factory=list, max_length=CLIPS_MAX)
    tracks: list[MixTrack] = Field(default_factory=list, max_length=MONTAGE_TRACKS_MAX)
    subtitles: Subtitles = Subtitles()
    opening_s: float = Field(default=0, ge=0, le=OPENING_MAX_S, description="Ouverture depuis le noir")
    closing_s: float = Field(default=0, ge=0, le=OPENING_MAX_S, description="Fermeture au noir")


class MontageInput(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    spec: MontageSpec
    thumbnail: str | None = Field(default=None, max_length=400_000, pattern=r"^data:image/(webp|png|jpeg);base64,[A-Za-z0-9+/=]+$")


class Montage(BaseModel):
    id: str
    name: str
    spec: MontageSpec
    thumbnail: str | None = None
    created_at: datetime
    updated_at: datetime


# --- Plan -------------------------------------------------------------------------------------------------


class PlannedClip(BaseModel):
    """Place d'un clip dans le montage, en images. `transition_frames` : images partagées avec le clip suivant."""

    first_frame: int
    frames: int
    transition_frames: int


class MontagePlan(BaseModel):
    ready: bool = Field(description="Le montage peut être exporté tel quel")
    width: int
    height: int
    fps: int
    frames: int
    duration_s: float
    clips: list[PlannedClip]
    checks: list[PreflightCheck]


class SubtitleSuggestion(BaseModel):
    cues: list[SubtitleCue]


class SubtitleFile(BaseModel):
    filename: str
    path: str


class MontageLimits(BaseModel):
    clips_max: int = CLIPS_MAX
    tracks_max: int = MONTAGE_TRACKS_MAX
    cues_max: int = CUES_MAX
    cue_text_max: int = CUE_TEXT_MAX
    montage_max_s: float = MONTAGE_MAX_S
    transition_min_s: float = TRANSITION_MIN_S
    transition_max_s: float = TRANSITION_MAX_S
    opening_max_s: float = OPENING_MAX_S


class MontageOptions(BaseModel):
    media_ready: bool = Field(description="PyAV et FFmpeg sont installés")
    sizes: dict[MontageResolution, dict[AspectRatio, tuple[int, int]]]
    limits: MontageLimits = MontageLimits()


# --- Export -----------------------------------------------------------------------------------------------


class MontageJob(BaseModel):
    id: str
    montage_id: str
    montage_name: str
    state: Literal["preparing", "encoding", "completed", "failed", "cancelled"]
    step: int = Field(default=0, description="Images écrites")
    total_steps: int
    eta_s: float | None = Field(default=None, description="Temps restant, d'après la vitesse mesurée")
    elapsed_s: float = 0
    cancelling: bool = False
    error: CompatibilityReason | None = None
    video: Video | None = None
    started_at: datetime
    finished_at: datetime | None = None
