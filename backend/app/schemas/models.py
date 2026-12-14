"""Schémas Pydantic du catalogue de modèles IA et de leur compatibilité."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, computed_field

from app.schemas.hardware import Profile

Task = Literal["text_to_video", "image_to_video"]
LicenseStatus = Literal["permissive", "conditional", "to_verify"]
CompatibilityStatus = Literal["compatible", "limited", "disk_space_needed", "incompatible"]
FileRole = Literal["diffusion_model", "text_encoder", "vae", "checkpoint", "motion_module", "voice_model", "tokenizer", "voice"]


class ModelFile(BaseModel):
    """Un fichier à télécharger, épinglé sur un commit précis et vérifié par son empreinte SHA-256."""

    role: FileRole
    repo: str = Field(description="Dépôt Hugging Face (ex. Comfy-Org/Wan-2.1)")
    revision: str = Field(description="Commit épinglé : le fichier obtenu est toujours exactement le même")
    path: str = Field(description="Chemin du fichier dans le dépôt")
    folder: str = Field(description="Sous-dossier de destination, au format ComfyUI (diffusion_models, vae, ...)")
    size_bytes: int
    sha256: str

    @computed_field  # type: ignore[prop-decorator]
    @property
    def filename(self) -> str:
        return self.path.rsplit("/", 1)[-1]


class DownloadableModel(BaseModel):
    """Ce que le gestionnaire de modèles doit connaître pour télécharger un modèle, vidéo ou audio."""

    id: str
    name: str
    publisher: str
    license: str
    license_status: LicenseStatus = Field(
        description="permissive : usage commercial libre ; conditional : restrictions d'usage ; to_verify : à confirmer"
    )
    source_url: str
    license_url: str | None = None
    notes: dict[str, str] = Field(default_factory=dict, description="Notes par langue (fr, en)")
    files: list[ModelFile] = Field(default_factory=list, description="Fichiers téléchargés par le gestionnaire de modèles")


class ModelSpec(DownloadableModel):
    engine: Literal["comfyui"]
    tasks: list[Task]
    style: Literal["realistic", "stylized"]
    min_vram_gb: float
    recommended_vram_gb: float
    min_ram_gb: float
    recommended_ram_gb: float
    disk_gb: float = Field(description="Poids des fichiers (modèle, encodeur de texte, VAE) dans la variante prévue")
    max_resolution: str
    typical_clip_seconds: float
    quality_rank: int = Field(description="Plus grand = meilleure qualité attendue ; sert à la recommandation")
    fps: int = Field(description="Images par seconde natives du modèle")
    frame_step: int = Field(default=1, description="Nombre d'images = frame_step × n + 1 (1 = libre)")
    min_frames: int
    max_frames: int
    pixel_multiple: int = Field(default=16, description="Largeur et hauteur doivent être des multiples de cette valeur")
    max_pixels: int = Field(description="Largeur × hauteur maximale prise en charge dans la variante prévue")
    default_steps: int
    default_guidance: float
    negative_prompt: str | None = Field(default=None, description="Prompt négatif conseillé par les auteurs du modèle")
    native_resolution: Literal["360p", "480p", "576p", "720p"] | None = Field(
        default=None, description="Résolution d'entraînement : en dessous, la qualité baisse (constaté par un essai réel)"
    )
    good_min_steps: int | None = Field(default=None, description="Sous ce nombre d'étapes, l'image se dégrade (constaté par un essai réel)")


class CompatibilityReason(BaseModel):
    code: str
    params: dict[str, float | str] = Field(default_factory=dict)


class ModelCompatibility(BaseModel):
    model: ModelSpec
    status: CompatibilityStatus
    reasons: list[CompatibilityReason]
    disk_required_gb: float
    installed: bool = Field(default=False, description="Tous les fichiers du modèle sont sur le disque")
    recommended: bool = False


class CompatibilityResponse(BaseModel):
    profile: Profile
    runtime_overhead_gb: float = Field(description="Espace réservé à PyTorch, ComfyUI et aux sorties")
    items: list[ModelCompatibility]
