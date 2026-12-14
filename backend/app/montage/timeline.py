"""Ligne de temps du montage, en images : où commence chaque clip et combien d'images il partage avec le suivant.

L'aperçu de l'interface fait le même calcul (`frontend/features/montage/timeline.ts`) : un test vérifie qu'ils s'accordent.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

from app.schemas.audio import AudioClip
from app.schemas.generation import Video
from app.schemas.montage import MONTAGE_MAX_S, ClipFit, MontageClip, MontagePlan, MontageSpec, PlannedClip
from app.schemas.studio import PreflightCheck
from app.three_d.catalog import SIZES

# Agrandir d'un cinquième reste discret. Au-delà, la perte de netteté se voit : AMINA le signale.
UPSCALE_NOTICED = 1.2
# Formats presque identiques (832×480 dans un cadre 16:9) : remplir l'image plutôt que d'ajouter deux fines bandes floues.
SAME_SHAPE = 0.05


def round_half_up(value: float) -> int:
    """Comme Math.round en JavaScript. `round` de Python arrondit 2,5 à 2."""
    return math.floor(value + 0.5)


def video_seconds(video: Video) -> float:
    return video.frames / video.fps


def extract(clip: MontageClip, video: Video) -> tuple[float, float]:
    """Début et fin de l'extrait, ramenés dans la vidéo."""
    total = video_seconds(video)
    end = total if clip.end_s is None else min(clip.end_s, total)
    return min(clip.start_s, end), end


def place(clips: list[tuple[MontageClip, float]], fps: int) -> list[PlannedClip]:
    """`clips` : chaque clip avec la durée de son extrait. Une transition prend au plus la moitié de chacun des deux clips."""
    lengths = [max(1, round_half_up(seconds * fps)) for _, seconds in clips]
    placed, first = [], 0
    for index, (clip, _) in enumerate(clips):
        shared = 0
        if index + 1 < len(clips) and clip.transition != "cut":
            shared = min(round_half_up(clip.transition_s * fps), lengths[index] // 2, lengths[index + 1] // 2)
        placed.append(PlannedClip(first_frame=first, frames=lengths[index], transition_frames=shared))
        first += lengths[index] - shared
    return placed


def effective_fit(clip: MontageClip, video: Video, width: int, height: int) -> ClipFit:
    ratio = (video.width / video.height) / (width / height)
    return "cover" if clip.fit == "blur" and abs(ratio - 1) < SAME_SHAPE else clip.fit


def _scale(clip: MontageClip, video: Video, width: int, height: int) -> float:
    ratios = width / video.width, height / video.height
    return max(ratios) if effective_fit(clip, video, width, height) == "cover" else min(ratios)


def plan(spec: MontageSpec, videos: Mapping[str, Video], sounds: Mapping[str, AudioClip], *, media_ready: bool) -> MontagePlan:
    """Calcule le montage et vérifie tout ce qui peut l'empêcher ou surprendre. Les clips introuvables sont ignorés."""
    width, height = SIZES[spec.resolution][spec.aspect_ratio]
    checks: list[PreflightCheck] = []

    def check(code: str, severity: str, **params: float | str) -> None:
        checks.append(PreflightCheck(code=code, severity=severity, params=params))  # type: ignore[arg-type]

    found = [(clip, videos[clip.video_id]) for clip in spec.clips if clip.video_id in videos]
    placed = place([(clip, end - start) for clip, video in found for start, end in [extract(clip, video)]], spec.fps)
    frames = placed[-1].first_frame + placed[-1].frames if placed else 0
    duration = frames / spec.fps

    if not spec.clips:
        check("NO_CLIP", "critical")
    if missing := len(spec.clips) - len(found):
        check("VIDEO_MISSING", "critical", count=missing)
    if duration > MONTAGE_MAX_S:
        check("MONTAGE_TOO_LONG", "critical", max=MONTAGE_MAX_S / 60)

    if missing := sum(track.audio_id not in sounds for track in spec.tracks):
        check("SOUND_MISSING", "critical", count=missing)
    if frames:
        late = [track for track in spec.tracks if track.audio_id in sounds and track.start_s >= duration]
        ends = [track.start_s + sounds[track.audio_id].duration_s for track in spec.tracks if track.audio_id in sounds and not track.loop]
        overflow = max(ends, default=0) - duration
        if late:
            check("SOUND_OUTSIDE", "warning", count=len(late))
        elif overflow > 0.05:
            check("SOUND_OVERFLOW", "warning", seconds=round(overflow, 1))
        if outside := sum(cue.start_s >= duration for cue in spec.subtitles.cues):
            check("SUBTITLE_OUTSIDE", "warning", count=outside)
        if enlarged := sum(_scale(clip, video, width, height) > UPSCALE_NOTICED for clip, video in found):
            check("UPSCALED", "info", count=enlarged)
        if uneven := sum(spec.fps % video.fps != 0 for _, video in found):
            check("UNEVEN_FRAME_RATE", "info", count=uneven, fps=spec.fps)

    blocked = any(item.severity == "critical" for item in checks)
    return MontagePlan(
        ready=media_ready and not blocked,
        width=width,
        height=height,
        fps=spec.fps,
        frames=frames,
        duration_s=round(duration, 3),
        clips=placed,
        checks=checks,
    )
