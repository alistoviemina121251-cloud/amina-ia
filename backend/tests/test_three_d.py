"""Moteur 3D : plan de tournage, bibliothèque, aperçus, rendus et exports, avec un Blender simulé.

Le faux Blender respecte le vrai protocole (lignes « AMINA {json} », fichiers de sortie). Le vrai Blender est
essayé par `test_blender_real.py`.
"""

from __future__ import annotations

import json
import math
import os
import sys
import textwrap
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.engine.errors import EngineError
from app.main import app
from app.schemas import three_d as s
from app.services import generation, videos
from app.three_d import assets, blender, catalog, planning, renders

FAKE_BLENDER = textwrap.dedent(
    '''
    import json, pathlib, sys, time
    say = lambda **event: print("AMINA " + json.dumps(event), flush=True)
    def run(job):
        say(event="building")
        if job["name"] == "PANNE":
            print("Traceback (most recent call last):")
            print("ValueError: forme impossible")
            sys.exit(1)
        if job.get("spec", {}).get("seed") == 666:
            return say(event="failed", detail="ValueError: décor impossible")
        for kind, path in job["outputs"].items():
            if kind == "video":
                say(event="rendering", total=job["frames"])
                for frame in range(1, job["frames"] + 1):
                    if job["name"] == "LENT":
                        time.sleep(0.05)
                    say(event="frame", frame=frame, total=job["frames"])
            pathlib.Path(path).write_bytes(json.dumps(job).encode())
        say(event="done")
    print("Blender 5.2.5 LTS")
    if sys.argv[1] == "--serve":
        for line in sys.stdin:
            run(json.loads(line))
    else:
        run(json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")))
    '''
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app, base_url="http://127.0.0.1:8100", headers={"Origin": "http://localhost:3100"})


