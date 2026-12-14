"""Téléchargement réel des fichiers de modèles, un modèle à la fois, dans un fil d'exécution dédié.

La réception elle-même (reprise, vérification, coupures de réseau) est dans `fetch.py`.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlparse

from app.core.config import get_settings
from app.schemas.manager import DownloadFileProgress, DownloadJobInfo, FileState, JobState
from app.schemas.models import CompatibilityReason, DownloadableModel, ModelFile
from app.services.fetch import (
    CHUNK_SIZE,
    RETRY_DELAYS_S,
    DownloadCancelled,
    DownloadError,
    Fetcher,
    RemoteFile,
    error_detail,
    is_allowed_url,
    partial_path,
)


def file_url(endpoint: str, file: ModelFile) -> str:
    return f"{endpoint}/{file.repo}/resolve/{file.revision}/{quote(file.path)}"


def target_paths(models_dir: Path, file: ModelFile) -> tuple[Path, Path]:
    """Chemin final du fichier et chemin du téléchargement en cours (.part)."""
    target = models_dir / file.folder / file.filename
    return target, partial_path(target)


@dataclass
class _FileTask:
    file: ModelFile
    done_bytes: int = 0
    state: FileState = "pending"


@dataclass
class DownloadJob:
    model: DownloadableModel
    models_dir: Path
    tasks: list[_FileTask]
    state: JobState = "preparing"
    error: CompatibilityReason | None = None
    speed_bps: float | None = None
    current_file: str | None = None
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: datetime | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event)
    lock: threading.Lock = field(default_factory=threading.Lock)
    thread: threading.Thread | None = None

    @property
    def active(self) -> bool:
        return self.state in ("preparing", "downloading", "verifying")

    def snapshot(self) -> DownloadJobInfo:
        with self.lock:
            done = sum(task.done_bytes for task in self.tasks)
            total = sum(task.file.size_bytes for task in self.tasks)
            eta = (total - done) / self.speed_bps if self.speed_bps and self.active else None
            return DownloadJobInfo(
                model_id=self.model.id,
                model_name=self.model.name,
                state=self.state,
                files=[
                    DownloadFileProgress(
                        filename=task.file.filename,
                        role=task.file.role,
                        size_bytes=task.file.size_bytes,
                        done_bytes=task.done_bytes,
                        state=task.state,
                    )
                    for task in self.tasks
                ],
                done_bytes=done,
                total_bytes=total,
                speed_bps=self.speed_bps if self.active else None,
                eta_s=round(eta, 1) if eta is not None else None,
                current_file=self.current_file,
                error=self.error,
                started_at=self.started_at,
                finished_at=self.finished_at,
            )


class DownloadManager:
    def __init__(
        self,
        endpoint: str | None = None,
        *,
        chunk_size: int = CHUNK_SIZE,
        timeout_s: float = 30.0,
        retry_delays_s: tuple[float, ...] = RETRY_DELAYS_S,
    ) -> None:
        self.endpoint = (endpoint or get_settings().hf_endpoint).rstrip("/")
        self._fetcher = Fetcher(chunk_size=chunk_size, timeout_s=timeout_s, retry_delays_s=retry_delays_s)
        self._lock = threading.Lock()
        self._job: DownloadJob | None = None

    @property
    def job(self) -> DownloadJob | None:
        return self._job

    def is_busy(self) -> bool:
        return self._job is not None and self._job.active

    def start(self, model: DownloadableModel, models_dir: Path) -> DownloadJob:
        with self._lock:
            if self._job is not None and self._job.active:
                raise DownloadError("BUSY", model=self._job.model.name)
            if not is_allowed_url(self.endpoint):
                raise DownloadError("INSECURE_ENDPOINT", host=urlparse(self.endpoint).netloc)
            job = DownloadJob(model=model, models_dir=models_dir, tasks=[_FileTask(file) for file in model.files])
            job.thread = threading.Thread(target=self._run, args=(job,), name=f"amina-download-{model.id}", daemon=True)
            self._job = job
            job.thread.start()
            return job

    def cancel(self) -> DownloadJob | None:
        job = self._job
        if job is not None and job.active:
            job.cancel_event.set()
        return job

    def wait(self, timeout: float | None = None) -> None:
        """Attend la fin du téléchargement en cours (utilisé par les tests)."""
        job = self._job
        if job is not None and job.thread is not None:
            job.thread.join(timeout)

    # --- Exécution ---------------------------------------------------------------------

    def _run(self, job: DownloadJob) -> None:
        try:
            for task in job.tasks:
                self._download_file(job, task)
            with job.lock:
                job.state = "completed"
                job.current_file = None
        except DownloadCancelled:
            with job.lock:
                job.state = "cancelled"
        except DownloadError as error:
            with job.lock:
                job.state = "failed"
                job.error = error.as_reason()
        except Exception as error:  # noqa: BLE001 — un fil d'exécution ne doit jamais mourir en silence
            with job.lock:
                job.state = "failed"
                job.error = CompatibilityReason(code="UNEXPECTED_ERROR", params={"detail": error_detail(error)})
        finally:
            with job.lock:
                job.finished_at = datetime.now(timezone.utc)
                job.speed_bps = None

    def _download_file(self, job: DownloadJob, task: _FileTask) -> None:
        file = task.file
        target, _ = target_paths(job.models_dir, file)
        if target.exists() and target.stat().st_size == file.size_bytes:
            with job.lock:
                task.done_bytes = file.size_bytes
                task.state = "already_present"
            return

        def report(state: FileState, done_bytes: int, speed_bps: float | None) -> None:
            with job.lock:
                job.state = "verifying" if state in ("verifying", "done") else "downloading"
                job.current_file = file.filename
                task.state, task.done_bytes = state, done_bytes
                job.speed_bps = speed_bps

        remote = RemoteFile(file_url(self.endpoint, file), file.filename, file.size_bytes, file.sha256)
        self._fetcher.fetch(remote, target, job.cancel_event, report)


_manager: DownloadManager | None = None
_manager_lock = threading.Lock()


def get_download_manager() -> DownloadManager:
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = DownloadManager()
        return _manager


def set_download_manager(manager: DownloadManager | None) -> None:
    """Remplace le gestionnaire global (tests)."""
    global _manager
    with _manager_lock:
        _manager = manager
