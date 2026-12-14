"""Programmes locaux lancés par AMINA (Blender, Pocket TTS, mixage) : sortie lue ligne par ligne, annulation.

Chaque programme s'arrête toujours avec AMINA (voir `win_job.py`). Son journal est gardé dans `data/logs/`.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
from collections import deque
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import TypeVar

from app.engine.errors import EngineError, GenerationCancelled
from app.engine.win_job import KillOnCloseJob

EVENT_PREFIX = "AMINA "

Event = dict[str, object]


def clean_environment(**extra: str) -> dict[str, str]:
    """Environnement sans les réglages du Python d'AMINA, qui perturberaient un autre Python."""
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith(("PYTHON", "__PYVENV", "VIRTUAL_ENV"))}
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1", **extra)
    return env


class Program:
    """Un programme sans fenêtre. `failure_code` : code d'erreur affiché par l'interface s'il échoue."""

    def __init__(
        self, command: Sequence[str], *, failure_code: str, log: Path, env: Mapping[str, str] | None = None, cwd: Path | None = None
    ) -> None:
        self.failure_code = failure_code
        self._tail: deque[str] = deque(maxlen=12)
        self._log = log
        log.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._popen = subprocess.Popen(  # noqa: S603
                list(command),
                env=dict(env) if env is not None else clean_environment(),
                cwd=cwd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self._guard = KillOnCloseJob(self._popen)  # type: ignore[arg-type]
        except OSError as error:
            raise EngineError(failure_code, detail=str(error)) from error

    @property
    def running(self) -> bool:
        return self._popen.poll() is None

    def write(self, text: str) -> None:
        assert self._popen.stdin is not None
        self._popen.stdin.write(text)
        self._popen.stdin.flush()

    def end_input(self) -> None:
        assert self._popen.stdin is not None
        self._popen.stdin.close()

    def lines(self) -> Iterator[str]:
        """Lignes de sortie, jusqu'à la fin du programme. Elles sont aussi écrites dans le journal."""
        assert self._popen.stdout is not None
        self._tail.clear()
        with self._log.open("a", encoding="utf-8") as log:
            for line in self._popen.stdout:
                log.write(line)
                if line.strip() and not line.startswith(EVENT_PREFIX):
                    self._tail.append(line.strip())
                yield line

    def succeeded(self) -> bool:
        """Attend la fin du programme. Vrai s'il s'est terminé normalement."""
        return self._popen.wait() == 0

    def failure(self) -> EngineError:
        """L'erreur à remonter : la ligne qui parle d'une erreur si elle existe, sinon la fin du journal."""
        lines = list(self._tail)
        errors = [line for line in lines if "error" in line.lower()]
        detail = (errors[-1] if errors else " | ".join(lines[-3:]))[-400:]
        return EngineError(self.failure_code, detail=detail or f"code {self._popen.poll()}")

    def kill(self) -> None:
        if self.running:
            self._popen.kill()

    def close(self) -> None:
        """Laisse le programme se fermer, puis libère tout."""
        assert self._popen.stdin is not None and self._popen.stdout is not None
        try:
            self._popen.stdin.close()
            self._popen.wait(10)
        except (OSError, subprocess.TimeoutExpired):
            self.kill()
            self._popen.wait()
        finally:
            self._popen.stdout.close()
            self._guard.close()


class EventProgram(Program):
    """Programme écrit pour AMINA : il annonce sa progression réelle par des lignes « AMINA {json} »."""

    def send(self, job: Mapping[str, object]) -> None:
        self.write(json.dumps(job) + "\n")  # ASCII : sans ambiguïté d'encodage avec l'autre Python

    def follow(self, on_event: Callable[[Event], None]) -> bool:
        """Transmet les événements jusqu'à la fin de la tâche. Faux si elle échoue ou si le programme s'arrête."""
        for line in self.lines():
            if not line.startswith(EVENT_PREFIX):
                continue
            event = json.loads(line[len(EVENT_PREFIX) :])
            if event["event"] == "done":
                return True
            if event["event"] == "failed":
                self._tail.append(event["detail"])
                return False
            on_event(event)
        return False


_P = TypeVar("_P", bound=Program)


class Runner:
    """Lance des programmes l'un après l'autre. `cancel()` peut venir d'un autre fil, même avant le premier."""

    def __init__(self) -> None:
        self._program: Program | None = None
        self._lock = threading.Lock()
        self.cancelled = threading.Event()

    def start(self, launch: Callable[[], _P]) -> _P:
        with self._lock:
            self.check()
            program = launch()
            self._program = program
            return program

    def check(self) -> None:
        if self.cancelled.is_set():
            raise GenerationCancelled

    def cancel(self) -> None:
        with self._lock:
            self.cancelled.set()
            if self._program is not None:
                self._program.kill()
