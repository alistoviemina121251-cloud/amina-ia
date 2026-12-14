"""Tâches audio : lecture d'un texte, bruitage, sonorisation d'une vidéo. Une seule à la fois, progression réelle."""

from __future__ import annotations

import random
import shutil
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import psutil

from app.audio import library, media, pocket, voice_track
from app.audio.catalog import SOUND_MODEL, VOICES, get_audio_model, voice_model_id, voices_for
from app.audio.text import has_speech, paragraphs, spoken_text
from app.engine import workflows
from app.engine.client import Event, NodeProgress, NodeStarted
from app.engine.errors import EngineError
from app.engine.install import is_installed as engine_is_installed
from app.schemas.audio import MIX_MAX_S, AudioClip, AudioJob, MixRequest, SoundRequest, SpokenSegment, VoiceRequest
from app.schemas.generation import Video, VideoSound, VideoTrack
from app.services import model_manager, videos
from app.services.generation import SEED_MAX, get_generation_manager, produced_file
from app.services.tasks import Task, TaskManager

# La voix occupe 1,1 Go. Sous ce seuil, ComfyUI inactif est fermé pour rendre la mémoire qu'il garde.
COMFORTABLE_RAM_BYTES = int(2.5 * 1024**3)
SOUND_RATE = 44_100
# Stable Audio termine souvent le son avant la durée demandée (mesuré : 84 %) : il calcule un peu plus, AMINA coupe.
SOUND_MARGIN = 1.2
INFRASOUND_HZ = 30
TITLE_LENGTH = 60


@dataclass(frozen=True)
class Passage:
    voice: str
    text: str
    spoken: str


def passages(request: VoiceRequest) -> list[Passage]:
    """Découpe les répliques en passages. Chacun est lu d'un trait, les silences sont ajoutés entre eux."""
    found = []
    for line in request.lines:
        for paragraph in paragraphs(line.text):
            spoken = spoken_text(paragraph, request.language)
            if has_speech(spoken):
                found.append(Passage(line.voice, paragraph, spoken))
    return found


def short_title(title: str, text: str) -> str:
    if title:
        return title
    words = " ".join(text.split())
    return words if len(words) <= TITLE_LENGTH else f"{words[:TITLE_LENGTH].rsplit(' ', 1)[0]}…"


def release_idle_engine() -> None:
    engine = get_generation_manager().engine
    if engine.is_running() and psutil.virtual_memory().available < COMFORTABLE_RAM_BYTES:
        engine.stop()


class _Job(Task[AudioJob]):
    def __init__(self, kind: Literal["voice", "sound", "mix"], title: str, total_steps: int = 0) -> None:
        now = datetime.now(timezone.utc)
        info = AudioJob(id=uuid.uuid4().hex, kind=kind, title=title, state="preparing", total_steps=total_steps, started_at=now)
        super().__init__(info, media.work_dir())


