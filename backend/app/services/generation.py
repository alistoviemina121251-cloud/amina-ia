"""Génération vidéo : une seule à la fois, dans un fil dédié, avec progression réelle et annulation."""

from __future__ import annotations

import logging
import random
import shutil
import threading
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from app.engine import workflows
from app.engine.client import ComfyClient, Event, NodeProgress, NodeStarted, OutputFile
from app.engine.errors import EngineError, GenerationCancelled
from app.engine.process import ComfyEngine, engine_output_dir
from app.schemas.generation import GenerationJob, GenerationState, Video
from app.schemas.models import CompatibilityReason, ModelSpec
from app.schemas.studio import GenerationRequest, PreflightResponse
from app.services import videos

logger = logging.getLogger(__name__)

TERMINAL_STATES: tuple[GenerationState, ...] = ("completed", "failed", "cancelled")
SEED_MAX = 2**32 - 1
# Le moteur garde le modèle en mémoire entre deux générations, puis libère la RAM et la carte graphique.
IDLE_STOP_S = 600.0

_SAMPLER_NODES = {"sampler"}
_DECODING_NODES = {"decode", "video", "save"}


def produced_file(outputs: list[OutputFile], suffix: str) -> Path:
    """Le fichier produit par ComfyUI, toujours dans son dossier de sortie."""
    root = engine_output_dir().resolve()
    for item in outputs:
        path = (root / item.subfolder / item.filename).resolve()
        if path.is_relative_to(root) and path.suffix == suffix and path.is_file() and path.stat().st_size > 0:
            return path
    raise EngineError("NO_OUTPUT")


class _Job:
    """État d'une génération, partagé entre le fil de calcul et l'API."""

    def __init__(self, model: ModelSpec, request: GenerationRequest, plan: PreflightResponse, project_id: str | None) -> None:
        assert plan.width and plan.height and plan.frames and plan.fps and plan.steps and plan.guidance is not None
        seed = request.seed if request.seed is not None else random.randint(0, SEED_MAX)
        self.model, self.request, self.plan = model, request, plan
        self.cancel = threading.Event()
        self.lock = threading.Lock()
        self.started = time.monotonic()
        self.first_step_at: float | None = None
        self.info = GenerationJob(
            id=uuid.uuid4().hex,
            project_id=project_id,
            model_id=model.id,
            model_name=model.name,
            universe=request.universe,
            prompt=request.prompt,
            state="starting_engine",
            total_steps=plan.steps,
            width=plan.width,
            height=plan.height,
            frames=plan.frames,
            fps=plan.fps,
            seed=seed,
            started_at=datetime.now(timezone.utc),
        )

    def snapshot(self) -> GenerationJob:
        with self.lock:
            elapsed = self.info.elapsed_s if self.info.finished_at else round(time.monotonic() - self.started, 1)
            return self.info.model_copy(update={"elapsed_s": elapsed}, deep=True)

    def update(self, **changes: object) -> None:
        with self.lock:
            self.info = self.info.model_copy(update=changes)

    def finish(self, state: GenerationState, **changes: object) -> None:
        elapsed = round(time.monotonic() - self.started, 1)
        self.update(state=state, eta_s=None, elapsed_s=elapsed, finished_at=datetime.now(timezone.utc), **changes)

    def on_event(self, event: Event) -> None:
        if isinstance(event, NodeStarted):
            if event.node_id in _SAMPLER_NODES:
                self.update(state="sampling")
            elif event.node_id in _DECODING_NODES:
                self.update(state="decoding", eta_s=None)
            else:
                self.update(state="loading")
        elif isinstance(event, NodeProgress) and event.node_id in _SAMPLER_NODES:
            self._on_step(event.value, event.maximum)

    def _on_step(self, step: int, total: int) -> None:
        now = time.monotonic()
        eta = None
        if step >= 1 and self.first_step_at is None:
            # La première étape comprend le chargement du modèle : elle ne sert pas à l'estimation.
            self.first_step_at = now
        elif step >= 2 and self.first_step_at is not None:
            eta = round((now - self.first_step_at) / (step - 1) * (total - step), 1)
        self.update(state="sampling", step=step, total_steps=total, eta_s=eta)


