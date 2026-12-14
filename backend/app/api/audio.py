"""Routes audio (préfixe /api/audio) : voix, bruitages, sonorisation des vidéos et bibliothèque de sons."""

from __future__ import annotations

from collections.abc import Callable

import psutil
from fastapi import APIRouter, Response, status
from fastapi.responses import FileResponse

from app.api.errors import api_error
from app.audio import library, media, pocket
from app.audio.catalog import ENGINE_NAMES, SOUND_MODEL, SOUND_PRESETS, TESTED_LANGUAGES, get_audio_model, voice_model_id, voices_for
from app.audio.jobs import get_audio_manager
from app.audio.text import converts_numbers, spoken_text
from app.engine.errors import EngineError
from app.engine.install import is_installed as engine_is_installed
from app.montage.library import montages_using
from app.schemas import audio as s
from app.services import model_manager, storage
from app.services.compute import BUSY_CODES, exclusive_compute
from app.services.generation import get_generation_manager

router = APIRouter(prefix="/api/audio", tags=["audio"])

_STATUS = {
    **dict.fromkeys(BUSY_CODES, status.HTTP_409_CONFLICT),
    "VOICE_NOT_INSTALLED": status.HTTP_409_CONFLICT,
    "VOICE_MODEL_NOT_INSTALLED": status.HTTP_409_CONFLICT,
    "SOUND_MODEL_NOT_INSTALLED": status.HTTP_409_CONFLICT,
    "ENGINE_NOT_INSTALLED": status.HTTP_409_CONFLICT,
    "MEDIA_NOT_INSTALLED": status.HTTP_409_CONFLICT,
    "VIDEO_NOT_FOUND": status.HTTP_404_NOT_FOUND,
    "AUDIO_NOT_FOUND": status.HTTP_404_NOT_FOUND,
}


def _launch(start: Callable[[], s.AudioJob]) -> s.AudioJob:
    """Un seul calcul lourd à la fois : génération IA, rendu 3D ou audio."""
    try:
        with exclusive_compute():
            return start()
    except EngineError as error:
        raise api_error(_STATUS.get(error.code, status.HTTP_400_BAD_REQUEST), error.code, **error.params) from error


def _language(language: s.Language) -> s.VoiceLanguage:
    model = get_audio_model(voice_model_id(language))
    assert model is not None
    statuses = model_manager.file_statuses(storage.get_models_dir(), model)
    return s.VoiceLanguage(
        id=language,
        model_id=model.id,
        installed=model_manager.install_status(statuses) == "installed",
        tested=language in TESTED_LANGUAGES,
        converts_numbers=converts_numbers(language),
        download_bytes=model_manager.missing_bytes(statuses),
        voices=voices_for(language),
    )


@router.get("/options", response_model=s.AudioOptions)
def options() -> s.AudioOptions:
    """Ce qui est installé, les langues, les voix et les limites."""
    install = pocket.read_install()
    engine_loaded = get_generation_manager().engine.is_running()
    sound_files = model_manager.file_statuses(storage.get_models_dir(), SOUND_MODEL)
    return s.AudioOptions(
        voice_program=install.pocket_tts if install else None,
        media_ready=media.is_ready(),
        engine_ready=engine_is_installed(),
        languages=[_language(language) for language in ENGINE_NAMES],  # type: ignore[arg-type]
        sound_model_id=SOUND_MODEL.id,
        sound_installed=model_manager.install_status(sound_files) == "installed",
        sound_download_bytes=model_manager.missing_bytes(sound_files),
        sound_presets=list(SOUND_PRESETS),
        available_ram_gb=None if engine_loaded else round(psutil.virtual_memory().available / 1024**3, 1),
    )


@router.post("/voice/text", response_model=s.SpokenText)
def spoken(request: s.SpokenTextRequest) -> s.SpokenText:
    """Le texte tel qu'il sera lu : nombres, heures et abréviations en toutes lettres."""
    return s.SpokenText(text=spoken_text(request.text, request.language))


@router.post("/voice", response_model=s.AudioJob, status_code=status.HTTP_202_ACCEPTED)
def start_voice(request: s.VoiceRequest) -> s.AudioJob:
    """Lit un texte à voix haute, avec une ou plusieurs voix."""
    return _launch(lambda: get_audio_manager().start_voice(request, storage.get_models_dir()))


@router.post("/sound", response_model=s.AudioJob, status_code=status.HTTP_202_ACCEPTED)
def start_sound(request: s.SoundRequest) -> s.AudioJob:
    """Crée un bruitage ou une ambiance à partir d'une description en anglais."""
    return _launch(lambda: get_audio_manager().start_sound(request, storage.get_models_dir()))


@router.post("/mix", response_model=s.AudioJob, status_code=status.HTTP_202_ACCEPTED)
def start_mix(request: s.MixRequest) -> s.AudioJob:
    """Ajoute des sons à une vidéo. Crée une nouvelle vidéo, l'originale est gardée."""
    return _launch(lambda: get_audio_manager().start_mix(request))


@router.get("/job", response_model=s.AudioJob | None)
def current_job() -> s.AudioJob | None:
    """Progression réelle de la tâche audio en cours ou de la dernière terminée."""
    return get_audio_manager().job


@router.post("/job/cancel", response_model=s.AudioJob)
def cancel_job() -> s.AudioJob:
    job = get_audio_manager().cancel()
    if job is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "NO_AUDIO_JOB")
    return job


# --- Bibliothèque ----------------------------------------------------------------------------------------


@router.get("/clips", response_model=list[s.AudioClip])
def list_clips() -> list[s.AudioClip]:
    return library.list_clips()


@router.get("/clips/{clip_id}/file", response_class=FileResponse)
def clip_file(clip_id: str) -> FileResponse:
    if library.get_clip(clip_id) is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "AUDIO_NOT_FOUND")
    return FileResponse(library.clip_path(clip_id), media_type="audio/wav")


@router.post("/clips/{clip_id}/reveal", status_code=status.HTTP_204_NO_CONTENT)
def reveal_clip(clip_id: str) -> Response:
    """Affiche le fichier WAV dans l'explorateur de l'ordinateur."""
    if not library.reveal_clip(clip_id):
        raise api_error(status.HTTP_404_NOT_FOUND, "AUDIO_NOT_FOUND")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/clips/{clip_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_clip(clip_id: str) -> Response:
    if used := montages_using(clip_id):
        raise api_error(status.HTTP_409_CONFLICT, "USED_IN_MONTAGE", montages=", ".join(used[:3]))
    if not library.delete_clip(clip_id):
        raise api_error(status.HTTP_404_NOT_FOUND, "AUDIO_NOT_FOUND")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