@pytest.fixture
def fake_blender(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Installe un faux Blender dans le dossier de moteur des tests."""
    folder = get_settings().engine_dir / "blender"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / blender.MARKER_NAME).write_text('{"blender": "5.2.5"}', encoding="ascii")
    blender.blender_executable().write_bytes(b"")
    script = tmp_path / "fake_blender.py"
    script.write_text(FAKE_BLENDER, encoding="utf-8")
    monkeypatch.setattr(blender, "build_command", lambda argument: [sys.executable, str(script), argument])
    renders.set_render_manager(None)
    generation.set_generation_manager(None)
    yield
    blender.build_worker.stop()
    if (manager := renders.get_render_manager()).is_busy():
        manager.cancel()
        manager.wait(10)
    renders.set_render_manager(None)
    (folder / blender.MARKER_NAME).unlink()
    blender.blender_executable().unlink()


def _character(client: TestClient, **spec: object) -> dict:
    response = client.post("/api/3d/characters", json={"name": "Awa", "spec": spec})
    assert response.status_code == 201
    return response.json()


def _scene(client: TestClient, name: str = "Essai", **spec: object) -> dict:
    response = client.post("/api/3d/scenes", json={"name": name, "spec": spec})
    assert response.status_code == 201, response.text
    return response.json()


def _people(**changes: object) -> tuple[s.SceneSpec, dict[str, s.Character]]:
    now = "2026-12-13T00:00:00Z"
    character = s.Character(id="a", name="Awa", spec=s.CharacterSpec(), created_at=now, updated_at=now)
    return s.SceneSpec(characters=[s.SceneCharacter(character_id="a", **changes)]), {"a": character}


# --- Plan de tournage ----------------------------------------------------------------------------------


@pytest.mark.parametrize("move", s.CameraMove.__args__)
@pytest.mark.parametrize("preset", s.EnvironmentPreset.__args__)
def test_every_camera_move_gives_a_usable_path(move: str, preset: str) -> None:
    spec, characters = _people(animation="walk", y=2)
    spec = spec.model_copy(update={"camera": s.SceneCamera(move=move, angle=90, distance=12), "environment": s.EnvironmentSpec(preset=preset)})
    plan = planning.plan_scene(spec, characters, installed=True)
    keys = plan.camera_keys
    assert (keys[0].frame, keys[-1].frame) == (0, plan.frames)
    assert [key.frame for key in keys] == sorted({key.frame for key in keys})
    for key in keys:
        assert math.dist(key.position, key.target) > 0.8
        assert key.position[2] >= planning.MIN_CAMERA_HEIGHT
        assert 15 < key.fov < 50
        if preset in ("city", "studio"):
            # Jamais dans un immeuble ni derrière le fond.
            assert catalog.inside(preset, key.position[0], key.position[1])  # type: ignore[arg-type]


def test_camera_moves_do_what_they_say() -> None:
    spec, characters = _people()

    def path(move: str) -> list[s.CameraKey]:
        camera = s.SceneCamera(move=move, angle=0, distance=5)  # type: ignore[arg-type]
        return planning.plan_scene(spec.model_copy(update={"camera": camera}), characters, installed=True).camera_keys

    static = path("static")
    assert static[0] == static[-1].model_copy(update={"frame": 0})
    assert static[0].position[:2] == (0, -5)
    assert path("zoom_in")[-1].fov < path("zoom_in")[0].fov
    assert path("zoom_out")[-1].fov > path("zoom_out")[0].fov
    left, right = path("pan_left")[-1], path("pan_right")[-1]
    assert left.target[0] < -1 < 1 < right.target[0]
    assert left.position == right.position == static[0].position
    assert path("orbit")[-1].position[0] > 3  # 130° en 5 s : la caméra passe sur le côté
    assert path("aerial")[0].position[2] > 5
    assert math.dist(path("close_up")[0].position, path("close_up")[0].target) < 2


def test_walking_characters_advance_the_way_they_face() -> None:
    spec, characters = _people(animation="walk", y=2)
    plan = planning.plan_scene(spec, characters, installed=True)
    assert plan.travel == [5.0] and plan.valid
    assert planning.position_at(spec.characters[0], 5.0, 1.0) == pytest.approx((0, -3))
    sideways = spec.characters[0].model_copy(update={"rotation": 90})
    assert planning.position_at(sideways, 5.0, 1.0) == pytest.approx((5, 2))
    still = spec.model_copy(update={"characters": [spec.characters[0].model_copy(update={"advance": False})]})
    assert planning.plan_scene(still, characters, installed=True).travel == [0.0]


def test_leaving_the_set_is_refused_with_an_explanation() -> None:
    spec, characters = _people(animation="run")
    plan = planning.plan_scene(spec.model_copy(update={"duration_s": 8}), characters, installed=True)
    assert not plan.valid and not plan.ready
    check = next(item for item in plan.checks if item.code == "CHARACTER_LEAVES_SET")
    assert check.params == {"name": "Awa", "distance": 20.8}


def test_plan_reports_missing_engine_and_characters() -> None:
    spec, _ = _people()
    plan = planning.plan_scene(spec, {}, installed=False)
    assert {item.code for item in plan.checks} == {"CHARACTER_MISSING", "BLENDER_NOT_INSTALLED"}
    empty = planning.plan_scene(s.SceneSpec(), {}, installed=True)
    assert empty.ready and [item.code for item in empty.checks] == ["SCENE_WITHOUT_SUBJECT"]


def test_plan_warns_about_low_memory_without_blocking() -> None:
    spec, characters = _people()
    plan = planning.plan_scene(spec, characters, installed=True, free_ram_gb=0.84)
    check = next(item for item in plan.checks if item.code == "LOW_MEMORY")
    assert plan.ready and check.severity == "warning" and check.params == {"free_gb": 0.8}
    roomy = planning.plan_scene(spec, characters, installed=True, free_ram_gb=2.4)
    assert "LOW_MEMORY" not in {item.code for item in roomy.checks}


def test_sizes_are_even_and_pavement_is_higher_than_the_road() -> None:
    assert all(v % 2 == 0 for sizes in catalog.SIZES.values() for size in sizes.values() for v in size)
    assert planning.ground_level("city", 5) == 0.1 and planning.ground_level("city", 0) == 0
    for preset in s.EnvironmentPreset.__args__:
        for time_of_day in s.TimeOfDay.__args__:
            assert catalog.lighting_for(s.EnvironmentSpec(preset=preset, time=time_of_day)).sun_energy > 0


# --- API ------------------------------------------------------------------------------------------------------


def test_options_without_blender(client: TestClient) -> None:
    options = client.get("/api/3d/options").json()
    assert options["status"] == {"installed": False, "blender_version": None}
    assert len(options["props"]) == 14 and len(options["environments"]) == 6 and len(options["character_presets"]) == 6
    refused = client.post("/api/3d/assets", json={"environment": {"preset": "forest"}})
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "BLENDER_NOT_INSTALLED"


def test_character_is_protected_while_a_scene_uses_it(client: TestClient) -> None:
    character = _character(client, species="robot")
    scene = _scene(client, "Rencontre", characters=[{"character_id": character["id"]}])
    refused = client.delete(f"/api/3d/characters/{character['id']}")
    assert refused.status_code == 409
    assert refused.json()["detail"] == {"code": "CHARACTER_IN_USE", "params": {"scenes": "Rencontre"}}
    changed = client.put(f"/api/3d/characters/{character['id']}", json={"name": "Zed", "spec": {"species": "creature"}}).json()
    assert (changed["name"], changed["spec"]["species"]) == ("Zed", "creature")
    assert client.delete(f"/api/3d/scenes/{scene['id']}").status_code == 204
    assert client.delete(f"/api/3d/characters/{character['id']}").status_code == 204
    assert client.get(f"/api/3d/characters/{character['id']}").status_code == 404


def test_invalid_values_are_refused(client: TestClient) -> None:
    for spec in ({"skin": "red"}, {"skin": "#12345"}, {"height": 9}, {"species": "dragon"}):
        assert client.post("/api/3d/characters", json={"name": "X", "spec": spec}).status_code == 422
    for spec in ({"duration_s": 60}, {"characters": [{"character_id": "a"}] * 7}, {"environment": {"preset": "../x"}}):
        assert client.post("/api/3d/scenes", json={"name": "X", "spec": spec}).status_code == 422


def test_assets_are_built_once(client: TestClient, fake_blender: None) -> None:
    body = {"prop": {"kind": "tree", "color": "#123456", "x": 1}}
    first = client.post("/api/3d/assets", json=body).json()
    assert first["cached"] is False and first["kind"] == "prop"
    # Déplacer ou recolorer l'objet ne refait pas son modèle.
    second = client.post("/api/3d/assets", json={"prop": {**body["prop"], "x": 5, "scale": 2, "color": "#abcdef"}}).json()
    assert second["cached"] is True and second["id"] == first["id"]
    file = client.get(f"/api/3d/assets/{first['id']}")
    assert file.status_code == 200 and file.headers["content-type"] == "model/gltf-binary"
    assert json.loads(file.content)["spec"] == {"kind": "tree", "color": "#4f9e45"}
    for bad in ("..%2f..%2famina", "0" * 40, "x"):
        assert client.get(f"/api/3d/assets/{bad}").status_code == 404
    assert client.post("/api/3d/assets", json={}).json()["detail"]["code"] == "ASSET_EMPTY"
    assert not list(assets.assets_dir().glob("*.partial.glb"))


def test_character_shape_is_shared_between_colors(client: TestClient, fake_blender: None) -> None:
    ids = {
        client.post("/api/3d/assets", json={"character": spec}).json()["id"]
        for spec in ({"skin": "#000000"}, {"top": "#ffffff", "eyes": "#00ff00"}, {}, {"build": "round"})
    }
    assert len(ids) == 2


def test_cache_keeps_the_newest_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(assets, "assets_dir", lambda: tmp_path)
    monkeypatch.setattr(assets, "CACHE_LIMIT_BYTES", 25)
    for index, name in enumerate(("vieux", "moyen", "neuf")):
        path = tmp_path / f"{name}.glb"
        path.write_bytes(b"0" * 10)
        os.utime(path, (1000 + index, 1000 + index))
    assets._prune_cache(keep="neuf")
    assert {path.stem for path in tmp_path.glob("*.glb")} == {"moyen", "neuf"}


def test_render_produces_a_listed_video(client: TestClient, fake_blender: None) -> None:
    character = _character(client)
    scene = _scene(client, "Bonjour", characters=[{"character_id": character["id"], "animation": "wave"}], duration_s=1, quality="draft")
    started = client.post(f"/api/3d/scenes/{scene['id']}/render")
    assert started.status_code == 202 and started.json()["total_frames"] == 24
    renders.get_render_manager().wait(20)
    job = client.get("/api/3d/render/current").json()
    assert (job["state"], job["frame"], job["error"]) == ("completed", 24, None)
    video = job["video"]
    assert (video["source"], video["scene_id"], video["title"]) == ("blender", scene["id"], "Bonjour")
    assert video["model_name"] == "Blender 5.2.5 · EEVEE" and video["request"] is None
    assert video["id"] in [item["id"] for item in client.get("/api/videos").json()]
    sent = json.loads(client.get(f"/api/videos/{video['id']}/file").content)
    assert sent["characters"][0]["animation"] == "wave" and sent["frames"] == 24
    assert not list((blender.work_dir() / "renders").iterdir()) and not list((blender.work_dir() / "jobs").iterdir())
    # La durée mesurée sert d'estimation pour les mêmes réglages, et pour eux seuls.
    assert client.post("/api/3d/scenes/plan", json=scene["spec"]).json()["estimated_s"] is not None
    assert client.post("/api/3d/scenes/plan", json={**scene["spec"], "quality": "high"}).json()["estimated_s"] is None
    assert videos.delete_video(video["id"])


def test_render_can_be_cancelled_and_blocks_other_computations(client: TestClient, fake_blender: None) -> None:
    scene = _scene(client, "LENT", duration_s=20, quality="draft")
    assert client.post(f"/api/3d/scenes/{scene['id']}/render").status_code == 202
    again = client.post(f"/api/3d/scenes/{scene['id']}/render")
    assert again.status_code == 409 and again.json()["detail"]["code"] == "RENDER_RUNNING"
    deadline = time.monotonic() + 10
    while client.get("/api/3d/render/current").json()["frame"] < 3 and time.monotonic() < deadline:
        time.sleep(0.05)
    assert client.post("/api/3d/render/cancel").json()["cancelling"] is True
    renders.get_render_manager().wait(10)
    job = client.get("/api/3d/render/current").json()
    assert job["state"] == "cancelled" and job["frame"] < 480 and job["video"] is None
    assert client.post("/api/3d/render/cancel").status_code == 404


def test_blender_failure_is_explained(client: TestClient, fake_blender: None) -> None:
    scene = _scene(client, "PANNE", duration_s=1)
    client.post(f"/api/3d/scenes/{scene['id']}/render")
    renders.get_render_manager().wait(20)
    error = client.get("/api/3d/render/current").json()["error"]
    assert error == {"code": "BLENDER_FAILED", "params": {"detail": "ValueError: forme impossible"}}


def test_nothing_3d_starts_during_an_ai_generation(client: TestClient, fake_blender: None, monkeypatch: pytest.MonkeyPatch) -> None:
    built = {"environment": {"preset": "desert"}}
    assert client.post("/api/3d/assets", json=built).status_code == 200
    monkeypatch.setattr(generation.GenerationManager, "is_busy", lambda self: True)
    # Déjà construit : affichable sans ouvrir Blender.
    assert client.post("/api/3d/assets", json=built).json()["cached"] is True
    scene = _scene(client, duration_s=1)
    for path, body in (
        (f"/api/3d/scenes/{scene['id']}/render", None),
        (f"/api/3d/scenes/{scene['id']}/export", {"format": "glb"}),
        ("/api/3d/assets", {"environment": {"preset": "snow"}}),
    ):
        response = client.post(path, json=body)
        assert response.status_code == 409 and response.json()["detail"]["code"] == "GENERATION_RUNNING"


def test_exports_never_overwrite_and_stay_in_their_folder(client: TestClient, fake_blender: None, monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[Path] = []
    shown: list[Path] = []
    monkeypatch.setattr(assets, "open_in_blender", opened.append)
    monkeypatch.setattr("app.services.files.reveal", shown.append)
    character = client.post("/api/3d/characters", json={"name": "../Éloïse: <1>", "spec": {}}).json()
    first = client.post(f"/api/3d/characters/{character['id']}/export", json={"format": "blend", "open": True}).json()
    second = client.post(f"/api/3d/characters/{character['id']}/export", json={"format": "blend"}).json()
    assert first["filename"].startswith("Éloïse 1 ") and first["path"] != second["path"]
    assert Path(first["path"]).parent == assets.exports_dir() and opened == [Path(first["path"])] and first["opened"]
    refused = client.post(f"/api/3d/characters/{character['id']}/export", json={"format": "glb", "open": True})
    assert refused.json()["detail"]["code"] == "OPEN_NEEDS_BLEND"
    assert client.post(f"/api/3d/exports/{first['filename']}/reveal").status_code == 204
    assert [path.name for path in shown] == [first["filename"]]
    for bad in ("absent.blend", "..%5camina.db", "..%2famina.db"):
        assert client.post(f"/api/3d/exports/{bad}/reveal").status_code == 404


def test_cancel_before_start_never_launches_blender(fake_blender: None) -> None:
    task = blender.BlenderTask({"name": "x", "outputs": {}})
    task.cancel()
    with pytest.raises(generation.GenerationCancelled):
        task.run()


def test_missing_blender_is_reported() -> None:
    with pytest.raises(EngineError, match="BLENDER_NOT_INSTALLED"):
        blender.BlenderTask({"name": "x", "outputs": {}}).run()


def test_same_asset_requested_twice_at_once_is_built_once(client: TestClient, fake_blender: None, monkeypatch: pytest.MonkeyPatch) -> None:
    runs: list[int] = []
    run = blender.BuildWorker.run
    monkeypatch.setattr(blender.BuildWorker, "run", lambda self, job: (runs.append(1), run(self, job)))
    request = s.AssetRequest(environment=s.EnvironmentSpec(preset="planet", seed=77))
    with ThreadPoolExecutor(4) as pool:
        built = list(pool.map(assets.build_asset, [request] * 4))
    assert len(runs) == 1 and len({item.id for item in built}) == 1


def test_build_worker_stays_open_then_leaves_room(client: TestClient, fake_blender: None, monkeypatch: pytest.MonkeyPatch) -> None:
    def build(seed: int) -> int:
        return client.post("/api/3d/assets", json={"environment": {"preset": "desert", "seed": seed}}).status_code

    assert build(101) == 200
    process = blender.build_worker._process
    assert build(102) == 200 and blender.build_worker._process is process
    # Un échec est expliqué, et la construction suivante repart avec un Blender neuf.
    failed = client.post("/api/3d/assets", json={"environment": {"preset": "desert", "seed": 666}})
    assert failed.status_code == 500 and failed.json()["detail"]["params"]["detail"] == "ValueError: décor impossible"
    assert build(103) == 200
    # Blender fermé de force entre deux demandes : il est relancé.
    blender.build_worker.kill()
    assert build(104) == 200 and blender.build_worker.running
    # Un rendu a besoin de toute la mémoire.
    scene = _scene(client, duration_s=1)
    assert client.post(f"/api/3d/scenes/{scene['id']}/render").status_code == 202
    assert not blender.build_worker.running
    renders.get_render_manager().wait(20)
    monkeypatch.setattr(blender.BuildWorker, "IDLE_S", 0.2)
    assert build(105) == 200
    deadline = time.monotonic() + 5
    while blender.build_worker.running and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not blender.build_worker.running


def test_thumbnail_must_be_a_small_image(client: TestClient) -> None:
    body = {"name": "Awa", "spec": {}, "thumbnail": "data:image/webp;base64,AAAA"}
    assert client.post("/api/3d/characters", json=body).json()["thumbnail"] == body["thumbnail"]
    for bad in ("https://exemple.fr/a.png", "data:text/html;base64,AAAA", "data:image/png;base64," + "A" * 200_000):
        assert client.post("/api/3d/characters", json={**body, "thumbnail": bad}).status_code == 422
