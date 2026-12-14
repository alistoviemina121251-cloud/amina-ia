"""Projets enregistrés localement (SQLite)."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone

from app.core.database import connect
from app.schemas.projects import Project, ProjectInput
from app.schemas.studio import GenerationRequest


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _from_row(row: sqlite3.Row) -> Project:
    return Project(
        id=row["id"],
        name=row["name"],
        universe=row["universe"],
        request=GenerationRequest.model_validate(json.loads(row["request_json"])),
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


def list_projects() -> list[Project]:
    with connect() as connection:
        rows = connection.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
    return [_from_row(row) for row in rows]


def get_project(project_id: str) -> Project | None:
    with connect() as connection:
        row = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return _from_row(row) if row else None


def create_project(data: ProjectInput) -> Project:
    project_id = uuid.uuid4().hex
    now = _now()
    with connect() as connection:
        connection.execute(
            "INSERT INTO projects (id, name, universe, request_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (project_id, data.name.strip(), data.universe, data.request.model_dump_json(), now, now),
        )
    project = get_project(project_id)
    assert project is not None
    return project


def update_project(project_id: str, data: ProjectInput) -> Project | None:
    with connect() as connection:
        cursor = connection.execute(
            "UPDATE projects SET name = ?, universe = ?, request_json = ?, updated_at = ? WHERE id = ?",
            (data.name.strip(), data.universe, data.request.model_dump_json(), _now(), project_id),
        )
        if cursor.rowcount == 0:
            return None
    return get_project(project_id)


def delete_project(project_id: str) -> bool:
    with connect() as connection:
        cursor = connection.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        return cursor.rowcount > 0
