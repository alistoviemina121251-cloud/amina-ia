"""Export d'un montage en MP4, une seule tâche à la fois, avec la progression réelle annoncée par le programme FFmpeg.

Le script `video_editor/amina_montage.py` utilise PyAV et FFmpeg, comme l'audio (voir `app/audio/media.py`).
"""

from __future__ import annotations

import shutil
import threading
import time
import uuid
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path

from app.audio import library as sounds_library
from app.audio import media
from app.audio.jobs import release_idle_engine
from app.core.config import PROJECT_ROOT, get_settings
from app.engine.errors import EngineError
from app.montage import subtitles
from app.montage.timeline import effective_fit, extract, plan
from app.schemas.audio import AudioClip
from app.schemas.generation import Video, VideoMontage
from app.schemas.montage import Montage, MontageJob, MontagePlan, MontageSpec
from app.services import videos
from app.services.tasks import Task, TaskManager

SCRIPT = PROJECT_ROOT / "video_editor" / "amina_montage.py"
SUBTITLES_FILE = "sous-titres.ass"
# Les premières images comprennent l'ouverture des fichiers : elles ne servent pas à l'estimation du temps restant.
WARMUP_FRAMES = 10


def work_dir() -> Path:
    return get_settings().data_dir / "montage"


def log_path() -> Path:
    return get_settings().data_dir / "logs" / "montage.log"


def build_command(job_file: Path) -> list[str]:
    return media.script_command(SCRIPT, job_file)


def known_media(spec: MontageSpec) -> tuple[dict[str, Video], dict[str, AudioClip]]:
    """Vidéos du montage, et tous ses sons, y compris les voix contenues dans les vidéos sonorisées."""
    found = {video.id: video for video in videos.list_videos() if any(clip.video_id == video.id for clip in spec.clips)}
    wanted = {track.audio_id for track in spec.tracks}
    wanted |= {track.audio_id for video in found.values() if video.sound for track in video.sound.tracks}
    return found, {clip.id: clip for clip in sounds_library.list_clips() if clip.id in wanted} if wanted else {}


def plan_montage(spec: MontageSpec) -> MontagePlan:
    return plan(spec, *known_media(spec), media_ready=media.is_ready())


class _Export(Task[MontageJob]):
    def __init__(self, montage: Montage, total_frames: int) -> None:
        now = datetime.now(timezone.utc)
        super().__init__(
            MontageJob(
                id=uuid.uuid4().hex,
                montage_id=montage.id,
                montage_name=montage.name,
                state="preparing",
                total_steps=total_frames,
                started_at=now,
            ),
            work_dir(),
        )
        self.has_audio = False
        self._measured_from: tuple[int, float] | None = None

    def on_event(self, event: dict[str, object]) -> None:
        if event["event"] == "encoding":
            self.update(state="encoding")
        elif event["event"] == "frame":
            frame, total, now = int(event["frame"]), int(event["total"]), time.monotonic()  # type: ignore[call-overload]
            eta = None
            if self._measured_from is None:
                if frame >= WARMUP_FRAMES:
                    self._measured_from = frame, now
            elif frame > self._measured_from[0]:
                first, since = self._measured_from
                eta = round((now - since) / (frame - first) * (total - frame), 1)
            self.update(step=frame, eta_s=eta)
        elif event["event"] == "video":
            self.has_audio = bool(event["has_audio"])


class MontageManager(TaskManager[MontageJob]):
    def __init__(self) -> None:
        super().__init__("amina-montage", "MONTAGE_RUNNING", lambda: (log_path(),))

    def start(self, montage: Montage) -> MontageJob:
        if not media.is_ready():
            raise EngineError("MEDIA_NOT_INSTALLED")
        found, sounds = known_media(montage.spec)
        planned = plan(montage.spec, found, sounds, media_ready=True)
        if not planned.ready:
            blocking = next(check for check in planned.checks if check.severity == "critical")
            raise EngineError(blocking.code, **blocking.params)
        return self._start(_Export(montage, planned.frames), lambda task: {"video": _export(task, montage, planned, found)})


def _export(task: Task[MontageJob], montage: Montage, planned: MontagePlan, found: Mapping[str, Video]) -> Video:
    assert isinstance(task, _Export)
    release_idle_engine()
    spec = montage.spec
    burned = spec.subtitles.burned and bool(subtitles.visible(spec.subtitles.cues))
    if burned:
        text = subtitles.to_ass(spec.subtitles, planned.width, planned.height)
        (task.folder / SUBTITLES_FILE).write_text(text, encoding="utf-8")
    partial = task.folder / "montage.mp4"
    clips = []
    for clip, where in zip(spec.clips, planned.clips, strict=True):
        video = found[clip.video_id]
        clips.append(
            {
                "path": str(videos.video_path(video.id).resolve()),
                "start_s": extract(clip, video)[0],
                "frames": where.frames,
                "fit": effective_fit(clip, video, planned.width, planned.height),
                "focus": clip.focus,
                "volume": clip.volume,
                "has_audio": video.has_audio,
                "transition": clip.transition,
                "shared": where.transition_frames,
            }
        )
    media.execute(
        build_command,
        {
            "folder": str(task.folder.resolve()),
            "output": str(partial.resolve()),
            "width": planned.width,
            "height": planned.height,
            "fps": planned.fps,
            "clips": clips,
            "tracks": [
                {**track.model_dump(), "path": str(sounds_library.clip_path(track.audio_id).resolve())} for track in spec.tracks
            ],
            "opening_s": spec.opening_s,
            "closing_s": spec.closing_s,
            "subtitles": SUBTITLES_FILE if burned else None,
        },
        task.runner,
        task.on_event,
        folder=work_dir(),
        failure_code="MONTAGE_FAILED",
        log=log_path(),
    )
    target = videos.video_path(task.info.id)
    target.parent.mkdir(parents=True, exist_ok=True)
    task.runner.check()
    shutil.move(partial, target)
    projects = {video.project_id for video in found.values()}
    video = Video(
        id=task.info.id,
        source="montage",
        project_id=projects.pop() if len(projects) == 1 else None,
        title=montage.name,
        model_id="montage",
        model_name="FFmpeg",
        width=planned.width,
        height=planned.height,
        frames=planned.frames,
        fps=planned.fps,
        steps=0,
        size_bytes=target.stat().st_size,
        generation_s=task.elapsed_s,
        created_at=datetime.now(timezone.utc),
        montage=VideoMontage(
            montage_id=montage.id, clips=len(spec.clips), has_audio=task.has_audio, burned_subtitles=burned
        ),
    )
    videos.add_video(video)
    return video


_manager: MontageManager | None = None
_manager_lock = threading.Lock()


def get_montage_manager() -> MontageManager:
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = MontageManager()
        return _manager


def set_montage_manager(manager: MontageManager | None) -> None:
    """Pour les tests."""
    global _manager
    with _manager_lock:
        _manager = manager
