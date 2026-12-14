"""Projets, préférences, options du studio et pré-vol via l'API (base SQLite temporaire)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app

client = TestClient(app, base_url="http://127.0.0.1:8100")

REQUEST = {
    "universe": "realistic",
    "model_id": "wan2.1-t2v-1.3b",
    "prompt": "Un homme marche seul dans une rue de Tokyo la nuit",
    "style": "cinematic",
    "camera": "tracking",
    "duration_s": 3,
    "aspect_ratio": "16:9",
    "resolution": "480p",
}


def test_tests_use_temporary_database() -> None:
    assert "amina-tests-" in str(get_settings().database_path)


def test_project_crud() -> None:
    created = client.post("/api/projects", json={"name": "Tokyo la nuit", "universe": "realistic", "request": REQUEST})
    assert created.status_code == 201
    project = created.json()
    assert project["name"] == "Tokyo la nuit"
    assert project["request"]["camera"] == "tracking"

    listed = client.get("/api/projects").json()
    assert any(item["id"] == project["id"] for item in listed)

    updated = client.put(
        f"/api/projects/{project['id']}",
        json={"name": "Tokyo sous la pluie", "universe": "realistic", "request": {**REQUEST, "duration_s": 4}},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Tokyo sous la pluie"
    assert updated.json()["request"]["duration_s"] == 4
    assert updated.json()["updated_at"] >= project["updated_at"]

    assert client.delete(f"/api/projects/{project['id']}").status_code == 204
    assert client.get(f"/api/projects/{project['id']}").status_code == 404
    assert client.delete(f"/api/projects/{project['id']}").status_code == 404


def test_project_validation() -> None:
    assert client.post("/api/projects", json={"name": "", "universe": "realistic", "request": REQUEST}).status_code == 422
    too_long = {**REQUEST, "prompt": "x" * 2001}
    assert client.post("/api/projects", json={"name": "a", "universe": "free", "request": too_long}).status_code == 422
    assert client.put("/api/projects/absent", json={"name": "a", "universe": "free", "request": REQUEST}).status_code == 404


def test_preferences_roundtrip() -> None:
    defaults = client.get("/api/settings").json()
    assert defaults["default_model"] == "auto"
    saved = client.put("/api/settings", json={**defaults, "default_aspect_ratio": "9:16", "default_duration_s": 4.5})
    assert saved.status_code == 200
    assert client.get("/api/settings").json()["default_aspect_ratio"] == "9:16"
    assert client.put("/api/settings", json={**defaults, "default_model": "inconnu"}).status_code == 422


def test_studio_options_and_preflight_endpoints() -> None:
    options = client.get("/api/studio/options").json()
    assert options["aspect_ratios"] == ["16:9", "9:16", "1:1"]
    assert "tracking" in options["camera_moves"]
    assert {style["universe"] for style in options["styles"]} == {"realistic", "animation3d"}

    response = client.post("/api/generation/preflight", json=REQUEST)
    assert response.status_code == 200
    body = response.json()
    assert body["can_generate"] is False
    assert body["final_prompt"].startswith("Un homme marche seul dans une rue de Tokyo la nuit. smooth tracking shot")


def test_system_info_lists_engine_components() -> None:
    info = client.get("/api/system").json()
    assert {tool["id"] for tool in info["tools"]} == {"pytorch", "comfyui", "ffmpeg", "blender", "pocket-tts"}
    assert info["database_path"].endswith("amina.db")


def test_cors_allows_put_from_frontend() -> None:
    preflight_request = client.options(
        "/api/settings",
        headers={"Origin": "http://localhost:3100", "Access-Control-Request-Method": "PUT", "Access-Control-Request-Headers": "content-type"},
    )
    assert preflight_request.status_code == 200
    assert "PUT" in preflight_request.headers["access-control-allow-methods"]
