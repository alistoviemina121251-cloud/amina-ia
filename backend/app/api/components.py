"""Programmes installés depuis AMINA (préfixe /api/components) : état, installation, annulation, suppression."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.errors import api_error
from app.components.catalog import Component, get_component
from app.components.manager import components_folder, describe_all, get_component_manager
from app.engine.errors import EngineError
from app.schemas.components import ComponentJob, ComponentsResponse
from app.services.compute import BUSY_CODES, exclusive_compute
from app.services.generation import get_generation_manager
from app.services.hardware_service import get_hardware_report
from app.services.storage import disk_usage

router = APIRouter(prefix="/api/components", tags=["components"])

_CONFLICTS = (*BUSY_CODES, "COMPONENT_RUNNING", "COMPONENT_ALREADY_INSTALLED", "COMPONENT_IN_USE")


def _find(component_id: str) -> Component:
    component = get_component(component_id)
    if component is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "COMPONENT_UNKNOWN", id=component_id)
    return component


def _refused(error: EngineError) -> Exception:
    code = status.HTTP_409_CONFLICT if error.code in _CONFLICTS else status.HTTP_400_BAD_REQUEST
    return api_error(code, error.code, **error.params)


@router.get("", response_model=ComponentsResponse)
def list_components() -> ComponentsResponse:
    """Chaque programme : version, licence, tailles, état, et ce qui empêche son installation sur cet ordinateur."""
    folder = components_folder()
    return ComponentsResponse(
        items=describe_all(get_hardware_report()),
        job=get_component_manager().job,
        folder=str(folder),
        free_bytes=disk_usage(folder).free,
    )


@router.get("/job", response_model=ComponentJob | None)
def current_job() -> ComponentJob | None:
    """Progression réelle de l'installation en cours ou de la dernière terminée."""
    return get_component_manager().job


@router.post("/cancel", response_model=ComponentJob)
def cancel() -> ComponentJob:
    """Arrête l'installation. Les fichiers déjà reçus sont gardés pour une reprise."""
    job = get_component_manager().cancel()
    if job is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "NO_COMPONENT_JOB")
    return job


@router.post("/{component_id}/install", response_model=ComponentJob, status_code=status.HTTP_202_ACCEPTED)
def install(component_id: str) -> ComponentJob:
    component = _find(component_id)
    try:
        # Diagnostic refait : un pilote ou de la place ont pu changer depuis l'affichage de la page.
        return get_component_manager().start(component, get_hardware_report(refresh=True))
    except EngineError as error:
        raise _refused(error) from error


@router.delete("/{component_id}")
def remove(component_id: str) -> dict[str, int]:
    """Supprime le programme et ses téléchargements interrompus. Les vidéos, projets et modèles IA ne sont pas touchés."""
    component = _find(component_id)
    try:
        with exclusive_compute():
            if component.id == "engine":
                get_generation_manager().engine.stop()
            freed = get_component_manager().remove(component)
    except EngineError as error:
        raise _refused(error) from error
    get_hardware_report(refresh=True)
    return {"freed_bytes": freed}
