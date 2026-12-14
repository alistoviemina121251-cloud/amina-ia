"""Audio : voix, bruitages, sonorisation, bibliothèque et API. Pocket TTS, FFmpeg et ComfyUI sont remplacés par des doubles."""

from __future__ import annotations

import json
import math
import sys
import textwrap
import threading
import time
import wave
from array import array
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.audio import jobs, library, media, pocket, voice_track
from app.audio.catalog import AUDIO_CATALOG, ENGINE_NAMES, SOUND_MODEL, SOUND_PRESETS, VOICES, get_audio_model, voice_model_id, voices_for
from app.core.database import connect
from app.engine import workflows
from app.engine.client import NodeProgress, NodeStarted, OutputFile
from app.engine.errors import EngineError, GenerationCancelled
from app.engine.process import engine_output_dir
from app.main import app
from app.schemas.audio import MixRequest, MixTrack, SoundRequest, VoiceLine, VoiceRequest
from app.schemas.generation import Video
from app.services import generation as generation_service
from app.services import model_manager, storage, videos
from app.services.compatibility import audio_compatibility
from app.services.compute import exclusive_compute
from app.services.generation import GenerationManager

from .conftest import make_report
from .test_generation import FakeEngine

RATE = pocket.SAMPLE_RATE

# Écrit un vrai WAV : une seconde de son par tranche de 10 caractères. Les textes spéciaux simulent les pannes.
FAKE_POCKET = textwrap.dedent(
    """
    import os, struct, sys, time, wave, math
    text = sys.stdin.buffer.read().decode("utf-8")
    output = sys.argv[1]
    seed = int(os.environ["POCKET_TTS_SEED"])
    if "attendre" in text:
        print("INFO: Generated: 100 ms of audio in 50 ms", flush=True)
        time.sleep(60)
    if seed % 10 < text.count("bafouille"):
        print("Error: Maximum generation length reached without EOS", flush=True)
        sys.exit(1)
    if "panne" in text:
        print("Error: modele illisible", flush=True)
        sys.exit(1)
    seconds = max(1, len(text) // 10)
    with wave.open(output, "wb") as out:
        out.setnchannels(1); out.setsampwidth(2); out.setframerate(24000)
        out.writeframes(b"".join(struct.pack("<h", int(3000 * math.sin(i / 10))) for i in range(24000 * seconds)))
    print(f"INFO: Generated: {seconds * 1000} ms of audio in 10 ms", flush=True)
    """
)

# Double du script engine/audio/amina_audio.py : mêmes tâches et mêmes événements, sans FFmpeg.
FAKE_MEDIA = textwrap.dedent(
    """
    import json, shutil, sys, wave
    job = json.load(open(sys.argv[1], encoding="utf-8"))
    def emit(event, **data): print("AMINA " + json.dumps({"event": event, **data}), flush=True)
    print(json.dumps(job), file=open(sys.argv[2], "w", encoding="utf-8"))
    if job["operation"] == "convert":
        if job["input"].endswith(".wav"):
            with wave.open(job["input"]) as source: frames, data = source.getnframes(), source.readframes(source.getnframes())
            kept = data[: 2 * int(frames / job.get("speed", 1))]
        else:
            kept = b"\\x10\\x20" * int(job["sample_rate"] * job["channels"] * job["max_s"])
        with wave.open(job["output"], "wb") as out:
            out.setnchannels(job["channels"]); out.setsampwidth(2); out.setframerate(job["sample_rate"]); out.writeframes(kept)
        emit("audio", duration_s=len(kept) / 2 / job["channels"] / job["sample_rate"], peaks=[0.5] * 160)
    elif "refusée" in job["video"]:
        emit("failed", detail="ValueError: aucune image")
        sys.exit(1)
    else:
        emit("mixing", total=48, reencoded=False)
        emit("frame", frame=24, total=48)
        shutil.copy(job["video"], job["output"])
        emit("video", frames=48, duration_s=2.0, reencoded=False, peak=0.5)
    emit("done")
    """
)


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Dossier accentué, avec Pocket TTS et les fichiers français et anglais « installés » (vides)."""
    root = tmp_path / "Créations d'été"
    settings = media.get_settings()
    replaced = type(settings)(**{**settings.__dict__, "data_dir": root, "engine_dir": root / "engine"})
    for module in (media, pocket, videos, storage):
        if hasattr(module, "get_settings"):
            monkeypatch.setattr(module, "get_settings", lambda: replaced)
    (root / "engine" / "voice").mkdir(parents=True)
    pocket.executable().write_bytes(b"exe")
    (root / "engine" / "voice" / pocket.MARKER_NAME).write_text('{"pocket_tts": "4.0.1"}', encoding="utf-8")
    with connect() as connection:
        connection.execute("DELETE FROM audios")
        connection.execute("DELETE FROM videos")
    return root


@pytest.fixture
def media_job(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Remplace les deux programmes par leurs doubles. Renvoie la trace de la dernière opération demandée."""
    (data_dir / "pocket.py").write_text(FAKE_POCKET, encoding="utf-8")
    (data_dir / "media.py").write_text(FAKE_MEDIA, encoding="utf-8")
    trace = data_dir / "derniere.json"
    monkeypatch.setattr(
        pocket, "build_command", lambda config, voice, output: [sys.executable, "-u", str(data_dir / "pocket.py"), str(output)]
    )
    monkeypatch.setattr(
        media, "build_command", lambda job_file: [sys.executable, "-u", str(data_dir / "media.py"), str(job_file), str(trace)]
    )
    monkeypatch.setattr(media, "is_ready", lambda: True)
    monkeypatch.setattr(jobs, "engine_is_installed", lambda: True)
    return trace


