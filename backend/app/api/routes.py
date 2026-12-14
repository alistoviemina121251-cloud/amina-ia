"""Routes de l'API locale AMINA IA (préfixe /api)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Response, status
from fastapi.responses import FileResponse

from app.api.errors import api_error
from app.audio.catalog import AUDIO_CATALOG, get_audio_model
from app.audio.jobs import get_audio_manager
from app.core.config import API_VERSION, APP_NAME, APP_VERSION
from app.engine import workflows
from app.engine.errors import EngineError
from app.engine.install import is_installed as engine_is_installed
from app.engine.install import read_install
from app.models.catalog import MODEL_CATALOG, get_model
from app.montage.library import montages_using
from app.schemas.audio import AudioModelSpec
from app.schemas.generation import EngineStatus, GenerationJob, GenerationStart, Video
from app.schemas.hardware import HardwareReport
from app.schemas.manager import DownloadJobInfo, DownloadRequest, ModelManagerResponse, StorageInfo, StorageUpdate
from app.schemas.models import CompatibilityResponse, DownloadableModel, ModelSpec
from app.schemas.projects import Project, ProjectInput
from app.schemas.settings import Preferences, SystemInfo
from app.schemas.studio import GenerationRequest, PreflightResponse, StudioOptions
from app.services import model_manager
from app.services import preferences as preferences_service
from app.services import projects as projects_service
from app.services import storage
from app.services import videos as videos_service
from app.services.compatibility import audio_compatibility, evaluate_catalog
from app.services.compute import BUSY_CODES, exclusive_compute
from app.services.downloads import DownloadError, get_download_manager
from app.services.generation import get_generation_manager
from app.services.hardware_service import get_hardware_report
from app.services.studio import build_studio_options, preflight
from app.services.tools import get_system_info

router = APIRouter(prefix="/api")


# --- Système -------------------------------------------------------------------------

@router.get("/health", tags=["system"])
def health() -> dict[str, str]:
    """Indique que le moteur local répond."""
    return {"status": "ok", "app": APP_NAME, "version": APP_VERSION, "api_version": API_VERSION}


@router.get("/system", response_model=SystemInfo, tags=["system"])
def system_info() -> SystemInfo:
    """Versions, chemins locaux et présence des composants externes (PyTorch, ComfyUI, FFmpeg, Blender, Pocket TTS)."""
    return get_system_info()


@router.get("/hardware", response_model=HardwareReport, tags=["hardware"])
def hardware(refresh: bool = Query(False, description="Ignorer le cache et relancer la détection")) -> HardwareReport:
    """Diagnostic matériel complet et profil AMINA (STARTER / CREATOR / STUDIO)."""
    return get_hardware_report(refresh=refresh)


# --- Modèles et studio -------------------------------------------------------------------

def _compatibility(refresh: bool = False) -> CompatibilityResponse:
    installed = model_manager.installed_model_ids(storage.get_models_dir(), MODEL_CATALOG)
    return evaluate_catalog(
        MODEL_CATALOG,
        get_hardware_report(refresh=refresh),
        installed_ids=installed,
        engine_installed=engine_is_installed(),
    )


def _refuse_while_generating() -> None:
    if get_generation_manager().is_busy():
        raise api_error(status.HTTP_409_CONFLICT, "GENERATION_RUNNING")
    if get_audio_manager().is_busy():
        raise api_error(status.HTTP_409_CONFLICT, "AUDIO_RUNNING")


def _find_model(model_id: str) -> DownloadableModel:
    model = get_model(model_id) or get_audio_model(model_id)
    if model is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "MODEL_UNKNOWN", model_id=model_id)
    return model


@router.get("/models", response_model=list[ModelSpec], tags=["models"])
def list_models() -> list[ModelSpec]:
    """Catalogue des modèles vidéo connus, avec les fichiers que le gestionnaire peut télécharger."""
    return list(MODEL_CATALOG)


@router.get("/models/compatibility", response_model=CompatibilityResponse, tags=["models"])
def models_compatibility(refresh: bool = Query(False)) -> CompatibilityResponse:
    """Compatibilité de chaque modèle avec le matériel détecté, et modèle recommandé."""
    return _compatibility(refresh)


# --- Gestionnaire de modèles --------------------------------------------------------------

@router.get("/models/manager", response_model=ModelManagerResponse, tags=["model manager"])
def models_manager() -> ModelManagerResponse:
    """Emplacement des modèles, espace libre, état de chaque fichier et téléchargement en cours."""
    info = storage.storage_info()
    models_dir = storage.get_models_dir()
    job = get_download_manager().job
    return ModelManagerResponse(
        storage=info,
        items=model_manager.build_managed_models(MODEL_CATALOG, _compatibility(), models_dir, info.free_bytes),
        audio=[
            model_manager.managed_audio_model(model, audio_compatibility(model, get_hardware_report()), models_dir, info.free_bytes)
            for model in AUDIO_CATALOG
        ],
        job=job.snapshot() if job else None,
    )


@router.post(
    "/models/{model_id}/download",
    response_model=DownloadJobInfo,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["model manager"],
)
def download_model(model_id: str, request: DownloadRequest) -> DownloadJobInfo:
    """Démarre le téléchargement réel des fichiers manquants du modèle (un seul à la fois)."""
    model = _find_model(model_id)
    manager = get_download_manager()
    if manager.is_busy():
        raise api_error(status.HTTP_409_CONFLICT, "BUSY", model=manager.job.model.name if manager.job else "")
    models_dir = storage.get_models_dir()
    if isinstance(model, AudioModelSpec):
        compatibility = audio_compatibility(model, get_hardware_report())
    else:
        compatibility = next(item for item in _compatibility().items if item.model.id == model_id).status
    try:
        model_manager.check_download_allowed(model, compatibility, request, models_dir, storage.disk_usage(models_dir).free)
        job = manager.start(model, models_dir)
    except DownloadError as error:
        code = status.HTTP_409_CONFLICT if error.code in ("BUSY", "ALREADY_INSTALLED") else status.HTTP_400_BAD_REQUEST
        raise api_error(code, error.code, **error.params) from error
    return job.snapshot()


@router.delete("/models/{model_id}/files", tags=["model manager"])
def delete_model_files(model_id: str) -> dict[str, int]:
    """Supprime les fichiers téléchargés du modèle (et ses téléchargements interrompus)."""
    model = _find_model(model_id)
    if get_download_manager().is_busy():
        raise api_error(status.HTTP_409_CONFLICT, "BUSY")
    _refuse_while_generating()
    freed = model_manager.delete_model_files(model, storage.get_models_dir(), (*MODEL_CATALOG, *AUDIO_CATALOG))
    return {"freed_bytes": freed}


@router.get("/downloads/current", response_model=DownloadJobInfo | None, tags=["model manager"])
def current_download() -> DownloadJobInfo | None:
    """Progression réelle du téléchargement en cours ou du dernier terminé (null s'il n'y en a pas eu)."""
    job = get_download_manager().job
    return job.snapshot() if job else None


@router.post("/downloads/cancel", response_model=DownloadJobInfo, tags=["model manager"])
def cancel_download() -> DownloadJobInfo:
    """Annule le téléchargement en cours. Les octets reçus sont gardés pour une reprise."""
    job = get_download_manager().cancel()
    if job is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "NO_DOWNLOAD")
    return job.snapshot()


@router.get("/storage", response_model=StorageInfo, tags=["model manager"])
def get_storage() -> StorageInfo:
    return storage.storage_info()


@router.put("/storage", response_model=StorageInfo, tags=["model manager"])
def update_storage(update: StorageUpdate) -> StorageInfo:
    """Change le dossier des modèles (null = dossier par défaut). Les fichiers existants ne sont pas déplacés."""
    if get_download_manager().is_busy():
        raise api_error(status.HTTP_409_CONFLICT, "BUSY")
    _refuse_while_generating()
    try:
        storage.set_models_dir(update.models_dir)
    except storage.StorageError as error:
        raise api_error(status.HTTP_400_BAD_REQUEST, error.code, **error.params) from error
    return storage.storage_info()


@router.get("/studio/options", response_model=StudioOptions, tags=["studio"])
def studio_options() -> StudioOptions:
    """Formats, résolutions, styles, mouvements de caméra et limites de chaque modèle."""
    return build_studio_options()


@router.post("/generation/preflight", response_model=PreflightResponse, tags=["studio"])
def generation_preflight(request: GenerationRequest) -> PreflightResponse:
    """Vérifie une requête avant génération : modèle, matériel, résolution, durée, prompt. Ne génère rien."""
    return _preflight(request)


def _preflight(request: GenerationRequest) -> PreflightResponse:
    model = get_model(request.model_id)
    installed = model_manager.is_installed(storage.get_models_dir(), model) if model else None
    return preflight(request, get_hardware_report(), engine_ready=engine_is_installed(), model_installed=installed)


# --- Génération ------------------------------------------------------------------------

@router.get("/engine", response_model=EngineStatus, tags=["generation"])
def engine_status() -> EngineStatus:
    """Moteur de génération : installé, en marche, versions et modèles pris en charge."""
    install = read_install()
    return EngineStatus(
        installed=install is not None,
        running=get_generation_manager().engine.is_running(),
        comfyui_version=install.comfyui if install else None,
        torch_version=install.torch if install else None,
        supported_models=list(workflows.WORKFLOWS),
    )


@router.post("/generation", response_model=GenerationJob, status_code=status.HTTP_202_ACCEPTED, tags=["generation"])
def start_generation(start: GenerationStart) -> GenerationJob:
    """Lance une vraie génération, après le même pré-vol que l'interface. Une seule à la fois."""
    plan = _preflight(start.request)
    model = get_model(start.request.model_id)
    if model is None or not plan.can_generate:
        blocking = [check.code for check in plan.checks if check.severity != "info"]
        raise api_error(status.HTTP_400_BAD_REQUEST, "PREFLIGHT_FAILED", checks=", ".join(blocking))
    try:
        with exclusive_compute():
            return get_generation_manager().start(model, start.request, plan, storage.get_models_dir(), start.project_id)
    except EngineError as error:
        code = status.HTTP_409_CONFLICT if error.code in BUSY_CODES else status.HTTP_400_BAD_REQUEST
        raise api_error(code, error.code, **error.params) from error


