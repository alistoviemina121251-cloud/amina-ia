"""Lancement : `python -m app` depuis le dossier backend (écoute sur 127.0.0.1 par défaut)."""

import uvicorn

from app.core.config import get_settings

if __name__ == "__main__":
    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.host, port=settings.port)
