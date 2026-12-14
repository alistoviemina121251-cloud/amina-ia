"""Préférences de l'utilisateur, stockées dans la table `settings`."""

from __future__ import annotations

from app.core.database import connect
from app.schemas.settings import Preferences

_KEY = "preferences"


def get_preferences() -> Preferences:
    with connect() as connection:
        row = connection.execute("SELECT value_json FROM settings WHERE key = ?", (_KEY,)).fetchone()
    if row is None:
        return Preferences()
    return Preferences.model_validate_json(row["value_json"])


def save_preferences(preferences: Preferences) -> Preferences:
    with connect() as connection:
        connection.execute(
            "INSERT INTO settings (key, value_json) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json",
            (_KEY, preferences.model_dump_json()),
        )
    return preferences
