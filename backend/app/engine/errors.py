"""Erreurs du moteur de génération : un code stable et des paramètres, traduits par l'interface."""

from __future__ import annotations


class EngineError(Exception):
    def __init__(self, code: str, **params: float | str) -> None:
        super().__init__(code)
        self.code = code
        self.params = params


class GenerationCancelled(Exception):
    """L'utilisateur a annulé la génération."""
