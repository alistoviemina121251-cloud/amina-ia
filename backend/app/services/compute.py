"""Un seul calcul lourd à la fois : génération IA, rendu 3D, audio et montage se partagent le processeur, la carte
graphique et la mémoire."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

from app.audio.jobs import get_audio_manager
from app.engine.errors import EngineError
from app.montage.jobs import get_montage_manager
from app.services.generation import get_generation_manager
from app.three_d.blender import build_worker
from app.three_d.renders import get_render_manager

BUSY_CODES = ("GENERATION_RUNNING", "RENDER_RUNNING", "AUDIO_RUNNING", "MONTAGE_RUNNING")

_lock = threading.Lock()


@contextmanager
def exclusive_compute() -> Iterator[None]:
    """Garantit qu'aucun autre calcul ne tourne ni ne démarre pendant le lancement. Libère la mémoire de l'aperçu 3D."""
    managers = get_generation_manager(), get_render_manager(), get_audio_manager(), get_montage_manager()
    with _lock:
        for code, manager in zip(BUSY_CODES, managers, strict=True):
            if manager.is_busy():
                raise EngineError(code)
        build_worker.stop()
        yield