class GenerationManager:
    def __init__(self, engine: ComfyEngine | None = None, client: ComfyClient | None = None, *, idle_stop_s: float = IDLE_STOP_S) -> None:
        self.engine = engine or ComfyEngine()
        self.client = client or ComfyClient(self.engine.base_url)
        self._idle_stop_s = idle_stop_s
        self._idle_timer: threading.Timer | None = None
        self._job: _Job | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @property
    def job(self) -> GenerationJob | None:
        return self._job.snapshot() if self._job else None

    def is_busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(
        self, model: ModelSpec, request: GenerationRequest, plan: PreflightResponse, models_dir: Path, project_id: str | None = None
    ) -> GenerationJob:
        """`plan` est le résultat du pré-vol : il a déjà validé la requête."""
        if not workflows.is_supported(model.id):
            raise EngineError("MODEL_NOT_INTEGRATED", model=model.name)
        with self._lock:
            if self.is_busy():
                raise EngineError("GENERATION_RUNNING")
            job = _Job(model, request, plan, project_id)
            self._job = job
            self._thread = threading.Thread(target=self._run, args=(job, models_dir), name="amina-generation", daemon=True)
            self._thread.start()
        return job.snapshot()

    def cancel(self) -> GenerationJob | None:
        if self._job is None or not self.is_busy():
            return None
        self._job.cancel.set()
        self._job.update(cancelling=True)
        return self._job.snapshot()

    def wait(self, timeout_s: float | None = None) -> None:
        if self._thread is not None:
            self._thread.join(timeout_s)

    def run_workflow(
        self,
        workflow: workflows.Workflow,
        models_dir: Path,
        cancel: threading.Event,
        *,
        on_ready: Callable[[], None],
        on_event: Callable[[Event], None],
    ) -> list[OutputFile]:
        """Démarre le moteur si besoin et exécute un workflow jusqu'au bout. Sert aussi aux bruitages (`audio/jobs.py`)."""
        self._cancel_idle_stop()
        try:
            self.engine.ensure_running(models_dir, cancel)
            on_ready()
            return self.client.run(workflow, on_event, cancel)
        except EngineError as error:
            if error.code in ("ENGINE_STOPPED", "CANCEL_TIMEOUT"):
                self.engine.stop()
            if error.code == "CANCEL_TIMEOUT":
                raise GenerationCancelled from error
            raise
        finally:
            self._schedule_idle_stop()

    def shutdown(self) -> None:
        """Arrêt d'AMINA : annule la génération en cours et ferme le moteur."""
        self._cancel_idle_stop()
        if self._job is not None:
            self._job.cancel.set()
        self.engine.stop()

    # --- Fil de génération ------------------------------------------------------------------

    def _run(self, job: _Job, models_dir: Path) -> None:
        try:
            plan, info = job.plan, job.snapshot()
            workflow = workflows.WORKFLOWS[job.model.id](
                job.model,
                workflows.WorkflowParams(
                    prompt=plan.final_prompt,
                    negative_prompt=plan.final_negative_prompt,
                    width=info.width,
                    height=info.height,
                    frames=info.frames,
                    fps=info.fps,
                    steps=info.total_steps,
                    guidance=float(plan.guidance or 0),
                    seed=info.seed,
                    output_prefix=f"amina_{info.id}",
                ),
            )
            outputs = self.run_workflow(
                workflow, models_dir, job.cancel, on_ready=lambda: job.update(state="loading"), on_event=job.on_event
            )
            job.finish("completed", video=self._store(job, outputs))
        except GenerationCancelled:
            job.finish("cancelled")
        except EngineError as error:
            logger.warning("Génération échouée : %s %s", error.code, error.params)
            job.finish("failed", error=CompatibilityReason(code=error.code, params=error.params))
        except Exception as error:  # noqa: BLE001 - l'interface doit toujours recevoir un état final
            logger.exception("Erreur inattendue pendant la génération")
            job.finish("failed", error=CompatibilityReason(code="UNEXPECTED_ERROR", params={"detail": str(error)[:300]}))

    def _store(self, job: _Job, outputs: list[OutputFile]) -> Video:
        source = produced_file(outputs, ".mp4")
        info = job.snapshot()
        target = videos.video_path(info.id)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(source, target)
        video = Video(
            id=info.id,
            project_id=info.project_id,
            model_id=info.model_id,
            model_name=info.model_name,
            request=job.request,
            final_prompt=job.plan.final_prompt,
            width=info.width,
            height=info.height,
            frames=info.frames,
            fps=info.fps,
            steps=info.total_steps,
            guidance=float(job.plan.guidance or 0),
            seed=info.seed,
            size_bytes=target.stat().st_size,
            generation_s=round(time.monotonic() - job.started, 1),
            created_at=datetime.now(timezone.utc),
        )
        videos.add_video(video)
        return video

    # --- Arrêt du moteur inactif ---------------------------------------------------------------

    def _schedule_idle_stop(self) -> None:
        self._cancel_idle_stop()
        timer = threading.Timer(self._idle_stop_s, self._stop_if_idle)
        timer.daemon = True
        self._idle_timer = timer
        timer.start()

    def _cancel_idle_stop(self) -> None:
        if self._idle_timer is not None:
            self._idle_timer.cancel()
            self._idle_timer = None

    def _stop_if_idle(self) -> None:
        with self._lock:
            if not self.is_busy():
                self.engine.stop()


_manager: GenerationManager | None = None
_manager_lock = threading.Lock()


def get_generation_manager() -> GenerationManager:
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = GenerationManager()
        return _manager


def set_generation_manager(manager: GenerationManager | None) -> None:
    """Pour les tests."""
    global _manager
    with _manager_lock:
        _manager = manager
