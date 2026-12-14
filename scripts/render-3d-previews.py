"""Calcule avec Blender les images des personnages de départ et des décors (frontend/public/3d/).

À relancer après une modification des scripts de engine/three_d ou des modèles de départ :
    cd AMINA-IA\\backend; .\\.venv\\Scripts\\python.exe ..\\scripts\\render-3d-previews.py
Pour quelques images seulement, ajouter leurs noms : `set-forest character-awa`.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.schemas import three_d as s  # noqa: E402
from app.three_d import blender, catalog, planning  # noqa: E402

TARGET = ROOT / "frontend" / "public" / "3d"
NOW = "2026-01-01T00:00:00Z"


def render(name: str, spec: s.SceneSpec, characters: dict[str, s.Character], width: int, height: int, frame: int) -> None:
    if sys.argv[1:] and name not in sys.argv[1:]:
        return
    plan = planning.plan_scene(spec, characters, installed=True)
    job = planning.blender_job(name, spec, plan, characters)
    job.update(width=width, height=height, image_frame=frame, outputs={"image": str(TARGET / f"{name}.webp")})
    blender.BlenderTask(job).run()
    print(f"{name}.webp : {(TARGET / f'{name}.webp').stat().st_size // 1024} Ko")


def main() -> None:
    TARGET.mkdir(parents=True, exist_ok=True)
    cast = {p.id: s.Character(id=p.id, name=p.name, spec=p.spec, created_at=NOW, updated_at=NOW) for p in catalog.CHARACTER_PRESETS}

    for preset in catalog.CHARACTER_PRESETS:
        spec = s.SceneSpec(
            environment=s.EnvironmentSpec(preset="studio"),
            characters=[s.SceneCharacter(character_id=preset.id, animation="wave", rotation=8)],
            camera=s.SceneCamera(distance=2.9, height=1.25, angle=12),
            quality="high",
        )
        render(f"character-{preset.id}", spec, cast, 320, 320, 30)

    times: dict[s.EnvironmentPreset, s.TimeOfDay] = {"city": "night", "desert": "sunset", "planet": "night"}
    for environment in catalog.ROOM:
        spec = s.SceneSpec(
            environment=s.EnvironmentSpec(preset=environment, time=times.get(environment, "day")),
            camera=s.SceneCamera(distance=8, height=1.9, angle=10, depth_of_field=False),
            quality="high",
        )
        render(f"set-{environment}", spec, {}, 640, 360, 1)


if __name__ == "__main__":
    main()
