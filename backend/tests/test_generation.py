"""Génération : workflow, événements ComfyUI, gestionnaire de tâches et API. ComfyUI est remplacé par un double."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.engine import workflows
from app.engine.client import NodeProgress, NodeStarted, OutputFile, execution_error, parse_message, rejection_detail
from app.engine.errors import EngineError, GenerationCancelled
from app.engine.install import MARKER_NAME, is_installed, read_install
from app.engine.process import ComfyEngine, build_command, engine_output_dir, log_path, log_tail
from app.engine.win_job import KillOnCloseJob
from app.main import app
from app.models.catalog import MODEL_CATALOG, get_model
from app.schemas.studio import GenerationRequest
from app.services import generation as generation_service
from app.services import videos
from app.services.compatibility import OUTPUT_MARGIN_GB, evaluate_model
from app.services.generation import GenerationManager
from app.services.studio import preflight

WAN = "wan2.1-t2v-1.3b"
MP4 = b"\x00\x00\x00\x18ftypmp42" + bytes(range(256)) * 8


class FakeEngine:
    base_url = "http://127.0.0.1:1"

    def __init__(self, error: EngineError | None = None) -> None:
        self.error, self.stopped, self.running = error, 0, False

    def ensure_running(self, models_dir: Path, cancel: threading.Event) -> None:
        if self.error:
            raise self.error
        self.running = True

    def is_running(self) -> bool:
        return self.running

    def stop(self) -> None:
        self.stopped += 1
        self.running = False


class FakeClient:
    """Rejoue les événements de ComfyUI. `hold` : attend l'annulation au milieu du calcul."""

    def __init__(self, *, hold: bool = False, error: EngineError | None = None, produce: bool = True) -> None:
        self.hold, self.error, self.produce = hold, error, produce
        self.sampling = threading.Event()
        self.workflow: workflows.Workflow = {}

    def run(self, workflow, on_event, cancel):  # noqa: ANN001, ANN201
        self.workflow = workflow
        total = workflow["sampler"]["inputs"]["steps"]
        for node in ("clip", "positive", "sampler"):
            on_event(NodeStarted(node))
        on_event(NodeProgress("sampler", 1, total))
        on_event(NodeProgress("sampler", 2, total))
        self.sampling.set()
        if self.hold:
            assert cancel.wait(10)
            raise GenerationCancelled
        if self.error:
            raise self.error
        on_event(NodeStarted("decode"))
        if not self.produce:
            return []
        name = f"{workflow['save']['inputs']['filename_prefix']}_00001_.mp4"
        engine_output_dir().mkdir(parents=True, exist_ok=True)
        (engine_output_dir() / name).write_bytes(MP4)
        return [OutputFile(name, "")]


def _request(**changes: object) -> GenerationRequest:
    return GenerationRequest(model_id=WAN, prompt="Un renard dans la neige", duration_s=2, seed=7, **changes)


@pytest.fixture
def plan(dev_machine):  # noqa: ANN001, ANN201
    result = preflight(_request(), dev_machine, engine_ready=True, model_installed=True)
    assert result.can_generate, result.checks
    return result


def _manager(client: FakeClient, engine: FakeEngine | None = None) -> GenerationManager:
    return GenerationManager(engine or FakeEngine(), client, idle_stop_s=600)  # type: ignore[arg-type]


def _run(manager: GenerationManager, plan, tmp_path: Path):  # noqa: ANN001, ANN202
    manager.start(get_model(WAN), _request(), plan, tmp_path)
    manager.wait(10)
    manager.shutdown()
    return manager.job


# --- Workflow -----------------------------------------------------------------------------

def _params(**changes: object) -> workflows.WorkflowParams:
    base = dict(prompt="p", negative_prompt="n", width=832, height=480, frames=33, fps=16, steps=30, guidance=6.0, seed=1, output_prefix="x")
    return workflows.WorkflowParams(**{**base, **changes})


@pytest.mark.parametrize("model_id", list(workflows.WORKFLOWS))
def test_workflow_links_point_to_existing_nodes(model_id: str) -> None:
    model = get_model(model_id)
    workflow = workflows.WORKFLOWS[model_id](model, _params())
    for node in workflow.values():
        for value in node["inputs"].values():
            if isinstance(value, list):
                assert value[0] in workflow
    used = {value for node in workflow.values() for value in node["inputs"].values() if isinstance(value, str)}
    assert {file.filename for file in model.files} <= used


def test_unsupported_models_cannot_generate(dev_machine) -> None:  # noqa: ANN001
    for model in MODEL_CATALOG:
        if workflows.is_supported(model.id):
            continue
        request = GenerationRequest(model_id=model.id, prompt="test", duration_s=2, resolution="360p")
        result = preflight(request, dev_machine, engine_ready=True, model_installed=True)
        assert result.can_generate is False
        assert "MODEL_NOT_INTEGRATED" in {check.code for check in result.checks}


