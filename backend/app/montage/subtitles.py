"""Sous-titres : découpage du texte des voix en phrases courtes, fichier ASS (écrit dans l'image) et fichier SRT."""

from __future__ import annotations

import logging
import math
import re
from array import array
from collections.abc import Mapping

from app.audio import library, voice_track
from app.audio.pocket import SAMPLE_RATE
from app.montage.timeline import extract, place, round_half_up
from app.schemas.audio import AudioClip, SpokenSegment
from app.schemas.generation import Video
from app.schemas.montage import CUE_TEXT_MAX, CUES_MAX, MontageSpec, SubtitleCue, Subtitles
from app.schemas.studio import AspectRatio

logger = logging.getLogger(__name__)

FONT = "Arial"
# Tailles en part du petit côté de l'image : le texte garde la même importance en 480p et en 1080p.
SIZES = {"small": 0.052, "medium": 0.066, "large": 0.085}
SIDE_MARGIN = 0.05
# En vertical, le bas de l'image est couvert par les boutons des réseaux sociaux : les sous-titres sont plus hauts.
EDGE_MARGIN, EDGE_MARGIN_VERTICAL = 0.06, 0.12
OUTLINE = 0.07
BOX_PADDING = 0.22
BOX_OPACITY = 0.6

# Longueur d'un sous-titre créé depuis une voix : deux lignes au plus avec la taille moyenne.
CUE_LENGTH: dict[AspectRatio, int] = {"16:9": 76, "1:1": 48, "9:16": 44}
SHORT_PIECE = 14
SENTENCE_END = ".!?…"
ABBREVIATION = re.compile(r"(?:^|\s)(?:[A-Z]|MM|Mme|Mlle|Mr|Mrs|Ms|Dr|Pr|St)\.$")
SNAP_S = 0.5
QUIET_WINDOW_S = 0.06
HOLD_S = 0.25
MIN_CUE_S = 0.3


# --- Découpage -------------------------------------------------------------------------------------------


def split_text(text: str, length: int) -> list[str]:
    """Coupe un passage en sous-titres courts : aux phrases, puis aux virgules, puis entre deux mots."""
    pieces: list[str] = []
    for sentence in _sentences(text):
        if len(sentence) <= length:
            pieces.append(sentence)
            continue
        for clause in _pack(_parts(r"(?<=[,;:])\s+|\s+(?=[–—] )", sentence), length):
            pieces.extend(_pack(clause.split(), math.ceil(len(clause) / math.ceil(len(clause) / length)) + 6, length))
    merged: list[str] = []
    for piece in pieces:
        short = merged and min(len(merged[-1]), len(piece)) <= SHORT_PIECE and len(merged[-1]) + 1 + len(piece) <= length
        # Le début d'une longue phrase ne se colle pas à la phrase d'avant.
        if short and (piece[-1] in SENTENCE_END or merged[-1][-1] not in SENTENCE_END):
            merged[-1] += f" {piece}"
        else:
            merged.append(piece)
    return merged


def _sentences(text: str) -> list[str]:
    """Phrases du texte. Le point d'une abréviation (M., Dr, initiale) n'en termine pas une."""
    sentences: list[str] = []
    for part in _parts(r"(?<=[.!?…])\s+", text):
        if sentences and ABBREVIATION.search(sentences[-1]):
            sentences[-1] += f" {part}"
        else:
            sentences.append(part)
    return sentences


def _parts(pattern: str, text: str) -> list[str]:
    return [part.strip() for part in re.split(pattern, text) if part.strip()]


def _pack(parts: list[str], target: int, limit: int | None = None) -> list[str]:
    """Regroupe des morceaux qui se suivent sans dépasser `target` caractères."""
    target = min(target, limit or target)
    lines: list[str] = []
    for part in parts:
        if lines and len(lines[-1]) + 1 + len(part) <= target:
            lines[-1] += f" {part}"
        else:
            lines.append(part)
    return lines