@router.get("/generation/current", response_model=GenerationJob | None, tags=["generation"])
def current_generation() -> GenerationJob | None:
    """Progression réelle de la génération en cours ou de la dernière terminée."""
    return get_generation_manager().job


@router.post("/generation/cancel", response_model=GenerationJob, tags=["generation"])
def cancel_generation() -> GenerationJob:
    """Demande l'arrêt de la génération. ComfyUI s'interrompt à la fin de l'opération en cours."""
    job = get_generation_manager().cancel()
    if job is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "NO_GENERATION")
    return job


@router.get("/videos", response_model=list[Video], tags=["generation"])
def list_videos(project_id: str | None = Query(None, max_length=64)) -> list[Video]:
    return videos_service.list_videos(project_id)


@router.get("/videos/{video_id}/file", response_class=FileResponse, tags=["generation"])
def video_file(video_id: str) -> FileResponse:
    """Le fichier MP4 (lecture par morceaux prise en charge). L'identifiant doit exister dans la base."""
    video = videos_service.get_video(video_id)
    if video is None or not videos_service.video_path(video.id).is_file():
        raise api_error(status.HTTP_404_NOT_FOUND, "VIDEO_NOT_FOUND")
    return FileResponse(
        videos_service.video_path(video.id),
        media_type="video/mp4",
    )


