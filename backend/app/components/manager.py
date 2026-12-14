"""État des programmes, et installation d'un programme à la fois, avec la progression réelle."""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.audio import media, pocket
from app.components import installers
from app.components.catalog import MIN_COMPUTE_CAPABILITY, MIN_DRIVER_CUDA, Component, catalog
from app.engine import install as engine_install
from app.engine.errors import EngineError
from app.schemas.components import ComponentInfo, ComponentJob, ComponentJobState, ComponentStatus
from app.schemas.hardware import HardwareReport
from app.schemas.models import CompatibilityReason
from app.services.fetch import Fetcher
from app.services.storage import RESERVE_BYTES, disk_usage
from app.services.tasks import Task, TaskManager
from app.three_d import blender

GIB = 1024**3


def _number(value: str | None) -> float | None:
    try:
        return float(value) if value else None
    except ValueError:
        return None


def status_of(component: Component) -> ComponentStatus:
    installed = {
        "media": media.component_version() is not None,
        "blender": blender.is_installed(),
        "voice": pocket.read_install() is not None,
        "engine": engine_install.is_installed(),
    }
    if installed[component.id]:
        return "installed"
    if component.id == "media" and installed["engine"]:
        return "included"
    return "partial" if partial_bytes(component) else "not_installed"


def partial_bytes(component: Component) -> int:
    folder = installers.downloads_dir(component)
    return installers.folder_size(folder) if folder.is_dir() else 0


def hardware_block(component: Component, report: HardwareReport) -> CompatibilityReason | None:
    """Ce qui rend le programme inutilisable sur cet ordinateur, avant d'avoir téléchargé quoi que ce soit."""
    if report.os.system != "Windows":
        return CompatibilityReason(code="PLATFORM_UNSUPPORTED", params={"system": report.os.name})
    if not component.needs_nvidia:
        return None
    gpu = report.primary_gpu
    if gpu is None:
        code = "NVIDIA_DRIVER_MISSING" if any(item.vendor == "nvidia" for item in report.gpus) else "NO_CUDA_GPU"
        return CompatibilityReason(code=code)
    capability = _number(gpu.compute_capability)
    if capability is not None and capability < MIN_COMPUTE_CAPABILITY:
        return CompatibilityReason(code="GPU_TOO_OLD", params={"gpu": gpu.name})
    cuda = _number(report.cuda.driver_cuda_version)
    if cuda is not None and cuda < MIN_DRIVER_CUDA:
        return CompatibilityReason(code="DRIVER_TOO_OLD", params={"driver": gpu.driver_version or "?", "gpu": gpu.name})
    return None


def disk_block(component: Component, received: int, free_bytes: int) -> CompatibilityReason | None:
    """Les fichiers téléchargés et le programme installé sont présents en même temps pendant l'installation."""
    needed = max(0, component.download_bytes - received) + component.installed_bytes
    if needed + RESERVE_BYTES <= free_bytes:
        return None
    return CompatibilityReason(
        code="DISK_SPACE",
        params={
            "missing_gb": round(needed / GIB, 1),
            "free_gb": round(free_bytes / GIB, 1),
            "reserve_gb": round(RESERVE_BYTES / GIB, 1),
            "to_free_gb": round((needed + RESERVE_BYTES - free_bytes) / GIB, 1),
        },
    )


def describe(component: Component, report: HardwareReport, free_bytes: int) -> ComponentInfo:
    status = status_of(component)
    received = 0 if status in ("installed", "included") else partial_bytes(component)
    block = None
    if status not in ("installed", "included"):
        block = hardware_block(component, report) or disk_block(component, received, free_bytes)
    return ComponentInfo(
        id=component.id,
        name=component.name,
        version=component.version,
        license=component.license,
        source_url=component.source_url,
        hosts=list(component.hosts),
        download_bytes=component.download_bytes,
        installed_bytes=component.installed_bytes,
        status=status,
        partial_bytes=min(received, component.download_bytes),
        block_reason=block,
    )


def describe_all(report: HardwareReport) -> list[ComponentInfo]:
    free = disk_usage(installers.engine_dir()).free
    return [describe(component, report, free) for component in catalog()]


class _Install(Task[ComponentJob]):
    def __init__(self, component: Component) -> None:
        info = ComponentJob(
            id=uuid.uuid4().hex,
            component_id=component.id,
            component_name=component.name,
            state="downloading",
            total_steps=component.download_bytes,
            started_at=datetime.now(timezone.utc),
        )
        super().__init__(info, installers.engine_dir() / ".tmp")

    def report(self, state: ComponentJobState, done: int, total: int, speed: float | None) -> None:
        self.update(state=state, step=done, total_steps=total, speed_bps=speed)


class ComponentManager(TaskManager[ComponentJob]):
    def __init__(self, fetcher: Fetcher | None = None) -> None:
        super().__init__("amina-components", "COMPONENT_RUNNING")
        self._fetcher = fetcher

    def start(self, component: Component, report: HardwareReport) -> ComponentJob:
        if self.is_busy():
            raise EngineError(self._busy_code)
        info = describe(component, report, disk_usage(installers.engine_dir()).free)
        if info.status in ("installed", "included"):
            raise EngineError("COMPONENT_ALREADY_INSTALLED", name=component.name)
        if info.block_reason is not None:
            raise EngineError(info.block_reason.code, **info.block_reason.params)

        def work(task: Task[ComponentJob]) -> dict[str, object]:
            assert isinstance(task, _Install)
            installers.clean_trash()
            installers.Installer(component, task.runner, task.report, self._fetcher).run()
            return {"speed_bps": None}

        return self._start(_Install(component), work)

    def remove(self, component: Component) -> int:
        if self.is_busy():
            raise EngineError(self._busy_code)
        return installers.remove(component)


_manager: ComponentManager | None = None
_manager_lock = threading.Lock()


def get_component_manager() -> ComponentManager:
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = ComponentManager()
        return _manager


def components_folder() -> Path:
    return installers.engine_dir()