class AudioManager(TaskManager[AudioJob]):
    def __init__(self) -> None:
        super().__init__("amina-audio", "AUDIO_RUNNING", lambda: (pocket.log_path(), media.log_path()))

    # --- Lancement --------------------------------------------------------------------------------------

    def start_voice(self, request: VoiceRequest, models_dir: Path) -> AudioJob:
        if pocket.read_install() is None:
            raise EngineError("VOICE_NOT_INSTALLED")
        model = get_audio_model(voice_model_id(request.language))
        assert model is not None
        if not model_manager.is_installed(models_dir, model):
            raise EngineError("VOICE_MODEL_NOT_INSTALLED", language=request.language)
        known = {voice.id for voice in voices_for(request.language)}
        if unknown := next((line.voice for line in request.lines if line.voice not in known), None):
            raise EngineError("VOICE_UNKNOWN", voice=unknown)
        parts = passages(request)
        if not parts:
            raise EngineError("TEXT_EMPTY")
        if request.speed != 1 and not media.is_ready():
            raise EngineError("MEDIA_NOT_INSTALLED")
        seed = request.seed if request.seed is not None else random.randint(0, SEED_MAX)
        request = request.model_copy(update={"title": short_title(request.title, parts[0].text), "seed": seed})
        return self._start(
            _Job("voice", request.title, total_steps=len(parts)),
            lambda job: {"clip": _read_aloud(job, request, parts, models_dir, model.name)},
        )

    def start_sound(self, request: SoundRequest, models_dir: Path) -> AudioJob:
        if not engine_is_installed():
            raise EngineError("ENGINE_NOT_INSTALLED")
        if not model_manager.is_installed(models_dir, SOUND_MODEL):
            raise EngineError("SOUND_MODEL_NOT_INSTALLED")
        seed = request.seed if request.seed is not None else random.randint(0, SEED_MAX)
        request = request.model_copy(update={"title": short_title(request.title, request.prompt), "seed": seed})
        return self._start(
            _Job("sound", request.title, total_steps=workflows.SOUND_STEPS),
            lambda job: {"clip": _make_sound(job, request, models_dir)},
        )

    def start_mix(self, request: MixRequest) -> AudioJob:
        if not media.is_ready():
            raise EngineError("MEDIA_NOT_INSTALLED")
        source = videos.get_video(request.video_id)
        if source is None or not videos.video_path(request.video_id).is_file():
            raise EngineError("VIDEO_NOT_FOUND")
        if source.has_audio:
            raise EngineError("VIDEO_HAS_SOUND")
        clips = [library.get_clip(track.audio_id) for track in request.tracks]
        if any(clip is None for clip in clips):
            raise EngineError("AUDIO_NOT_FOUND")
        if all(track.volume == 0 for track in request.tracks):
            raise EngineError("MIX_SILENT")
        if request.fit == "video" and all(track.start_s >= source.frames / source.fps for track in request.tracks):
            raise EngineError("MIX_SILENT")
        title = short_title(source.title, source.request.prompt if source.request else source.model_name)
        return self._start(
            _Job("mix", title),
            lambda job: {"video": _add_sound(job, request, source, [clip for clip in clips if clip])},
        )


# --- Voix -----------------------------------------------------------------------------------------------


def _read_aloud(job: _Job, request: VoiceRequest, parts: list[Passage], models_dir: Path, model_name: str) -> AudioClip:
    release_idle_engine()
    speaker = pocket.Speaker(request.language, models_dir, job.folder, job.runner)
    job.update(state="speaking")
    assert request.seed is not None
    files: list[Path] = []
    produced = 0.0
    for index, part in enumerate(parts):
        path = job.folder / f"{index}.wav"
        before = produced
        speaker.speak(
            part.spoken, part.voice, path, (request.seed + index) % 2**32, lambda seconds: job.update(audio_s=round(before + seconds, 1))
        )
        files.append(path)
        produced = job.info.audio_s
        job.update(step=index + 1)

    job.update(state="finishing")
    track = job.folder / "track.wav"
    placed = voice_track.assemble(files, track, request.pause_s)
    if request.speed != 1:
        faster = job.folder / "speed.wav"
        media.run(
            {
                "operation": "convert",
                "input": str(track),
                "output": str(faster),
                "channels": 1,
                "sample_rate": pocket.SAMPLE_RATE,
                "speed": request.speed,
            },
            job.runner,
        )
        track = faster
        placed = [voice_track.Placed(item.start_s / request.speed, item.end_s / request.speed) for item in placed]
    samples = voice_track.read_wav(track)
    names = {voice.id: voice.name for voice in VOICES}
    return _store_clip(
        job,
        track,
        kind="voice",
        title=request.title,
        duration_s=len(samples) / pocket.SAMPLE_RATE,
        sample_rate=pocket.SAMPLE_RATE,
        channels=1,
        peaks=voice_track.waveform(samples),
        model_id=voice_model_id(request.language),
        model_name=model_name,
        seed=request.seed,
        voice_request=request,
        segments=[
            SpokenSegment(voice=names[part.voice], text=part.text, start_s=round(item.start_s, 2), end_s=round(item.end_s, 2))
            for part, item in zip(parts, placed, strict=True)
        ],
    )


def _store_clip(job: _Job, source: Path, *, duration_s: float, **fields: object) -> AudioClip:
    target = library.clip_path(job.info.id)
    target.parent.mkdir(parents=True, exist_ok=True)
    job.runner.check()
    shutil.move(source, target)
    clip = AudioClip(
        id=job.info.id,
        duration_s=round(duration_s, 2),
        size_bytes=target.stat().st_size,
        compute_s=job.elapsed_s,
        created_at=datetime.now(timezone.utc),
        **fields,  # type: ignore[arg-type]
    )
    library.add_clip(clip)
    return clip