@router.post("/videos/{video_id}/reveal", status_code=status.HTTP_204_NO_CONTENT, tags=["generation"])
def reveal_video(video_id: str) -> Response:
    """Affiche le fichier dans l'explorateur de l'ordinateur."""
    if not videos_service.reveal_video(video_id):
        raise api_error(status.HTTP_404_NOT_FOUND, "VIDEO_NOT_FOUND")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/videos/{video_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["generation"])
def delete_video(video_id: str) -> Response:
    """Un montage enregistré garde ses vidéos : il faut d'abord les en retirer, ou supprimer le montage."""
    if used := montages_using(video_id):
        raise api_error(status.HTTP_409_CONFLICT, "USED_IN_MONTAGE", montages=", ".join(used[:3]))
    if not videos_service.delete_video(video_id):
        raise api_error(status.HTTP_404_NOT_FOUND, "VIDEO_NOT_FOUND")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Projets ---------------------------------------------------------------------------

def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Projet introuvable")


@router.get("/projects", response_model=list[Project], tags=["projects"])
def list_projects() -> list[Project]:
    return projects_service.list_projects()


@router.post("/projects", response_model=Project, status_code=status.HTTP_201_CREATED, tags=["projects"])
def create_project(data: ProjectInput) -> Project:
    return projects_service.create_project(data)


@router.get("/projects/{project_id}", response_model=Project, tags=["projects"])
def get_project(project_id: str) -> Project:
    project = projects_service.get_project(project_id)
    if project is None:
        raise _not_found()
    return project


@router.put("/projects/{project_id}", response_model=Project, tags=["projects"])
def update_project(project_id: str, data: ProjectInput) -> Project:
    project = projects_service.update_project(project_id, data)
    if project is None:
        raise _not_found()
    return project


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["projects"])
def delete_project(project_id: str) -> Response:
    if not projects_service.delete_project(project_id):
        raise _not_found()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Préférences -------------------------------------------------------------------------

@router.get("/settings", response_model=Preferences, tags=["settings"])
def get_preferences() -> Preferences:
    return preferences_service.get_preferences()


@router.put("/settings", response_model=Preferences, tags=["settings"])
def save_preferences(preferences: Preferences) -> Preferences:
    if preferences.default_model != "auto" and get_model(preferences.default_model) is None:
        raise HTTPException(status_code=422, detail="Modèle inconnu")
    return preferences_service.save_preferences(preferences)
