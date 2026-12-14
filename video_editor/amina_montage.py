"""Montage vidéo d'AMINA IA, avec FFmpeg (PyAV) : exécuté par le Python du moteur (engine/.venv).

Usage : python amina_montage.py tache.json

Les clips sont lus image par image, mis au format de la vidéo finale, reliés par leurs transitions, puis recouverts des
sous-titres (libass). Les vidéos d'origine ne sont jamais modifiées. La tâche décrit déjà la place de chaque clip en
images : ce programme ne décide de rien, il assemble.

La progression réelle est annoncée sur la sortie standard par des lignes « AMINA {json} ».
"""

from __future__ import annotations

import gc
import json
import os
import sys
import traceback
from collections.abc import Iterator
from fractions import Fraction
from itertools import islice
from pathlib import Path

import av
import numpy as np

# Le programme est lancé avec -I : son dossier et celui des outils audio ne sont pas dans le chemin de Python.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine" / "audio"))

from amina_audio import MIX_RATE, PEAK_LIMIT, AudioTrack, emit, place, read_audio  # noqa: E402

CRF = "18"
PRESET = "medium"
# Fondu imperceptible aux coupes franches : évite un claquement dans le son.
CUT_FADE_S = 0.008
# Écart toléré entre l'heure d'une image source et celle de l'image à écrire (arrondis des fichiers).
TIME_TOLERANCE_S = 0.002
# Au-delà de cette distance, avancer directement à l'image clé précédente est plus rapide que tout décoder.
SEEK_FROM_S = 2.0
BLACK, WHITE = (16, 128, 128), (235, 128, 128)

Planes = tuple[np.ndarray, np.ndarray, np.ndarray]


# --- Images d'un clip ----------------------------------------------------------------------------------------


def _even(value: float) -> int:
    return max(2, round(value / 2) * 2)


def _fit_filters(width: int, height: int, out_w: int, out_h: int, fit: str, focus: float) -> str:
    """Filtres FFmpeg qui placent une image de `width`×`height` dans le cadre final."""
    if fit == "cover":
        scale = max(out_w / width, out_h / height)
        inner_w, inner_h = max(out_w, _even(width * scale)), max(out_h, _even(height * scale))
        left, top = _even_offset((inner_w - out_w) * focus), _even_offset((inner_h - out_h) * focus)
        return f"scale={inner_w}:{inner_h}:flags=lanczos,crop={out_w}:{out_h}:{left}:{top}"
    scale = min(out_w / width, out_h / height)
    inner_w, inner_h = min(out_w, _even(width * scale)), min(out_h, _even(height * scale))
    left, top = _even_offset((out_w - inner_w) / 2), _even_offset((out_h - inner_h) / 2)
    if fit == "contain":
        return f"scale={inner_w}:{inner_h}:flags=lanczos,pad={out_w}:{out_h}:{left}:{top}:black"
    # Fond flou : la même image agrandie, floutée en petit (rapide) et assombrie d'un tiers.
    cover = max(out_w / width, out_h / height) / 8
    small_w, small_h = _even(out_w / 8), _even(out_h / 8)
    back_w, back_h = max(small_w, _even(width * cover)), max(small_h, _even(height * cover))
    return (
        f"split[a][b];[a]scale={back_w}:{back_h}:flags=area,crop={small_w}:{small_h},gblur=sigma={small_h / 30:.2f},"
        f"lutyuv=y='16+(val-16)*0.66':u='128+(val-128)*0.66':v='128+(val-128)*0.66',scale={out_w}:{out_h}:flags=bicubic[back];"
        f"[b]scale={inner_w}:{inner_h}:flags=lanczos[front];[back][front]overlay={left}:{top}"
    )


def _even_offset(value: float) -> int:
    """Décalage pair : en 4:2:0, une coordonnée impaire décalerait les couleurs d'un demi-pixel."""
    return round(value / 2) * 2


