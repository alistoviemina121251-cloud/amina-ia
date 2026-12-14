"""Essais avec les VRAIS programmes : Pocket TTS, FFmpeg (PyAV) et les voix téléchargées. Aucun téléchargement.

Lents (environ deux minutes), ils ne tournent que sur demande :
    $env:AMINA_TEST_AUDIO = "1"; .\\.venv\\Scripts\\python.exe -m pytest tests/test_audio_real.py
"""

from __future__ import annotations

import math
import os
import random
import wave
from array import array
from pathlib import Path

import pytest

from app.audio import media, pocket, voice_track
from app.audio.catalog import TESTED_LANGUAGES, get_audio_model, voice_model_id, voices_for
from app.core.config import PROJECT_ROOT
from app.engine.errors import EngineError
from app.engine.program import Runner
from app.services import model_manager

pytestmark = pytest.mark.skipif(os.environ.get("AMINA_TEST_AUDIO") != "1", reason="Définir AMINA_TEST_AUDIO=1 pour lancer la vraie synthèse")

MODELS = PROJECT_ROOT / "data" / "models"
ENGINE = PROJECT_ROOT / "engine"
SENTENCES = {"fr": "Bonjour, je m'appelle Amina et je lis ce texte.", "en": "Hello, my name is Amina and I am reading this text."}


@pytest.fixture(autouse=True)
def real_programs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(pocket, "voice_dir", lambda: ENGINE / "voice")
    monkeypatch.setattr(media, "engine_python", lambda: ENGINE / ".venv" / "Scripts" / "python.exe")
    monkeypatch.setattr(media, "is_installed", lambda: True)
    monkeypatch.setattr(media, "is_ready", lambda: True)
    monkeypatch.setattr(media, "work_dir", lambda: tmp_path / "travail")
    assert pocket.read_install(), "Lancez scripts/setup-voice.ps1"


def _duration(path: Path) -> float:
    with wave.open(str(path)) as source:
        return source.getnframes() / source.getframerate()


@pytest.mark.parametrize(("language", "voice"), [(lang, voice.id) for lang in TESTED_LANGUAGES for voice in voices_for(lang)])
def test_every_tested_voice_speaks(tmp_path: Path, language: str, voice: str) -> None:
    if not model_manager.is_installed(MODELS, get_audio_model(voice_model_id(language))):
        pytest.skip(f"voix {language} non téléchargée")
    output = tmp_path / "été.wav"
    heard: list[float] = []
    pocket.Speaker(language, MODELS, tmp_path, Runner()).speak(SENTENCES[language], voice, output, 3, heard.append)
    assert 1.5 < _duration(output) < 8
    assert heard and heard[-1] == pytest.approx(_duration(output), abs=0.5), "la progression annoncée suit la durée réelle"
    assert max(voice_track.waveform(voice_track.read_wav(output))) > 0.05, "la voix est audible"


def _tone(path: Path, seconds: float, frequency: float, rate: int = 24000) -> Path:
    samples = array("h", (int(9000 * math.sin(2 * math.pi * frequency * i / rate)) for i in range(int(seconds * rate))))
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples.tobytes())
    return path


