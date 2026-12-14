"""Tâche longue calculée par des programmes locaux : une seule à la fois par gestionnaire, progression réelle, annulation.

Sert à l'audio et au montage. Le travail lui-même est une fonction qui reçoit la tâche et renvoie les champs du résultat.
"""

from __future__ import annotations

import logging
import shutil
import threading
import time
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from app.engine.errors import EngineError, GenerationCancelled
from app.engine.program import Runner
from app.schemas.models import CompatibilityReason

logger = logging.getLogger(__name__)


class Task[Info: BaseModel]:
    """État d'une tâche, partagé entre le fil de calcul et l'API.

    `info` a toujours les champs `id`, `state`, `cancelling`, `elapsed_s`, `finished_at` et `error`.
    """

    def __init__(self, info: Info, work_dir: Path) -> None:
        self.runner = Runner()
        self.lock = threading.Lock()
        self.started = time.monotonic()
        self.info: Any = info
        self.folder = work_dir / self.info.id

    @property
    def elapsed_s(self) -> float:
        return round(time.monotonic() - self.started, 1)

    def snapshot(self) -> Info:
        with self.lock:
            elapsed = self.info.elapsed_s if self.info.finished_at else self.elapsed_s
            return self.info.model_copy(update={"elapsed_s": elapsed}, deep=True)

    def update(self, **changes: object) -> None:
        with self.lock:
            self.info = self.info.model_copy(update=changes)

    def finish(self, state: str, **changes: object) -> None:
        self.update(state=state, elapsed_s=self.elapsed_s, finished_at=datetime.now(timezone.utc), **changes)


class TaskManager[Info: BaseModel]:
    """`busy_code` : erreur renvoyée si une tâche tourne déjà. `logs` : journaux vidés au début de chaque tâche."""

    def __init__(self, name: str, busy_code: str, logs: Callable[[], Sequence[Path]] = tuple) -> None:
        self._name, self._busy_code, self._logs = name, busy_code, logs
        self._task: Task[Info] | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @property
    def job(self) -> Info | None:
        return self._task.snapshot() if self._task else None

    def is_busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def cancel(self) -> Info | None:
        if self._task is None or not self.is_busy():
            return None
        self._task.update(cancelling=True)
        self._task.runner.cancel()
        return self._task.snapshot()

    def wait(self, timeout_s: float | None = None) -> None:
        if self._thread is not None:
            self._thread.join(timeout_s)

    def shutdown(self) -> None:
        if self.is_busy() and self._task is not None:
            self._task.runner.cancel()

    def _start(self, task: Task[Info], work: Callable[[Task[Info]], dict[str, object]]) -> Info:
        with self._lock:
            if self.is_busy():
                raise EngineError(self._busy_code)
            self._task = task
            self._thread = threading.Thread(target=self._run, args=(task, work), name=self._name, daemon=True)
            self._thread.start()
        return task.snapshot()

    def _run(self, task: Task[Info], work: Callable[[Task[Info]], dict[str, object]]) -> None:
        try:
            task.folder.mkdir(parents=True, exist_ok=True)
            for log in self._logs():
                log.unlink(missing_ok=True)
            result = work(task)
            task.finish("completed", step=task.info.total_steps, **result)
        except GenerationCancelled:
            task.finish("cancelled")
        except EngineError as error:
            logger.warning("Tâche %s échouée : %s %s", self._name, error.code, error.params)
            task.finish("failed", error=CompatibilityReason(code=error.code, params=error.params))
        except Exception as error:  # noqa: BLE001 - l'interface doit toujours recevoir un état final
            logger.exception("Erreur inattendue pendant une tâche %s", self._name)
            task.finish("failed", error=CompatibilityReason(code="UNEXPECTED_ERROR", params={"detail": str(error)[:300]}))
        finally:
            shutil.rmtree(task.folder, ignore_errors=True)
