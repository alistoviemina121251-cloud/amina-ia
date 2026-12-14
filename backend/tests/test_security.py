from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app

BASE = "http://127.0.0.1:8100"


@pytest.mark.parametrize("origin", [None, "http://localhost:3100", "http://tauri.localhost", BASE])
def test_interface_and_command_line_are_accepted(origin: str | None) -> None:
    headers = {"Origin": origin} if origin else {}
    response = TestClient(app, base_url=BASE).post("/api/downloads/cancel", headers=headers)
    assert response.json()["detail"]["code"] == "NO_DOWNLOAD"


@pytest.mark.parametrize("origin", ["https://example.com", "http://localhost:3000", "null"])
def test_other_sites_cannot_act(origin: str) -> None:
    response = TestClient(app, base_url=BASE).post("/api/downloads/cancel", headers={"Origin": origin})
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "ORIGIN_NOT_ALLOWED"


def test_dns_rebinding_is_refused() -> None:
    response = TestClient(app, base_url="http://attaquant.example:8100").get("/api/health")
    assert response.status_code == 403
    assert TestClient(app, base_url="http://localhost:8100").get("/api/health").status_code == 200