def _crossings(path: Path) -> float:
    """Fréquence dominante d'un son pur, d'après ses passages par zéro."""
    with wave.open(str(path)) as source:
        samples = array("h", source.readframes(source.getnframes()))[:: source.getnchannels()]
        rate = source.getframerate()
    middle = samples[len(samples) // 4 : 3 * len(samples) // 4]
    crossings = sum(1 for a, b in zip(middle, middle[1:]) if (a < 0) != (b < 0))
    return crossings / 2 / (len(middle) / rate)


def test_speed_changes_duration_but_not_pitch(tmp_path: Path) -> None:
    source, output = _tone(tmp_path / "la.wav", 4, 440), tmp_path / "rapide.wav"
    events: list[dict] = []
    job = {"operation": "convert", "input": str(source), "output": str(output), "channels": 1, "sample_rate": 24000, "speed": 1.25}
    media.run(job, Runner(), events.append)
    assert _duration(output) == pytest.approx(3.2, abs=0.1)
    assert _crossings(output) == pytest.approx(440, rel=0.02)
    assert events[-1]["duration_s"] == pytest.approx(_duration(output), abs=0.01)


def test_sound_is_cut_trimmed_and_cleaned_of_infrasound(tmp_path: Path) -> None:
    rate = 44100
    noise = random.Random(1)
    rumble = (0.6 * math.sin(2 * math.pi * 5 * i / rate) + (0.05 * noise.uniform(-1, 1) if i < 3 * rate else 0) for i in range(6 * rate))
    samples = array("h", (int(32000 * value) for value in rumble))
    source = tmp_path / "grondement.wav"
    with wave.open(str(source), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples.tobytes())
    output = tmp_path / "propre.wav"
    job = {"operation": "convert", "input": str(source), "output": str(output), "channels": 2, "sample_rate": rate}
    media.run({**job, "high_pass_hz": 30, "max_s": 5, "trim_end": True, "normalize": True, "fade_out_s": 0.2}, Runner())
    assert 2.9 < _duration(output) < 3.6, "le silence final est retiré"
    assert _crossings(output) > 1000, "le grondement à 5 Hz ne domine plus"


@pytest.fixture
def video(tmp_path: Path) -> Path:
    """Petite vidéo H.264 de 2 s, créée par le Python du moteur."""
    import subprocess

    path = tmp_path / "vidéo.mp4"
    script = (
        "import av, numpy as np, sys\n"
        "out = av.open(sys.argv[1], 'w'); s = out.add_stream('libx264', rate=24)\n"
        "s.codec_context.width, s.codec_context.height, s.codec_context.pix_fmt = 320, 180, 'yuv420p'\n"
        "for i in range(48):\n"
        "    f = av.VideoFrame.from_ndarray(np.full((180, 320, 3), i * 5, dtype=np.uint8), format='rgb24')\n"
        "    out.mux(s.encode(f))\n"
        "out.mux(s.encode(None)); out.close()\n"
    )
    subprocess.run([str(ENGINE / ".venv/Scripts/python.exe"), "-c", script, str(path)], check=True)  # noqa: S603
    return path


@pytest.mark.parametrize(
    ("fit", "start", "loop", "frames", "reencoded"),
    [("video", 1, False, 48, False), ("freeze", 1, False, 96, True), ("loop", 1, False, 96, True), ("loop", 0, True, 48, False)],
)
def test_mix_length_follows_the_chosen_option(
    tmp_path: Path, video: Path, fit: str, start: float, loop: bool, frames: int, reencoded: bool
) -> None:
    sound, output = _tone(tmp_path / "la.wav", 3, 440), tmp_path / "résultat.mp4"
    track = {"path": str(sound), "start_s": start, "volume": 1, "loop": loop, "fade_in_s": 0.1, "fade_out_s": 0.1}
    events: list[dict] = []
    media.run(
        {"operation": "mix", "video": str(video), "output": str(output), "fit": fit, "max_s": 600, "tracks": [track]},
        Runner(),
        events.append,
    )
    result = events[-1]
    assert (result["event"], result["frames"], result["reencoded"]) == ("video", frames, reencoded)
    assert output.stat().st_size > 1000


def test_unreadable_video_is_reported(tmp_path: Path) -> None:
    broken = tmp_path / "cassée.mp4"
    broken.write_bytes(b"pas une video")
    track = {"path": str(_tone(tmp_path / "la.wav", 1, 440)), "start_s": 0, "volume": 1}
    with pytest.raises(EngineError, match="AUDIO_FAILED") as error:
        media.run(
            {"operation": "mix", "video": str(broken), "output": str(tmp_path / "x.mp4"), "fit": "video", "max_s": 600, "tracks": [track]},
            Runner(),
        )
    assert "Invalid" in str(error.value.params["detail"])
