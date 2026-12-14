"""Montage : ligne de temps, vérifications, sous-titres, export (programme remplacé par un double) et API."""

from __future__ import annotations

import json
import sys
import textwrap
from array import array
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.audio import library as sounds_library
from app.audio import media, voice_track
from app.audio.pocket import SAMPLE_RATE
from app.core.database import connect
from app.engine.errors import EngineError
from app.main import app
from app.montage import jobs, subtitles, timeline
from app.montage.library import montages
from app.schemas.audio import AudioClip, MixTrack, SpokenSegment
from app.schemas.generation import Video, VideoSound, VideoTrack
from app.schemas.montage import Montage, MontageClip, MontageInput, MontageSpec, SubtitleCue, Subtitles
from app.services import videos
from app.services.compute import exclusive_compute

# Double du script video_editor/amina_montage.py : mêmes événements, sans FFmpeg.
FAKE_EXPORT = textwrap.dedent(
    """
    import json, sys, time
    job = json.load(open(sys.argv[1], encoding="utf-8"))
    json.dump(job, open(sys.argv[2], "w", encoding="utf-8"))
    def emit(event, **data): print("AMINA " + json.dumps({"event": event, **data}), flush=True)
    total = sum(clip["frames"] - clip["shared"] for clip in job["clips"])
    emit("encoding", total=total)
    for frame in range(5, total + 1, 5):
        emit("frame", frame=frame, total=total)
        if job["fps"] == 30: time.sleep(0.2)
    if job["opening_s"] == 3:
        emit("failed", detail="ValueError: aucune image"); sys.exit(1)
    open(job["output"], "wb").write(b"montage")
    emit("video", frames=total, duration_s=total / job["fps"], has_audio=any(clip["has_audio"] for clip in job["clips"]))
    emit("done")
    """
)


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "Créations d'été"
    settings = media.get_settings()
    replaced = type(settings)(**{**settings.__dict__, "data_dir": root})
    for module in (media, videos, jobs):
        monkeypatch.setattr(module, "get_settings", lambda: replaced)
    monkeypatch.setattr("app.api.montage.get_settings", lambda: replaced)
    root.mkdir()
    (root / "export.py").write_text(FAKE_EXPORT, encoding="utf-8")
    monkeypatch.setattr(jobs, "build_command", lambda job: [sys.executable, "-u", str(root / "export.py"), str(job), str(root / "tache.json")])
    monkeypatch.setattr(media, "is_ready", lambda: True)
    with connect() as connection:
        for table in ("audios", "videos", "montages"):
            connection.execute(f"DELETE FROM {table}")  # noqa: S608
    return root


@pytest.fixture
def manager(data_dir: Path):  # noqa: ANN201
    instance = jobs.MontageManager()
    jobs.set_montage_manager(instance)
    yield instance
    instance.cancel()
    instance.wait(10)
    jobs.set_montage_manager(None)


@pytest.fixture
def client(manager: jobs.MontageManager) -> TestClient:
    return TestClient(app, base_url="http://127.0.0.1:8100")


def _video(video_id: str = "v1", *, frames: int = 96, fps: int = 24, width: int = 1280, height: int = 720, **fields: object) -> Video:
    return Video(
        id=video_id,
        title="Promenade",
        model_id="blender-eevee",
        model_name="Blender",
        width=width,
        height=height,
        fps=fps,
        frames=frames,
        steps=16,
        size_bytes=5,
        generation_s=60,
        created_at=datetime.now(timezone.utc),
        **fields,  # type: ignore[arg-type]
    )


def _store_video(video_id: str = "v1", **fields: object) -> Video:
    target = videos.video_path(video_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"video")
    video = _video(video_id, **fields)  # type: ignore[arg-type]
    videos.add_video(video)
    return video


def _sound(audio_id: str = "s1", *, duration_s: float = 3, segments: tuple[SpokenSegment, ...] = ()) -> AudioClip:
    return AudioClip(
        id=audio_id,
        kind="voice",
        title="Narration",
        duration_s=duration_s,
        sample_rate=24000,
        channels=1,
        size_bytes=1,
        peaks=[],
        model_id="pocket-tts-fr",
        model_name="Pocket",
        seed=1,
        compute_s=1,
        created_at=datetime.now(timezone.utc),
        segments=list(segments),
    )


def _clip(video_id: str = "v1", **fields: object) -> MontageClip:
    return MontageClip(video_id=video_id, **fields)  # type: ignore[arg-type]


