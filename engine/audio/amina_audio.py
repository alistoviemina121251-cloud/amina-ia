"""Son et vidéo d'AMINA IA, avec FFmpeg (PyAV) : exécuté par le Python du moteur (engine/.venv).

Usage : python amina_audio.py tache.json

Opérations :
    convert  un fichier audio vers un WAV 16 bits, avec changement de vitesse sans changer la hauteur de la voix ;
    mix      une vidéo et des sons vers une nouvelle vidéo MP4. La vidéo d'origine n'est jamais modifiée.

La progression réelle est annoncée sur la sortie standard par des lignes « AMINA {json} ».
"""

from __future__ import annotations

import json
import math
import sys
import traceback
import wave
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

MIX_RATE = 48_000
PEAK_LIMIT = 0.97
# En dessous (-54 dB), la fin d'un bruitage est considérée comme un silence.
SILENCE = 0.002
# Fondu très court aux endroits où un son est coupé : évite un claquement.
CUT_FADE_S = 0.03


def emit(event: str, **data: object) -> None:
    print("AMINA " + json.dumps({"event": event, **data}), flush=True)


# --- Son -------------------------------------------------------------------------------------------------


def read_audio(path: str, rate: int, layout: str, speed: float = 1.0) -> np.ndarray:
    """Échantillons flottants (canaux, n) au format demandé."""
    blocks: list[np.ndarray] = []
    with av.open(path) as container:
        if not container.streams.audio:
            raise ValueError(f"aucune piste audio dans {Path(path).name}")
        stream = container.streams.audio[0]
        tempo = _tempo_graph(stream, speed) if speed != 1.0 else None
        resampler = av.AudioResampler(format="fltp", layout=layout, rate=rate)

        def collect(frame: av.AudioFrame | None) -> None:
            blocks.extend(out.to_ndarray() for out in resampler.resample(frame))

        for frame in container.decode(stream):
            if tempo is None:
                collect(frame)
            else:
                tempo.push(frame)
                _drain(tempo, collect)
        if tempo is not None:
            tempo.push(None)
            _drain(tempo, collect)
        collect(None)
    if not blocks:
        raise ValueError(f"aucun son dans {Path(path).name}")
    return np.concatenate(blocks, axis=1)


def _tempo_graph(stream: av.AudioStream, speed: float) -> av.filter.Graph:
    graph = av.filter.Graph()
    source = graph.add_abuffer(template=stream)
    tempo = graph.add("atempo", f"{speed:.4f}")
    sink = graph.add("abuffersink")
    source.link_to(tempo)
    tempo.link_to(sink)
    graph.configure()
    return graph


def _drain(graph: av.filter.Graph, collect) -> None:  # type: ignore[no-untyped-def]
    while True:
        try:
            collect(graph.pull())
        except (av.error.BlockingIOError, av.error.EOFError):
            return


def peaks(samples: np.ndarray, count: int = 160) -> list[float]:
    """Forme d'onde : amplitude maximale de chaque tranche."""
    loudest = np.abs(samples).max(axis=0)
    return [round(float(part.max()), 3) if part.size else 0.0 for part in np.array_split(loudest, count)]


def high_pass(samples: np.ndarray, rate: int, cutoff_hz: float) -> np.ndarray:
    """Enlève les infrasons : inaudibles, ils empêchent pourtant de monter le volume du reste."""
    size = samples.shape[1]
    frequencies = np.fft.rfftfreq(size, 1 / rate)
    response = np.zeros_like(frequencies)
    response[1:] = 1 / np.sqrt(1 + (cutoff_hz / frequencies[1:]) ** 8)
    return np.fft.irfft(np.fft.rfft(samples, axis=1) * response, n=size, axis=1).astype(np.float32)