class Chain:
    """Suite de filtres FFmpeg : une image entre, une image sort."""

    def __init__(self, source: dict[str, object], filters: str) -> None:
        self.graph = av.filter.Graph()
        self.graph.threads = 0
        entry = self.graph.add("buffer", ":".join(f"{key}={value}" for key, value in source.items()))
        sink = self.graph.add("buffersink")
        self._parse(entry, sink, filters + ",format=yuv420p,setsar=1")
        self.graph.configure()
        self.entry, self.sink = entry, sink

    def _parse(self, entry: av.filter.context.FilterContext, sink: av.filter.context.FilterContext, filters: str) -> None:
        """Lit la notation FFmpeg « a=x,b[nom];[nom]c » : PyAV ne relie les filtres qu'un par un."""
        named: dict[str, tuple[av.filter.context.FilterContext, int]] = {}
        last: av.filter.context.FilterContext | None = None
        for index, branch in enumerate(filters.split(";")):
            inputs, outputs = [], []
            while branch.startswith("["):
                label, branch = branch[1:].split("]", 1)
                inputs.append(label)
            while branch.endswith("]"):
                branch, label = branch[:-1].rsplit("[", 1)
                outputs.insert(0, label)
            links = [named.pop(label) for label in inputs] if inputs else [(entry, 0)] if index == 0 else []
            for step in _split_filters(branch):
                name, _, arguments = step.partition("=")
                node = self.graph.add(name, arguments) if arguments else self.graph.add(name)
                for pad, (previous, output) in enumerate(links):
                    previous.link_to(node, output, pad)
                links, last = [(node, 0)], node
            for output, label in enumerate(outputs):
                assert last is not None
                named[label] = (last, output)
        assert last is not None
        last.link_to(sink)

    def __call__(self, frame: av.VideoFrame) -> av.VideoFrame:
        self.entry.push(frame)
        return self.sink.pull()


def _split_filters(branch: str) -> Iterator[str]:
    """Sépare les filtres aux virgules, sauf à l'intérieur des apostrophes."""
    start, quoted = 0, False
    for position, character in enumerate(branch):
        if character == "'":
            quoted = not quoted
        elif character == "," and not quoted:
            yield branch[start:position]
            start = position + 1
    yield branch[start:]


def clip_frames(clip: dict, width: int, height: int, fps: int) -> Iterator[av.VideoFrame]:
    """Les `frames` images du clip, au format final. Chaque instant montre l'image que le lecteur vidéo afficherait."""
    start_s, wanted = float(clip["start_s"]), int(clip["frames"])
    with av.open(clip["path"]) as container:
        stream = container.streams.video[0]
        stream.codec_context.thread_type = "AUTO"
        if start_s > SEEK_FROM_S:
            container.seek(int(start_s / stream.time_base), stream=stream)
        chain: Chain | None = None
        shown: av.VideoFrame | None = None
        produced = 0

        def fitted(frame: av.VideoFrame) -> av.VideoFrame:
            nonlocal chain
            if chain is None:
                source = {
                    "video_size": f"{frame.width}x{frame.height}",
                    "pix_fmt": frame.format.name,
                    "time_base": f"1/{fps}",
                    "pixel_aspect": "1/1",
                    "colorspace": int(frame.colorspace),
                    "range": int(frame.color_range),
                }
                chain = Chain(source, _fit_filters(frame.width, frame.height, width, height, clip["fit"], float(clip["focus"])))
            return chain(frame)

        for frame in container.decode(stream):
            if frame.time is None:
                continue
            # L'image précédente reste affichée jusqu'à l'heure de celle-ci.
            while shown is not None and produced < wanted and start_s + produced / fps < frame.time - TIME_TOLERANCE_S:
                yield fitted(shown)
                produced += 1
            if produced >= wanted:
                return
            shown = frame
        if shown is None:
            raise ValueError(f"aucune image dans {Path(clip['path']).name}")
        while produced < wanted:  # fin de la vidéo : la dernière image est tenue
            yield fitted(shown)
            produced += 1


# --- Transitions -----------------------------------------------------------------------------------------------


