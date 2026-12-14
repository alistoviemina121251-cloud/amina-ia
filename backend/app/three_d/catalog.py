"""Réglages du moteur 3D : lumières, tailles d'image, qualités, objets et personnages de départ.

Les formes elles-mêmes sont modélisées par les scripts Blender de `engine/three_d/`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import get_args

from app.schemas import three_d as s
from app.schemas.studio import AspectRatio

FPS = 24

SIZES: dict[s.Resolution3D, dict[AspectRatio, tuple[int, int]]] = {
    "480p": {"16:9": (854, 480), "9:16": (480, 854), "1:1": (480, 480)},
    "720p": {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (720, 720)},
    "1080p": {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)},
}


@dataclass(frozen=True)
class QualityPreset:
    samples: int
    raytracing: bool
    motion_blur: bool


QUALITIES: dict[s.Quality, QualityPreset] = {
    "draft": QualityPreset(samples=10, raytracing=False, motion_blur=False),
    "standard": QualityPreset(samples=32, raytracing=False, motion_blur=False),
    "high": QualityPreset(samples=48, raytracing=True, motion_blur=True),
}

# Vitesse des personnages (m/s, taille 1), accordée à la longueur de leurs pas.
SPEEDS: dict[s.Animation, float] = {"walk": 1.0, "run": 2.6}

PROP_COLORS: dict[s.PropKind, str] = {
    "tree": "#4f9e45",
    "pine": "#2f6f4f",
    "palm": "#5d9a4c",
    "cactus": "#4f8a55",
    "rock": "#8a8f98",
    "crystal": "#46e6ff",
    "mushroom": "#e2483d",
    "lamp": "#ffd9a0",
    "bench": "#a8683a",
    "house": "#f3e3c3",
    "car": "#e2483d",
    "campfire": "#ff7a12",
    "snowman": "#e2483d",
    "crate": "#b98248",
}

# --- Lumières ---------------------------------------------------------------------------------------

_TIMES: dict[s.TimeOfDay, dict[str, object]] = {
    "day": {
        "sky_top": "#3579d0", "sky_horizon": "#cfe6f7", "sun_color": "#fff1d6", "sun_energy": 4.0, "sun_elevation": 48,
        "sun_azimuth": -38, "sun_softness": 3, "ambient": 0.75, "fill_color": "#dbe8ff", "fill_energy": 0.35,
        "fog_amount": 0.95, "stars": False, "lamps": False,
    },
    "sunset": {
        "sky_top": "#4a3f9f", "sky_horizon": "#ffa56a", "sun_color": "#ffa25e", "sun_energy": 3.8, "sun_elevation": 15,
        "sun_azimuth": -58, "sun_softness": 4, "ambient": 0.75, "fill_color": "#c9b8ff", "fill_energy": 0.9,
        "fog_amount": 0.9, "stars": False, "lamps": True,
    },
    "night": {
        "sky_top": "#070b20", "sky_horizon": "#26336b", "sun_color": "#9db8ff", "sun_energy": 1.0, "sun_elevation": 42,
        "sun_azimuth": 40, "sun_softness": 3, "ambient": 0.6, "fill_color": "#b8c8ff", "fill_energy": 1.1,
        "fog_amount": 0.9, "stars": True, "lamps": True,
    },
}  # fmt: skip

_OVERRIDES: dict[tuple[s.EnvironmentPreset, s.TimeOfDay], dict[str, object]] = {
    ("desert", "day"): {"sky_horizon": "#f6e3c4", "sun_color": "#ffeccb", "sun_energy": 4.4},
    ("snow", "day"): {"sun_energy": 3.2, "sky_horizon": "#dcebfa"},
    ("snow", "night"): {"ambient": 0.75},
    ("city", "day"): {"sun_azimuth": -14, "ambient": 0.95, "fill_energy": 0.6},
    ("city", "night"): {"sky_horizon": "#2d2a63"},
    ("planet", "day"): {"sky_top": "#2c1c66", "sky_horizon": "#e79ad0", "sun_color": "#ffe1f3", "stars": True},
    ("planet", "sunset"): {"sky_top": "#1d1550", "sky_horizon": "#ff7f8f", "stars": True},
    ("planet", "night"): {"sky_horizon": "#3b2a7a", "ambient": 0.85, "fill_energy": 1.4},
}


def lighting_for(environment: s.EnvironmentSpec) -> s.Lighting:
    values = {**_TIMES[environment.time], **_OVERRIDES.get((environment.preset, environment.time), {})}
    if environment.preset == "studio":
        # Fond uni : pas de brume sur le décor.
        values["fog_amount"] = 0.0
    return s.Lighting.model_validate(values)


# --- Zone de jeu ---------------------------------------------------------------------------------------

# Partie plate de chaque décor où un personnage peut marcher : rayon maximal, ou (x min, x max, y min, y max).
ROOM: dict[s.EnvironmentPreset, float | tuple[float, float, float, float]] = {
    "forest": 10.0,
    "desert": 10.0,
    "snow": 10.0,
    "planet": 10.0,
    "city": (-7.4, 7.4, -38.0, 70.0),
    "studio": (-25.0, 25.0, -30.0, 6.0),
}


def inside(preset: s.EnvironmentPreset, x: float, y: float) -> bool:
    room = ROOM[preset]
    if isinstance(room, tuple):
        return room[0] <= x <= room[1] and room[2] <= y <= room[3]
    return x * x + y * y <= room * room


def clamp_camera(preset: s.EnvironmentPreset, x: float, y: float) -> tuple[float, float]:
    """Empêche la caméra d'entrer dans les immeubles ou derrière le fond du studio."""
    room = ROOM[preset]
    if isinstance(room, tuple):
        return max(room[0], min(room[1], x)), max(room[2], min(room[3] - 0.5, y))
    return x, y