# --- Bruitages --------------------------------------------------------------------------------------------


def _make_sound(job: _Job, request: SoundRequest, models_dir: Path) -> AudioClip:
    assert request.seed is not None
    job.update(state="starting_engine")

    def on_event(event: Event) -> None:
        if isinstance(event, NodeProgress) and event.node_id == "sampler":
            job.update(state="sampling", step=event.value, total_steps=event.maximum)
        elif isinstance(event, NodeStarted):
            job.update(state={"sampler": "sampling", "decode": "finishing", "save": "finishing"}.get(event.node_id, "loading"))

    workflow = workflows.build_stable_audio_sfx(
        SOUND_MODEL,
        prompt=request.prompt,
        seconds=round(request.duration_s * SOUND_MARGIN + 0.5, 1),
        seed=request.seed,
        output_prefix=f"amina_{job.info.id}",
    )
    outputs = get_generation_manager().run_workflow(
        workflow, models_dir, job.runner.cancelled, on_ready=lambda: job.update(state="loading"), on_event=on_event
    )
    job.update(state="finishing")
    raw, wav = produced_file(outputs, ".flac"), job.folder / "sound.wav"
    measured: dict[str, object] = {}
    try:
        media.run(
            {
                "operation": "convert",
                "input": str(raw),
                "output": str(wav),
                "channels": 2,
                "sample_rate": SOUND_RATE,
                "high_pass_hz": INFRASOUND_HZ,
                "max_s": request.duration_s,
                "trim_end": True,
                "fade_out_s": min(0.4, request.duration_s / 8),
                "normalize": True,
            },
            job.runner,
            measured.update,
        )
    finally:
        raw.unlink(missing_ok=True)
    return _store_clip(
        job,
        wav,
        kind="sound",
        title=request.title,
        duration_s=float(measured["duration_s"]),  # type: ignore[arg-type]
        sample_rate=SOUND_RATE,
        channels=2,
        peaks=measured["peaks"],
        model_id=SOUND_MODEL.id,
        model_name=SOUND_MODEL.name,
        seed=request.seed,
        sound_request=request,
    )


# --- Vidéo avec son -----------------------------------------------------------------------------------------


def _add_sound(job: _Job, request: MixRequest, source: Video, clips: list[AudioClip]) -> Video:
    release_idle_engine()
    result: dict[str, object] = {}

    def on_event(event: dict[str, object]) -> None:
        if event["event"] == "mixing":
            job.update(state="encoding", total_steps=event["total"])
        elif event["event"] == "frame":
            job.update(step=event["frame"])
        elif event["event"] == "video":
            result.update(event)

    partial = job.folder / "video.mp4"
    media.run(
        {
            "operation": "mix",
            "video": str(videos.video_path(source.id)),
            "output": str(partial),
            "fit": request.fit,
            "max_s": MIX_MAX_S,
            "tracks": [{**track.model_dump(), "path": str(library.clip_path(track.audio_id))} for track in request.tracks],
        },
        job.runner,
        on_event,
    )
    target = videos.video_path(job.info.id)
    target.parent.mkdir(parents=True, exist_ok=True)
    job.runner.check()
    shutil.move(partial, target)
    video = source.model_copy(
        update={
            "id": job.info.id,
            "frames": int(result["frames"]),  # type: ignore[call-overload]
            "size_bytes": target.stat().st_size,
            "generation_s": job.elapsed_s,
            "created_at": datetime.now(timezone.utc),
            "sound": VideoSound(
                source_video_id=source.id,
                fit=request.fit,
                tracks=[
                    VideoTrack(title=clip.title, kind=clip.kind, **track.model_dump())
                    for track, clip in zip(request.tracks, clips, strict=True)
                ],
            ),
        }
    )
    videos.add_video(video)
    return video


_manager: AudioManager | None = None
_manager_lock = threading.Lock()


def get_audio_manager() -> AudioManager:
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = AudioManager()
        return _manager


def set_audio_manager(manager: AudioManager | None) -> None:
    """Pour les tests."""
    global _manager
    with _manager_lock:
        _manager = manager
