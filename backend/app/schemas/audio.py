"""Schémas de l'audio : voix, bruitages, sonorisation de vidéos et bibliothèque de sons."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.generation import Video
from app.schemas.models import CompatibilityReason, DownloadableModel

Language = Literal["fr", "en", "es", "it", "de", "pt", "nl"]
AudioKind = Literal["voice", "sound"]
Fit = Literal["video", "freeze", "loop"]

TEXT_MAX_LENGTH = 5000
LINES_MAX = 40
TRACKS_MAX = 8
SOUND_PROMPT_MAX_LENGTH = 500
SOUND_MIN_S, SOUND_MAX_S = 1.0, 30.0
MIX_MAX_S = 600.0

Title = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]


# --- Catalogue ------------------------------------------------------------------------------------------


class AudioModelSpec(DownloadableModel):
    kind: AudioKind
    language: Language | None = None
    tested: bool = Field(default=True, description="Essayé réellement avec AMINA")
    min_vram_gb: float | None = None


class Voice(BaseModel):
    id: str
    name: str
    gender: Literal["female", "male"]
    native: Language = Field(description="Langue maternelle de la personne enregistrée")
    credit: str = Field(description="Origine et licence de l'enregistrement")


class VoiceLanguage(BaseModel):
    id: Language
    model_id: str
    installed: bool
    tested: bool
    converts_numbers: bool = Field(description="AMINA écrit elle-même les nombres en toutes lettres dans cette langue")
    download_bytes: int
    voices: list[Voice]


class SoundPreset(BaseModel):
    id: str
    group: Literal["nature", "place", "action"]
    prompt: str
    duration_s: float


class AudioLimits(BaseModel):
    text_max_length: int = TEXT_MAX_LENGTH
    lines_max: int = LINES_MAX
    tracks_max: int = TRACKS_MAX
    sound_prompt_max_length: int = SOUND_PROMPT_MAX_LENGTH
    sound_min_s: float = SOUND_MIN_S
    sound_max_s: float = SOUND_MAX_S
    mix_max_s: float = MIX_MAX_S


class AudioOptions(BaseModel):
    voice_program: str | None = Field(description="Version de Pocket TTS, ou null s'il n'est pas installé")
    media_ready: bool = Field(description="PyAV et FFmpeg sont installés : vitesse de la voix et sonorisation des vidéos")
    engine_ready: bool = Field(description="Le moteur de génération (PyTorch et ComfyUI) est installé : bruitages")
    languages: list[VoiceLanguage]
    sound_model_id: str
    sound_installed: bool
    sound_download_bytes: int
    sound_presets: list[SoundPreset]
    available_ram_gb: float | None = Field(
        description="Mémoire vive libre maintenant. Null si ComfyUI est chargé : il la rendra ou la réutilisera"
    )
    limits: AudioLimits = AudioLimits()


# --- Demandes -------------------------------------------------------------------------------------------


class VoiceLine(BaseModel):
    """Une réplique : une voix et son texte. Une ligne vide dans le texte crée un silence."""

    voice: str = Field(max_length=40)
    text: str = Field(min_length=1, max_length=TEXT_MAX_LENGTH)


class VoiceRequest(BaseModel):
    title: Title = ""
    language: Language
    lines: list[VoiceLine] = Field(min_length=1, max_length=LINES_MAX)
    pause_s: float = Field(default=0.5, ge=0, le=5, description="Silence entre deux paragraphes ou deux répliques")
    speed: float = Field(default=1.0, ge=0.75, le=1.35)
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)


class SpokenTextRequest(BaseModel):
    language: Language
    text: str = Field(max_length=TEXT_MAX_LENGTH)


class SpokenText(BaseModel):
    text: str = Field(description="Le texte exact envoyé à la voix, nombres compris")


class SoundRequest(BaseModel):
    title: Title = ""
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=SOUND_PROMPT_MAX_LENGTH)]
    duration_s: float = Field(default=8, ge=SOUND_MIN_S, le=SOUND_MAX_S)
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)


class MixTrack(BaseModel):
    audio_id: str = Field(max_length=64)
    start_s: float = Field(default=0, ge=0, le=MIX_MAX_S)
    volume: float = Field(default=1, ge=0, le=2)
    loop: bool = Field(default=False, description="Répéter le son jusqu'à la fin de la vidéo (ambiances)")
    fade_in_s: float = Field(default=0, ge=0, le=10)
    fade_out_s: float = Field(default=0, ge=0, le=10)


class MixRequest(BaseModel):
    video_id: str = Field(max_length=64)
    tracks: list[MixTrack] = Field(min_length=1, max_length=TRACKS_MAX)
    fit: Fit = Field(
        default="video",
        description="Si le son dépasse : video = le couper, freeze = tenir la dernière image, loop = répéter la vidéo",
    )


# --- Résultats ------------------------------------------------------------------------------------------


class SpokenSegment(BaseModel):
    """Passage réellement prononcé, avec sa position mesurée. Servira aux sous-titres."""

    voice: str
    text: str
    start_s: float
    end_s: float


class AudioClip(BaseModel):
    """Un son réellement produit, avec les réglages qui permettent de le refaire."""

    id: str
    kind: AudioKind
    title: str
    duration_s: float
    sample_rate: int
    channels: int
    size_bytes: int
    peaks: list[float] = Field(description="Forme d'onde mesurée, entre 0 et 1")
    model_id: str
    model_name: str
    seed: int
    compute_s: float = Field(description="Durée réelle du calcul")
    created_at: datetime
    voice_request: VoiceRequest | None = None
    sound_request: SoundRequest | None = None
    segments: list[SpokenSegment] = Field(default_factory=list)


AudioJobState = Literal[
    "preparing",
    "speaking",  # lecture du texte par la voix
    "starting_engine",  # ComfyUI démarre
    "loading",  # lecture du modèle de bruitages
    "sampling",  # calcul du bruitage, étape par étape
    "finishing",  # assemblage et écriture du fichier
    "encoding",  # vidéo avec le son
    "completed",
    "failed",
    "cancelled",
]


class AudioJob(BaseModel):
    id: str
    kind: Literal["voice", "sound", "mix"]
    title: str
    state: AudioJobState
    step: int = Field(default=0, description="Passages lus, étapes de calcul ou images écrites")
    total_steps: int = 0
    audio_s: float = Field(default=0, description="Durée de voix déjà produite")
    elapsed_s: float = 0
    cancelling: bool = False
    error: CompatibilityReason | None = None
    clip: AudioClip | None = None
    video: Video | None = None
    started_at: datetime
    finished_at: datetime | None = None
