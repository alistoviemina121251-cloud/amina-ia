"""Routes du moteur 3D (préfixe /api/3d) : personnages, scènes, aperçus, rendus et exports Blender."""

from __future__ import annotations

import psutil
from fastapi import APIRouter, Response, status
from fastapi.responses import FileResponse

from app.api.errors import api_error
from app.audio.jobs import get_audio_manager
from app.engine.errors import EngineError
from app.schemas import three_d as s
from app.services import files
from app.services.compute import BUSY_CODES, exclusive_compute
from app.services.generation import get_generation_manager
from app.three_d import assets, catalog, planning
from app.three_d.blender import read_install
from app.three_d.library import characters, characters_by_id, scenes, scenes_using
from app.three_d.renders import get_render_manager, measured_seconds_per_frame

router = APIRouter(prefix="/api/3d", tags=["3d"])

_STATUS = {
    **dict.fromkeys(BUSY_CODES, status.HTTP_409_CONFLICT),
    "BLENDER_NOT_INSTALLED": status.HTTP_409_CONFLICT,
    "BLENDER_FAILED": status.HTTP_500_INTERNAL_SERVER_ERROR,
    "NO_OUTPUT": status.HTTP_500_INTERNAL_SERVER_ERROR,
}


def _refused(error: EngineError) -> Exception:
    return api_error(_STATUS.get(error.code, status.HTTP_400_BAD_REQUEST), error.code, **error.params)


def _require_memory() -> None:
    """Pendant une génération IA ou audio, la mémoire est presque pleine : ouvrir Blender ferait échouer les deux."""
    if get_generation_manager().is_busy():
        raise api_error(status.HTTP_409_CONFLICT, "GENERATION_RUNNING")
    if get_audio_manager().is_busy():
        raise api_error(status.HTTP_409_CONFLICT, "AUDIO_RUNNING")


def _scene(scene_id: str) -> s.Scene:
    scene = scenes.get(scene_id)
    if scene is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "SCENE_NOT_FOUND")
    return scene


def _character(character_id: str) -> s.Character:
    character = characters.get(character_id)
    if character is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "CHARACTER_NOT_FOUND")
    return character


def _plan(spec: s.SceneSpec) -> s.ScenePlan:
    measured = measured_seconds_per_frame(*catalog.SIZES[spec.resolution][spec.aspect_ratio], spec.quality)
    return planning.plan_scene(
        spec,
        characters_by_id(),
        installed=read_install() is not None,
        seconds_per_frame=measured,
        free_ram_gb=psutil.virtual_memory().available / 1024**3,
    )


def _require_valid(plan: s.ScenePlan) -> None:
    if not plan.valid:
        blocking = [check.code for check in plan.checks if check.severity == "critical"]
        raise api_error(status.HTTP_400_BAD_REQUEST, "PREFLIGHT_FAILED", checks=", ".join(blocking))


@router.get("/options", response_model=s.ThreeDOptions)
def options() -> s.ThreeDOptions:
    """État de Blender et tous les choix proposés par les studios 3D."""
    install = read_install()
    return catalog.build_options(s.ThreeDStatus(installed=install is not None, blender_version=install.blender if install else None))


# --- Éléments 3D ----------------------------------------------------------------------------------------


@router.post("/assets", response_model=s.Asset)
def build_asset(request: s.AssetRequest) -> s.Asset:
    """Construit (ou retrouve) un personnage, un objet ou un décor. Répond quand le fichier GLB est prêt."""
    try:
        if (ready := assets.cached_asset(request)) is not None:
            return ready
        _require_memory()
        return assets.build_asset(request)
    except EngineError as error:
        raise _refused(error) from error


@router.get("/assets/{asset_id}", response_class=FileResponse)
def asset_file(asset_id: str) -> FileResponse:
    path = assets.asset_path(asset_id)
    if path is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "ASSET_NOT_FOUND")
    return FileResponse(path, media_type="model/gltf-binary", headers={"Cache-Control": "private, max-age=31536000, immutable"})


# --- Personnages ------------------------------------------------------------------------------------------


@router.get("/characters", response_model=list[s.Character])
def list_characters() -> list[s.Character]:
    return characters.all()


@router.post("/characters", response_model=s.Character, status_code=status.HTTP_201_CREATED)
def create_character(data: s.CharacterInput) -> s.Character:
    return characters.create(data)


@router.get("/characters/{character_id}", response_model=s.Character)
def get_character(character_id: str) -> s.Character:
    return _character(character_id)


