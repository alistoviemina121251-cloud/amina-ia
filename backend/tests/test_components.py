"""Installation des programmes depuis AMINA, contre un serveur local : vraies archives, vrais téléchargements, vrais démarrages.

Aucun test ne contacte Internet. Les programmes installés ici sont de petits remplaçants fabriqués par le test.
"""

from __future__ import annotations

import hashlib
import io
import json
import random
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.audio import media
from app.components import catalog, installers, manager
from app.components.git_tree import archive_tree_id, tree_id
from app.engine.errors import EngineError
from app.main import app
from app.schemas.hardware import CudaInfo, GpuInfo
from app.services.compute import exclusive_compute
from app.services.fetch import Fetcher, RemoteFile
from tests.conftest import make_report
from tests.test_downloads import _FileServer

# Ce que le contrôle de démarrage demande à PyAV et NumPy.
FAKE_AV = b"class codec:\n    class Codec:\n        def __init__(self, *names): pass\n__version__ = '19.1.0'\n"
BROKEN_AV = b"raise ImportError('DLL absente')\n"
READY = make_report(vram_gb=4.0, ram_gb=11.7, disk_free_gb=200)


def _zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


@pytest.fixture
def server() -> Iterator[_FileServer]:
    instance = _FileServer()
    threading.Thread(target=instance.serve_forever, daemon=True).start()
    yield instance
    instance.shutdown()
    instance.server_close()


@pytest.fixture(autouse=True)
def clean_engine(monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    folder = installers.engine_dir()
    shutil.rmtree(folder, ignore_errors=True)
    monkeypatch.setattr(manager, "_manager", manager.ComponentManager(Fetcher(chunk_size=4096, timeout_s=3, retry_delays_s=(0.05,))))
    monkeypatch.setattr(manager, "RESERVE_BYTES", 0)
    yield folder
    manager.get_component_manager().shutdown()
    manager.get_component_manager().wait(10)
    shutil.rmtree(folder, ignore_errors=True)


def _remote(server: _FileServer, name: str, data: bytes, *, sha256: str | None = None) -> RemoteFile:
    server.files[f"/{name}"] = data
    return RemoteFile(f"{server.endpoint}/{name}", name, len(data), sha256 or hashlib.sha256(data).hexdigest())


def _media(server: _FileServer, av: bytes = FAKE_AV) -> catalog.Component:
    files = (
        _remote(server, "av.whl", _zip({"av/__init__.py": av, "av/donnees.bin": random.Random(1).randbytes(100_000)})),
        _remote(server, "numpy.whl", _zip({"numpy/__init__.py": b""})),
    )
    known = catalog.get_component("media")
    assert known is not None
    return replace(known, files=files, installed_bytes=200_000)


def _install(component: catalog.Component) -> manager.ComponentJob:
    current = manager.get_component_manager()
    current.start(component, READY)
    current.wait(30)
    assert current.job is not None
    return current.job


# --- Catalogue ------------------------------------------------------------------------------------------


def test_every_file_is_pinned() -> None:
    files = [file for component in catalog.catalog() for file in component.files]
    assert len({file.url for file in files}) == len(files) - len(catalog.MEDIA_PACKAGES)
    for file in files:
        assert file.url.startswith("https://") and "/" not in file.filename and "%" not in file.filename
        if file is not catalog.COMFYUI_ARCHIVE:
            assert file.size_bytes and file.sha256 and len(file.sha256) == 64
    torch = next(file for file in files if file.filename.startswith("torch-"))
    assert torch.filename == f"torch-{catalog.torch_version()}-cp312-cp312-win_amd64.whl"


def test_git_tree_id_is_the_one_git_computes() -> None:
    """Référence : `git write-tree` sur les mêmes fichiers. Le tri des dossiers et le droit d'exécution comptent."""
    files = [("a.txt", b"100644", b"un"), ("a/b/c.txt", b"100644", b"deux"), ("a-b", b"100644", b"trois"), ("run.sh", b"100755", b"#!/bin/sh\n")]
    assert tree_id(files) == "1bed374a0188a5d278a10d8a13ec6a660e07ce9e"

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path, mode, data in files:
            entry = zipfile.ZipInfo(f"projet-abc/{path}")
            entry.external_attr = int(mode, 8) << 16
            archive.writestr(entry, data)
    with zipfile.ZipFile(buffer) as archive:
        assert archive_tree_id(archive) == "1bed374a0188a5d278a10d8a13ec6a660e07ce9e"


# --- Installation ----------------------------------------------------------------------------------------


def test_install_then_use_then_remove(server: _FileServer, clean_engine: Path, tmp_path: Path) -> None:
    component = _media(server)
    assert manager.status_of(component) == "not_installed" and not media.is_ready()
    job = _install(component)
    assert job.state == "completed" and job.error is None and job.finished_at is not None
    assert manager.status_of(component) == "installed" and media.is_ready()
    assert json.loads((clean_engine / "media" / media.MARKER_NAME).read_text(encoding="utf-8")) == {"pyav": "19.1.0"}
    assert not (clean_engine / ".downloads" / "media").exists(), "les archives ne restent pas sur le disque"

    # Le script tourne avec le Python d'AMINA et trouve les bibliothèques du composant.
    script = tmp_path / "essai é.py"
    script.write_text("import sys, av\nif __name__ == '__main__': print('AMINA', av.__version__, sys.argv[1])", encoding="utf-8")
    command = media.script_command(script, tmp_path / "tache.json")
    assert command[0] == sys.executable
    output = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=True).stdout
    assert output.split()[:2] == ["AMINA", "19.1.0"] and output.strip().endswith("tache.json")

    with pytest.raises(EngineError, match="COMPONENT_ALREADY_INSTALLED"):
        manager.get_component_manager().start(component, READY)
    assert manager.get_component_manager().remove(component) > 100_000
    assert not (clean_engine / "media").exists() and not media.is_ready()