@pytest.fixture
def manager(media_job: Path, monkeypatch: pytest.MonkeyPatch):  # noqa: ANN201
    monkeypatch.setattr(model_manager, "is_installed", lambda models_dir, model: True)
    instance = jobs.AudioManager()
    yield instance
    instance.shutdown()
    instance.wait(10)


class FakeSoundClient:
    def __init__(self, *, hold: bool = False) -> None:
        self.hold = hold
        self.sampling = threading.Event()
        self.workflow: workflows.Workflow = {}

    def run(self, workflow, on_event, cancel):  # noqa: ANN001, ANN201
        self.workflow = workflow
        for node in ("checkpoint", "sampler"):
            on_event(NodeStarted(node))
        on_event(NodeProgress("sampler", 3, 8))
        self.sampling.set()
        if self.hold:
            assert cancel.wait(10)
            raise GenerationCancelled
        on_event(NodeStarted("decode"))
        name = f"{workflow['save']['inputs']['filename_prefix']}_00001_.flac"
        engine_output_dir().mkdir(parents=True, exist_ok=True)
        (engine_output_dir() / name).write_bytes(b"fLaC")
        return [OutputFile(name, "")]


@pytest.fixture
def generation(monkeypatch: pytest.MonkeyPatch):  # noqa: ANN201
    """ComfyUI simulé, partagé par les générations et les bruitages."""
    instance = GenerationManager(FakeEngine(), FakeSoundClient(), idle_stop_s=600)  # type: ignore[arg-type]
    monkeypatch.setattr(jobs, "get_generation_manager", lambda: instance)
    yield instance
    instance.shutdown()


def _voice(*lines: tuple[str, str], **changes: object) -> VoiceRequest:
    spoken = lines or (("estelle", "Il était une fois un musée."),)
    return VoiceRequest(**{"language": "fr", "seed": 10, "lines": [VoiceLine(voice=v, text=t) for v, t in spoken], **changes})


def _done(manager: jobs.AudioManager):  # noqa: ANN202
    manager.wait(30)
    assert manager.job is not None
    return manager.job


def _video(video_id: str, path_name: str | None = None) -> Video:
    target = videos.video_path(video_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"video")
    video = Video(
        id=video_id,
        title="Promenade",
        model_id="blender-eevee",
        model_name="Blender",
        width=1280,
        height=720,
        fps=24,
        frames=96,
        steps=16,
        guidance=0,
        seed=0,
        size_bytes=5,
        generation_s=60,
        created_at=datetime.now(timezone.utc),
    )
    videos.add_video(video)
    return video


