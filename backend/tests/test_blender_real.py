"""Essais avec le VRAI Blender : chaque option proposée dans l'interface doit produire un modèle 3D.

Lents (environ une minute), ils ne tournent que sur demande :
    $env:AMINA_TEST_BLENDER = "1"; .\\.venv\\Scripts\\python.exe -m pytest tests/test_blender_real.py
"""

from __future__ import annotations

import json
import struct
import os
from pathlib import Path

import pytest

from app.core.config import PROJECT_ROOT
from app.schemas import three_d as s
from app.three_d import blender, catalog, planning

pytestmark = pytest.mark.skipif(os.environ.get("AMINA_TEST_BLENDER") != "1", reason="Définir AMINA_TEST_BLENDER=1 pour lancer le vrai Blender")


@pytest.fixture(autouse=True)
def real_blender(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(blender, "blender_dir", lambda: PROJECT_ROOT / "engine" / "blender")
    assert blender.is_installed(), "Lancez scripts/setup-blender.ps1"


def read_glb(path: Path) -> dict:
    data = path.read_bytes()
    assert data[:4] == b"glTF"
    return json.loads(data[20 : 20 + int.from_bytes(data[12:16], "little")])


def _specs() -> list[s.CharacterSpec]:
    """Toutes les valeurs de chaque option, réparties sur un minimum de personnages."""
    specs = [
        s.CharacterSpec(hair_style=hair, outfit=outfit, accessory=accessory, build=build)
        for hair, outfit, accessory, build in zip(
            s.HairStyle.__args__,
            [*s.Outfit.__args__, "coat"],
            s.Accessory.__args__,
            [*s.Build.__args__, "round", "slim"],
            strict=True,
        )
    ]
    specs += [s.CharacterSpec(species="creature", ears=ears, build=build) for ears, build in zip(s.Ears.__args__, s.Build.__args__, strict=True)]
    specs += [s.CharacterSpec(species="robot", accessory=accessory) for accessory in s.Accessory.__args__]
    return specs


@pytest.mark.parametrize("preset", s.EnvironmentPreset.__args__)
def test_complete_scenes(preset: str, tmp_path: Path) -> None:
    now, index = "2026-12-13T00:00:00Z", s.EnvironmentPreset.__args__.index(preset)
    cast = _specs()[index * 3 : index * 3 + 3]
    characters = {str(i): s.Character(id=str(i), name=f"P{i}", spec=spec, created_at=now, updated_at=now) for i, spec in enumerate(cast)}
    animations = s.Animation.__args__
    spec = s.SceneSpec(
        environment=s.EnvironmentSpec(preset=preset, time=s.TimeOfDay.__args__[index % 3], density=0.4),
        characters=[s.SceneCharacter(character_id=str(i), x=i - 1, animation=animations[(index + i * 2) % 6], advance=False) for i in range(len(cast))],
        props=[s.SceneProp(kind=kind, color=color, x=i - 6, y=3) for i, (kind, color) in enumerate(catalog.PROP_COLORS.items())],
        duration_s=1,
        quality="draft",
    )
    plan = planning.plan_scene(spec, characters, installed=True)
    assert plan.ready
    job = planning.blender_job("Scène d'essai", spec, plan, characters)
    blend, glb = tmp_path / "scène.blend", tmp_path / "scène.glb"
    events: list[blender.Event] = []
    blender.BlenderTask({**job, "outputs": {"blend": str(blend), "glb": str(glb)}}).run(events.append)
    assert [event["event"] for event in events] == ["building", "built"]
    assert blend.stat().st_size > 50_000
    names = {node["name"] for node in read_glb(glb)["nodes"]}
    assert {f"P{i} {i + 1}" for i in range(len(cast))} <= names and "tree 1" in names


def test_exported_scene_keeps_the_camera_move_and_the_walk(tmp_path: Path) -> None:
    now, path = "2026-12-13T00:00:00Z", tmp_path / "scène.glb"
    characters = {"a": s.Character(id="a", name="Awa", spec=s.CharacterSpec(), created_at=now, updated_at=now)}
    spec = s.SceneSpec(
        environment=s.EnvironmentSpec(preset="studio"),
        characters=[s.SceneCharacter(character_id="a", animation="walk", advance=True)],
        camera=s.SceneCamera(move="tracking"),
        duration_s=2,
    )
    plan = planning.plan_scene(spec, characters, installed=True)
    blender.BlenderTask({**planning.blender_job("Essai", spec, plan, characters), "outputs": {"glb": str(path)}}).run()
    model, data = read_glb(path), path.read_bytes()
    binary = data[28 + int.from_bytes(data[12:16], "little") :]
    (animation,) = model["animations"]

    def ends(name: str) -> tuple[tuple[float, ...], tuple[float, ...], float]:
        """Première et dernière positions d'un objet, et durée, lues dans le fichier."""
        channel = next(c for c in animation["channels"] if model["nodes"][c["target"]["node"]]["name"] == name and c["target"]["path"] == "translation")
        sampler = animation["samplers"][channel["sampler"]]
        times, values = (model["accessors"][sampler[key]] for key in ("input", "output"))
        start = model["bufferViews"][values["bufferView"]].get("byteOffset", 0) + values.get("byteOffset", 0)
        numbers = struct.unpack_from(f"<{values['count'] * 3}f", binary, start)
        return numbers[:3], numbers[-3:], times["max"][0]

    first, last, duration = ends("Caméra")
    for found, key in ((first, plan.camera_keys[0]), (last, plan.camera_keys[-1])):
        x, y, z = key.position
        assert found == pytest.approx((x, z, -y), abs=0.06)  # glTF : Y vers le haut
    assert duration == pytest.approx(2, abs=0.05)
    walk_start, walk_end, _ = ends("Awa 1")
    assert walk_end[2] - walk_start[2] == pytest.approx(plan.travel[0], abs=0.1)


def test_character_has_a_skeleton_and_all_animations(tmp_path: Path) -> None:
    path = tmp_path / "personnage.glb"
    spec = s.CharacterSpec(species="creature")
    blender.BlenderTask({"task": "asset", "kind": "character", "spec": spec.model_dump(), "name": "AMINA", "outputs": {"glb": str(path)}}).run()
    model = read_glb(path)
    assert [item["name"] for item in model["animations"]] == list(s.Animation.__args__)
    # L'aperçu recolore les matières d'après ces informations.
    paints = {item["extras"]["amina_field"]: item["extras"]["amina_amount"] for item in model["materials"] if "amina_field" in item.get("extras", {})}
    assert {"skin", "eyes", "accent"} <= paints.keys()
    assert len(model["skins"][0]["joints"]) == 22  # 20 os, et 2 pour la queue


def test_build_worker_makes_several_models(tmp_path: Path) -> None:
    """Un seul Blender enchaîne les constructions, et une erreur n'empêche pas la suivante."""
    worker = blender.BuildWorker()
    try:
        for index, (kind, spec) in enumerate((("character", s.CharacterSpec().model_dump()), ("prop", {"kind": "car", "color": "#ff0000"}))):
            path = tmp_path / f"modèle {index}.glb"
            worker.run({"task": "asset", "kind": kind, "spec": spec, "name": "AMINA", "outputs": {"glb": str(path)}})
            assert read_glb(path)["meshes"]
        with pytest.raises(blender.EngineError) as failure:
            worker.run({"task": "asset", "kind": "inconnu", "spec": {}, "name": "AMINA", "outputs": {}})
        assert "Élément inconnu" in str(failure.value.params["detail"])
    finally:
        worker.stop()
    assert not worker.running


def test_small_video_render(tmp_path: Path) -> None:
    path, frames = tmp_path / "vidéo.mp4", []
    spec = s.SceneSpec(environment=s.EnvironmentSpec(preset="studio"), duration_s=1, resolution="480p", quality="draft")
    plan = planning.plan_scene(spec, {}, installed=True)
    job = {**planning.blender_job("Essai", spec, plan, {}), "outputs": {"video": str(path)}}
    blender.BlenderTask(job).run(lambda event: frames.append(event["frame"]) if event["event"] == "frame" else None)
    assert frames == list(range(1, 25))
    assert path.read_bytes()[4:8] == b"ftyp"
