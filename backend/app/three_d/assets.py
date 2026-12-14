"""Éléments 3D (personnage, objet, décor) au format GLB pour l'aperçu, et exports de scènes complètes.

Chaque élément est construit une fois par Blender puis gardé dans `data/three_d/assets/`, sous l'empreinte de ses
réglages et des scripts : le même réglage est instantané, et une mise à jour des scripts refait les fichiers.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings
from app.engine.errors import EngineError
from app.schemas import three_d as s
from app.services import files
from app.three_d import planning
from app.three_d.blender import SCRIPTS_DIR, BlenderTask, build_worker, open_in_blender, work_dir
from app.three_d.catalog import PROP_COLORS

CACHE_LIMIT_BYTES = 300 * 1024**2
ASSET_ID = re.compile(r"^[0-9a-f]{40}$")

_build_lock = threading.Lock()


def assets_dir() -> Path:
    return work_dir() / "assets"


def exports_dir() -> Path:
    return get_settings().data_dir / "exports-3d"


@lru_cache
def scripts_version() -> str:
    digest = hashlib.sha256()
    for path in sorted(SCRIPTS_DIR.glob("*.py")):
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _content(request: s.AssetRequest) -> tuple[str, dict[str, object]]:
    # Couleurs, positions et échelles sont appliquées par l'aperçu : elles ne changent pas la forme du modèle.
    if request.character is not None:
        neutral = {key: value for key, value in s.CharacterSpec().model_dump().items() if str(value).startswith("#")}
        return "character", {**request.character.model_dump(), **neutral}
    if request.prop is not None:
        return "prop", {"kind": request.prop.kind, "color": PROP_COLORS[request.prop.kind]}
    if request.environment is not None:
        return "environment", request.environment.model_dump()
    raise EngineError("ASSET_EMPTY")


def asset_path(asset_id: str) -> Path | None:
    """Fichier d'un élément déjà construit. L'identifiant est vérifié avant de toucher au disque."""
    if not ASSET_ID.match(asset_id):
        return None
    path = assets_dir() / f"{asset_id}.glb"
    return path if path.is_file() else None


def _identify(request: s.AssetRequest) -> tuple[str, dict[str, object], str]:
    kind, spec = _content(request)
    key = json.dumps([kind, spec, scripts_version()], sort_keys=True)
    return kind, spec, hashlib.sha256(key.encode()).hexdigest()[:40]


def _asset(asset_id: str, kind: str, *, cached: bool, seconds: float) -> s.Asset | None:
    path = asset_path(asset_id)
    if path is None:
        return None
    path.touch()  # récemment utilisé : gardé plus longtemps
    return s.Asset(id=asset_id, kind=kind, size_bytes=path.stat().st_size, cached=cached, build_s=seconds)  # type: ignore[arg-type]


def cached_asset(request: s.AssetRequest) -> s.Asset | None:
    """Élément déjà construit, disponible sans ouvrir Blender."""
    kind, _, asset_id = _identify(request)
    return _asset(asset_id, kind, cached=True, seconds=0.0)


def build_asset(request: s.AssetRequest) -> s.Asset:
    kind, spec, asset_id = _identify(request)
    with _build_lock:
        # Un autre fil a pu le construire pendant l'attente.
        if (asset := _asset(asset_id, kind, cached=True, seconds=0.0)) is not None:
            return asset
        started = time.monotonic()
        assets_dir().mkdir(parents=True, exist_ok=True)
        partial = assets_dir() / f"{asset_id}.partial.glb"
        try:
            build_worker.run({"task": "asset", "kind": kind, "spec": spec, "name": "AMINA", "outputs": {"glb": str(partial)}})
            if not partial.is_file():
                raise EngineError("NO_OUTPUT")
            partial.replace(assets_dir() / f"{asset_id}.glb")
        finally:
            partial.unlink(missing_ok=True)
        _prune_cache(keep=asset_id)
    asset = _asset(asset_id, kind, cached=False, seconds=round(time.monotonic() - started, 2))
    assert asset is not None
    return asset


def _prune_cache(keep: str) -> None:
    """Supprime les éléments les plus anciens au-delà de la limite. Ils seront refaits à la demande."""
    files = sorted(assets_dir().glob("*.glb"), key=lambda path: path.stat().st_mtime, reverse=True)
    total = 0
    for path in files:
        total += path.stat().st_size
        if total > CACHE_LIMIT_BYTES and path.stem != keep:
            path.unlink(missing_ok=True)


# --- Exports -------------------------------------------------------------------------------------------


def _export(job: dict[str, object], name: str, request: s.ExportRequest) -> s.ExportResult:
    if request.open and request.format != "blend":
        raise EngineError("OPEN_NEEDS_BLEND")
    exports_dir().mkdir(parents=True, exist_ok=True)
    path = files.export_path(exports_dir(), name, request.format)
    BlenderTask({**job, "outputs": {request.format: str(path)}}).run()
    if not path.is_file():
        raise EngineError("NO_OUTPUT")
    if request.open:
        open_in_blender(path)
    return s.ExportResult(filename=path.name, path=str(path), size_bytes=path.stat().st_size, opened=request.open)


def export_character(character: s.Character, request: s.ExportRequest) -> s.ExportResult:
    job = {"task": "asset", "kind": "character", "spec": character.spec.model_dump(), "name": character.name}
    return _export(job, character.name, request)


def export_scene(scene: s.Scene, plan: s.ScenePlan, characters: Mapping[str, s.Character], request: s.ExportRequest) -> s.ExportResult:
    return _export(planning.blender_job(scene.name, scene.spec, plan, characters), scene.name, request)


def export_file(filename: str) -> Path | None:
    """Fichier déjà exporté, strictement à l'intérieur du dossier des exports."""
    root = exports_dir().resolve()
    path = (root / filename).resolve()
    return path if path.parent == root and path.is_file() else None
