"""Plan de tournage : déplacements des personnages, trajet de la caméra et vérifications.

L'aperçu du studio et le rendu Blender suivent exactement ces positions : ce qui est cadré à l'écran est ce qui est rendu.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

from app.schemas import three_d as s
from app.schemas.studio import PreflightCheck
from app.three_d import catalog

KEY_STEP = 4  # une position de caméra toutes les 4 images
FOV = 38.0
CHEST, HEAD = 0.95, 1.36  # hauteurs visées, pour un personnage de taille 1
MIN_CAMERA_HEIGHT = 0.25
CLOSE_UP_DISTANCE = 1.75
RENDER_RAM_GB = 1.5  # Blender occupe 0,8 Go (480p, brouillon) à 1,2 Go (1080p, haute) : mesuré sur le PC de développement

Point = tuple[float, float, float]


def frame_count(duration_s: float) -> int:
    return round(duration_s * catalog.FPS)


def travel_distance(item: s.SceneCharacter, height: float, duration_s: float) -> float:
    if not item.advance:
        return 0.0
    return round(catalog.SPEEDS.get(item.animation, 0.0) * height * duration_s, 3)


def position_at(item: s.SceneCharacter, travel: float, progress: float) -> tuple[float, float]:
    """Le personnage avance droit devant lui (0° = vers la caméra, donc vers -y)."""
    facing = math.radians(item.rotation)
    return item.x + math.sin(facing) * travel * progress, item.y - math.cos(facing) * travel * progress


def ground_level(preset: s.EnvironmentPreset, x: float) -> float:
    """En ville, les trottoirs sont 10 cm au-dessus de la chaussée."""
    return 0.1 if preset == "city" and abs(x) > 3.78 else 0.0


def _ease(t: float) -> float:
    return t * t * (3 - 2 * t)


def camera_keys(spec: s.SceneSpec, heights: list[float], travel: list[float]) -> list[s.CameraKey]:
    """Positions de la caméra et du point visé. La caméra suit le groupe de personnages."""
    camera, frames = spec.camera, frame_count(spec.duration_s)
    preset = spec.environment.preset
    close = camera.move == "close_up" and bool(spec.characters)

    def focus(progress: float) -> Point:
        people = list(zip(spec.characters, heights, travel, strict=True))
        if not people:
            return 0.0, 0.0, 1.0
        if close:
            people = people[:1]
        points = [position_at(item, distance, progress) for item, _, distance in people]
        level = HEAD if close else CHEST
        return (
            sum(x for x, _ in points) / len(points),
            sum(y for _, y in points) / len(points),
            level * sum(height for _, height, _ in people) / len(people),
        )

    def frame_at(t: float) -> tuple[Point, Point, float]:
        target, eased = focus(t), _ease(t)
        angle, distance, height, fov = camera.angle, camera.distance, camera.height, FOV
        shift = 0.0
        match camera.move:
            case "zoom_in":
                fov = FOV * (1.12 - 0.60 * eased)
            case "zoom_out":
                fov = FOV * (0.52 + 0.60 * eased)
            case "tracking":
                shift = distance * 0.55 * (eased - 0.5)
            case "orbit":
                angle += min(360.0, 26.0 * spec.duration_s) * t
            case "close_up":
                distance, height = CLOSE_UP_DISTANCE - 0.25 * eased, target[2] + 0.08
            case "wide":
                distance, height = distance * 1.9, height * 1.35
            case "aerial":
                distance, height = distance * (1.5 - 0.35 * eased), max(height, distance * 1.15) * (1.15 - 0.2 * eased)
                angle += 14 * (eased - 0.5)
        a = math.radians(angle)
        side = (math.cos(a) * shift, math.sin(a) * shift)
        # Pendant un panoramique la caméra ne bouge pas, même si le personnage se déplace.
        origin = focus(0.0) if camera.move in ("pan_left", "pan_right") else target
        x = origin[0] + math.sin(a) * distance + side[0]
        y = origin[1] - math.cos(a) * distance + side[1]
        x, y = catalog.clamp_camera(preset, x, y)
        position = (x, y, max(MIN_CAMERA_HEIGHT, height))
        if camera.move in ("pan_left", "pan_right"):
            # Le regard balaie 40°, en passant par le sujet au milieu du mouvement.
            turn = math.radians(40 * (eased - 0.5) * (1 if camera.move == "pan_left" else -1))
            dx, dy = origin[0] - x, origin[1] - y
            target = (x + dx * math.cos(turn) - dy * math.sin(turn), y + dx * math.sin(turn) + dy * math.cos(turn), origin[2])
        elif camera.move == "tracking":
            target = (target[0] + side[0] * 0.8, target[1] + side[1] * 0.8, target[2])
        return position, target, fov

    numbers = sorted({*range(0, frames, KEY_STEP), frames})
    keys = []
    for number in numbers:
        position, target, fov = frame_at(number / frames)
        keys.append(
            s.CameraKey(
                frame=number,
                position=tuple(round(v, 4) for v in position),  # type: ignore[arg-type]
                target=tuple(round(v, 4) for v in target),  # type: ignore[arg-type]
                fov=round(fov, 3),
            )
        )
    return keys


def plan_scene(
    spec: s.SceneSpec,
    characters: Mapping[str, s.Character],
    *,
    installed: bool,
    seconds_per_frame: float | None = None,
    free_ram_gb: float | None = None,
) -> s.ScenePlan:
    checks: list[PreflightCheck] = []

    def check(code: str, severity: str, **params: float | str) -> None:
        checks.append(PreflightCheck(code=code, severity=severity, params=params))  # type: ignore[arg-type]

    heights, travel = [], []
    for item in spec.characters:
        character = characters.get(item.character_id)
        height = character.spec.height if character else 1.0
        distance = travel_distance(item, height, spec.duration_s)
        heights.append(height)
        travel.append(distance)
        if character is None:
            check("CHARACTER_MISSING", "critical")
        elif not catalog.inside(spec.environment.preset, *position_at(item, distance, 1.0)):
            check("CHARACTER_LEAVES_SET", "critical", name=character.name, distance=round(distance, 1))
    if not spec.characters and not spec.props:
        check("SCENE_WITHOUT_SUBJECT", "info")
    if spec.environment.preset == "city" and spec.environment.time == "night" and not catalog.QUALITIES[spec.quality].raytracing:
        check("REFLECTIONS_NEED_HIGH", "info")
    if not installed:
        check("BLENDER_NOT_INSTALLED", "warning")
    elif free_ram_gb is not None and free_ram_gb < RENDER_RAM_GB:
        check("LOW_MEMORY", "warning", free_gb=round(free_ram_gb, 1))

    frames = frame_count(spec.duration_s)
    width, height = catalog.SIZES[spec.resolution][spec.aspect_ratio]
    valid = not any(item.severity == "critical" for item in checks)
    return s.ScenePlan(
        valid=valid,
        ready=valid and installed,
        width=width,
        height=height,
        fps=catalog.FPS,
        frames=frames,
        samples=catalog.QUALITIES[spec.quality].samples,
        lighting=catalog.lighting_for(spec.environment),
        camera_keys=camera_keys(spec, heights, travel),
        travel=travel,
        character_z=[ground_level(spec.environment.preset, item.x) for item in spec.characters],
        prop_z=[ground_level(spec.environment.preset, item.x) for item in spec.props],
        estimated_s=round(seconds_per_frame * frames, 1) if seconds_per_frame is not None else None,
        checks=checks,
    )


def blender_job(name: str, spec: s.SceneSpec, plan: s.ScenePlan, characters: Mapping[str, s.Character]) -> dict[str, object]:
    """Description complète de la scène, lue par `engine/three_d/amina_job.py`."""
    quality = catalog.QUALITIES[spec.quality]
    return {
        "task": "scene",
        "name": name,
        "environment": spec.environment.model_dump(),
        "lighting": plan.lighting.model_dump(),
        "characters": [
            {
                "name": f"{characters[item.character_id].name} {index + 1}",
                "spec": characters[item.character_id].spec.model_dump(),
                "animation": item.animation,
                "x": item.x,
                "y": item.y,
                "z": z,
                "rotation": item.rotation,
                "travel": distance,
            }
            for index, (item, distance, z) in enumerate(zip(spec.characters, plan.travel, plan.character_z, strict=True))
        ],
        "props": [
            {**item.model_dump(), "z": z, "name": f"{item.kind} {index + 1}"}
            for index, (item, z) in enumerate(zip(spec.props, plan.prop_z, strict=True))
        ],
        "camera": {
            "keys": [key.model_dump() for key in plan.camera_keys],
            "depth_of_field": spec.camera.depth_of_field,
        },
        "width": plan.width,
        "height": plan.height,
        "frames": plan.frames,
        "quality": {"samples": quality.samples, "raytracing": quality.raytracing, "motion_blur": quality.motion_blur},
    }