def _quietest(samples: array[int], around_s: float, low_s: float, high_s: float) -> float:
    """Instant le plus silencieux près du changement de phrase estimé : c'est là que la voix respire."""
    window = round(QUIET_WINDOW_S * SAMPLE_RATE)
    first = max(round(max(low_s, around_s - SNAP_S) * SAMPLE_RATE), 0)
    last = min(round(min(high_s, around_s + SNAP_S) * SAMPLE_RATE), len(samples)) - window
    best, best_level = around_s, math.inf
    for start in range(first, last, window // 3):
        level = sum(map(abs, samples[start : start + window : 4]))
        if level < best_level:
            best, best_level = (start + window / 2) / SAMPLE_RATE, level
    return best


def segment_cues(segment: SpokenSegment, length: int, samples: array[int] | None = None) -> list[SubtitleCue]:
    """Sous-titres d'un passage lu. Le début et la fin du passage sont mesurés ; les coupures internes sont estimées
    d'après la longueur du texte, puis déplacées sur le silence le plus proche."""
    pieces = split_text(segment.text, min(length, CUE_TEXT_MAX))
    total = sum(map(len, pieces))
    cues: list[SubtitleCue] = []
    start, spoken = segment.start_s, 0
    for piece in pieces:
        spoken += len(piece)
        end = segment.start_s + (segment.end_s - segment.start_s) * spoken / total
        if samples is not None and spoken < total:
            end = _quietest(samples, end, start + MIN_CUE_S, segment.end_s - MIN_CUE_S)
        if end > start:
            cues.append(SubtitleCue(start_s=round(start, 2), end_s=round(end, 2) or 0.01, text=piece))
            start = end
    return cues


def suggest(spec: MontageSpec, videos: Mapping[str, Video], sounds: Mapping[str, AudioClip]) -> list[SubtitleCue]:
    """Sous-titres de toutes les voix du montage : celles posées dans le montage et celles des vidéos sonorisées."""
    clips = [(clip, videos[clip.video_id]) for clip in spec.clips if clip.video_id in videos]
    extracts = [extract(clip, video) for clip, video in clips]
    placed = place([(clip, end - start) for (clip, _), (start, end) in zip(clips, extracts, strict=True)], spec.fps)
    if not placed:
        return []
    duration = (placed[-1].first_frame + placed[-1].frames) / spec.fps

    # (son, instant du montage où il commence, début et fin de la partie audible dans le montage)
    voices = [(track.audio_id, track.start_s, track.start_s, duration) for track in spec.tracks if track.volume > 0]
    for (clip, video), (start_s, _), where in zip(clips, extracts, placed, strict=True):
        if video.sound is None or clip.volume == 0:
            continue
        first, last = where.first_frame / spec.fps, (where.first_frame + where.frames) / spec.fps
        voices += [(item.audio_id, first + item.start_s - start_s, first, last) for item in video.sound.tracks if item.volume > 0]

    cues: list[SubtitleCue] = []
    for audio_id, origin, first, last in voices:
        sound = sounds.get(audio_id)
        if sound is None or not sound.segments:
            continue
        samples = _samples(sound)
        for segment in sound.segments:
            for cue in segment_cues(segment, CUE_LENGTH[spec.aspect_ratio], samples):
                start, end = max(origin + cue.start_s, first), min(origin + cue.end_s, last, duration)
                if end - start >= MIN_CUE_S:
                    cues.append(SubtitleCue(start_s=round(start, 2), end_s=round(end, 2), text=cue.text))
    # Deux voix en même temps : le sous-titre de la seconde remplace celui de la première, comme à l'écran.
    return visible(_held(cues, duration))[:CUES_MAX]


def _samples(sound: AudioClip) -> array[int] | None:
    try:
        return voice_track.read_wav(library.clip_path(sound.id))
    except (OSError, ValueError, EOFError) as error:
        logger.warning("Voix illisible, sous-titres placés sans elle : %s", error)
        return None


def _held(cues: list[SubtitleCue], duration: float) -> list[SubtitleCue]:
    """Garde chaque sous-titre un court instant après la phrase, sans toucher le suivant : plus confortable à lire."""
    cues = sorted(cues, key=lambda cue: cue.start_s)
    limits = [cue.start_s for cue in cues[1:]] + [duration]
    return [cue.model_copy(update={"end_s": round(max(cue.end_s, min(cue.end_s + HOLD_S, limit)), 2)}) for cue, limit in zip(cues, limits)]


def visible(cues: list[SubtitleCue]) -> list[SubtitleCue]:
    """Un seul sous-titre à la fois : le suivant remplace le précédent. Les textes vides sont ignorés."""
    ordered = sorted((cue for cue in cues if cue.text.strip()), key=lambda cue: cue.start_s)
    kept: list[SubtitleCue] = []
    for index, cue in enumerate(ordered):
        end = min(cue.end_s, ordered[index + 1].start_s) if index + 1 < len(ordered) else cue.end_s
        if end > cue.start_s:
            kept.append(cue.model_copy(update={"end_s": end, "text": cue.text.strip()}))
    return kept


# --- Fichiers ----------------------------------------------------------------------------------------------


def _clock(seconds: float, unit: int, separator: str) -> str:
    total = round_half_up(seconds * unit)
    minutes, rest = divmod(total, 60 * unit)
    hours, minutes = divmod(minutes, 60)
    digits = len(str(unit)) - 1
    return f"{hours:02d}:{minutes:02d}:{rest // unit:02d}{separator}{rest % unit:0{digits}d}"


def to_srt(cues: list[SubtitleCue]) -> str:
    blocks = [
        f"{number}\n{_clock(cue.start_s, 1000, ',')} --> {_clock(cue.end_s, 1000, ',')}\n{_srt_text(cue.text)}\n"
        for number, cue in enumerate(visible(cues), start=1)
    ]
    return "\n".join(blocks)


def _srt_text(text: str) -> str:
    """Une ligne vide terminerait le sous-titre."""
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def _ass_text(text: str) -> str:
    """Texte brut : les accolades et barres obliques ne doivent pas être lues comme des commandes ASS."""
    joiner = "⁠"
    clean = text.replace("\\", "\\" + joiner).replace("{", "\\{").replace("}", "\\}")
    return "\\N".join(line.strip() for line in clean.splitlines() if line.strip())


def to_ass(subtitles: Subtitles, width: int, height: int) -> str:
    """Sous-titres mis en forme pour libass, mesurés en pixels de la vidéo finale."""
    size = round_half_up(SIZES[subtitles.size] * min(width, height))
    side = round_half_up(SIDE_MARGIN * width)
    edge = round_half_up((EDGE_MARGIN_VERTICAL if height > width else EDGE_MARGIN) * height)
    colour = "&H0000E1FF" if subtitles.style == "yellow" else "&H00FFFFFF"
    if subtitles.style == "box":
        # BorderStyle 4 : un seul bandeau derrière toutes les lignes ; « Shadow » y règle la marge intérieure.
        border, outline, shadow, edge = 4, 0.0, round(BOX_PADDING * size, 1), edge + round_half_up(BOX_PADDING * size)
    else:
        border, outline, shadow = 1, round(OUTLINE * size, 1), 0.0
    back = f"&H{round_half_up((1 - BOX_OPACITY) * 255):02X}000000"
    alignment = {"bottom": 2, "middle": 5, "top": 8}[subtitles.position]
    events = "\n".join(
        f"Dialogue: 0,{_clock(cue.start_s, 100, '.')},{_clock(cue.end_s, 100, '.')},AMINA,,0,0,0,,{_ass_text(cue.text)}"
        for cue in visible(subtitles.cues)
    )
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: AMINA,{FONT},{size},{colour},{colour},&H00000000,{back},-1,0,0,0,100,100,0,0,{border},{outline},{shadow},{alignment},{side},{side},{edge},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
{events}
"""