def planes(frame: av.VideoFrame) -> Planes:
    data = frame.to_ndarray(format="yuv420p").reshape(-1)
    width, height = frame.width, frame.height
    luma, chroma = width * height, (width // 2) * (height // 2)
    return (
        data[:luma].reshape(height, width),
        data[luma : luma + chroma].reshape(height // 2, width // 2),
        data[luma + chroma : luma + 2 * chroma].reshape(height // 2, width // 2),
    )


def from_planes(parts: list[np.ndarray]) -> av.VideoFrame:
    height, width = parts[0].shape
    data = np.concatenate([part.reshape(-1) for part in parts]).reshape(height * 3 // 2, width)
    return av.VideoFrame.from_ndarray(data, format="yuv420p")


def _smooth(value: float) -> float:
    return value * value * (3 - 2 * value)


def _mix(first: np.ndarray, second: np.ndarray | float, weight: np.ndarray | float) -> np.ndarray:
    """`weight` : part du second, entre 0 et 1."""
    blended = first.astype(np.float32) * (1 - weight) + np.asarray(second, dtype=np.float32) * weight
    return (blended + 0.5).astype(np.uint8)


def _wipe_weight(shape: tuple[int, int], progress: float) -> np.ndarray:
    """Volet : la nouvelle image se découvre de gauche à droite, avec un bord adouci."""
    soft = 0.04
    across = (np.arange(shape[1], dtype=np.float32) + 0.5) / shape[1]
    return np.clip((progress * (1 + soft) - across) / soft, 0, 1)[None, :]


def _circle_weight(shape: tuple[int, int], progress: float) -> np.ndarray:
    """Cercle qui s'ouvre depuis le centre, jusqu'aux coins."""
    height, width = shape
    y, x = np.ogrid[:height, :width]
    distance = np.hypot(x + 0.5 - width / 2, y + 0.5 - height / 2).astype(np.float32) / np.hypot(width / 2, height / 2)
    soft = 0.02
    return np.clip((progress * (1 + soft) - distance) / soft, 0, 1)


def transition(kind: str, first: av.VideoFrame, second: av.VideoFrame, progress: float) -> av.VideoFrame:
    """`progress` va de 0 (première image seule) à 1 (seconde image seule)."""
    before, after = planes(first), planes(second)
    if kind == "fade":
        return from_planes([_mix(a, b, progress) for a, b in zip(before, after)])
    if kind in ("black", "white"):
        colour = BLACK if kind == "black" else WHITE
        source, weight = (before, 2 * progress) if progress < 0.5 else (after, 2 - 2 * progress)
        return from_planes([_mix(plane, value, weight) for plane, value in zip(source, colour)])
    eased = _smooth(progress)
    if kind == "slide":
        # Même décalage, en pixels de couleur, pour les trois plans.
        shift = round(eased * before[1].shape[1])
        pushed = []
        for a, b in zip(before, after):
            offset = shift * (a.shape[1] // before[1].shape[1])
            pushed.append(np.concatenate([a[:, offset:], b[:, :offset]], axis=1))
        return from_planes(pushed)
    weight_of = {"wipe": _wipe_weight, "circle": _circle_weight}[kind]
    return from_planes([_mix(a, b, weight_of(a.shape, eased)) for a, b in zip(before, after)])


def montage_frames(clips: list[dict], width: int, height: int, fps: int) -> Iterator[av.VideoFrame]:
    """Toutes les images du montage, dans l'ordre. `shared` : images communes à un clip et au suivant."""
    current = clip_frames(clips[0], width, height, fps)
    entered = 0
    for index, clip in enumerate(clips):
        shared = int(clip["shared"])
        yield from islice(current, int(clip["frames"]) - entered - shared)
        if index + 1 == len(clips):
            return
        following = clip_frames(clips[index + 1], width, height, fps)
        for step in range(shared):
            yield transition(clip["transition"], next(current), next(following), (step + 1) / (shared + 1))
        current.close()
        gc.collect()  # les filtres du clip terminé gardent des images en mémoire tant que Python ne les ramasse pas
        current, entered = following, shared


# --- Son ---------------------------------------------------------------------------------------------------------


def montage_sound(job: dict, total_frames: int) -> np.ndarray | None:
    """Son des clips et sons ajoutés, en stéréo. None si le montage est muet."""
    fps = job["fps"]
    audible = [clip for clip in job["clips"] if clip["has_audio"] and clip["volume"] > 0]
    tracks = [track for track in job["tracks"] if track["volume"] > 0]
    if not audible and not tracks:
        return None
    master = np.zeros((2, round(total_frames / fps * MIX_RATE)), dtype=np.float32)
    first = entered = 0
    for clip in job["clips"]:
        if clip in audible:
            _add_clip_sound(master, clip, first / fps, entered / fps, fps)
        first += clip["frames"] - clip["shared"]
        entered = clip["shared"]
    for track in tracks:
        place(master, read_audio(track["path"], MIX_RATE, "stereo"), track)
    for seconds, rising in ((job["opening_s"], True), (job["closing_s"], False)):
        if length := min(round(seconds * MIX_RATE), master.shape[1]):
            ramp = np.linspace(0, 1, length, dtype=np.float32)
            if rising:
                master[:, :length] *= ramp
            else:
                master[:, -length:] *= ramp[::-1]
    loudest = float(np.abs(master).max(initial=0))
    if loudest > PEAK_LIMIT:
        master *= PEAK_LIMIT / loudest  # évite la saturation quand plusieurs sons s'additionnent
    return master


def _add_clip_sound(master: np.ndarray, clip: dict, at_s: float, entering_s: float, fps: int) -> None:
    """Son propre au clip, avec un fondu enchaîné sur la durée des transitions."""
    samples = read_audio(clip["path"], MIX_RATE, "stereo")
    start = round(clip["start_s"] * MIX_RATE)
    target = round(at_s * MIX_RATE)
    length = min(round(clip["frames"] / fps * MIX_RATE), samples.shape[1] - start, master.shape[1] - target)
    if length <= 0:
        return
    part = samples[:, start : start + length].copy()
    for seconds, rising in ((entering_s, True), (clip["shared"] / fps, False)):
        size = min(round(max(seconds, CUT_FADE_S) * MIX_RATE), length)
        ramp = np.sqrt(np.linspace(0, 1, size, dtype=np.float32))  # puissance constante : le volume ne baisse pas au milieu
        if rising:
            part[:, :size] *= ramp
        else:
            part[:, -size:] *= ramp[::-1]
    master[:, target : target + length] += part * float(clip["volume"])


# --- Fichier final ---------------------------------------------------------------------------------------------------


def finishing_filters(job: dict, total_frames: int) -> str:
    """Sous-titres, ouverture depuis le noir et fermeture au noir."""
    steps = []
    if job.get("subtitles"):
        steps.append(f"ass={job['subtitles']}")
    fps = job["fps"]
    if opening := round(job["opening_s"] * fps):
        steps.append(f"fade=t=in:s=0:n={opening}")
    if closing := min(round(job["closing_s"] * fps), total_frames):
        steps.append(f"fade=t=out:s={total_frames - closing}:n={closing}")
    return ",".join(steps)


def export(job: dict) -> None:
    width, height, fps, clips = job["width"], job["height"], job["fps"], job["clips"]
    total = sum(clip["frames"] - clip["shared"] for clip in clips)
    samples = montage_sound(job, total)
    filters = finishing_filters(job, total)
    source = {
        "video_size": f"{width}x{height}",
        "pix_fmt": "yuv420p",
        "time_base": f"1/{fps}",
        "pixel_aspect": "1/1",
        "colorspace": 1,
        "range": 1,
    }
    finish = Chain(source, filters) if filters else None

    emit("encoding", total=total)
    with av.open(job["output"], "w", format="mp4", options={"movflags": "+faststart"}) as output:
        encoder = output.add_stream("libx264", rate=fps, options={"crf": CRF, "preset": PRESET})
        settings = encoder.codec_context
        settings.width, settings.height, settings.pix_fmt = width, height, "yuv420p"
        settings.color_range = settings.colorspace = settings.color_primaries = settings.color_trc = 1  # BT.709
        settings.time_base = Fraction(1, fps)
        audio = AudioTrack(output, samples) if samples is not None else None
        written = 0
        for frame in montage_frames(clips, width, height, fps):
            frame.pts, frame.time_base = written, Fraction(1, fps)
            frame.colorspace, frame.color_range = 1, 1
            if finish is not None:
                frame = finish(frame)
                frame.pts, frame.time_base = written, Fraction(1, fps)
            frame.pict_type = 0
            if audio is not None:
                audio.until(written / fps + 0.1)
            output.mux(encoder.encode(frame))
            written += 1
            if written % 5 == 0 or written == total:
                emit("frame", frame=written, total=total)
        output.mux(encoder.encode(None))
        if audio is not None:
            audio.finish()
    if written != total:
        raise ValueError(f"{written} images écrites au lieu de {total}")
    emit("video", frames=written, duration_s=round(written / fps, 3), has_audio=audio is not None)


def main() -> int:
    path = Path(sys.argv[1]).resolve()
    job = json.loads(path.read_text(encoding="utf-8"))
    # Le fichier de sous-titres est désigné par son seul nom : aucun caractère du chemin ne peut gêner FFmpeg.
    os.chdir(job["folder"])
    try:
        export(job)
    except Exception as error:  # noqa: BLE001 - l'interface doit toujours recevoir une explication
        traceback.print_exc()
        emit("failed", detail=f"{type(error).__name__}: {error}"[:300])
        return 1
    emit("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
