"""Configuration du backend AMINA IA, lue depuis les variables d'environnement.

Variables reconnues :
    AMINA_HOST             Adresse d'écoute (défaut 127.0.0.1 : jamais exposé au réseau).
    AMINA_PORT             Port d'écoute (défaut 8100).
    AMINA_ALLOWED_ORIGINS  Origines CORS autorisées, séparées par des virgules.
    AMINA_DATA_DIR         Dossier des données locales : base des projets, puis modèles et vidéos
                           (défaut : AMINA-IA/data). Sert aussi à mesurer l'espace disque.
    AMINA_COMFYUI_URL      Adresse locale où AMINA démarre ComfyUI (défaut http://127.0.0.1:8188, ou un autre port s'il est pris).
    AMINA_ENGINE_DIR       Dossier des programmes installés depuis AMINA : PyTorch et ComfyUI, Blender, Pocket TTS, PyAV
                           (défaut : AMINA-IA/engine).
    AMINA_MODELS_DIR       Dossier des modèles IA téléchargés. S'il est défini, il remplace le réglage de l'interface.
    AMINA_HF_ENDPOINT      Source des téléchargements (défaut https://huggingface.co). HTTP n'est accepté qu'en local
                           (utilisé par les tests).
"""

from __future__ import annotations

import os
import socket
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

APP_NAME = "AMINA IA"
APP_VERSION = "0.8.0"
API_VERSION = "1"

PROJECT_ROOT = Path(__file__).resolve().parents[3]

# Interface web en développement, puis application de bureau Tauri (WebView2 sous Windows, WebKit ailleurs).
_DEFAULT_ORIGINS = "http://localhost:3100,http://127.0.0.1:3100,http://tauri.localhost,tauri://localhost"


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _available_port(preferred: int) -> int:
    """`preferred` s'il est libre, sinon un port choisi par Windows : un autre logiciel, ou un autre utilisateur, peut l'occuper."""
    for port in (preferred, 0):
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
            return probe.getsockname()[1]
    return preferred


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8100
    allowed_origins: list[str] = field(default_factory=lambda: _split_csv(_DEFAULT_ORIGINS))
    data_dir: Path = PROJECT_ROOT / "data"
    comfyui_url: str = "http://127.0.0.1:8188"
    engine_dir: Path = PROJECT_ROOT / "engine"
    hardware_cache_seconds: float = 30.0
    models_dir_override: Path | None = None
    hf_endpoint: str = "https://huggingface.co"

    @property
    def database_path(self) -> Path:
        return self.data_dir / "amina.db"


@lru_cache
def get_settings() -> Settings:
    return Settings(
        host=os.environ.get("AMINA_HOST", "127.0.0.1"),
        port=int(os.environ.get("AMINA_PORT", "8100")),
        allowed_origins=_split_csv(os.environ.get("AMINA_ALLOWED_ORIGINS", _DEFAULT_ORIGINS)),
        data_dir=Path(os.environ.get("AMINA_DATA_DIR", str(PROJECT_ROOT / "data"))).expanduser(),
        comfyui_url=os.environ.get("AMINA_COMFYUI_URL", f"http://127.0.0.1:{_available_port(8188)}").rstrip("/"),
        engine_dir=Path(os.environ.get("AMINA_ENGINE_DIR", str(PROJECT_ROOT / "engine"))).expanduser(),
        models_dir_override=Path(models_dir).expanduser() if (models_dir := os.environ.get("AMINA_MODELS_DIR")) else None,
        hf_endpoint=os.environ.get("AMINA_HF_ENDPOINT", "https://huggingface.co").rstrip("/"),
    )
