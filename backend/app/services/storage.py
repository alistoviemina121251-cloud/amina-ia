"""Emplacement des modèles IA téléchargés et espace disque disponible.

Ordre de priorité : variable AMINA_MODELS_DIR, puis dossier choisi dans l'interface, puis `data/models`.
Le dossier suit l'organisation de ComfyUI (diffusion_models, text_encoders, vae, ...) pour être branché
directement sur le moteur par ses options de lancement.
"""

from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from typing import Literal

from app.core.config import get_settings
from app.core.database import connect
from app.schemas.manager import StorageInfo

_KEY = "models_dir"
RESERVE_BYTES = 2 * 1024**3  # toujours laisser 2 Gio libres pour Windows


class StorageError(Exception):
    def __init__(self, code: str, **params: str | float) -> None:
        super().__init__(code)
        self.code = code
        self.params = params


def default_models_dir() -> Path:
    return get_settings().data_dir / "models"


def _stored_models_dir() -> str | None:
    with connect() as connection:
        row = connection.execute("SELECT value_json FROM settings WHERE key = ?", (_KEY,)).fetchone()
    return json.loads(row["value_json"]) if row else None


def models_dir_source() -> Literal["env", "custom", "default"]:
    if get_settings().models_dir_override is not None:
        return "env"
    return "custom" if _stored_models_dir() else "default"


def get_models_dir() -> Path:
    override = get_settings().models_dir_override
    if override is not None:
        return override
    stored = _stored_models_dir()
    return Path(stored) if stored else default_models_dir()


def disk_usage(path: Path) -> shutil._ntuple_diskusage:
    """Espace du disque qui contient `path`, même si le dossier n'existe pas encore."""
    probe = path
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    return shutil.disk_usage(probe)


def storage_info() -> StorageInfo:
    models_dir = get_models_dir()
    usage = disk_usage(models_dir)
    return StorageInfo(
        models_dir=str(models_dir),
        default_models_dir=str(default_models_dir()),
        source=models_dir_source(),
        free_bytes=usage.free,
        total_bytes=usage.total,
        reserve_bytes=RESERVE_BYTES,
    )


def set_models_dir(value: str | None) -> Path:
    """Change le dossier des modèles. Les fichiers déjà téléchargés ne sont pas déplacés."""
    if get_settings().models_dir_override is not None:
        raise StorageError("MODELS_DIR_LOCKED")

    if value is None or not value.strip():
        with connect() as connection:
            connection.execute("DELETE FROM settings WHERE key = ?", (_KEY,))
        return default_models_dir()

    path = Path(value.strip()).expanduser()
    if not path.is_absolute():
        raise StorageError("PATH_NOT_ABSOLUTE")
    if not Path(path.anchor).exists():
        raise StorageError("DRIVE_NOT_FOUND", drive=path.anchor)
    path = path.resolve()
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / f".amina-write-test-{uuid.uuid4().hex}"
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as error:
        raise StorageError("PATH_NOT_WRITABLE", detail=error.strerror or str(error)) from error

    with connect() as connection:
        connection.execute(
            "INSERT INTO settings (key, value_json) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json",
            (_KEY, json.dumps(str(path))),
        )
    return path
