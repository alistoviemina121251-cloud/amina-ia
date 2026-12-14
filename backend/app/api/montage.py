"""Routes du montage (préfixe /api/montage) : montages enregistrés, plan, sous-titres et export MP4."""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from app.api.errors import api_error
from app.audio import media
from app.core.config import get_settings
from app.engine.errors import EngineError
from app.montage import subtitles
from app.montage.jobs import get_montage_manager, known_media, plan_montage
from app.montage.library import montages
from app.schemas import montage as s
from app.services import files
from app.services.compute import BUSY_CODES, exclusive_compute
from app.three_d.catalog import SIZES

router = APIRouter(prefix="/api/montage", tags=["montage"])


def _montage(montage_id: str) -> s.Montage:
    montage = montages.get(montage_id)
    if montage is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "MONTAGE_NOT_FOUND")
    return montage


@router.get("/options", response_model=s.MontageOptions)
def options() -> s.MontageOptions:
    """Dimensions exactes de chaque format, et limites."""
    return s.MontageOptions(media_ready=media.is_ready(), sizes=SIZES)


# --- Montages enregistrés ----------------------------------------------------------------------------------


@router.get("/montages", response_model=list[s.Montage])
def list_montages() -> list[s.Montage]:
    return montages.all()


@router.post("/montages", response_model=s.Montage, status_code=status.HTTP_201_CREATED)
def create_montage(data: s.MontageInput) -> s.Montage:
    return montages.create(data)


@router.get("/montages/{montage_id}", response_model=s.Montage)
def get_montage(montage_id: str) -> s.Montage:
    return _montage(montage_id)


@router.put("/montages/{montage_id}", response_model=s.Montage)
def update_montage(montage_id: str, data: s.MontageInput) -> s.Montage:
    updated = montages.update(montage_id, data)
    if updated is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "MONTAGE_NOT_FOUND")
    return updated


@router.delete("/montages/{montage_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_montage(montage_id: str) -> Response:
    """Supprime les réglages du montage. Les vidéos déjà exportées, les vidéos utilisées et les sons sont gardés."""
    if not montages.delete(montage_id):
        raise api_error(status.HTTP_404_NOT_FOUND, "MONTAGE_NOT_FOUND")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Plan et sous-titres -----------------------------------------------------------------------------------------


@router.post("/plan", response_model=s.MontagePlan)
def plan(spec: s.MontageSpec) -> s.MontagePlan:
    """Place de chaque clip, durée exacte et vérifications, sans rien encoder."""
    return plan_montage(spec)


@router.post("/subtitles", response_model=s.SubtitleSuggestion)
def suggest_subtitles(spec: s.MontageSpec) -> s.SubtitleSuggestion:
    """Sous-titres créés à partir du texte et de la position mesurée des voix du montage."""
    return s.SubtitleSuggestion(cues=subtitles.suggest(spec, *known_media(spec)))


@router.post("/montages/{montage_id}/srt", response_model=s.SubtitleFile)
def export_srt(montage_id: str) -> s.SubtitleFile:
    """Crée un fichier de sous-titres séparé, accepté par YouTube, VLC et les logiciels de montage."""
    montage = _montage(montage_id)
    if not subtitles.visible(montage.spec.subtitles.cues):
        raise api_error(status.HTTP_400_BAD_REQUEST, "NO_SUBTITLE")
    folder = get_settings().data_dir / "exports-montage"
    folder.mkdir(parents=True, exist_ok=True)
    path = files.export_path(folder, montage.name, "srt")
    # L'en-tête UTF-8 (BOM) évite les accents abîmés dans les anciens lecteurs de Windows.
    path.write_text(subtitles.to_srt(montage.spec.subtitles.cues), encoding="utf-8-sig", newline="\r\n")
    files.reveal(path.resolve())
    return s.SubtitleFile(filename=path.name, path=str(path))


# --- Export MP4 ------------------------------------------------------------------------------------------------------


@router.post("/montages/{montage_id}/export", response_model=s.MontageJob, status_code=status.HTTP_202_ACCEPTED)
def start_export(montage_id: str) -> s.MontageJob:
    """Assemble la vidéo finale avec FFmpeg. Un seul calcul lourd à la fois."""
    montage = _montage(montage_id)
    try:
        with exclusive_compute():
            return get_montage_manager().start(montage)
    except EngineError as error:
        conflict = error.code in BUSY_CODES or error.code == "MEDIA_NOT_INSTALLED"
        code = status.HTTP_409_CONFLICT if conflict else status.HTTP_400_BAD_REQUEST
        raise api_error(code, error.code, **error.params) from error


@router.get("/job", response_model=s.MontageJob | None)
def current_job() -> s.MontageJob | None:
    """Progression réelle de l'export en cours ou du dernier terminé."""
    return get_montage_manager().job


@router.post("/job/cancel", response_model=s.MontageJob)
def cancel_job() -> s.MontageJob:
    job = get_montage_manager().cancel()
    if job is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "NO_MONTAGE_JOB")
    return job
