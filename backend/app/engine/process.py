"""Cycle de vie de ComfyUI : démarrage à la demande, surveillance et arrêt.

ComfyUI (GPL-3.0) tourne dans un processus séparé, avec son propre environnement Python. Il n'écoute que sur
127.0.0.1, sans nœuds tiers ni accès Internet (`--offline`). AMINA communique avec lui par son API HTTP locale.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import IO
from urllib.parse import urlsplit

from app.core.config import get_settings
from app.engine.errors import EngineError, GenerationCancelled
from app.engine.install import comfyui_dir, engine_python, is_installed
from app.engine.win_job import KillOnCloseJob

START_TIMEOUT_S = 300.0
LOCAL_HOSTS = ("127.0.0.1", "localhost")
_ANSI_COLORS = re.compile(r"\x1b\[[0-9;]*m")


def engine_data_dir() -> Path:
    return get_settings().data_dir / "engine"


def engine_output_dir() -> Path:
    return engine_data_dir() / "output"


def log_path() -> Path:
    return get_settings().data_dir / "logs" / "comfyui.log"


def log_tail(lines: int = 3, max_chars: int = 400) -> str:
    """Dernières lignes du journal de ComfyUI, pour expliquer un échec."""
    try:
        text = log_path().read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    kept = [line.strip() for line in _ANSI_COLORS.sub("", text).splitlines() if line.strip()][-lines:]
    return " | ".join(kept)[-max_chars:]


def build_command(port: int, models_dir: Path, data: Path | None = None) -> list[str]:
    """`data` : dossier de travail de ComfyUI, celui d'AMINA par défaut."""
    data = data or engine_data_dir()
    return [
        str(engine_python()),
        "main.py",
        "--listen", "127.0.0.1",
        "--port", str(port),
        "--offline",
        "--disable-all-custom-nodes",
        "--disable-auto-launch",
        "--disable-product-tips",
        "--disable-metadata",
        "--models-directory", str(models_dir),
        "--output-directory", str(data / "output"),
        "--input-directory", str(data / "input"),
        "--temp-directory", str(data / "temp"),
        "--user-directory", str(data / "user"),
    ]  # fmt: skip


def _environment() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith(("PYTHON", "__PYVENV", "VIRTUAL_ENV"))}
    env.update(PYTHONUTF8="1", PYTHONUNBUFFERED="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    return env


class ComfyEngine:
    """Le processus ComfyUI d'AMINA. Un seul à la fois."""

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or get_settings().comfyui_url).rstrip("/")
        self._process: subprocess.Popen[bytes] | None = None
        self._job: KillOnCloseJob | None = None
        self._log: IO[bytes] | None = None
        self._models_dir: Path | None = None
        self._lock = threading.RLock()

    def responds(self, timeout_s: float = 1.0) -> bool:
        try:
            with urllib.request.urlopen(f"{self.base_url}/system_stats", timeout=timeout_s) as response:  # noqa: S310
                return response.status == 200 and "system" in json.load(response)
        except (urllib.error.URLError, OSError, ValueError):
            return False

    def is_running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def ensure_running(self, models_dir: Path, cancel: threading.Event) -> None:
        """Démarre ComfyUI si besoin et attend qu'il réponde. Lève EngineError ou GenerationCancelled."""
        with self._lock:
            if self.is_running() and self._models_dir == models_dir and self.responds():
                return
            self.stop()
            parts = urlsplit(self.base_url)
            if parts.scheme != "http" or parts.hostname not in LOCAL_HOSTS:
                raise EngineError("ENGINE_URL_NOT_LOCAL", url=self.base_url)
            if not is_installed():
                raise EngineError("ENGINE_NOT_INSTALLED")
            if self.responds():
                # Un autre ComfyUI occupe déjà ce port : on n'y touche pas.
                raise EngineError("ENGINE_PORT_IN_USE", url=self.base_url)
            self._start(parts.port or 80, models_dir)
            self._wait_until_ready(cancel)

    def _start(self, port: int, models_dir: Path) -> None:
        for name in ("output", "input", "temp", "user"):
            (engine_data_dir() / name).mkdir(parents=True, exist_ok=True)
        models_dir.mkdir(parents=True, exist_ok=True)
        log_path().parent.mkdir(parents=True, exist_ok=True)
        self._log = log_path().open("wb")
        try:
            self._process = subprocess.Popen(  # noqa: S603
                build_command(port, models_dir),
                cwd=comfyui_dir(),
                env=_environment(),
                stdin=subprocess.DEVNULL,
                stdout=self._log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self._job = KillOnCloseJob(self._process)
        except OSError as error:
            self.stop()
            raise EngineError("ENGINE_START_FAILED", detail=str(error)) from error
        self._models_dir = models_dir

    def _wait_until_ready(self, cancel: threading.Event) -> None:
        deadline = time.monotonic() + START_TIMEOUT_S
        while time.monotonic() < deadline:
            if cancel.is_set():
                self.stop()
                raise GenerationCancelled
            if not self.is_running():
                detail = log_tail()
                self.stop()
                raise EngineError("ENGINE_START_FAILED", detail=detail)
            if self.responds():
                return
            time.sleep(0.4)
        self.stop()
        raise EngineError("ENGINE_START_TIMEOUT", seconds=START_TIMEOUT_S)

    def stop(self) -> None:
        with self._lock:
            process, self._process = self._process, None
            job, self._job = self._job, None
            if job is not None:
                job.close()
            if process is not None:
                if process.poll() is None:
                    process.kill()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    pass
            if self._log is not None:
                self._log.close()
                self._log = None
            self._models_dir = None
