"""Catalogue des fichiers, état sur le disque, règles de téléchargement et API du gestionnaire de modèles."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.catalog import MODEL_CATALOG, get_model
from app.schemas.manager import DownloadRequest
from app.services import storage
from app.services.downloads import DownloadError, DownloadManager, get_download_manager, set_download_manager, target_paths
from app.services.model_manager import (
    check_download_allowed,
    delete_model_files,
    file_statuses,
    install_status,
    static_block_reason,
)

GIB = 1024**3
client = TestClient(app, base_url="http://127.0.0.1:8100")


# --- Catalogue des fichiers ----------------------------------------------------------------

def test_every_file_is_pinned_and_hashed() -> None:
    for model in MODEL_CATALOG:
        for file in model.files:
            assert re.fullmatch(r"[0-9a-f]{40}", file.revision), file.path
            assert re.fullmatch(r"[0-9a-f]{64}", file.sha256), file.path
            assert file.size_bytes > 0
            assert "/" not in file.filename and ".." not in file.path


def test_declared_disk_size_covers_real_files() -> None:
    for model in MODEL_CATALOG:
        assert model.disk_gb * GIB >= sum(file.size_bytes for file in model.files), model.id


def test_unverified_licenses_have_nothing_to_download() -> None:
    for model in MODEL_CATALOG:
        if model.license_status == "to_verify":
            assert model.files == [], model.id


def test_shared_destination_means_identical_file() -> None:
    seen: dict[tuple[str, str], str] = {}
    for model in MODEL_CATALOG:
        for file in model.files:
            key = (file.folder, file.filename)
            assert seen.setdefault(key, file.sha256) == file.sha256, key


def test_recommended_model_is_downloadable() -> None:
    wan = get_model("wan2.1-t2v-1.3b")
    assert wan is not None
    assert {file.role for file in wan.files} == {"diffusion_model", "text_encoder", "vae"}


# --- État sur le disque et règles ------------------------------------------------------------

def _write(path: Path, size: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\0" * size)


def _small(model_id: str):
    """Version du modèle avec des fichiers minuscules, pour écrire de vrais fichiers sans gaspiller le disque."""
    model = get_model(model_id)
    assert model is not None
    files = [file.model_copy(update={"size_bytes": 100 + index}) for index, file in enumerate(model.files)]
    return model.model_copy(update={"files": files})


def test_install_status_follows_files(tmp_path: Path) -> None:
    model = _small("wan2.1-t2v-1.3b")
    assert install_status(file_statuses(tmp_path, model)) == "not_installed"

    first_target, first_part = target_paths(tmp_path, model.files[0])
    _write(first_part, 40)
    statuses = file_statuses(tmp_path, model)
    assert install_status(statuses) == "partial"
    assert statuses[0].partial_bytes == 40

    for file in model.files:
        _write(target_paths(tmp_path, file)[0], file.size_bytes)
    first_part.unlink()
    assert install_status(file_statuses(tmp_path, model)) == "installed"

    _write(first_target, 3)  # taille inattendue : le fichier n'est pas considéré comme installé
    assert install_status(file_statuses(tmp_path, model)) == "partial"


def test_disk_shortage_blocks_download(tmp_path: Path) -> None:
    model = get_model("wan2.1-t2v-1.3b")
    assert model is not None
    reason = static_block_reason(model, file_statuses(tmp_path, model), free_bytes=3 * GIB)
    assert reason is not None and reason.code == "DISK_SPACE"
    assert reason.params["to_free_gb"] > 0
    assert static_block_reason(model, file_statuses(tmp_path, model), free_bytes=50 * GIB) is None


def test_license_rules() -> None:
    ltx = get_model("ltx-video-2b")
    animatediff = get_model("animatediff-sd15")
    assert ltx is not None and animatediff is not None
    huge = 10_000 * GIB

    with pytest.raises(DownloadError) as error:
        check_download_allowed(ltx, "incompatible", DownloadRequest(accept_incompatible=True), Path("Z:/nope"), huge)
    assert error.value.code == "LICENSE_TO_VERIFY"

    with pytest.raises(DownloadError) as error:
        check_download_allowed(animatediff, "limited", DownloadRequest(), Path("Z:/nope"), huge)
    assert error.value.code == "LICENSE_NOT_ACCEPTED"

    check_download_allowed(animatediff, "limited", DownloadRequest(accept_license=True), Path("Z:/nope"), huge)


def test_incompatible_model_needs_explicit_confirmation(tmp_path: Path) -> None:
    a14b = get_model("wan2.2-a14b")
    assert a14b is not None
    huge = 10_000 * GIB
    with pytest.raises(DownloadError) as error:
        check_download_allowed(a14b, "incompatible", DownloadRequest(), tmp_path, huge)
    assert error.value.code == "INCOMPATIBLE_NOT_CONFIRMED"
    check_download_allowed(a14b, "incompatible", DownloadRequest(accept_incompatible=True), tmp_path, huge)


def test_delete_keeps_files_shared_with_an_installed_model(tmp_path: Path) -> None:
    small_wan = _small("wan2.1-t2v-1.3b")
    vae = next(file for file in small_wan.files if file.role == "vae")
    other = small_wan.model_copy(update={"id": "other", "files": [vae]})
    for file in small_wan.files:
        _write(target_paths(tmp_path, file)[0], file.size_bytes)

    freed = delete_model_files(small_wan, tmp_path, [small_wan, other])

    assert target_paths(tmp_path, vae)[0].exists()
    assert freed == sum(file.size_bytes for file in small_wan.files if file is not vae)
    assert install_status(file_statuses(tmp_path, small_wan)) == "partial"


# --- API ----------------------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def fresh_manager():
    set_download_manager(None)
    yield
    manager = get_download_manager()
    manager.cancel()
    manager.wait(10)
    set_download_manager(None)
    storage.set_models_dir(None)


def _fake_free(monkeypatch: pytest.MonkeyPatch, free_bytes: int) -> None:
    monkeypatch.setattr(storage, "disk_usage", lambda path: shutil._ntuple_diskusage(20_000 * GIB, 0, free_bytes))


def test_manager_lists_every_model() -> None:
    response = client.get("/api/models/manager")
    assert response.status_code == 200
    body = response.json()
    assert [item["model_id"] for item in body["items"]] == [model.id for model in MODEL_CATALOG]
    assert body["job"] is None
    assert body["storage"]["source"] == "default"
    ltx = next(item for item in body["items"] if item["model_id"] == "ltx-video-2b")
    assert ltx["status"] == "unavailable" and ltx["block_reason"]["code"] == "LICENSE_TO_VERIFY"


def test_download_refused_with_stable_error_codes(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_free(monkeypatch, 10_000 * GIB)
    response = client.post("/api/models/ltx-video-2b/download", json={})
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "LICENSE_TO_VERIFY"

    response = client.post("/api/models/animatediff-sd15/download", json={"accept_incompatible": True})
    assert response.json()["detail"]["code"] == "LICENSE_NOT_ACCEPTED"

    assert client.post("/api/models/nope/download", json={}).status_code == 404

    _fake_free(monkeypatch, 1 * GIB)
    response = client.post("/api/models/wan2.1-t2v-1.3b/download", json={"accept_incompatible": True})
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "DISK_SPACE"


def test_download_goes_through_api_and_reports_real_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """Les tests pointent vers 127.0.0.1:9 (aucun serveur) : l'échec réseau doit être rapporté tel quel."""
    _fake_free(monkeypatch, 10_000 * GIB)
    set_download_manager(DownloadManager(retry_delays_s=()))  # sans reprise automatique, pour un test rapide
    response = client.post("/api/models/wan2.1-t2v-1.3b/download", json={"accept_incompatible": True})
    assert response.status_code == 202
    get_download_manager().wait(15)

    current = client.get("/api/downloads/current").json()
    assert current["model_id"] == "wan2.1-t2v-1.3b"
    assert current["state"] == "failed"
    assert current["error"]["code"] == "NETWORK_ERROR"


