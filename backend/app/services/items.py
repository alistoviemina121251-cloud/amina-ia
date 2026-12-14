"""Éléments modifiables enregistrés localement (SQLite) : personnages, scènes et montages."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone

from pydantic import BaseModel

from app.core.database import connect


class ItemStore[Input: BaseModel, Item: BaseModel]:
    """Table (id, name, spec_json, thumbnail, created_at, updated_at)."""

    def __init__(self, table: str, item: type[Item]) -> None:
        self._table, self._item = table, item  # `table` est une constante du code, jamais une saisie

    def _from_row(self, row: sqlite3.Row) -> Item:
        return self._item.model_validate({**dict(row), "spec": json.loads(row["spec_json"])})

    def all(self) -> list[Item]:
        with connect() as connection:
            rows = connection.execute(f"SELECT * FROM {self._table} ORDER BY updated_at DESC").fetchall()  # noqa: S608
        return [self._from_row(row) for row in rows]

    def get(self, item_id: str) -> Item | None:
        with connect() as connection:
            row = connection.execute(f"SELECT * FROM {self._table} WHERE id = ?", (item_id,)).fetchone()  # noqa: S608
        return self._from_row(row) if row else None

    def create(self, data: Input) -> Item:
        item_id, now = uuid.uuid4().hex, datetime.now(timezone.utc).isoformat()
        with connect() as connection:
            connection.execute(
                f"INSERT INTO {self._table} (id, name, spec_json, thumbnail, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",  # noqa: S608
                (item_id, data.name.strip(), data.spec.model_dump_json(), data.thumbnail, now, now),  # type: ignore[attr-defined]
            )
        item = self.get(item_id)
        assert item is not None
        return item

    def update(self, item_id: str, data: Input) -> Item | None:
        now = datetime.now(timezone.utc).isoformat()
        with connect() as connection:
            connection.execute(
                f"UPDATE {self._table} SET name = ?, spec_json = ?, thumbnail = ?, updated_at = ? WHERE id = ?",  # noqa: S608
                (data.name.strip(), data.spec.model_dump_json(), data.thumbnail, now, item_id),  # type: ignore[attr-defined]
            )
        return self.get(item_id)

    def delete(self, item_id: str) -> bool:
        with connect() as connection:
            return connection.execute(f"DELETE FROM {self._table} WHERE id = ?", (item_id,)).rowcount > 0  # noqa: S608
