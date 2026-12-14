"""État des modèles sur le disque et règles de téléchargement du gestionnaire de modèles.

Un fichier est « installé » quand il existe avec la taille exacte attendue. Son empreinte SHA-256 a été
vérifiée au moment du téléchargement ; le `.part` d'un téléchargement interrompu n'est jamais compté.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path

from app.schemas.audio import AudioModelSpec
from app.schemas.manager import DownloadRequest, FileStatus, InstallStatus, ManagedModel
from app.schemas.models import CompatibilityReason, CompatibilityResponse, CompatibilityStatus, DownloadableModel, ModelSpec
from app.services.downloads import DownloadError, target_paths
from app.services.storage import RESERVE_BYTES

GIB = 1024**3


def _gib(value: int) -> float:
    return round(value / GIB, 1)


def file_statuses(models_dir: Path, model: DownloadableModel) -> list[FileStatus]:
    statuses: list[FileStatus] = []
    for file in model.files:
        target, part = target_paths(models_dir, file)
        installed = target.is_file() and target.stat().st_size == file.size_bytes
        partial = part.stat().st_size if not installed and part.is_file() else 0
        statuses.append(
            FileStatus(
                role=file.role,
                filename=file.filename,
                folder=file.folder,
                repo=file.repo,
                size_bytes=file.size_bytes,
                installed=installed,
                partial_bytes=min(partial, file.size_bytes),
            )
        )
    return statuses


def install_status(statuses: Sequence[FileStatus]) -> InstallStatus:
    if not statuses:
        return "unavailable"
    if all(item.installed for item in statuses):
        return "installed"
    if any(item.installed or item.partial_bytes for item in statuses):
        return "partial"
    return "not_installed"


def missing_bytes(statuses: Iterable[FileStatus]) -> int:
    return sum(item.size_bytes - item.partial_bytes for item in statuses if not item.installed)


def is_installed(models_dir: Path, model: DownloadableModel) -> bool:
    return install_status(file_statuses(models_dir, model)) == "installed"


def installed_model_ids(models_dir: Path, models: Iterable[DownloadableModel]) -> set[str]:
    return {model.id for model in models if is_installed(models_dir, model)}


def static_block_reason(model: DownloadableModel, statuses: Sequence[FileStatus], free_bytes: int) -> CompatibilityReason | None:
    """Ce qui empêche le téléchargement indépendamment des choix de l'utilisateur."""
    if model.license_status == "to_verify":
        return CompatibilityReason(code="LICENSE_TO_VERIFY")
    if not model.files:
        return CompatibilityReason(code="NO_FILES")
    if install_status(statuses) == "installed":
        return None
    needed = missing_bytes(statuses)
    if needed + RESERVE_BYTES > free_bytes:
        return CompatibilityReason(
            code="DISK_SPACE",
            params={
                "missing_gb": _gib(needed),
                "free_gb": _gib(free_bytes),
                "reserve_gb": _gib(RESERVE_BYTES),
                "to_free_gb": _gib(needed + RESERVE_BYTES - free_bytes),
            },
        )
    return None


def check_download_allowed(
    model: DownloadableModel,
    compatibility: CompatibilityStatus,
    request: DownloadRequest,
    models_dir: Path,
    free_bytes: int,
) -> None:
    """Lève DownloadError avec un code stable si le téléchargement ne doit pas démarrer."""
    statuses = file_statuses(models_dir, model)
    if install_status(statuses) == "installed":
        raise DownloadError("ALREADY_INSTALLED", model=model.name)
    reason = static_block_reason(model, statuses, free_bytes)
    if reason is not None:
        raise DownloadError(reason.code, **reason.params)
    if model.license_status == "conditional" and not request.accept_license:
        raise DownloadError("LICENSE_NOT_ACCEPTED", license=model.license)
    if compatibility == "incompatible" and not request.accept_incompatible:
        raise DownloadError("INCOMPATIBLE_NOT_CONFIRMED", model=model.name)


def delete_model_files(model: DownloadableModel, models_dir: Path, catalog: Iterable[DownloadableModel]) -> int:
    """Supprime les fichiers du modèle et ses `.part`. Garde ceux qu'un autre modèle installé utilise."""
    shared: set[Path] = set()
    for other in catalog:
        if other.id != model.id and is_installed(models_dir, other):
            shared.update(target_paths(models_dir, file)[0] for file in other.files)

    freed = 0
    for file in model.files:
        target, part = target_paths(models_dir, file)
        candidates = [part] if target in shared else [target, part]
        for path in candidates:
            if path.is_file():
                freed += path.stat().st_size
                path.unlink()
    return freed


def _managed(
    model: DownloadableModel, compatibility: CompatibilityStatus, models_dir: Path, free_bytes: int, **extra: object
) -> ManagedModel:
    statuses = file_statuses(models_dir, model)
    return ManagedModel(
        model_id=model.id,
        name=model.name,
        notes=model.notes,
        license=model.license,
        license_status=model.license_status,
        license_url=model.license_url,
        source_url=model.source_url,
        compatibility=compatibility,
        status=install_status(statuses),
        files=statuses,
        total_bytes=sum(file.size_bytes for file in model.files),
        installed_bytes=sum(item.size_bytes for item in statuses if item.installed),
        missing_bytes=missing_bytes(statuses),
        block_reason=static_block_reason(model, statuses, free_bytes),
        needs_license_acceptance=model.license_status == "conditional",
        needs_incompatible_confirmation=compatibility == "incompatible",
        **extra,  # type: ignore[arg-type]
    )


def build_managed_models(
    catalog: Iterable[ModelSpec], compatibility: CompatibilityResponse, models_dir: Path, free_bytes: int
) -> list[ManagedModel]:
    by_id = {item.model.id: item for item in compatibility.items}
    return [
        _managed(model, by_id[model.id].status, models_dir, free_bytes, recommended=by_id[model.id].recommended) for model in catalog
    ]


def managed_audio_model(
    model: AudioModelSpec, compatibility: CompatibilityStatus, models_dir: Path, free_bytes: int
) -> ManagedModel:
    return _managed(
        model, compatibility, models_dir, free_bytes, recommended=False, kind=model.kind, language=model.language, tested=model.tested
    )