# --- Catalogue --------------------------------------------------------------------------------------------


def test_catalog_is_consistent() -> None:
    assert [model.id for model in AUDIO_CATALOG] == [*(f"pocket-tts-{language}" for language in ENGINE_NAMES), SOUND_MODEL.id]
    assert len({voice.id for voice in VOICES}) == len(VOICES)
    for model in AUDIO_CATALOG:
        assert model.license_url and model.source_url and set(model.notes) == {"fr", "en"}
        for file in model.files:
            assert len(file.sha256 or "") == 64 and file.size_bytes > 0
            assert len(file.revision) == 40, "version épinglée sur un commit"
    for language in ENGINE_NAMES:
        stems = {Path(file.filename).stem for file in get_audio_model(voice_model_id(language)).files if file.role == "voice"}
        assert stems == {voice.id for voice in voices_for(language)}


def test_voices_with_restrictive_or_unknown_licences_are_excluded() -> None:
    assert not {"cosette", "jean", "juergen", "rafael"} & {voice.id for voice in VOICES}
    assert all(voice.credit.endswith(("CC0", "CC BY 4.0")) for voice in VOICES)


def test_sound_presets_are_within_limits() -> None:
    for preset in SOUND_PRESETS:
        SoundRequest(prompt=preset.prompt, duration_s=preset.duration_s)


def test_sound_model_needs_an_nvidia_card_but_voices_do_not() -> None:
    laptop = make_report(vram_gb=None, ram_gb=8, disk_free_gb=50, nvidia=False)
    assert audio_compatibility(get_audio_model("pocket-tts-fr"), laptop) == "compatible"
    assert audio_compatibility(SOUND_MODEL, laptop) == "incompatible"
    assert audio_compatibility(SOUND_MODEL, make_report(vram_gb=4, ram_gb=12, disk_free_gb=50)) == "compatible"


# --- Pocket TTS ---------------------------------------------------------------------------------------------


def test_model_config_uses_only_local_files(tmp_path: Path) -> None:
    for language in ENGINE_NAMES:
        config = model_config = pocket.model_config(language, tmp_path)
        assert config["weights_path"] == str(tmp_path / "model.safetensors")
        assert "hf://" not in json.dumps(model_config)
        layers = model_config["flow_lm"]["transformer"]["num_layers"]  # type: ignore[index]
        assert layers == (24 if language == "fr" else 6)
    assert pocket.model_config("en", tmp_path)["default_temperature"] == 0.3
    assert "default_temperature" not in pocket.model_config("fr", tmp_path)


def test_pocket_cannot_reach_the_internet(tmp_path: Path) -> None:
    environment = pocket._environment(5)
    assert environment["HF_ENDPOINT"] == "http://127.0.0.1:9" and environment["HF_HUB_OFFLINE"] == "1"
    command = pocket.build_command(tmp_path / "c.yaml", tmp_path / "v.safetensors", tmp_path / "o.wav")
    assert command[1:4] == ["generate", "--text", "-"], "le texte passe par l'entrée standard, jamais par la ligne de commande"


def test_install_needs_both_the_marker_and_the_program(data_dir: Path) -> None:
    assert pocket.read_install().pocket_tts == "4.0.1"
    pocket.executable().unlink()
    assert pocket.read_install() is None


# --- Assemblage -----------------------------------------------------------------------------------------------


def _tone(path: Path, seconds: float, amplitude: int) -> Path:
    voice_track.write_wav(path, array("h", (int(amplitude * math.sin(i / 10)) for i in range(int(seconds * RATE)))))
    return path


def test_assembled_voices_share_the_same_level_and_are_separated_by_silence(tmp_path: Path) -> None:
    quiet, loud = _tone(tmp_path / "a.wav", 1, 800), _tone(tmp_path / "b.wav", 2, 15000)
    placed = voice_track.assemble([quiet, loud], tmp_path / "piste.wav", 0.5)
    assert [(item.start_s, item.end_s) for item in placed] == [(0, 1), (1.5, 3.5)]
    samples = voice_track.read_wav(tmp_path / "piste.wav")
    assert len(samples) == int(3.5 * RATE)
    first, gap, second = samples[: int(0.9 * RATE)], samples[int(1.1 * RATE) : int(1.4 * RATE)], samples[int(1.6 * RATE) :]
    assert max(gap) == min(gap) == 0
    assert max(first) == pytest.approx(max(second), rel=0.1)