# --- Messages de ComfyUI ---------------------------------------------------------------------

def test_messages_of_other_prompts_and_previews_are_ignored() -> None:
    mine = json.dumps({"type": "progress", "data": {"prompt_id": "a", "node": "sampler", "value": 3, "max": 30}})
    other = json.dumps({"type": "progress", "data": {"prompt_id": "b", "node": "sampler", "value": 3, "max": 30}})
    assert parse_message(mine, "a") == ("progress", {"prompt_id": "a", "node": "sampler", "value": 3, "max": 30})
    assert parse_message(other, "a") is None
    assert parse_message(b"\x00image", "a") is None
    assert parse_message("pas du json", "a") is None


def test_out_of_memory_is_recognised() -> None:
    assert execution_error({"exception_type": "torch.OutOfMemoryError"}).code == "OUT_OF_MEMORY"
    assert execution_error({"exception_type": "torch.cuda.OutOfMemoryError"}).code == "OUT_OF_MEMORY"
    error = execution_error({"exception_type": "ValueError", "exception_message": "bad\ntrace", "node_type": "KSampler"})
    assert (error.code, error.params) == ("EXECUTION_ERROR", {"node": "KSampler", "detail": "bad"})


# --- Gestionnaire --------------------------------------------------------------------------

def test_completed_generation_is_stored(plan, tmp_path) -> None:  # noqa: ANN001
    client = FakeClient()
    job = _run(_manager(client), plan, tmp_path)
    assert job.state == "completed" and job.video is not None
    assert (job.step, job.total_steps, job.seed) == (2, 30, 7)
    assert videos.video_path(job.id).read_bytes() == MP4
    assert videos.get_video(job.id) == job.video
    assert client.workflow["positive"]["inputs"]["text"] == plan.final_prompt
    assert not list(engine_output_dir().glob(f"*{job.id}*")), "le fichier est déplacé, pas copié"
    videos.delete_video(job.id)
    assert not videos.video_path(job.id).exists()


def test_cancel(plan, tmp_path) -> None:  # noqa: ANN001
    client = FakeClient(hold=True)
    manager = _manager(client)
    manager.start(get_model(WAN), _request(), plan, tmp_path)
    assert client.sampling.wait(5)
    assert manager.job.state == "sampling"
    assert manager.job.step == 2
    with pytest.raises(EngineError, match="GENERATION_RUNNING"):
        manager.start(get_model(WAN), _request(), plan, tmp_path)
    assert manager.cancel().cancelling is True
    manager.wait(5)
    assert manager.job.state == "cancelled" and manager.job.video is None
    assert manager.cancel() is None
    manager.shutdown()


@pytest.mark.parametrize(
    ("client", "engine", "code"),
    [
        (FakeClient(error=EngineError("OUT_OF_MEMORY")), FakeEngine(), "OUT_OF_MEMORY"),
        (FakeClient(error=EngineError("ENGINE_STOPPED")), FakeEngine(), "ENGINE_STOPPED"),
        (FakeClient(produce=False), FakeEngine(), "NO_OUTPUT"),
        (FakeClient(), FakeEngine(EngineError("ENGINE_PORT_IN_USE")), "ENGINE_PORT_IN_USE"),
    ],
)
def test_failures_are_reported_and_store_nothing(plan, tmp_path, client, engine, code) -> None:  # noqa: ANN001
    job = _run(_manager(client, engine), plan, tmp_path)
    assert job.state == "failed" and job.error.code == code
    assert videos.get_video(job.id) is None


def test_idle_engine_is_stopped(plan, tmp_path) -> None:  # noqa: ANN001
    engine = FakeEngine()
    manager = GenerationManager(engine, FakeClient(), idle_stop_s=0.05)  # type: ignore[arg-type]
    manager.start(get_model(WAN), _request(), plan, tmp_path)
    manager.wait(5)
    stopped = threading.Event()
    for _ in range(100):
        if engine.stopped:
            break
        stopped.wait(0.05)
    assert engine.stopped == 1 and not engine.is_running()
    videos.delete_video(manager.job.id)


# --- Processus -----------------------------------------------------------------------------

def test_engine_is_not_installed_in_tests(tmp_path) -> None:  # noqa: ANN001
    assert is_installed() is False
    with pytest.raises(EngineError, match="ENGINE_NOT_INSTALLED"):
        ComfyEngine("http://127.0.0.1:9").ensure_running(tmp_path, threading.Event())


def test_engine_refuses_remote_address(tmp_path) -> None:  # noqa: ANN001
    with pytest.raises(EngineError, match="ENGINE_URL_NOT_LOCAL"):
        ComfyEngine("http://192.0.2.1:8188").ensure_running(tmp_path, threading.Event())


