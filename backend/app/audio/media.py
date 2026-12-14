"""Traitement du son et des vidéos par FFmpeg (bibliothèque PyAV du moteur AMINA), dans un programme séparé.

Le script `engine/audio/amina_audio.py` a besoin de PyAV et de NumPy. Ils viennent du moteur de génération (`engine/.venv`)
s'il est installé, sinon du petit composant « montage et son » (`engine/media/`), qui ne demande aucune carte graphique.
"""

from __future__ import annotations

import json
import sys
import uuid
from collections.abc import Callable
from pathlib import Path

from app.core.config import PROJECT_ROOT, get_settings
from app.engine.errors import EngineError
from app.engine.install import engine_python, is_installed
from app.engine.program import Event, EventProgram, Runner

SCRIPT = PROJECT_ROOT / "engine" / "audio" / "amina_audio.py"
MARKER_NAME = "amina-media.json"
_WITH_PACKAGES = "import sys; sys.path.insert(0, sys.argv[1]); del sys.argv[:2]; "


def media_dir() -> Path:
    return get_settings().engine_dir / "media"


def component_version() -> str | None:
    """Version de PyAV du composant « montage et son », ou None s'il n'est pas installé."""
    try:
        return str(json.loads((media_dir() / MARKER_NAME).read_text(encoding="utf-8"))["pyav"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def is_ready() -> bool:
    return is_installed() or component_version() is not None


def check_command(packages: Path, code: str) -> list[str]:
    """Exécute `code` avec les bibliothèques du dossier `packages`."""
    return [sys.executable, "-I", "-X", "utf8", "-c", _WITH_PACKAGES + code, str(packages)]


def script_command(script: Path, job_file: Path) -> list[str]:
    """Lance un script FFmpeg d'AMINA avec le Python du moteur s'il est installé, sinon avec celui d'AMINA."""
    if is_installed():
        return [str(engine_python()), "-I", "-X", "utf8", "-u", str(script), str(job_file)]
    run_script = _WITH_PACKAGES + "import runpy; runpy.run_path(sys.argv[0], run_name='__main__')"
    return [sys.executable, "-I", "-X", "utf8", "-u", "-c", run_script, str(media_dir()), str(script), str(job_file)]


def work_dir() -> Path:
    return get_settings().data_dir / "audio"


def log_path() -> Path:
    return get_settings().data_dir / "logs" / "audio.log"


def build_command(job_file: Path) -> list[str]:
    return script_command(SCRIPT, job_file)


def run(job: dict[str, object], runner: Runner, on_event: Callable[[Event], None] = lambda _: None) -> None:
    """Exécute une opération (« convert » ou « mix ») et attend la fin. Lève EngineError en cas d'échec."""
    execute(build_command, job, runner, on_event, folder=work_dir(), failure_code="AUDIO_FAILED", log=log_path())


def execute(
    command: Callable[[Path], list[str]],
    job: dict[str, object],
    runner: Runner,
    on_event: Callable[[Event], None],
    *,
    folder: Path,
    failure_code: str,
    log: Path,
) -> None:
    """Lance un programme FFmpeg du moteur avec sa tâche au format JSON, et suit sa progression. Sert aussi au montage."""
    if not is_ready():
        raise EngineError("MEDIA_NOT_INSTALLED")
    folder.mkdir(parents=True, exist_ok=True)
    job_file = folder / f"{uuid.uuid4().hex}.json"
    job_file.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    try:
        program = runner.start(lambda: EventProgram(command(job_file), failure_code=failure_code, log=log))
        try:
            finished = program.follow(on_event)
        finally:
            program.close()
        runner.check()
        if not finished:
            raise program.failure()
    finally:
        job_file.unlink(missing_ok=True)
