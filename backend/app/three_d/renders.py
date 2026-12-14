"""Rendu vidéo des scènes 3D par Blender : un seul à la fois, avec progression réelle image par image."""

from __future__ import annotations

import logging
import shutil
import statistics
import threading
import time
import uuid
from collections.abc import Mapping
from datetime import datetime, timezone

from app.engine.errors import EngineError, GenerationCancelled
from app.schemas.generation import Video
from app.schemas.models import CompatibilityReason
from app.schemas.three_d import Character, Quality, RenderJob, RenderState, Scene, ScenePlan
from app.services import videos
from app.three_d import planning
from app.three_d.blender import BlenderTask, Event, read_install, work_dir

logger = logging.getLogger(__name__)

MODEL_ID = "blender-eevee"


class _Render:
    """État d'un rendu, partagé entre le fil de calcul et l'API."""

    def __init__(self, scene: Scene, plan: ScenePlan, characters: Mapping[str, Character]) -> None:
        self.scene, self.plan = scene, plan
        self.lock = threading.Lock()
        self.started = time.monotonic()
        self.first_frame_at: float | None = None
        self.info = RenderJob(
            id=uuid.uuid4().hex,
            scene_id=scene.id,
            scene_name=scene.name,
            state="preparing",
            total_frames=plan.frames,
            width=plan.width,
            height=plan.height,
            quality=scene.spec.quality,
            started_at=datetime.now(timezone.utc),
        )
        self.partial = work_dir() / "renders" / f"{self.info.id}.mp4"
        job = planning.blender_job(scene.name, scene.spec, plan, characters)
        self.task = BlenderTask({**job, "outputs": {"video": str(self.partial)}})

    def snapshot(self) -> RenderJob:
        with self.lock:
            elapsed = self.info.elapsed_s if self.info.finished_at else round(time.monotonic() - self.started, 1)
            return self.info.model_copy(update={"elapsed_s": elapsed}, deep=True)

    def update(self, **changes: object) -> None:
        with self.lock:
            self.info = self.info.model_copy(update=changes)

    def finish(self, state: RenderState, **changes: object) -> None:
        elapsed = round(time.monotonic() - self.started, 1)
        self.update(state=state, eta_s=None, elapsed_s=elapsed, finished_at=datetime.now(timezone.utc), **changes)

    def on_event(self, event: Event) -> None:
        if event["event"] == "rendering":
            self.update(state="rendering")
        elif event["event"] == "frame":
            frame, total, now = int(event["frame"]), int(event["total"]), time.monotonic()  # type: ignore[call-overload]
            eta = None
            if self.first_frame_at is None:
                # La première image comprend la préparation des matières : elle ne sert pas à l'estimation.
                self.first_frame_at = now
            else:
                eta = round((now - self.first_frame_at) / (frame - 1) * (total - frame), 1)
            self.update(state="rendering", frame=frame, total_frames=total, eta_s=eta)


class RenderManager:
    def __init__(self) -> None:
        self._render: _Render | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @property
    def job(self) -> RenderJob | None:
        return self._render.snapshot() if self._render else None

    def is_busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, scene: Scene, plan: ScenePlan, characters: Mapping[str, Character]) -> RenderJob:
        with self._lock:
            if self.is_busy():
                raise EngineError("RENDER_RUNNING")
            render = _Render(scene, plan, characters)
            self._render = render
            self._thread = threading.Thread(target=self._run, args=(render,), name="amina-render", daemon=True)
            self._thread.start()
        return render.snapshot()

    def cancel(self) -> RenderJob | None:
        if self._render is None or not self.is_busy():
            return None
        self._render.update(cancelling=True)
        self._render.task.cancel()
        return self._render.snapshot()

    def wait(self, timeout_s: float | None = None) -> None:
        if self._thread is not None:
            self._thread.join(timeout_s)

    def shutdown(self) -> None:
        if self.is_busy() and self._render is not None:
            self._render.task.cancel()

    def _run(self, render: _Render) -> None:
        try:
            render.partial.parent.mkdir(parents=True, exist_ok=True)
            render.task.run(render.on_event)
            render.finish("completed", video=self._store(render))
        except GenerationCancelled:
            render.finish("cancelled")
        except EngineError as error:
            logger.warning("Rendu 3D échoué : %s %s", error.code, error.params)
            render.finish("failed", error=CompatibilityReason(code=error.code, params=error.params))
        except Exception as error:  # noqa: BLE001 - l'interface doit toujours recevoir un état final
            logger.exception("Erreur inattendue pendant le rendu 3D")
            render.finish("failed", error=CompatibilityReason(code="UNEXPECTED_ERROR", params={"detail": str(error)[:300]}))
        finally:
            render.partial.unlink(missing_ok=True)

    def _store(self, render: _Render) -> Video:
        if not render.partial.is_file() or render.partial.stat().st_size == 0:
            raise EngineError("NO_OUTPUT")
        info, install = render.snapshot(), read_install()
        target = videos.video_path(info.id)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(render.partial, target)
        video = Video(
            id=info.id,
            source="blender",
            scene_id=info.scene_id,
            title=info.scene_name,
            quality=info.quality,
            model_id=MODEL_ID,
            model_name=f"Blender {install.blender} · EEVEE" if install else "Blender · EEVEE",
            width=info.width,
            height=info.height,
            frames=info.total_frames,
            fps=render.plan.fps,
            steps=render.plan.samples,
            size_bytes=target.stat().st_size,
            generation_s=round(time.monotonic() - render.started, 1),
            created_at=datetime.now(timezone.utc),
        )
        videos.add_video(video)
        return video


def measured_seconds_per_frame(width: int, height: int, quality: Quality) -> float | None:
    """Durée moyenne par image des derniers rendus faits ici à cette taille et cette qualité. None si aucun."""
    times = [
        video.generation_s / video.frames
        for video in videos.list_videos()
        if video.source == "blender"
        and video.sound is None  # une vidéo sonorisée n'est pas un nouveau rendu
        and video.quality == quality
        and {video.width, video.height} == {width, height}
        and video.frames
    ]
    return statistics.mean(times[:5]) if times else None


_manager: RenderManager | None = None
_manager_lock = threading.Lock()


def get_render_manager() -> RenderManager:
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = RenderManager()
        return _manager


def set_render_manager(manager: RenderManager | None) -> None:
    """Pour les tests."""
    global _manager
    with _manager_lock:
        _manager = manager
