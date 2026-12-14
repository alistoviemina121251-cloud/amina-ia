"""Programmes du moteur présents sur l'ordinateur : PyTorch, ComfyUI, FFmpeg, Blender, Pocket TTS.

Seuls ceux qu'AMINA a installés comptent (`app/components`) : une autre version déjà présente dans Windows n'est pas utilisée.
"""

from __future__ import annotations

import platform
import urllib.error
import urllib.request

from app.audio import media, pocket
from app.components.catalog import engine_packages
from app.core.config import APP_VERSION, get_settings
from app.engine.install import read_install
from app.hardware.detector import detect_torch
from app.schemas.settings import SystemInfo, ToolStatus
from app.services.storage import get_models_dir
from app.three_d import blender


def detect_ffmpeg() -> ToolStatus:
    """FFmpeg est utilisé par la bibliothèque PyAV, fournie avec le moteur de génération ou avec le composant « montage et son »."""
    version = media.component_version() or next(item["version"] for item in engine_packages() if item["name"] == "av")
    ready = media.is_ready()
    return ToolStatus(id="ffmpeg", found=ready, version=f"PyAV {version}" if ready else None)


def detect_blender() -> ToolStatus:
    """La version portable d'AMINA, la seule testée avec ses scripts. Un autre Blender installé n'est pas utilisé."""
    install = blender.read_install()
    return ToolStatus(id="blender", found=install is not None, version=install.blender if install else None)


def detect_voice() -> ToolStatus:
    install = pocket.read_install()
    return ToolStatus(id="pocket-tts", found=install is not None, version=install.pocket_tts if install else None)


def detect_pytorch() -> ToolStatus:
    installed, version = detect_torch()
    return ToolStatus(id="pytorch", found=installed, version=version)


def detect_comfyui(base_url: str, timeout_s: float = 0.6) -> ToolStatus:
    """Version installée dans `engine/`. L'adresse n'est donnée que si ComfyUI tourne (AMINA le démarre à la demande)."""
    install = read_install()
    if install is None:
        return ToolStatus(id="comfyui", found=False)
    running = False
    if base_url.startswith(("http://127.0.0.1", "http://localhost")):
        try:
            with urllib.request.urlopen(f"{base_url}/system_stats", timeout=timeout_s) as response:  # noqa: S310
                running = response.status == 200
        except (urllib.error.URLError, OSError, ValueError):
            pass
    return ToolStatus(id="comfyui", found=True, version=install.comfyui, detail=base_url if running else None)


def get_system_info() -> SystemInfo:
    settings = get_settings()
    return SystemInfo(
        app_version=APP_VERSION,
        python_version=platform.python_version(),
        data_dir=str(settings.data_dir),
        database_path=str(settings.database_path),
        models_dir=str(get_models_dir()),
        comfyui_url=settings.comfyui_url,
        tools=[detect_pytorch(), detect_comfyui(settings.comfyui_url), detect_ffmpeg(), detect_blender(), detect_voice()],
    )