@router.put("/characters/{character_id}", response_model=s.Character)
def update_character(character_id: str, data: s.CharacterInput) -> s.Character:
    """Modifie le personnage. Toutes les scènes qui l'utilisent suivent."""
    updated = characters.update(character_id, data)
    if updated is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "CHARACTER_NOT_FOUND")
    return updated


@router.delete("/characters/{character_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_character(character_id: str) -> Response:
    used = scenes_using(character_id)
    if used:
        raise api_error(status.HTTP_409_CONFLICT, "CHARACTER_IN_USE", scenes=", ".join(scene.name for scene in used[:3]))
    if not characters.delete(character_id):
        raise api_error(status.HTTP_404_NOT_FOUND, "CHARACTER_NOT_FOUND")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/characters/{character_id}/export", response_model=s.ExportResult)
def export_character(character_id: str, request: s.ExportRequest) -> s.ExportResult:
    """Crée un vrai fichier 3D (.blend ou .glb) avec squelette et animations."""
    character = _character(character_id)
    _require_memory()
    try:
        return assets.export_character(character, request)
    except EngineError as error:
        raise _refused(error) from error


# --- Scènes -------------------------------------------------------------------------------------------------


@router.get("/scenes", response_model=list[s.Scene])
def list_scenes() -> list[s.Scene]:
    return scenes.all()


@router.post("/scenes", response_model=s.Scene, status_code=status.HTTP_201_CREATED)
def create_scene(data: s.SceneInput) -> s.Scene:
    return scenes.create(data)


@router.post("/scenes/plan", response_model=s.ScenePlan)
def plan_scene(spec: s.SceneSpec) -> s.ScenePlan:
    """Trajet de la caméra, déplacements, lumières et vérifications, sans rien calculer en 3D."""
    return _plan(spec)


@router.get("/scenes/{scene_id}", response_model=s.Scene)
def get_scene(scene_id: str) -> s.Scene:
    return _scene(scene_id)


@router.put("/scenes/{scene_id}", response_model=s.Scene)
def update_scene(scene_id: str, data: s.SceneInput) -> s.Scene:
    updated = scenes.update(scene_id, data)
    if updated is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "SCENE_NOT_FOUND")
    return updated


@router.delete("/scenes/{scene_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_scene(scene_id: str) -> Response:
    """Supprime la scène. Les vidéos déjà rendues et les fichiers exportés sont gardés."""
    if not scenes.delete(scene_id):
        raise api_error(status.HTTP_404_NOT_FOUND, "SCENE_NOT_FOUND")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/scenes/{scene_id}/export", response_model=s.ExportResult)
def export_scene(scene_id: str, request: s.ExportRequest) -> s.ExportResult:
    """Crée la scène 3D complète et modifiable (.blend, ou .glb pour d'autres logiciels)."""
    scene = _scene(scene_id)
    plan = _plan(scene.spec)
    _require_valid(plan)
    _require_memory()
    try:
        return assets.export_scene(scene, plan, characters_by_id(), request)
    except EngineError as error:
        raise _refused(error) from error


@router.post("/exports/{filename}/reveal", status_code=status.HTTP_204_NO_CONTENT)
def reveal_export(filename: str) -> Response:
    path = assets.export_file(filename)
    if path is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "EXPORT_NOT_FOUND")
    files.reveal(path)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Rendu vidéo ------------------------------------------------------------------------------------------------


@router.post("/scenes/{scene_id}/render", response_model=s.RenderJob, status_code=status.HTTP_202_ACCEPTED)
def start_render(scene_id: str) -> s.RenderJob:
    """Calcule la vidéo de la scène avec Blender. Un seul calcul lourd à la fois, IA ou 3D."""
    scene = _scene(scene_id)
    plan = _plan(scene.spec)
    _require_valid(plan)
    if not plan.ready:
        raise api_error(status.HTTP_409_CONFLICT, "BLENDER_NOT_INSTALLED")
    try:
        with exclusive_compute():
            # ComfyUI inactif garde plusieurs Go : il est fermé, et redémarrera à la prochaine génération.
            get_generation_manager().engine.stop()
            return get_render_manager().start(scene, plan, characters_by_id())
    except EngineError as error:
        raise _refused(error) from error


@router.get("/render/current", response_model=s.RenderJob | None)
def current_render() -> s.RenderJob | None:
    """Progression réelle du rendu en cours ou du dernier terminé."""
    return get_render_manager().job


@router.post("/render/cancel", response_model=s.RenderJob)
def cancel_render() -> s.RenderJob:
    job = get_render_manager().cancel()
    if job is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "NO_RENDER")
    return job
