"""État d'installation du moteur de génération (dossier `engine/`, rempli par `app/components`)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from pydantic import BaseModel, ValidationError

from app.core.config import get_settings

MARKER_NAME = "amina-engine.json"


class EngineInstall(BaseModel):
    """Versions installées, écrites une fois CUDA et ComfyUI vérifiés."""

    comfyui: str
    torch: str


def comfyui_dir() -> Path:
    return get_settings().engine_dir / "comfyui"


def engine_python() -> Path:
    venv = get_settings().engine_dir / ".venv"
    return venv / "Scripts" / "python.exe" if os.name == "nt" else venv / "bin" / "python"


def read_install() -> EngineInstall | None:
    """Versions du moteur, ou None s'il n'est pas (entièrement) installé."""
    marker = get_settings().engine_dir / ".venv" / MARKER_NAME
    try:
        install = EngineInstall.model_validate(json.loads(marker.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, ValidationError):
        return None
    if not (comfyui_dir() / "main.py").is_file() or not engine_python().is_file():
        return None
    return install


def is_installed() -> bool:
    return read_install() is not None
