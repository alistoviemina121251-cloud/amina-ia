"""Assemblage des passages lus : même volume pour toutes les voix, silences, forme d'onde.

Écrit avec la bibliothèque standard : la voix fonctionne donc sans le moteur de génération (PyTorch, ComfyUI).
"""

from __future__ import annotations

import math
import sys
import wave
from array import array
from dataclasses import dataclass
from pathlib import Path

from app.audio.pocket import SAMPLE_RATE

FULL_SCALE = 32767
PEAK_LIMIT = 0.97
TARGET_LEVEL = 0.11  # niveau moyen de la parole, environ -19 dB
SPEECH_FLOOR = 0.05  # en dessous de cette part du maximum, c'est un silence : il ne compte pas dans le niveau moyen
PEAKS = 160


@dataclass(frozen=True)
class Placed:
    """Position d'un passage dans la piste finale, en secondes."""

    start_s: float
    end_s: float


def read_wav(path: Path) -> array[int]:
    with wave.open(str(path), "rb") as source:
        if (source.getnchannels(), source.getsampwidth(), source.getframerate()) != (1, 2, SAMPLE_RATE):
            raise ValueError(f"format audio inattendu : {path.name}")
        samples = array("h", source.readframes(source.getnframes()))
    if sys.byteorder == "big":
        samples.byteswap()
    return samples


def write_wav(path: Path, samples: array[int]) -> None:
    data = array("h", samples)
    if sys.byteorder == "big":
        data.byteswap()
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes(data.tobytes())


def _peak(samples: array[int]) -> int:
    return max(max(samples), -min(samples)) if samples else 0


def leveled(samples: array[int]) -> array[int]:
    """Ramène la voix au niveau commun, sans jamais saturer."""
    peak = _peak(samples)
    floor = SPEECH_FLOOR * peak
    speech = [sample * sample for sample in samples[::4] if sample > floor or sample < -floor]
    if not speech:
        return samples
    level = math.sqrt(sum(speech) / len(speech)) / FULL_SCALE
    gain = min(TARGET_LEVEL / level, PEAK_LIMIT * FULL_SCALE / peak)
    return array("h", (round(sample * gain) for sample in samples))


def assemble(passages: list[Path], output: Path, pause_s: float) -> list[Placed]:
    """Met les passages bout à bout dans `output`, séparés par `pause_s` secondes de silence."""
    track: array[int] = array("h")
    placed: list[Placed] = []
    silence = array("h", bytes(2 * round(pause_s * SAMPLE_RATE)))
    for index, path in enumerate(passages):
        if index:
            track.extend(silence)
        start = len(track)
        track.extend(leveled(read_wav(path)))
        placed.append(Placed(start / SAMPLE_RATE, len(track) / SAMPLE_RATE))
    write_wav(output, track)
    return placed


def waveform(samples: array[int], count: int = PEAKS) -> list[float]:
    """Amplitude maximale de chaque tranche, entre 0 et 1."""
    size = max(1, math.ceil(len(samples) / count))
    parts = (samples[start : start + size] for start in range(0, len(samples), size))
    return [round(_peak(part) / FULL_SCALE, 3) for part in parts]
