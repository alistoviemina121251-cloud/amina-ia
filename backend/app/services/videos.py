"""Vidéos produites : fichiers MP4 dans `data/outputs`, description dans SQLite."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from app.core.config import get_settings
from app.core.database import connect
from app.schemas.generation import Video
from app.services import files


def outputs_dir() -> Path:
    return get_settings().data_dir / "outputs"


def video_path(video_id: str) -> Path:
    return outputs_dir() / f"{video_id}.mp4"


def _from_row(row: sqlite3.Row) -> Video:
    return Video.model_validate(json.loads(row["data_json"]))


def add_video(video: Video) -> None:
    with connect() as connection:
        connection.execute(
            "INSERT INTO videos (id, project_id, data_json, created_at) VALUES (?, ?, ?, ?)",
            (video.id, video.project_id, video.model_dump_json(), _iso(video.created_at)),
        )


def _iso(value: datetime) -> str:
    return value.isoformat()


def list_videos(project_id: str | None = None) -> list[Video]:
    """Vidéos de la plus récente à la plus ancienne. Celles dont le fichier a disparu sont ignorées."""
    query, args = "SELECT * FROM videos", ()
    if project_id is not None:
        query, args = f"{query} WHERE project_id = ?", (project_id,)
    with connect() as connection:
        rows = connection.execute(f"{query} ORDER BY created_at DESC", args).fetchall()
    return [video for video in map(_from_row, rows) if video_path(video.id).is_file()]


def get_video(video_id: str) -> Video | None:
    with connect() as connection:
        row = connection.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
    return _from_row(row) if row else None


def reveal_video(video_id: str) -> bool:
    """Ouvre l'explorateur de fichiers sur la vidéo."""
    if get_video(video_id) is None or not (path := video_path(video_id).resolve()).is_file():
        return False
    files.reveal(path)
    return True


def delete_video(video_id: str) -> bool:
    if get_video(video_id) is None:
        return False
    video_path(video_id).unlink(missing_ok=True)
    with connect() as connection:
        connection.execute("DELETE FROM videos WHERE id = ?", (video_id,))
    return True