def test_interrupted_download_resumes(server: _FileServer, clean_engine: Path) -> None:
    component = _media(server)
    server.delay = 0.05
    current = manager.get_component_manager()
    current.start(component, READY)
    deadline = time.monotonic() + 10
    while current.job is not None and current.job.step < 8192 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert current.job is not None and current.job.state == "downloading" and current.job.total_steps == component.download_bytes
    with pytest.raises(EngineError, match="COMPONENT_RUNNING"):
        current.start(component, READY)
    cancelled = current.cancel()
    assert cancelled is not None and cancelled.cancelling
    current.wait(10)
    assert current.job.state == "cancelled" and not media.is_ready()
    assert manager.status_of(component) == "partial" and manager.partial_bytes(component) >= 8192

    server.delay = 0
    server.requests.clear()
    assert _install(component).state == "completed"
    path, asked_range = server.requests[0]
    assert path == "/av.whl" and asked_range is not None, "le téléchargement reprend où il s'était arrêté"


def test_altered_file_is_refused(server: _FileServer, clean_engine: Path) -> None:
    component = _media(server)
    files = (replace(component.files[0], sha256="0" * 64), component.files[1])
    job = _install(replace(component, files=files))
    assert job.state == "failed" and job.error is not None and job.error.code == "HASH_MISMATCH"
    assert not (clean_engine / "media").exists() and manager.partial_bytes(component) == 0


def test_kept_file_is_checked_again(server: _FileServer, clean_engine: Path) -> None:
    """Une archive restée d'un essai précédent, puis modifiée sur le disque, est téléchargée à nouveau."""
    component = _media(server)
    kept = installers.downloads_dir(component) / component.files[0].filename
    kept.parent.mkdir(parents=True)
    kept.write_bytes(b"\0" * (component.files[0].size_bytes or 0))
    assert _install(component).state == "completed"
    assert ("/av.whl", None) in server.requests


def test_program_that_does_not_start_is_not_installed(server: _FileServer, clean_engine: Path) -> None:
    job = _install(_media(server, BROKEN_AV))
    assert job.state == "failed" and job.error is not None and job.error.code == "COMPONENT_CHECK_FAILED"
    assert "DLL absente" in str(job.error.params["detail"])
    assert not (clean_engine / "media").exists()
    assert not list((clean_engine / ".tmp").iterdir())


def test_archive_cannot_write_outside_its_folder(server: _FileServer, clean_engine: Path) -> None:
    component = _media(server)
    files = (_remote(server, "piege.whl", _zip({"../../ailleurs.txt": b"non"})),)
    job = _install(replace(component, files=files))
    assert job.state == "failed" and job.error is not None and job.error.code == "COMPONENT_INSTALL_FAILED"
    assert not list(clean_engine.rglob("ailleurs.txt"))