def convert(job: dict) -> None:
    channels, rate = int(job["channels"]), int(job["sample_rate"])
    samples = read_audio(job["input"], rate, "mono" if channels == 1 else "stereo", float(job.get("speed", 1.0)))
    if job.get("high_pass_hz"):
        samples = high_pass(samples, rate, float(job["high_pass_hz"]))
    limit = job.get("max_s")
    if limit is not None:
        samples = samples[:, : round(float(limit) * rate)]
    if job.get("trim_end"):
        audible = np.flatnonzero(np.abs(samples).max(axis=0) > SILENCE)
        if audible.size:
            samples = samples[:, : audible[-1] + 1 + round(0.1 * rate)]
    fade = min(round(float(job.get("fade_out_s", 0)) * rate), samples.shape[1])
    if fade:
        samples[:, -fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
    loudest = float(np.abs(samples).max())
    if loudest < 1e-4:
        raise ValueError("le son produit est silencieux")
    if job.get("normalize") or loudest > PEAK_LIMIT:
        samples *= PEAK_LIMIT / loudest
    with wave.open(job["output"], "wb") as out:
        out.setnchannels(channels)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes((samples.T * 32767).round().astype("<i2").tobytes())
    emit("audio", duration_s=round(samples.shape[1] / rate, 3), peaks=peaks(samples))


# --- Vidéo avec son ----------------------------------------------------------------------------------------


def place(mix: np.ndarray, samples: np.ndarray, track: dict) -> None:
    """Ajoute un son au mélange, à sa place, avec son volume et ses fondus."""
    start, total = round(float(track["start_s"]) * MIX_RATE), mix.shape[1]
    if start >= total:
        return
    room = total - start
    if track.get("loop"):
        samples = repeat(samples, room)
    cut = samples.shape[1] > room
    samples = samples[:, :room].copy()
    length = samples.shape[1]
    fade_in = min(round(float(track.get("fade_in_s", 0)) * MIX_RATE), length)
    fade_out = min(round(max(float(track.get("fade_out_s", 0)), CUT_FADE_S if cut or track.get("loop") else 0) * MIX_RATE), length)
    if fade_in:
        samples[:, :fade_in] *= np.linspace(0, 1, fade_in, dtype=np.float32)
    if fade_out:
        samples[:, -fade_out:] *= np.linspace(1, 0, fade_out, dtype=np.float32)
    mix[:, start : start + length] += samples * float(track["volume"])


def repeat(samples: np.ndarray, length: int) -> np.ndarray:
    """Répète un son avec un fondu enchaîné d'une demi-seconde, pour qu'on n'entende pas le raccord."""
    size = samples.shape[1]
    if size >= length:
        return samples
    cross = min(MIX_RATE // 2, size // 4)
    step = size - cross
    out = np.zeros((samples.shape[0], step * math.ceil(length / step) + cross), dtype=np.float32)
    rise = np.sqrt(np.linspace(0, 1, cross, dtype=np.float32))
    for index, start in enumerate(range(0, out.shape[1] - cross, step)):
        part = samples.copy()
        if index:
            part[:, :cross] *= rise
        part[:, -cross:] *= rise[::-1]
        out[:, start : start + size] += part
    return out[:, :length]


class AudioTrack:
    """Encode le mélange au fil de la vidéo, pour que le fichier se lise bien dès le début."""

    def __init__(self, output: av.container.OutputContainer, samples: np.ndarray) -> None:
        self.output, self.samples, self.position = output, samples, 0
        self.stream = output.add_stream("aac", rate=MIX_RATE)
        self.stream.codec_context.layout = "stereo"
        self.stream.codec_context.bit_rate = 192_000

    def until(self, seconds: float) -> None:
        end = min(self.samples.shape[1], round(seconds * MIX_RATE))
        while self.position < end:
            block = self.samples[:, self.position : min(self.position + 1024, self.samples.shape[1])]
            frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(block), format="fltp", layout="stereo")
            frame.sample_rate, frame.pts, frame.time_base = MIX_RATE, self.position, Fraction(1, MIX_RATE)
            self.output.mux(self.stream.encode(frame))
            self.position += block.shape[1]

    def finish(self) -> None:
        self.until(self.samples.shape[1] / MIX_RATE)
        self.output.mux(self.stream.encode(None))


def mix(job: dict) -> None:
    sounds = [read_audio(track["path"], MIX_RATE, "stereo") for track in job["tracks"]]
    with av.open(job["video"]) as source:
        stream = source.streams.video[0]
        fps = Fraction(stream.average_rate or 24)
        frames = stream.frames or sum(1 for _ in source.decode(stream))
    video_s = float(frames / fps)
    needed = max((t["start_s"] + s.shape[1] / MIX_RATE for t, s in zip(job["tracks"], sounds) if not t.get("loop")), default=0.0)
    extended = job["fit"] != "video" and needed > video_s + 0.5 / float(fps)
    total_frames = min(math.ceil(needed * fps), round(float(job["max_s"]) * fps)) if extended else frames
    total_s = float(total_frames / fps)

    samples = np.zeros((2, round(total_s * MIX_RATE)), dtype=np.float32)
    for track, sound in zip(job["tracks"], sounds):
        place(samples, sound, track)
    loudest = float(np.abs(samples).max(initial=0))
    if loudest > PEAK_LIMIT:
        samples *= PEAK_LIMIT / loudest  # évite la saturation quand plusieurs sons s'additionnent

    emit("mixing", total=total_frames, reencoded=extended)
    with av.open(job["output"], "w", format="mp4", options={"movflags": "+faststart"}) as output:
        if extended:
            _write_extended(job, output, samples, fps, frames, total_frames)
        else:
            _write_copied(job, output, samples, total_frames)
    emit("video", frames=total_frames, duration_s=round(total_s, 3), reencoded=extended, peak=round(min(loudest, PEAK_LIMIT), 3))


def _progress(written: int, total: int) -> None:
    if written % 10 == 0 or written == total:
        emit("frame", frame=written, total=total)


def _write_copied(job: dict, output: av.container.OutputContainer, samples: np.ndarray, total: int) -> None:
    """Images reprises telles quelles, sans perte ni recompression."""
    with av.open(job["video"]) as source:
        stream = source.streams.video[0]
        copy = output.add_stream_from_template(stream)
        audio = AudioTrack(output, samples)
        written = 0
        for packet in source.demux(stream):
            if packet.dts is None:
                continue
            audio.until(float(packet.dts * packet.time_base) + 0.1)
            packet.stream = copy
            output.mux(packet)
            written += 1
            _progress(written, total)
        audio.finish()


def _write_extended(
    job: dict, output: av.container.OutputContainer, samples: np.ndarray, fps: Fraction, frames: int, total: int
) -> None:
    """La vidéo est trop courte pour le son : dernière image tenue (freeze) ou vidéo répétée (loop)."""
    with av.open(job["video"]) as source:
        original = source.streams.video[0].codec_context
        encoder = output.add_stream("libx264", rate=fps, options={"crf": "16", "preset": "medium"})
        settings = encoder.codec_context
        settings.width, settings.height, settings.pix_fmt = original.width, original.height, "yuv420p"
        for name in ("color_range", "colorspace", "color_primaries", "color_trc"):
            setattr(settings, name, getattr(original, name))
        settings.time_base = 1 / fps
    audio = AudioTrack(output, samples)
    written = 0

    def write(frame: av.VideoFrame) -> None:
        nonlocal written
        frame.pts, frame.time_base = written, 1 / fps
        frame.pict_type = 0
        audio.until(float(written / fps) + 0.1)
        output.mux(encoder.encode(frame))
        written += 1
        _progress(written, total)

    last = None
    while written < total:
        with av.open(job["video"]) as source:
            for frame in source.decode(source.streams.video[0]):
                if written >= total:
                    break
                last = frame
                write(frame)
        if job["fit"] == "freeze":
            while written < total and last is not None:
                write(last)
        if last is None:
            raise ValueError("la vidéo ne contient aucune image")
    output.mux(encoder.encode(None))
    audio.finish()


def main() -> int:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    try:
        {"convert": convert, "mix": mix}[job["operation"]](job)
    except Exception as error:  # noqa: BLE001 - l'interface doit toujours recevoir une explication
        traceback.print_exc()
        emit("failed", detail=f"{type(error).__name__}: {error}"[:300])
        return 1
    emit("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
