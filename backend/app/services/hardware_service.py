"""Accès au diagnostic matériel avec un petit cache (la détection lance nvidia-smi)."""

from __future__ import annotations

import threading
import time

from app.core.config import get_settings
from app.hardware.detector import detect_hardware
from app.schemas.hardware import HardwareReport

_lock = threading.Lock()
_cached: tuple[float, HardwareReport] | None = None


def get_hardware_report(refresh: bool = False) -> HardwareReport:
    global _cached
    settings = get_settings()
    with _lock:
        now = time.monotonic()
        if not refresh and _cached is not None and now - _cached[0] < settings.hardware_cache_seconds:
            return _cached[1]
        report = detect_hardware(settings.data_dir)
        _cached = (now, report)
        return report
