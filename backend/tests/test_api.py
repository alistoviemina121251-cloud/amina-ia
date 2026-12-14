"""Tests d'intégration : ces tests interrogent le VRAI matériel de la machine qui les exécute."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, base_url="http://127.0.0.1:8100")


def test_health() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["app"] == "AMINA IA"


def test_hardware_report_on_this_machine() -> None:
    response = client.get("/api/hardware", params={"refresh": True})
    assert response.status_code == 200
    report = response.json()
    assert report["profile"] in {"STARTER", "CREATOR", "STUDIO"}
    assert report["memory"]["total_gb"] > 0
    assert report["disk"]["free_gb"] >= 0
    assert report["cpu"]["logical_cores"] >= 1
    if report["primary_gpu"] is not None:
        assert report["primary_gpu"]["cuda_capable"] is True
        assert report["primary_gpu"]["vram_gb"] > 0


def test_models_and_compatibility() -> None:
    models = client.get("/api/models").json()
    assert len(models) >= 5
    compatibility = client.get("/api/models/compatibility").json()
    assert len(compatibility["items"]) == len(models)
    assert sum(1 for item in compatibility["items"] if item["recommended"]) <= 1


def test_cors_allows_frontend_origin_only() -> None:
    allowed = client.get("/api/health", headers={"Origin": "http://localhost:3100"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3100"
    denied = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in denied.headers
