"""Blender, le moteur 3D (GPL-3.0) : un programme séparé, lancé sans fenêtre.

AMINA lui transmet chaque tâche en JSON et lit la progression réelle sur la sortie standard de Blender
(lignes « AMINA {json} »). Blender est installé dans `engine/blender/` depuis AMINA (`app/components`).
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import uuid
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, ValidationError

from app.core.config import PROJECT_ROOT, get_settings
from app.engine.errors import EngineError
from app.engine.program import Event, EventProgram, Runner, clean_environment

MARKER_NAME = "amina-blender.json"
SCRIPTS_DIR = PROJECT_ROOT / "engine" / "three_d"
SERVE = "--serve"


class BlenderInstall(BaseModel):
    """Version installée, écrite une fois le démarrage vérifié."""

    blender: str


def blender_dir() -> Path:
    return get_settings().engine_dir / "blender"


def blender_executable() -> Path:
    return blender_dir() / ("blender.exe" if os.name == "nt" else "blender")


def read_install() -> BlenderInstall | None:
    try:
        install = BlenderInstall.model_validate(json.loads((blender_dir() / MARKER_NAME).read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, ValidationError):
        return None
    return install if blender_executable().is_file() else None


def is_installed() -> bool:
    return read_install() is not None


def work_dir() -> Path:
    return get_settings().data_dir / "three_d"


def log_path() -> Path:
    return get_settings().data_dir / "logs" / "blender.log"


def build_command(argument: str) -> list[str]:
    """`argument` : un fichier de tâche, ou SERVE pour un Blender qui attend ses tâches."""
    return [
        str(blender_executable()),
        "--background",
        "--factory-startup",
        "--offline-mode",
        "--disable-autoexec",
        "--python-exit-code", "1",
        "--python", str(SCRIPTS_DIR / "amina_job.py"),
        "--", argument,
    ]  # fmt: skip


def _open(argument: str) -> EventProgram:
    return EventProgram(build_command(argument), failure_code="BLENDER_FAILED", log=log_path())


class BlenderTask:
    """Une tâche dans son propre Blender (rendu, export). `cancel()` peut venir d'un autre fil, même avant `run()`."""

    def __init__(self, job: dict[str, object]) -> None:
        self._job = job
        self._runner = Runner()

    def cancel(self) -> None:
        self._runner.cancel()

    def run(self, on_event: Callable[[Event], None] = lambda _: None) -> None:
        """Attend la fin de Blender. Lève EngineError en cas d'échec, GenerationCancelled après une annulation."""
        if not is_installed():
            raise EngineError("BLENDER_NOT_INSTALLED")
        jobs = work_dir() / "jobs"
        jobs.mkdir(parents=True, exist_ok=True)
        log_path().unlink(missing_ok=True)
        job_file = jobs / f"{uuid.uuid4().hex}.json"
        job_file.write_text(json.dumps(self._job, ensure_ascii=False), encoding="utf-8")
        try:
            program = self._runner.start(lambda: _open(str(job_file)))
            try:
                finished = program.follow(on_event)
            finally:
                program.close()
            self._runner.check()
            if not finished:
                raise program.failure()
        finally:
            job_file.unlink(missing_ok=True)


class BuildWorker:
    """Blender gardé ouvert pour construire les modèles de l'aperçu : il évite 2 à 3 s de démarrage à chaque modèle.

    Il se ferme après quelques minutes sans demande, et avant tout calcul lourd (voir `services/compute.py`).
    """

    IDLE_S = 180.0

    def __init__(self) -> None:
        self._process: EventProgram | None = None
        self._lock = threading.Lock()
        self._timer: threading.Timer | None = None

    def run(self, job: dict[str, object]) -> None:
        if not is_installed():
            raise EngineError("BLENDER_NOT_INSTALLED")
        with self._lock:
            self._stop_timer()
            if self._process is None or not self._process.running:
                self._release()
                log_path().unlink(missing_ok=True)
                self._process = _open(SERVE)
            try:
                self._process.send(job)
                finished = self._process.follow(lambda _: None)
            except OSError as error:
                finished, failure = False, EngineError("BLENDER_FAILED", detail=str(error))
            else:
                failure = self._process.failure()
            self._timer = threading.Timer(self.IDLE_S, self.stop)
            self._timer.daemon = True
            self._timer.start()
            if not finished:
                self._release()
                raise failure

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.running

    def stop(self) -> None:
        """Ferme Blender, après la construction en cours s'il y en a une."""
        with self._lock:
            self._stop_timer()
            self._release()

    def kill(self) -> None:
        """Arrêt immédiat, à la fermeture d'AMINA."""
        if self._process is not None:
            self._process.kill()

    def _stop_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _release(self) -> None:
        if self._process is not None:
            self._process.close()
            self._process = None


build_worker = BuildWorker()


def open_in_blender(path: Path) -> None:
    """Ouvre un fichier .blend dans la fenêtre de Blender, indépendante d'AMINA."""
    if not is_installed():
        raise EngineError("BLENDER_NOT_INSTALLED")
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    try:
        subprocess.Popen(  # noqa: S603
            [str(blender_executable()), str(path)],
            env=clean_environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
        )
    except OSError as error:
        raise EngineError("BLENDER_FAILED", detail=str(error)) from error
