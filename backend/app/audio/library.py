"""Sons produits : fichiers WAV dans `data/outputs/audio`, description dans SQLite."""

from __future__ import annotations

from pathlib import Path

from app.core.database import connect
from app.schemas.audio import AudioClip
from app.services import files
from app.services.videos import outputs_dir


def clip_path(clip_id: str) -> Path:
    return outputs_dir() / "audio" / f"{clip_id}.wav"


def add_clip(clip: AudioClip) -> None:
    with connect() as connection:
        connection.execute(
            "INSERT INTO audios (id, data_json, created_at) VALUES (?, ?, ?)",
            (clip.id, clip.model_dump_json(), clip.created_at.isoformat()),
        )


def list_clips() -> list[AudioClip]:
    """Sons du plus récent au plus ancien. Ceux dont le fichier a disparu sont ignorés."""
    with connect() as connection:
        rows = connection.execute("SELECT data_json FROM audios ORDER BY created_at DESC").fetchall()
    clips = (AudioClip.model_validate_json(row["data_json"]) for row in rows)
    return [clip for clip in clips if clip_path(clip.id).is_file()]


def get_clip(clip_id: str) -> AudioClip | None:
    with connect() as connection:
        row = connection.execute("SELECT data_json FROM audios WHERE id = ?", (clip_id,)).fetchone()
    if row is None or not clip_path(clip_id).is_file():
        return None
    return AudioClip.model_validate_json(row["data_json"])


def reveal_clip(clip_id: str) -> bool:
    """Ouvre l'explorateur de fichiers sur le son."""
    if get_clip(clip_id) is None:
        return False
    files.reveal(clip_path(clip_id).resolve())
    return True


def delete_clip(clip_id: str) -> bool:
    """Supprime le son. Les vidéos déjà sonorisées avec lui ne changent pas : elles contiennent leur propre piste."""
    if get_clip(clip_id) is None:
        return False
    clip_path(clip_id).unlink(missing_ok=True)
    with connect() as connection:
        connection.execute("DELETE FROM audios WHERE id = ?", (clip_id,))
    return True
