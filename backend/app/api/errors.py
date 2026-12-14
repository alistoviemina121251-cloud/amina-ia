"""Erreurs de l'API au format stable {code, params}, traduites par l'interface."""

from __future__ import annotations

from fastapi import HTTPException


def api_error(status_code: int, code: str, **params: object) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "params": params})