def test_leveling_never_saturates_and_keeps_silence(tmp_path: Path) -> None:
    spiky = array("h", [600, -600] * 2000 + [32000, -32000])
    assert max(abs(sample) for sample in voice_track.leveled(spiky)) <= 32767 * 0.97 + 1
    silence = array("h", [0] * 100)
    assert voice_track.leveled(silence) == silence


def test_waveform_is_between_zero_and_one(tmp_path: Path) -> None:
    peaks = voice_track.waveform(array("h", [0] * 500 + [16384] * 500))
    assert len(peaks) <= voice_track.PEAKS and peaks[0] == 0 and peaks[-1] == 0.5


def test_unexpected_wav_format_is_refused(tmp_path: Path) -> None:
    with wave.open(str(tmp_path / "stereo.wav"), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(44100)
        out.writeframes(b"\0" * 400)
    with pytest.raises(ValueError, match="format audio inattendu"):
        voice_track.read_wav(tmp_path / "stereo.wav")


# --- Lecture d'un texte -----------------------------------------------------------------------------------------


def test_voice_job_reads_every_passage_with_its_voice(manager: jobs.AudioManager, data_dir: Path) -> None:
    manager.start_voice(_voice(("estelle", "Bonjour à tous.\n\nBienvenue en 2046."), ("charles", "Merci Estelle.")), data_dir)
    job = _done(manager)
    assert job.state == "completed", job.error
    clip = job.clip
    assert [segment.voice for segment in clip.segments] == ["Estelle", "Estelle", "Charles"]
    assert clip.segments[1].text == "Bienvenue en 2046."
    assert all(later.start_s == pytest.approx(earlier.end_s + 0.5, abs=0.02) for earlier, later in zip(clip.segments, clip.segments[1:]))
    assert clip.duration_s == pytest.approx(clip.segments[-1].end_s, abs=0.02)
    assert (job.step, job.total_steps) == (3, 3) and job.audio_s > 0
    assert clip.title == "Bonjour à tous." and clip.voice_request.seed == 10 and clip.compute_s > 0
    assert library.clip_path(clip.id).stat().st_size == clip.size_bytes
    assert library.list_clips() == [clip]
    assert not (media.work_dir() / job.id).exists(), "les fichiers temporaires sont supprimés"


def test_numbers_are_spelled_out_before_reading() -> None:
    (passage,) = jobs.passages(_voice(("estelle", "Il y a 25 robots.")))
    assert passage.spoken == "Il y a vingt-cinq robots." and passage.text == "Il y a 25 robots."


def test_speed_change_rescales_the_segments(manager: jobs.AudioManager, data_dir: Path, media_job: Path) -> None:
    manager.start_voice(_voice(("estelle", "Bonjour à tous les visiteurs."), ("paul", "Bienvenue au musée."), speed=1.25), data_dir)
    job = _done(manager)
    assert job.state == "completed", job.error
    assert json.loads(media_job.read_text(encoding="utf-8"))["speed"] == 1.25
    assert job.clip.duration_s == pytest.approx(job.clip.segments[-1].end_s, abs=0.05)


def test_runaway_voice_is_retried_with_another_seed(manager: jobs.AudioManager, data_dir: Path) -> None:
    manager.start_voice(_voice(("estelle", "Elle bafouille, bafouille.")), data_dir)
    assert _done(manager).state == "completed"


def test_runaway_voice_gives_up_after_three_attempts(manager: jobs.AudioManager, data_dir: Path) -> None:
    manager.start_voice(_voice(("estelle", "Elle bafouille, bafouille, bafouille, bafouille.")), data_dir)
    job = _done(manager)
    assert job.state == "failed" and job.error.code == "VOICE_RUNAWAY"


def test_program_errors_are_reported(manager: jobs.AudioManager, data_dir: Path) -> None:
    manager.start_voice(_voice(("estelle", "Une panne arrive.")), data_dir)
    job = _done(manager)
    assert job.state == "failed" and job.error.code == "VOICE_FAILED"
    assert "modele illisible" in job.error.params["detail"]
    assert library.list_clips() == []


def test_voice_job_can_be_cancelled(manager: jobs.AudioManager, data_dir: Path) -> None:
    started = manager.start_voice(_voice(("estelle", "Il faut attendre longtemps.")), data_dir)
    deadline = time.monotonic() + 10
    while manager.job.audio_s == 0 and time.monotonic() < deadline:
        time.sleep(0.02)
    assert manager.job.audio_s > 0
    assert manager.cancel().cancelling is True
    job = _done(manager)
    assert job.state == "cancelled" and library.list_clips() == [] and manager.cancel() is None
    assert not (media.work_dir() / started.id).exists()


@pytest.mark.parametrize(
    ("request_", "code"),
    [(_voice(("inconnue", "Bonjour")), "VOICE_UNKNOWN"), (_voice(("estelle", "… !")), "TEXT_EMPTY")],
)
def test_invalid_voice_requests(manager: jobs.AudioManager, data_dir: Path, request_: VoiceRequest, code: str) -> None:
    with pytest.raises(EngineError, match=code):
        manager.start_voice(request_, data_dir)


def test_voice_needs_the_program_and_the_model(media_job: Path, data_dir: Path) -> None:
    manager = jobs.AudioManager()
    with pytest.raises(EngineError, match="VOICE_MODEL_NOT_INSTALLED"):
        manager.start_voice(_voice(), data_dir / "vide")
    pocket.executable().unlink()
    with pytest.raises(EngineError, match="VOICE_NOT_INSTALLED"):
        manager.start_voice(_voice(), data_dir)


# --- Bruitages ------------------------------------------------------------------------------------------------


def test_sound_workflow_links_point_to_existing_nodes() -> None:
    workflow = workflows.build_stable_audio_sfx(SOUND_MODEL, prompt="rain", seconds=6, seed=3, output_prefix="x")
    for node in workflow.values():
        for value in node["inputs"].values():
            if isinstance(value, list):
                assert value[0] in workflow
    used = {value for node in workflow.values() for value in node["inputs"].values() if isinstance(value, str)}
    assert {file.filename for file in SOUND_MODEL.files} <= used


def test_sound_job(manager: jobs.AudioManager, generation: GenerationManager, data_dir: Path) -> None:
    manager.start_sound(SoundRequest(prompt="rain on leaves", duration_s=6, seed=4), data_dir)
    job = _done(manager)
    assert job.state == "completed", job.error
    assert job.clip.kind == "sound" and job.clip.channels == 2 and job.clip.duration_s == 6
    assert job.clip.sound_request.seed == 4 and job.clip.title == "rain on leaves"
    assert generation.client.workflow["latent"]["inputs"]["seconds"] == 7.7, "une marge, coupée ensuite"
    assert not list(engine_output_dir().glob(f"amina_{job.id}*")), "le fichier de ComfyUI n'est pas gardé en double"
    assert (job.step, job.total_steps) == (8, 8)


def test_cancelled_sound_keeps_nothing(manager: jobs.AudioManager, generation: GenerationManager, data_dir: Path) -> None:
    generation.client.hold = True
    manager.start_sound(SoundRequest(prompt="rain on leaves", seed=4), data_dir)
    assert generation.client.sampling.wait(10)
    assert (manager.job.state, manager.job.step, manager.job.total_steps) == ("sampling", 3, 8)
    manager.cancel()
    assert _done(manager).state == "cancelled" and library.list_clips() == []


# --- Vidéo avec son ----------------------------------------------------------------------------------------------


@pytest.fixture
def clip_id(manager: jobs.AudioManager, data_dir: Path) -> str:
    manager.start_voice(_voice(), data_dir)
    return _done(manager).clip.id


def test_mix_creates_a_new_video_and_keeps_the_original(manager: jobs.AudioManager, clip_id: str, media_job: Path) -> None:
    source = _video("origine")
    track = MixTrack(audio_id=clip_id, start_s=1, volume=0.8)
    manager.start_mix(MixRequest(video_id="origine", tracks=[track], fit="freeze"))
    job = _done(manager)
    assert job.state == "completed", job.error
    assert job.video.id != "origine" and job.video.frames == 48 and job.video.title == "Promenade"
    assert job.video.sound.source_video_id == "origine" and job.video.sound.tracks[0].title == "Il était une fois un musée."
    assert videos.get_video("origine") == source and videos.get_video(job.video.id) == job.video
    sent = json.loads(media_job.read_text(encoding="utf-8"))
    assert sent["tracks"][0]["path"] == str(library.clip_path(clip_id)) and sent["fit"] == "freeze"


def test_mix_refuses_impossible_requests(manager: jobs.AudioManager, clip_id: str) -> None:
    _video("origine")
    track = MixTrack(audio_id=clip_id)

    def refused(code: str, **changes: object) -> None:
        with pytest.raises(EngineError, match=code):
            manager.start_mix(MixRequest(**{"video_id": "origine", "tracks": [track], **changes}))

    refused("VIDEO_NOT_FOUND", video_id="absente")
    refused("AUDIO_NOT_FOUND", tracks=[MixTrack(audio_id="absent")])
    refused("MIX_SILENT", tracks=[MixTrack(audio_id=clip_id, volume=0)])
    refused("MIX_SILENT", tracks=[MixTrack(audio_id=clip_id, start_s=4)])  # la vidéo dure 4 s
    manager.start_mix(MixRequest(video_id="origine", tracks=[track]))
    refused("VIDEO_HAS_SOUND", video_id=_done(manager).video.id)


def test_failed_mix_is_reported_and_keeps_nothing(manager: jobs.AudioManager, clip_id: str) -> None:
    _video("refusée")
    manager.start_mix(MixRequest(video_id="refusée", tracks=[MixTrack(audio_id=clip_id)]))
    job = _done(manager)
    assert job.state == "failed" and job.error.code == "AUDIO_FAILED" and "aucune image" in job.error.params["detail"]
    assert len(videos.list_videos()) == 1


# --- Un seul calcul à la fois ---------------------------------------------------------------------------------------


def test_only_one_heavy_job_at_a_time(manager: jobs.AudioManager, data_dir: Path) -> None:
    jobs.set_audio_manager(manager)
    try:
        manager.start_voice(_voice(("estelle", "Il faut attendre longtemps.")), data_dir)
        with pytest.raises(EngineError, match="AUDIO_RUNNING"):
            manager.start_voice(_voice(), data_dir)
        with pytest.raises(EngineError, match="AUDIO_RUNNING"), exclusive_compute():
            pass
        client = TestClient(app, base_url="http://127.0.0.1:8100")
        for method, path, body in (
            ("DELETE", "/api/models/pocket-tts-fr/files", None),
            ("POST", "/api/audio/sound", {"prompt": "rain"}),
        ):
            response = client.request(method, path, json=body)
            assert (response.status_code, response.json()["detail"]["code"]) == (409, "AUDIO_RUNNING"), path
    finally:
        manager.cancel()
        manager.wait(10)
        jobs.set_audio_manager(None)


def test_idle_engine_is_released_only_when_memory_is_short(generation: GenerationManager, monkeypatch: pytest.MonkeyPatch) -> None:
    generation.engine.running = True
    monkeypatch.setattr(jobs.psutil, "virtual_memory", lambda: type("M", (), {"available": 8 * 1024**3})())
    jobs.release_idle_engine()
    assert generation.engine.stopped == 0
    monkeypatch.setattr(jobs.psutil, "virtual_memory", lambda: type("M", (), {"available": 1024**3})())
    jobs.release_idle_engine()
    assert generation.engine.stopped == 1


# --- API --------------------------------------------------------------------------------------------------------------


@pytest.fixture
def client(manager: jobs.AudioManager):  # noqa: ANN201
    jobs.set_audio_manager(manager)
    yield TestClient(app, base_url="http://127.0.0.1:8100")
    jobs.set_audio_manager(None)


def test_api_voice_library_and_files(client: TestClient, manager: jobs.AudioManager) -> None:
    body = {"language": "fr", "title": "  Accueil ", "lines": [{"voice": "estelle", "text": "Bienvenue."}]}
    started = client.post("/api/audio/voice", json=body)
    assert started.status_code == 202 and started.json()["kind"] == "voice"
    manager.wait(10)
    job = client.get("/api/audio/job").json()
    assert job["state"] == "completed" and job["clip"]["title"] == "Accueil"
    clip_id = job["clip"]["id"]
    assert [clip["id"] for clip in client.get("/api/audio/clips").json()] == [clip_id]
    file = client.get(f"/api/audio/clips/{clip_id}/file")
    assert file.headers["content-type"] == "audio/wav" and file.content[:4] == b"RIFF"
    partial = client.get(f"/api/audio/clips/{clip_id}/file", headers={"Range": "bytes=0-9"})
    assert partial.status_code == 206 and len(partial.content) == 10, "nécessaire pour avancer dans la lecture"
    assert client.delete(f"/api/audio/clips/{clip_id}").status_code == 204
    assert client.get(f"/api/audio/clips/{clip_id}/file").status_code == 404
    assert client.delete(f"/api/audio/clips/{clip_id}").json()["detail"]["code"] == "AUDIO_NOT_FOUND"


def test_api_options_describe_what_is_installed(client: TestClient) -> None:
    options = client.get("/api/audio/options").json()
    assert options["voice_program"] == "4.0.1" and options["media_ready"] is True
    languages = {item["id"]: item for item in options["languages"]}
    assert [voice["id"] for voice in languages["fr"]["voices"]][0] == "estelle"
    assert languages["fr"]["tested"] and languages["fr"]["converts_numbers"] and not languages["es"]["tested"]
    assert len(options["sound_presets"]) == len(SOUND_PRESETS)


def test_api_shows_the_spoken_text(client: TestClient) -> None:
    response = client.post("/api/audio/voice/text", json={"language": "fr", "text": "Rendez-vous à 14h30."})
    assert response.json()["text"] == "Rendez-vous à quatorze heures trente."


def test_api_refuses_invalid_requests(client: TestClient) -> None:
    line = {"voice": "estelle", "text": "Bonjour"}
    for body in (
        {"language": "ja", "lines": [line]},
        {"language": "fr", "lines": []},
        {"language": "fr", "lines": [line], "speed": 3},
        {"language": "fr", "lines": [{**line, "text": "a" * 5001}]},
    ):
        assert client.post("/api/audio/voice", json=body).status_code == 422
    assert client.post("/api/audio/sound", json={"prompt": "rain", "duration_s": 300}).status_code == 422
    assert client.post("/api/audio/job/cancel").json()["detail"]["code"] == "NO_AUDIO_JOB"
    missing = client.post("/api/audio/mix", json={"video_id": "absente", "tracks": [{"audio_id": "x"}]})
    assert (missing.status_code, missing.json()["detail"]["code"]) == (404, "VIDEO_NOT_FOUND")


def test_model_manager_lists_audio_models() -> None:
    response = TestClient(app, base_url="http://127.0.0.1:8100").get("/api/models/manager").json()
    audio = {item["model_id"]: item for item in response["audio"]}
    assert list(audio) == [model.id for model in AUDIO_CATALOG]
    assert audio["pocket-tts-fr"]["kind"] == "voice" and audio["pocket-tts-fr"]["language"] == "fr"
    assert audio[SOUND_MODEL.id]["needs_license_acceptance"] is True
    assert audio["pocket-tts-es"]["tested"] is False


def test_sound_model_requires_accepting_its_licence() -> None:
    response = TestClient(app, base_url="http://127.0.0.1:8100").post(f"/api/models/{SOUND_MODEL.id}/download", json={"accept_incompatible": True})
    assert response.json()["detail"]["code"] == "LICENSE_NOT_ACCEPTED"


def test_generation_service_still_exposes_the_shared_runner() -> None:
    assert hasattr(generation_service.GenerationManager, "run_workflow")
