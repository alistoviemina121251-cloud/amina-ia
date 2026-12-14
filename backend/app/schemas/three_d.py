"""Schémas du moteur 3D : personnages, scènes, plan de tournage, rendus et exports Blender.

Repère des scènes, en mètres : x vers la droite, y vers le fond (la caméra est devant, du côté -y), z vers le haut.
Une rotation de 0° regarde la caméra.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.schemas.generation import Video
from app.schemas.models import CompatibilityReason
from app.schemas.studio import AspectRatio, PreflightCheck

Species = Literal["human", "robot", "creature"]
Build = Literal["slim", "average", "strong", "round"]
HairStyle = Literal["bald", "short", "long", "bun", "curly", "spiky"]
Outfit = Literal["tshirt", "hoodie", "dress", "coat", "overalls"]
Accessory = Literal["none", "glasses", "cap", "backpack", "cape", "scarf"]
Ears = Literal["cat", "bear", "rabbit", "horns"]
Animation = Literal["idle", "walk", "run", "wave", "jump", "dance"]
EnvironmentPreset = Literal["forest", "city", "desert", "snow", "planet", "studio"]
TimeOfDay = Literal["day", "sunset", "night"]
PropKind = Literal[
    "tree", "pine", "palm", "cactus", "rock", "crystal", "mushroom",
    "lamp", "bench", "house", "car", "campfire", "snowman", "crate",
]  # fmt: skip
CameraMove = Literal[
    "static", "zoom_in", "zoom_out", "tracking", "pan_left", "pan_right", "orbit", "close_up", "wide", "aerial"
]
Resolution3D = Literal["480p", "720p", "1080p"]
Quality = Literal["draft", "standard", "high"]
HexColor = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]

# Petite image prise dans la vue 3D au moment de l'enregistrement.
Thumbnail = Annotated[str | None, Field(max_length=150_000, pattern=r"^data:image/(webp|png|jpeg);base64,[A-Za-z0-9+/=]+$")]

MAX_CHARACTERS = 6
MAX_PROPS = 40


# --- Personnages --------------------------------------------------------------------------------


class CharacterSpec(BaseModel):
    species: Species = "human"
    build: Build = "average"
    height: float = Field(default=1.0, ge=0.6, le=1.3, description="1 = environ 1,60 m")
    head_size: float = Field(default=1.0, ge=0.8, le=1.35)
    skin: HexColor = Field(default="#e8b48c", description="Peau, pelage ou métal selon l'espèce")
    eyes: HexColor = "#3b7dd8"
    hair_style: HairStyle = "short"
    hair: HexColor = "#2a1b14"
    outfit: Outfit = "tshirt"
    top: HexColor = "#6d5bd0"
    bottom: HexColor = "#26324f"
    shoes: HexColor = "#d94f4f"
    accent: HexColor = Field(default="#f2b632", description="Accessoire, boutons, cornes, antenne")
    accessory: Accessory = "none"
    ears: Ears = "cat"


class CharacterInput(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    spec: CharacterSpec
    thumbnail: Thumbnail = None


class Character(CharacterInput):
    id: str
    created_at: datetime
    updated_at: datetime


# --- Scènes ---------------------------------------------------------------------------------------


class EnvironmentSpec(BaseModel):
    preset: EnvironmentPreset = "forest"
    time: TimeOfDay = "day"
    seed: int = Field(default=1, ge=0, le=99999, description="La même graine redonne le même décor")
    density: float = Field(default=1.0, ge=0.3, le=1.5)


class SceneCharacter(BaseModel):
    character_id: str = Field(max_length=64)
    animation: Animation = "idle"
    advance: bool = Field(default=True, description="Marche et course : avancer, ou rester sur place")
    x: float = Field(default=0, ge=-8, le=8)
    y: float = Field(default=0, ge=-8, le=8)
    rotation: float = Field(default=0, ge=-180, le=180)


class SceneProp(BaseModel):
    kind: PropKind
    color: HexColor
    x: float = Field(default=0, ge=-12, le=12)
    y: float = Field(default=0, ge=-12, le=12)
    rotation: float = Field(default=0, ge=-180, le=180)
    scale: float = Field(default=1, ge=0.3, le=3)


class SceneCamera(BaseModel):
    move: CameraMove = "static"
    distance: float = Field(default=4.5, ge=1.5, le=12)
    height: float = Field(default=1.5, ge=0.2, le=8)
    angle: float = Field(default=15, ge=-180, le=180, description="0° = face aux personnages")
    depth_of_field: bool = True


class SceneSpec(BaseModel):
    environment: EnvironmentSpec = Field(default_factory=EnvironmentSpec)
    characters: list[SceneCharacter] = Field(default_factory=list, max_length=MAX_CHARACTERS)
    props: list[SceneProp] = Field(default_factory=list, max_length=MAX_PROPS)
    camera: SceneCamera = Field(default_factory=SceneCamera)
    duration_s: float = Field(default=5, ge=1, le=20)
    aspect_ratio: AspectRatio = "16:9"
    resolution: Resolution3D = "720p"
    quality: Quality = "standard"


class SceneInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    spec: SceneSpec
    thumbnail: Thumbnail = None


class Scene(SceneInput):
    id: str
    created_at: datetime
    updated_at: datetime


# --- Plan de tournage : calculé une fois, suivi par l'aperçu ET par Blender ----------------------------


class Lighting(BaseModel):
    sky_top: str
    sky_horizon: str
    sun_color: str
    sun_energy: float
    sun_elevation: float
    sun_azimuth: float
    sun_softness: float
    ambient: float
    fill_color: str
    fill_energy: float
    fog_amount: float
    stars: bool
    lamps: bool = Field(description="Lampadaires, vitrines et phares allumés")


class CameraKey(BaseModel):
    frame: int
    position: tuple[float, float, float]
    target: tuple[float, float, float]
    fov: float = Field(description="Angle de vue vertical, en degrés")


class ScenePlan(BaseModel):
    valid: bool
    ready: bool = Field(description="Blender est installé et la scène est valide")
    width: int
    height: int
    fps: int
    frames: int
    samples: int
    lighting: Lighting
    camera_keys: list[CameraKey]
    travel: list[float] = Field(description="Distance parcourue par chaque personnage, en mètres")
    character_z: list[float] = Field(description="Hauteur du sol sous chaque personnage")
    prop_z: list[float]
    estimated_s: float | None = Field(default=None, description="D'après les rendus déjà faits ici avec ces réglages")
    checks: list[PreflightCheck]


# --- Éléments 3D, rendus et exports ---------------------------------------------------------------------


class AssetRequest(BaseModel):
    """Un seul des trois champs est rempli."""

    character: CharacterSpec | None = None
    prop: SceneProp | None = None
    environment: EnvironmentSpec | None = None


class Asset(BaseModel):
    id: str
    kind: Literal["character", "prop", "environment"]
    size_bytes: int
    cached: bool
    build_s: float


RenderState = Literal["preparing", "rendering", "completed", "failed", "cancelled"]


class RenderJob(BaseModel):
    id: str
    scene_id: str
    scene_name: str
    state: RenderState
    frame: int = 0
    total_frames: int
    eta_s: float | None = Field(default=None, description="D'après la durée mesurée des images déjà calculées")
    elapsed_s: float = 0.0
    cancelling: bool = False
    width: int
    height: int
    quality: Quality
    error: CompatibilityReason | None = None
    video: Video | None = None
    started_at: datetime
    finished_at: datetime | None = None


class ExportRequest(BaseModel):
    format: Literal["blend", "glb"]
    open: bool = Field(default=False, description="Ouvrir le fichier .blend dans Blender après l'export")


class ExportResult(BaseModel):
    filename: str
    path: str
    size_bytes: int
    opened: bool


class ThreeDStatus(BaseModel):
    installed: bool
    blender_version: str | None


class PropOption(BaseModel):
    kind: PropKind
    default_color: str


class CharacterPreset(BaseModel):
    id: str
    name: str
    spec: CharacterSpec


class ThreeDOptions(BaseModel):
    status: ThreeDStatus
    species: list[str]
    builds: list[str]
    hair_styles: list[str]
    outfits: list[str]
    accessories: list[str]
    ears: list[str]
    animations: list[str]
    moving_animations: list[str]
    environments: list[str]
    times: list[str]
    props: list[PropOption]
    camera_moves: list[str]
    resolutions: list[str]
    qualities: list[str]
    max_characters: int
    max_props: int
    character_presets: list[CharacterPreset]