def test_cancel_without_download() -> None:
    response = client.post("/api/downloads/cancel")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "NO_DOWNLOAD"


def test_delete_removes_partial_download() -> None:
    model = get_model("wan2.1-t2v-1.3b")
    assert model is not None
    _, part = target_paths(storage.get_models_dir(), model.files[0])
    _write(part, 1234)

    response = client.delete("/api/models/wan2.1-t2v-1.3b/files")
    assert response.status_code == 200
    assert response.json()["freed_bytes"] == 1234
    assert not part.exists()


def test_models_dir_can_be_changed_and_reset(tmp_path: Path) -> None:
    response = client.put("/api/storage", json={"models_dir": "relatif/modeles"})
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "PATH_NOT_ABSOLUTE"

    target = tmp_path / "Modèles AMINA"
    response = client.put("/api/storage", json={"models_dir": str(target)})
    assert response.status_code == 200
    assert response.json()["source"] == "custom"
    assert Path(response.json()["models_dir"]) == target.resolve()
    assert target.is_dir()
    assert Path(client.get("/api/system").json()["models_dir"]) == target.resolve()

    response = client.put("/api/storage", json={"models_dir": None})
    assert response.json()["source"] == "default"


def test_preflight_warns_when_model_is_not_downloaded() -> None:
    response = client.post(
        "/api/generation/preflight",
        json={"universe": "free", "model_id": "wan2.1-t2v-1.3b", "prompt": "a cat", "aspect_ratio": "16:9", "resolution": "480p", "duration_s": 3},
    )
    body = response.json()
    assert "MODEL_NOT_DOWNLOADED" in [check["code"] for check in body["checks"]]
    assert body["can_generate"] is False


def test_desktop_origin_is_allowed_by_cors() -> None:
    response = client.options(
        "/api/models/manager",
        headers={"Origin": "http://tauri.localhost", "Access-Control-Request-Method": "GET"},
    )
    assert response.headers.get("access-control-allow-origin") == "http://tauri.localhost"