def _codes(spec: MontageSpec, found: dict[str, Video], sounds: dict[str, AudioClip] | None = None) -> dict[str, str]:
    return {check.code: check.severity for check in timeline.plan(spec, found, sounds or {}, media_ready=True).checks}


# --- Ligne de temps -----------------------------------------------------------------------------------------


def test_clips_follow_each_other_and_share_their_transitions() -> None:
    placed = timeline.place([(_clip(transition="fade", transition_s=1), 4), (_clip(), 3), (_clip(transition="fade"), 2)], 24)
    assert [(item.first_frame, item.frames, item.transition_frames) for item in placed] == [(0, 96, 24), (72, 72, 0), (144, 48, 0)]


def test_transition_never_exceeds_half_of_a_short_clip() -> None:
    placed = timeline.place([(_clip(transition="slide", transition_s=2), 4), (_clip(transition="fade", transition_s=2), 0.5), (_clip(), 4)], 24)
    assert [item.transition_frames for item in placed] == [6, 6, 0]
    assert all(item.frames >= 1 for item in timeline.place([(_clip(), 0.001)], 24))


def test_rounding_matches_javascript() -> None:
    assert [timeline.round_half_up(value) for value in (2.5, 3.5, 2.49, 0.5)] == [3, 4, 2, 1]


def test_extract_stays_inside_the_video() -> None:
    video = _video(frames=48)
    assert timeline.extract(_clip(start_s=0.5), video) == (0.5, 2)
    assert timeline.extract(_clip(start_s=1, end_s=50), video) == (1, 2)
    assert timeline.extract(_clip(start_s=9), video) == (2, 2)


def test_nearly_identical_shapes_fill_the_frame() -> None:
    wan = _video(width=832, height=480)
    assert timeline.effective_fit(_clip(), wan, 1280, 720) == "cover"
    assert timeline.effective_fit(_clip(), wan, 720, 1280) == "blur"
    assert timeline.effective_fit(_clip(fit="contain"), wan, 1280, 720) == "contain", "un choix explicite est respecté"


def test_plan_reports_exact_length_and_size() -> None:
    spec = MontageSpec(clips=[_clip(transition="fade", transition_s=0.5), _clip()], aspect_ratio="9:16", resolution="1080p")
    plan = timeline.plan(spec, {"v1": _video()}, {}, media_ready=True)
    assert (plan.width, plan.height, plan.frames, plan.duration_s, plan.ready) == (1080, 1920, 180, 7.5, True)
    assert not timeline.plan(spec, {"v1": _video()}, {}, media_ready=False).ready


def test_plan_checks() -> None:
    found, sounds = {"v1": _video(), "wan": _video("wan", fps=16, width=832, height=480), "long": _video("long", frames=24 * 400)}, {"s1": _sound()}
    assert _codes(MontageSpec(), found) == {"NO_CLIP": "critical"}
    assert _codes(MontageSpec(clips=[_clip("perdue"), _clip()]), found) == {"VIDEO_MISSING": "critical"}
    assert _codes(MontageSpec(clips=[_clip("long"), _clip("long")]), found) == {"MONTAGE_TOO_LONG": "critical"}
    assert _codes(MontageSpec(clips=[_clip()], tracks=[MixTrack(audio_id="perdu")]), found) == {"SOUND_MISSING": "critical"}
    assert _codes(MontageSpec(clips=[_clip()], tracks=[MixTrack(audio_id="s1", start_s=5)]), found, sounds) == {"SOUND_OUTSIDE": "warning"}
    assert _codes(MontageSpec(clips=[_clip()], tracks=[MixTrack(audio_id="s1", start_s=2)]), found, sounds) == {"SOUND_OVERFLOW": "warning"}
    assert _codes(MontageSpec(clips=[_clip()], tracks=[MixTrack(audio_id="s1", start_s=2, loop=True)]), found, sounds) == {}
    late = Subtitles(cues=[SubtitleCue(start_s=6, end_s=7, text="trop tard")])
    assert _codes(MontageSpec(clips=[_clip()], subtitles=late), found) == {"SUBTITLE_OUTSIDE": "warning"}
    assert _codes(MontageSpec(clips=[_clip("wan")], resolution="1080p"), found) == {"UPSCALED": "info", "UNEVEN_FRAME_RATE": "info"}
    assert _codes(MontageSpec(clips=[_clip("wan")], aspect_ratio="9:16", resolution="480p"), found) == {"UNEVEN_FRAME_RATE": "info"}