# --- Personnages de départ ---------------------------------------------------------------------------------

CHARACTER_PRESETS: list[s.CharacterPreset] = [
    s.CharacterPreset(
        id="awa",
        name="Awa",
        spec=s.CharacterSpec(
            skin="#8a5535", hair_style="curly", hair="#1a1210", eyes="#4a2c17", outfit="dress", top="#e0568a", shoes="#f2b632",
            accent="#ffd34d", height=0.96,
        ),
    ),
    s.CharacterPreset(
        id="milo",
        name="Milo",
        spec=s.CharacterSpec(hair_style="spiky", hair="#3a2213", outfit="hoodie", top="#2f9e8f", accessory="backpack", accent="#f28c38"),
    ),
    s.CharacterPreset(
        id="ines",
        name="Inès",
        spec=s.CharacterSpec(
            build="slim", skin="#d9a27c", hair_style="long", hair="#5a2a1a", eyes="#2f8f4e", outfit="coat", top="#394a78",
            accessory="glasses", accent="#e8c25a", shoes="#2a2f45",
        ),
    ),
    s.CharacterPreset(
        id="robo",
        name="Robo",
        spec=s.CharacterSpec(
            species="robot", skin="#c9d2dc", top="#f08a3c", bottom="#3a4250", shoes="#2a3040", eyes="#4fe3ff", accent="#ffd34d",
        ),
    ),
    s.CharacterPreset(
        id="gloups",
        name="Gloups",
        spec=s.CharacterSpec(species="creature", build="round", skin="#7bc86c", ears="horns", accent="#f29a4a", eyes="#7a3fc2", height=0.85),
    ),
    s.CharacterPreset(
        id="lila",
        name="Lila",
        spec=s.CharacterSpec(
            species="creature", build="slim", skin="#d8b4f0", ears="rabbit", accent="#ff8fb8", eyes="#d0407a", height=0.8, accessory="cape",
        ),
    ),
]  # fmt: skip


def build_options(status: s.ThreeDStatus) -> s.ThreeDOptions:
    return s.ThreeDOptions(
        status=status,
        species=list(get_args(s.Species)),
        builds=list(get_args(s.Build)),
        hair_styles=list(get_args(s.HairStyle)),
        outfits=list(get_args(s.Outfit)),
        accessories=list(get_args(s.Accessory)),
        ears=list(get_args(s.Ears)),
        animations=list(get_args(s.Animation)),
        moving_animations=list(SPEEDS),
        environments=list(get_args(s.EnvironmentPreset)),
        times=list(get_args(s.TimeOfDay)),
        props=[s.PropOption(kind=kind, default_color=color) for kind, color in PROP_COLORS.items()],
        camera_moves=list(get_args(s.CameraMove)),
        resolutions=list(SIZES),
        qualities=list(QUALITIES),
        max_characters=s.MAX_CHARACTERS,
        max_props=s.MAX_PROPS,
        character_presets=CHARACTER_PRESETS,
    )
