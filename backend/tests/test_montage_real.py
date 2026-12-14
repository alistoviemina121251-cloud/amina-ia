"""Essais du montage avec le VRAI FFmpeg (PyAV) du moteur, sur de petites vidéos créées pour l'occasion. Aucun téléchargement.

Environ une minute, sur demande :
    $env:AMINA_TEST_MONTAGE = "1"; .\\.venv\\Scripts\\python.exe -m pytest tests/test_montage_real.py
"""

from __future__ import annotations

import json
import os
import subprocess
import textwrap
from pathlib import Path

import pytest

from app.audio import media
from app.core.config import PROJECT_ROOT
from app.engine.errors import EngineError
from app.engine.program import Runner
from app.montage import jobs
from app.montage.subtitles import to_ass
from app.schemas.montage import SubtitleCue, Subtitles

pytestmark = pytest.mark.skipif(os.environ.get("AMINA_TEST_MONTAGE") != "1", reason="Définir AMINA_TEST_MONTAGE=1 pour lancer le vrai montage")

PYTHON = PROJECT_ROOT / "engine" / ".venv" / "Scripts" / "python.exe"
BLACK, WHITE = 16, 235

# Vidéo unie dont la luminosité augmente de 2 à chaque image : on peut lire quelle image source est affichée.
MAKE = textwrap.dedent(
    """
    import sys, av, numpy as np
    from fractions import Fraction
    path, width, height, fps, frames, first, step, tone = sys.argv[1], *map(int, sys.argv[2:8]), float(sys.argv[8])
    with av.open(path, "w") as out:
        stream = out.add_stream("libx264", rate=fps, options={"crf": "4"})
        stream.codec_context.width, stream.codec_context.height, stream.codec_context.pix_fmt = width, height, "yuv420p"
        stream.codec_context.color_range = stream.codec_context.colorspace = 1
        sound = out.add_stream("aac", rate=48000) if tone else None
        if sound: sound.codec_context.layout = "stereo"
        for index in range(frames):
            data = np.full((height * 3 // 2, width), 128, np.uint8); data[:height] = first + step * index
            out.mux(stream.encode(av.VideoFrame.from_ndarray(data, format="yuv420p")))
        out.mux(stream.encode(None))
        if sound:
            t = np.arange(round(48000 * frames / fps)) / 48000
            wave = np.tile(0.3 * np.sin(2 * np.pi * tone * t), (2, 1)).astype(np.float32)
            for start in range(0, wave.shape[1], 1024):
                frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(wave[:, start:start + 1024]), format="fltp", layout="stereo")
                frame.sample_rate = 48000; frame.pts = start; out.mux(sound.encode(frame))
            out.mux(sound.encode(None))
    """
)

# Mesures sur le fichier final : luminosité moyenne de chaque image (tout le cadre et quelques zones) et niveau du son.
MEASURE = textwrap.dedent(
    """
    import sys, json, av, numpy as np
    with av.open(sys.argv[1]) as source:
        video = source.streams.video[0]; context = video.codec_context
        result = dict(width=context.width, height=context.height, fps=float(video.average_rate), codec=context.name, pix_fmt=context.pix_fmt,
            colours=[context.color_range, context.colorspace, context.color_primaries, context.color_trc], audio=[s.codec_context.name for s in source.streams.audio])
        frames = [f.to_ndarray(format="yuv420p")[: f.height].astype(float) for f in source.decode(video)]
    h, w = frames[0].shape
    area = lambda f, x, y: round(float(f[int(y*h)-3:int(y*h)+3, int(x*w)-3:int(x*w)+3].mean()), 1)
    result.update(mean=[round(float(f.mean()), 1) for f in frames], brightest=[float(f[int(h*.7):].max()) for f in frames],
        left=[area(f, .1, .5) for f in frames], centre=[area(f, .5, .5) for f in frames], right=[area(f, .9, .5) for f in frames], corner=[area(f, .03, .03) for f in frames], top=[area(f, .5, .04) for f in frames])
    if result["audio"]:
        with av.open(sys.argv[1]) as source:
            samples = np.concatenate([f.to_ndarray() for f in source.decode(audio=0)], axis=1)[0]
        result["level"] = [round(float(np.sqrt((samples[i:i+2400] ** 2).mean())), 3) for i in range(0, samples.size - 2400, 2400)]
    with open(sys.argv[1], "rb") as file: head = file.read(4096)
    result["streamable"] = b"moov" in head
    print(json.dumps(result))
    """
)