@pytest.mark.parametrize(
    "fields", [{"start_s": 2, "end_s": 2}, {"start_s": -1}, {"transition_s": 9}, {"transition": "explosion"}, {"volume": 3}, {"focus": 2}]
)
def test_impossible_clips_are_refused(fields: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _clip(**fields)


# --- Sous-titres ----------------------------------------------------------------------------------------------


def test_text_is_cut_at_sentences_then_clauses_then_words() -> None:
    text = "Bienvenue au musée. Ici, chaque salle raconte une époque de l'humanité, depuis les premières peintures jusqu'aux robots d'aujourd'hui ! Entrez."
    pieces = subtitles.split_text(text, 48)
    assert " ".join(pieces) == text, "aucun mot perdu"
    assert all(len(piece) <= 48 for piece in pieces)
    assert pieces[0] == "Bienvenue au musée."
    assert pieces[-1].endswith("Entrez.")
    words = subtitles.split_text("un texte sans aucune ponctuation qui continue encore et encore sans jamais vouloir prendre une respiration", 44)
    assert len(words) == 3 and max(map(len, words)) - min(map(len, words)) < 16, "les morceaux ont des longueurs proches"


def test_very_long_word_is_kept() -> None:
    assert subtitles.split_text("a" * 120, 44) == ["a" * 120]


def test_short_sentences_are_grouped() -> None:
    assert subtitles.split_text("Oui. Bien sûr. M. Martin vous attend dans la grande salle du musée.", 60) == [
        "Oui. Bien sûr.",
        "M. Martin vous attend dans la grande salle du musée.",
    ]


def test_cut_moves_to_the_silence_of_the_voice() -> None:
    """Deux phrases de même longueur, mais la voix se tait à 2,4 s et non au milieu (2 s)."""
    samples = array("h", (0 if 2.3 < i / SAMPLE_RATE < 2.5 else 8000 * (1 if i % 40 < 20 else -1) for i in range(4 * SAMPLE_RATE)))
    segment = SpokenSegment(voice="Estelle", text="Voici la première phrase. Voilà la deuxième phrase.", start_s=0, end_s=4)
    first, second = subtitles.segment_cues(segment, 30, samples)
    assert first.end_s == second.start_s == pytest.approx(2.4, abs=0.08)
    assert subtitles.segment_cues(segment, 30)[0].end_s == pytest.approx(2, abs=0.1), "sans la voix : estimation par la longueur"


def test_suggestions_follow_the_voices_of_the_montage(data_dir: Path) -> None:
    voice = _sound(segments=(SpokenSegment(voice="Estelle", text="Bonjour à tous.", start_s=0.5, end_s=2),))
    voice_track.write_wav(sounds_library.clip_path("s1"), array("h", bytes(2 * 3 * SAMPLE_RATE)))
    track = VideoTrack(audio_id="s1", title="Narration", kind="voice", start_s=1, volume=1, loop=False, fade_in_s=0, fade_out_s=0)
    sounding = _video("son", sound=VideoSound(source_video_id="v1", fit="video", tracks=[track]))
    found, sounds = {"v1": _video(), "son": sounding}, {"s1": voice}

    added = MontageSpec(clips=[_clip()], tracks=[MixTrack(audio_id="s1", start_s=1)])
    (cue,) = subtitles.suggest(added, found, sounds)
    assert (cue.start_s, cue.end_s, cue.text) == (1.5, 3.25, "Bonjour à tous."), "0,25 s de plus pour finir de lire"

    inside = MontageSpec(clips=[_clip(), _clip("son", start_s=1)])
    (cue,) = subtitles.suggest(inside, found, sounds)
    assert (cue.start_s, cue.end_s) == (4.5, 6.25), "position du clip, moins le début coupé"

    cut = MontageSpec(clips=[_clip("son", end_s=2), _clip()])
    (cue,) = subtitles.suggest(cut, found, sounds)
    assert (cue.start_s, cue.end_s) == (1.5, 2.25), "la voix s'arrête avec l'extrait"

    both = MontageSpec(clips=[_clip("son")], tracks=[MixTrack(audio_id="s1", start_s=2)])
    assert [(cue.start_s, cue.end_s) for cue in subtitles.suggest(both, found, sounds)] == [(1.5, 2.5), (2.5, 4)], "jamais deux à la fois"

    assert subtitles.suggest(MontageSpec(clips=[_clip("son", volume=0)]), found, sounds) == []
    assert subtitles.suggest(MontageSpec(tracks=[MixTrack(audio_id="s1")]), found, sounds) == []


def test_only_one_subtitle_at_a_time() -> None:
    cues = [SubtitleCue(start_s=3, end_s=5, text="B"), SubtitleCue(start_s=1, end_s=4, text=" A "), SubtitleCue(start_s=4, end_s=6, text="  ")]
    assert [(cue.start_s, cue.end_s, cue.text) for cue in subtitles.visible(cues)] == [(1, 3, "A"), (3, 5, "B")]


def test_srt_file() -> None:
    cues = [
        SubtitleCue(start_s=0, end_s=1.5, text="Première\n\nligne"),
        SubtitleCue(start_s=59.9996, end_s=61.25, text="« Fin »"),
    ]
    assert subtitles.to_srt(cues) == (
        "1\n00:00:00,000 --> 00:00:01,500\nPremière\nligne\n\n2\n00:01:00,000 --> 00:01:01,250\n« Fin »\n"
    )


def test_ass_text_cannot_contain_commands() -> None:
    script = subtitles.to_ass(Subtitles(cues=[SubtitleCue(start_s=0, end_s=1, text="{\\b1}gras\ndeux")]), 1280, 720)
    line = script.strip().splitlines()[-1]
    assert line.startswith("Dialogue: 0,00:00:00.00,00:00:01.00,AMINA,,0,0,0,,")
    assert "\\N" in line and "{\\b1}" not in line and "\\{" in line


def test_subtitle_style_follows_the_frame() -> None:
    def style(**fields: object) -> list[str]:
        script = subtitles.to_ass(Subtitles(**fields), 720, 1280)  # type: ignore[arg-type]
        return next(line for line in script.splitlines() if line.startswith("Style:")).split(",")

    outline, box = style(), style(style="box", position="top", size="large")
    assert (outline[1], outline[2], outline[15], outline[18]) == ("Arial", "48", "1", "2")
    assert outline[21] == "154", "plus haut en vertical"
    assert (box[2], box[15], box[18]) == ("61", "4", "8")
    assert style(style="yellow")[3] == "&H0000E1FF"


# --- Export --------------------------------------------------------------------------------------------------------


def _montage(**fields: object) -> Montage:
    return montages.create(MontageInput(name="Visite guidée", spec=MontageSpec(**fields)))  # type: ignore[arg-type]


def test_export_creates_a_video_of_the_library(manager: jobs.MontageManager, data_dir: Path) -> None:
    _store_video("v1", project_id="p1")
    _store_video("wan", fps=16, frames=33, width=832, height=480, project_id="p1")
    montage = _montage(
        clips=[_clip(transition="fade", start_s=1), _clip("wan", volume=0.5)],
        subtitles=Subtitles(cues=[SubtitleCue(start_s=0, end_s=1, text="Bonjour")]),
    )
    manager.start(montage)
    manager.wait(20)
    job = manager.job
    assert job is not None and job.state == "completed", job
    assert job.video is not None and (job.step, job.total_steps) == (110, 110)
    stored = videos.list_videos()[0]
    assert stored == job.video and stored.source == "montage" and stored.title == "Visite guidée"
    assert (stored.frames, stored.fps, stored.width, stored.project_id, stored.has_audio) == (110, 24, 1280, "p1", False)
    assert stored.montage is not None and stored.montage.burned_subtitles and stored.montage.clips == 2
    sent = json.loads((data_dir / "tache.json").read_text(encoding="utf-8"))
    assert [(clip["start_s"], clip["frames"], clip["shared"], clip["fit"]) for clip in sent["clips"]] == [(1, 72, 12, "cover"), (0, 50, 0, "cover")]
    assert sent["subtitles"] == "sous-titres.ass"
    assert not any(jobs.work_dir().iterdir()), "aucun fichier de travail ne reste"
    assert videos.video_path("v1").read_bytes() == b"video", "les originaux ne changent pas"


def test_export_can_be_cancelled(manager: jobs.MontageManager) -> None:
    _store_video()
    manager.start(_montage(clips=[_clip()], fps=30))
    with pytest.raises(EngineError, match="MONTAGE_RUNNING"), exclusive_compute():
        pass
    cancelled = manager.cancel()
    assert cancelled is not None and cancelled.cancelling
    manager.wait(10)
    assert manager.job is not None and manager.job.state == "cancelled" and manager.job.video is None
    assert len(videos.list_videos()) == 1 and manager.cancel() is None


def test_failed_export_is_explained_and_keeps_nothing(manager: jobs.MontageManager) -> None:
    _store_video()
    manager.start(_montage(clips=[_clip()], opening_s=3))
    manager.wait(20)
    assert manager.job is not None and manager.job.state == "failed" and manager.job.error is not None
    assert manager.job.error.code == "MONTAGE_FAILED" and "aucune image" in str(manager.job.error.params)
    assert len(videos.list_videos()) == 1


def test_impossible_montages_are_not_started(manager: jobs.MontageManager, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(EngineError, match="NO_CLIP"):
        manager.start(_montage())
    with pytest.raises(EngineError, match="VIDEO_MISSING"):
        manager.start(_montage(clips=[_clip("perdue")]))
    monkeypatch.setattr(media, "is_ready", lambda: False)
    with pytest.raises(EngineError, match="MEDIA_NOT_INSTALLED"):
        manager.start(_montage())
    assert manager.job is None


# --- API -----------------------------------------------------------------------------------------------------------------


def test_api_saves_montages(client: TestClient) -> None:
    _store_video()
    body = {"name": "  Film  ", "spec": {"clips": [{"video_id": "v1"}]}}
    created = client.post("/api/montage/montages", json=body).json()
    assert created["name"] == "Film" and created["spec"]["clips"][0]["fit"] == "blur"
    path = f"/api/montage/montages/{created['id']}"
    updated = client.put(path, json={**body, "name": "Film 2"}).json()
    assert client.get(path).json() == updated and client.get("/api/montage/montages").json() == [updated]
    refused = client.delete("/api/videos/v1")
    assert (refused.status_code, refused.json()["detail"]) == (409, {"code": "USED_IN_MONTAGE", "params": {"montages": "Film 2"}})
    assert client.delete(path).status_code == 204
    assert client.get(path).json()["detail"]["code"] == "MONTAGE_NOT_FOUND"
    assert client.put(path, json=body).status_code == client.delete(path).status_code == 404
    assert client.delete("/api/videos/v1").status_code == 204


def test_api_plan_options_and_subtitles(client: TestClient) -> None:
    _store_video()
    options = client.get("/api/montage/options").json()
    assert options["sizes"]["720p"]["9:16"] == [720, 1280] and options["limits"]["clips_max"] == 40
    plan = client.post("/api/montage/plan", json={"clips": [{"video_id": "v1"}]}).json()
    assert plan["ready"] and plan["duration_s"] == 4
    assert client.post("/api/montage/subtitles", json={"clips": [{"video_id": "v1"}]}).json() == {"cues": []}
    assert client.post("/api/montage/plan", json={"clips": [{"video_id": "v1", "start_s": 3, "end_s": 1}]}).status_code == 422


def test_api_exports_a_subtitle_file(client: TestClient, data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shown: list[Path] = []
    monkeypatch.setattr("app.api.montage.files.reveal", shown.append)
    empty = _montage(clips=[_clip()])
    assert client.post(f"/api/montage/montages/{empty.id}/srt").json()["detail"]["code"] == "NO_SUBTITLE"
    montage = _montage(subtitles=Subtitles(burned=False, cues=[SubtitleCue(start_s=0, end_s=1, text="Été")]))
    first, second = (client.post(f"/api/montage/montages/{montage.id}/srt").json() for _ in range(2))
    assert first["filename"] != second["filename"] and first["filename"].startswith("Visite guidée ")
    assert (data_dir / "exports-montage" / first["filename"]).read_bytes() == "﻿1\r\n00:00:00,000 --> 00:00:01,000\r\nÉté\r\n".encode()
    assert len(shown) == 2


def test_api_export_job(client: TestClient, manager: jobs.MontageManager) -> None:
    _store_video()
    assert client.get("/api/montage/job").json() is None
    assert client.post("/api/montage/job/cancel").json()["detail"]["code"] == "NO_MONTAGE_JOB"
    montage = _montage(clips=[_clip()], fps=30)
    started = client.post(f"/api/montage/montages/{montage.id}/export")
    assert started.status_code == 202 and started.json()["montage_name"] == "Visite guidée"
    again = client.post(f"/api/montage/montages/{montage.id}/export")
    assert (again.status_code, again.json()["detail"]["code"]) == (409, "MONTAGE_RUNNING")
    assert client.post("/api/montage/job/cancel").json()["cancelling"]
    manager.wait(10)
    assert client.get("/api/montage/job").json()["state"] == "cancelled"
    blocked = client.post(f"/api/montage/montages/{_montage().id}/export")
    assert (blocked.status_code, blocked.json()["detail"]["code"]) == (400, "NO_CLIP")
    assert client.post("/api/montage/montages/inconnu/export").status_code == 404