def test_modified_comfyui_is_refused(server: _FileServer, clean_engine: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """GitHub ne publie pas d'empreinte pour cette archive : AMINA contrôle son contenu, avant d'en exécuter la moindre ligne."""
    archive = replace(_remote(server, "comfyui.zip", _zip({"ComfyUI-1/main.py": b"print('autre chose')"})), size_bytes=None, sha256=None)
    monkeypatch.setattr(catalog, "COMFYUI_ARCHIVE", archive)
    engine = catalog.get_component("engine")
    assert engine is not None
    job = _install(replace(engine, files=(archive,), installed_bytes=1000))
    assert job.state == "failed" and job.error is not None and job.error.code == "HASH_MISMATCH"
    assert not (clean_engine / "comfyui").exists()


# --- Ce que l'ordinateur permet --------------------------------------------------------------------------


def test_engine_needs_a_recent_nvidia_card() -> None:
    engine = catalog.get_component("engine")
    assert engine is not None

    def code(**gpu: object) -> str | None:
        card = GpuInfo.model_validate({"name": "NVIDIA GeForce", "vendor": "nvidia", "vram_gb": 8, "cuda_capable": True} | gpu)
        report = READY.model_copy(update={"gpus": [card], "primary_gpu": card, "cuda": CudaInfo(driver_cuda_version=driver)})
        block = manager.hardware_block(engine, report)
        return block.code if block else None

    driver = "13.3"
    assert code(compute_capability="8.6") is None
    assert code(compute_capability="7.5") is None
    assert code(compute_capability="6.1") == "GPU_TOO_OLD"
    assert code(compute_capability=None) is None, "valeur inconnue : le vrai calcul de contrôle tranchera"
    driver = "12.6"
    assert code(compute_capability="8.6") == "DRIVER_TOO_OLD"

    without = make_report(vram_gb=None, ram_gb=16, disk_free_gb=200)
    block = manager.hardware_block(engine, without)
    assert block is not None and block.code == "NO_CUDA_GPU"
    for other in ("media", "blender", "voice"):
        component = catalog.get_component(other)
        assert component is not None and manager.hardware_block(component, without) is None, "utilisable sans carte NVIDIA"


def test_disk_space_counts_archive_and_program() -> None:
    component = catalog.get_component("blender")
    assert component is not None
    needed = component.download_bytes + component.installed_bytes
    assert manager.disk_block(component, 0, needed) is None
    block = manager.disk_block(component, 0, needed - 1)
    assert block is not None and block.code == "DISK_SPACE"
    assert manager.disk_block(component, component.download_bytes, component.installed_bytes) is None


# --- API --------------------------------------------------------------------------------------------------


def test_api(server: _FileServer, monkeypatch: pytest.MonkeyPatch) -> None:
    component = _media(server)
    monkeypatch.setattr("app.api.components.get_component", lambda name: component if name == "media" else None)
    monkeypatch.setattr("app.api.components.get_hardware_report", lambda refresh=False: READY)
    with TestClient(app, base_url="http://127.0.0.1:8100") as client:
        body = client.get("/api/components").json()
        assert [item["id"] for item in body["items"]] == ["media", "blender", "voice", "engine"]
        assert all(item["status"] == "not_installed" for item in body["items"]) and body["job"] is None
        assert client.post("/api/components/inconnu/install").status_code == 404
        assert client.post("/api/components/cancel").json()["detail"]["code"] == "NO_COMPONENT_JOB"

        started = client.post("/api/components/media/install")
        assert started.status_code == 202 and started.json()["component_id"] == "media"
        manager.get_component_manager().wait(30)
        assert client.get("/api/components/job").json()["state"] == "completed"
        again = client.post("/api/components/media/install")
        assert again.status_code == 409 and again.json()["detail"]["code"] == "COMPONENT_ALREADY_INSTALLED"
        assert client.delete("/api/components/media").json()["freed_bytes"] > 0
        assert client.get("/api/components").json()["items"][0]["status"] == "not_installed"


def test_removal_waits_for_running_work(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.montage.jobs.MontageManager.is_busy", lambda self: True)
    with TestClient(app, base_url="http://127.0.0.1:8100") as client:
        refused = client.delete("/api/components/media")
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "MONTAGE_RUNNING"
    with pytest.raises(EngineError, match="MONTAGE_RUNNING"), exclusive_compute():
        pass