@pytest.fixture(autouse=True)
def real_program(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(media, "engine_python", lambda: PYTHON)
    monkeypatch.setattr(media, "is_installed", lambda: True)
    monkeypatch.setattr(media, "is_ready", lambda: True)


def _python(code: str, *arguments: object) -> str:
    done = subprocess.run([str(PYTHON), "-X", "utf8", "-c", code, *map(str, arguments)], capture_output=True, encoding="utf-8", timeout=120)
    assert done.returncode == 0, done.stderr[-1500:]
    return done.stdout


class Studio:
    def __init__(self, folder: Path) -> None:
        self.folder = folder / "Créations d'été, n°1"
        self.folder.mkdir()
        self.events: list[dict] = []

    def video(self, name: str, *, size: tuple[int, int] = (320, 180), fps: int = 24, frames: int = 48, first: int = 60, step: int = 0, tone: float = 0) -> dict:
        path = self.folder / f"{name}.mp4"
        _python(MAKE, path, *size, fps, frames, first, step, tone)
        return dict(path=str(path), start_s=0, frames=frames, fit="cover", focus=0.5, volume=1, has_audio=bool(tone), transition="cut", shared=0)

    def export(self, *clips: dict, size: tuple[int, int] = (320, 180), runner: Runner | None = None, **fields: object) -> dict:
        work = self.folder / "travail"
        work.mkdir(exist_ok=True)
        output = work / "montage.mp4"
        job = dict(folder=str(work), output=str(output), width=size[0], height=size[1], fps=24, clips=list(clips), tracks=[], opening_s=0, closing_s=0, subtitles=None)
        media.execute(
            jobs.build_command, {**job, **fields}, runner or Runner(), self.events.append, folder=work, failure_code="MONTAGE_FAILED", log=self.folder / "journal.log"
        )
        return json.loads(_python(MEASURE, output))


@pytest.fixture
def studio(tmp_path: Path) -> Studio:
    return Studio(tmp_path)


def test_cut_montage_is_a_standard_mp4(studio: Studio) -> None:
    result = studio.export(studio.video("a", first=60), studio.video("b", first=200, frames=24))
    assert (result["width"], result["height"], result["fps"], result["codec"], result["pix_fmt"]) == (320, 180, 24, "h264", "yuv420p")
    assert result["colours"] == [1, 1, 1, 1] and result["audio"] == [] and result["streamable"]
    assert len(result["mean"]) == 72
    assert result["mean"][47] == pytest.approx(60, abs=1.5) and result["mean"][48] == pytest.approx(200, abs=1.5), "coupe à l'image près"
    steps = [event["frame"] for event in studio.events if event["event"] == "frame"]
    assert steps[-1] == 72 and steps == sorted(steps), "la progression compte les images écrites"


def test_every_frame_rate_keeps_its_speed(studio: Studio) -> None:
    """Vidéo IA à 16 images/s dans un montage à 24 : chaque instant montre l'image attendue, la durée ne change pas."""
    clip = studio.video("ia", fps=16, frames=33, step=5, first=40)
    result = studio.export({**clip, "frames": 50})
    expected = [40 + 5 * min(32, int(index / 24 * 16 + 0.04)) for index in range(50)]
    assert result["mean"] == pytest.approx(expected, abs=1.6)


def test_extract_starts_at_the_exact_frame(studio: Studio) -> None:
    clip = studio.video("long", frames=120, step=1, first=50)
    result = studio.export({**clip, "start_s": 3.5, "frames": 24})
    assert result["mean"][0] == pytest.approx(50 + 84, abs=1.2) and result["mean"][-1] == pytest.approx(50 + 107, abs=1.2)
    early = studio.export({**clip, "start_s": 0.5, "frames": 12})
    assert early["mean"][0] == pytest.approx(62, abs=1.2)


def test_short_source_holds_its_last_frame(studio: Studio) -> None:
    result = studio.export({**studio.video("court", frames=10, step=10), "frames": 20})
    assert len(result["mean"]) == 20 and result["mean"][-1] == pytest.approx(150, abs=1.5)


@pytest.mark.parametrize("kind", ["fade", "black", "white", "wipe", "slide", "circle"])
def test_transitions(studio: Studio, kind: str) -> None:
    first, second = studio.video("a", first=60), studio.video("b", first=200)
    result = studio.export({**first, "transition": kind, "shared": 23}, second)
    assert len(result["mean"]) == 73
    middle = 48 - 23 + 11  # progression 12/24
    assert result["mean"][24] == pytest.approx(60, abs=1.5) and result["mean"][48] == pytest.approx(200, abs=1.5), "les deux côtés sont intacts"
    left, centre, right, corner = (result[key][middle] for key in ("left", "centre", "right", "corner"))
    expected = {
        "fade": (130, 130, 130, 130),
        "black": (BLACK,) * 4,
        "white": (WHITE,) * 4,
        "wipe": (200, None, 60, 200),
        "slide": (60, None, 200, 60),
        "circle": (None, 200, None, 60),
    }[kind]
    for value, target in zip((left, centre, right, corner), expected):
        assert target is None or value == pytest.approx(target, abs=4), (kind, left, centre, right, corner)
    if kind in ("fade", "wipe", "slide", "circle"):
        assert result["mean"][25:48] == pytest.approx(sorted(result["mean"][25:48]), abs=1), "progression régulière"


def test_framing_of_a_horizontal_video_in_a_vertical_one(studio: Studio) -> None:
    clip = studio.video("a", first=200, frames=4)
    bars = studio.export({**clip, "fit": "contain"}, size=(180, 320))
    blurred = studio.export({**clip, "fit": "blur"}, size=(180, 320))
    filled = studio.export({**clip, "fit": "cover"}, size=(180, 320))
    assert (bars["width"], bars["height"]) == (180, 320)
    assert bars["centre"][0] == blurred["centre"][0] == filled["centre"][0] == pytest.approx(200, abs=1.5)
    assert bars["top"][0] == pytest.approx(BLACK, abs=1.5)
    assert blurred["top"][0] == pytest.approx(BLACK + (200 - BLACK) * 0.66, abs=3), "fond assombri"
    assert filled["top"][0] == pytest.approx(200, abs=1.5)


def test_opening_closing_and_subtitles(studio: Studio) -> None:
    work = studio.folder / "travail"
    work.mkdir()
    cues = [SubtitleCue(start_s=0.5, end_s=1, text="Été à l'œuvre")]
    (work / "s.ass").write_text(to_ass(Subtitles(cues=cues), 320, 180), encoding="utf-8")
    result = studio.export(studio.video("a", first=60), subtitles="s.ass", opening_s=0.25, closing_s=0.25)
    assert result["mean"][0] == pytest.approx(BLACK, abs=2) and result["mean"][47] < 30
    visible = [index for index, value in enumerate(result["brightest"]) if value > 200]
    assert visible == list(range(12, 24)), "affiché exactement de 0,5 s à 1 s"


def test_sound_of_the_clips_and_added_sounds(studio: Studio) -> None:
    quiet, loud = studio.video("muet"), studio.video("son", tone=440)
    result = studio.export(quiet, {**loud, "volume": 0.5}, quiet)
    assert result["audio"] == ["aac"] and len(result["mean"]) == 144
    level = result["level"]  # une mesure toutes les 50 ms
    assert max(level[:38]) < 0.01 and max(level[84:]) < 0.01, "seul le clip sonore s'entend"
    assert level[60] == pytest.approx(0.3 * 0.5 / 2**0.5, rel=0.1)

    track = dict(path=loud["path"], start_s=1, volume=1, loop=True, fade_in_s=0, fade_out_s=0)
    looped = studio.export(quiet, quiet, tracks=[track])
    assert max(looped["level"][:18]) < 0.01 and min(looped["level"][22:76]) > 0.15, "répété jusqu'à la fin"

    crossed = studio.export({**loud, "transition": "fade", "shared": 24}, loud)
    assert min(crossed["level"][4:56]) > 0.12, "le son ne disparaît pas pendant la transition"


def test_missing_frames_are_reported(studio: Studio) -> None:
    broken = studio.folder / "abîmée.mp4"
    broken.write_bytes(b"pas une video")
    clip = dict(path=str(broken), start_s=0, frames=10, fit="cover", focus=0.5, volume=1, has_audio=False, transition="cut", shared=0)
    with pytest.raises(EngineError, match="MONTAGE_FAILED") as caught:
        studio.export(clip)
    assert "InvalidDataError" in str(caught.value.params)