def test_install_marker_requires_the_files(tmp_path, monkeypatch) -> None:  # noqa: ANN001
    from app.core.config import Settings
    from app.engine import install

    monkeypatch.setattr(install, "get_settings", lambda: Settings(engine_dir=tmp_path))
    marker = tmp_path / ".venv" / MARKER_NAME
    marker.parent.mkdir()
    marker.write_text('{"comfyui": "0.48.0", "torch": "2.14.1+cu130"}')
    assert read_install() is None
    for path in (install.comfyui_dir() / "main.py", install.engine_python()):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    assert read_install().torch == "2.14.1+cu130"


def test_comfyui_is_local_offline_and_without_third_party_nodes(tmp_path) -> None:  # noqa: ANN001
    command = build_command(8188, tmp_path)
    assert command[command.index("--listen") + 1] == "127.0.0.1"
    assert {"--offline", "--disable-all-custom-nodes", "--disable-metadata"} <= set(command)


@pytest.mark.skipif(sys.platform != "win32", reason="objet job propre à Windows")
def test_closing_the_job_kills_the_process() -> None:
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    job = KillOnCloseJob(process)
    assert process.poll() is None
    job.close()
    assert process.wait(timeout=10) is not None


def test_installed_engine_needs_less_disk(dev_machine) -> None:  # noqa: ANN001
    model = get_model(WAN)
    assert evaluate_model(model, dev_machine, installed=True, engine_installed=True).disk_required_gb == OUTPUT_MARGIN_GB


# --- API -----------------------------------------------------------------------------------

@pytest.fixture
def api():  # noqa: ANN201
    yield TestClient(app, base_url="http://127.0.0.1:8100")
    generation_service.set_generation_manager(None)


def test_api_refuses_without_engine(api: TestClient) -> None:
    response = api.post("/api/generation", json={"request": _request().model_dump()})
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail["code"] == "PREFLIGHT_FAILED"
    assert "ENGINE_NOT_INSTALLED" in detail["params"]["checks"]
    assert api.get("/api/engine").json()["installed"] is False
    assert api.post("/api/generation/cancel").status_code == 404


def test_api_generates_streams_and_deletes(api: TestClient, plan, monkeypatch) -> None:  # noqa: ANN001
    manager = _manager(FakeClient())
    generation_service.set_generation_manager(manager)
    monkeypatch.setattr("app.api.routes._preflight", lambda request: plan)
    response = api.post("/api/generation", json={"request": _request().model_dump(), "project_id": "p1"})
    assert response.status_code == 202, response.text
    manager.wait(10)
    job = api.get("/api/generation/current").json()
    assert job["state"] == "completed"
    video_id = job["video"]["id"]
    assert [video["id"] for video in api.get("/api/videos", params={"project_id": "p1"}).json()] == [video_id]
    assert api.get("/api/videos", params={"project_id": "autre"}).json() == []
    part = api.get(f"/api/videos/{video_id}/file", headers={"Range": "bytes=0-9"})
    assert part.status_code == 206 and part.content == MP4[:10]
    assert part.headers["content-type"] == "video/mp4"
    assert api.delete(f"/api/videos/{video_id}").status_code == 204
    assert api.get(f"/api/videos/{video_id}/file").status_code == 404


def test_api_video_ids_cannot_escape_the_folder(api: TestClient) -> None:
    assert api.get("/api/videos/..%2Famina/file").status_code == 404
    assert api.delete("/api/videos/..%5Camina").status_code == 404


def test_api_protects_models_during_generation(api: TestClient, plan, tmp_path) -> None:  # noqa: ANN001
    client = FakeClient(hold=True)
    manager = _manager(client)
    generation_service.set_generation_manager(manager)
    manager.start(get_model(WAN), _request(), plan, tmp_path)
    assert client.sampling.wait(5)
    for response in (api.delete(f"/api/models/{WAN}/files"), api.put("/api/storage", json={"models_dir": None})):
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "GENERATION_RUNNING"
    assert api.post("/api/generation/cancel").json()["cancelling"] is True
    manager.wait(5)


def test_workflow_rejection_is_readable() -> None:
    # Réponse réelle de ComfyUI 0.48 quand un fichier de modèle manque.
    body = json.dumps(
        {
            "error": {"type": "prompt_outputs_failed_validation", "message": "Prompt outputs failed validation"},
            "node_errors": {
                "vae": {
                    "class_type": "VAELoader",
                    "errors": [{"type": "value_not_in_list", "details": "vae_name: 'wan_2.1_vae.safetensors' not in []"}],
                }
            },
        }
    )
    assert rejection_detail(body) == "VAELoader : vae_name: 'wan_2.1_vae.safetensors' not in []"
    assert rejection_detail('{"error": {"message": "No prompt provided"}, "node_errors": {}}') == "No prompt provided"
    assert rejection_detail("Internal Server Error") == "Internal Server Error"


def test_log_tail_has_no_color_codes() -> None:
    log_path().parent.mkdir(parents=True, exist_ok=True)
    log_path().write_text("\x1b[32m[INFO]\x1b[0m Starting server\n", encoding="utf-8")
    assert log_tail() == "[INFO] Starting server"
