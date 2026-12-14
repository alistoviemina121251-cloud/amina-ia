"""Détection du matériel local : système, processeur, RAM, GPU/VRAM, CUDA, disque.

Sources utilisées, sans PyTorch :
- `psutil` pour la RAM, les cœurs et le disque ;
- `nvidia-smi` pour les GPU NVIDIA (VRAM exacte, pilote, compute capability, CUDA) ;
- le registre Windows pour le nom du processeur et les GPU non NVIDIA
  (la valeur WMI `AdapterRAM` est plafonnée à 4 Go et n'est donc pas utilisée).

Les commandes externes sont lancées sans shell, avec des arguments fixes et un délai maximal.
"""

from __future__ import annotations

import platform
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import psutil

from app.engine.install import read_install
from app.hardware.profiles import build_warnings, classify_profile, pick_primary_gpu
from app.schemas.hardware import (
    CpuInfo,
    CudaInfo,
    DiskInfo,
    GpuInfo,
    GpuVendor,
    HardwareReport,
    MemoryInfo,
    OsInfo,
)

GIB = 1024**3
_COMMAND_TIMEOUT_S = 8
_DISPLAY_CLASS_KEY = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
_IGNORED_ADAPTERS = ("microsoft basic", "microsoft remote", "virtual", "parsec", "displaylink")
_CUDA_VERSION_RE = re.compile(r"CUDA(?:\s+UMD)?\s+Version:\s*([\d.]+)")


def _gb(value_bytes: float) -> float:
    return round(value_bytes / GIB, 2)


def run_command(args: list[str]) -> str | None:
    """Exécute un programme présent dans le PATH et renvoie sa sortie, ou None en cas d'échec."""
    executable = shutil.which(args[0])
    if executable is None:
        return None
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        completed = subprocess.run(
            [executable, *args[1:]],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_COMMAND_TIMEOUT_S,
            check=True,
            creationflags=creationflags,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return completed.stdout


def vendor_from_name(name: str) -> GpuVendor:
    lowered = name.lower()
    if any(token in lowered for token in ("nvidia", "geforce", "quadro", "tesla", "rtx")):
        return "nvidia"
    if any(token in lowered for token in ("amd", "radeon")):
        return "amd"
    if "intel" in lowered:
        return "intel"
    return "other"


# --- Système et processeur -------------------------------------------------------------

def detect_os() -> OsInfo:
    system = platform.system()
    version = platform.version()
    name = f"{system} {platform.release()}".strip()
    edition: str | None = None

    if system == "Windows":
        # platform.release() renvoie parfois « 10 » sous Windows 11 : on se fie au numéro de build.
        try:
            build = int(version.split(".")[-1])
        except ValueError:
            build = 0
        name = "Windows 11" if build >= 22000 else "Windows 10"
        edition = platform.win32_edition() or None
    elif system == "Darwin":
        name = f"macOS {platform.mac_ver()[0]}"

    return OsInfo(system=system, name=name, edition=edition, version=version, machine=platform.machine())


def _windows_cpu_name() -> str | None:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            value, _ = winreg.QueryValueEx(key, "ProcessorNameString")
            return str(value).strip()
    except OSError:
        return None


def _linux_cpu_name() -> str | None:
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        return None
    return None


def detect_cpu() -> CpuInfo:
    name = None
    if sys.platform == "win32":
        name = _windows_cpu_name()
    elif sys.platform.startswith("linux"):
        name = _linux_cpu_name()
    return CpuInfo(
        name=name or platform.processor() or "Processeur inconnu",
        physical_cores=psutil.cpu_count(logical=False),
        logical_cores=psutil.cpu_count(logical=True),
    )


def detect_memory() -> MemoryInfo:
    memory = psutil.virtual_memory()
    return MemoryInfo(total_gb=_gb(memory.total), available_gb=_gb(memory.available))


# --- GPU -----------------------------------------------------------------------------

def parse_nvidia_smi_csv(output: str) -> list[GpuInfo]:
    """Analyse `nvidia-smi --query-gpu=name,memory.total,driver_version,compute_cap --format=csv,noheader,nounits`."""
    gpus: list[GpuInfo] = []
    for line in output.splitlines():
        if not line.strip():
            continue
        parts = [part.strip() for part in line.rsplit(",", 3)]
        if len(parts) != 4:
            continue
        name, memory_mib, driver, compute_cap = parts
        try:
            vram_gb = round(float(memory_mib) / 1024, 2)
        except ValueError:
            vram_gb = None
        gpus.append(
            GpuInfo(
                name=name,
                vendor="nvidia",
                vram_gb=vram_gb,
                driver_version=driver or None,
                compute_capability=compute_cap if compute_cap not in ("", "[N/A]") else None,
                cuda_capable=True,
            )
        )
    return gpus


def parse_cuda_version(nvidia_smi_output: str) -> str | None:
    match = _CUDA_VERSION_RE.search(nvidia_smi_output)
    return match.group(1) if match else None


def _detect_nvidia() -> tuple[list[GpuInfo], str | None]:
    csv_output = run_command(
        [
            "nvidia-smi",
            "--query-gpu=name,memory.total,driver_version,compute_cap",
            "--format=csv,noheader,nounits",
        ]
    )
    if csv_output is None:
        return [], None
    header_output = run_command(["nvidia-smi"]) or ""
    return parse_nvidia_smi_csv(csv_output), parse_cuda_version(header_output)


def _windows_registry_gpus() -> list[GpuInfo]:
    """Adaptateurs d'affichage déclarés dans le registre (valeur 64 bits de la mémoire dédiée)."""
    try:
        import winreg
    except ImportError:
        return []

    gpus: dict[str, GpuInfo] = {}
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _DISPLAY_CLASS_KEY) as class_key:
            index = 0
            while True:
                try:
                    subkey_name = winreg.EnumKey(class_key, index)
                except OSError:
                    break
                index += 1
                if not subkey_name.isdigit():
                    continue
                try:
                    with winreg.OpenKey(class_key, subkey_name) as adapter_key:
                        name = str(winreg.QueryValueEx(adapter_key, "DriverDesc")[0]).strip()
                        try:
                            memory = int(winreg.QueryValueEx(adapter_key, "HardwareInformation.qwMemorySize")[0])
                        except (OSError, ValueError, TypeError):
                            memory = 0
                        try:
                            driver = str(winreg.QueryValueEx(adapter_key, "DriverVersion")[0])
                        except OSError:
                            driver = None
                except OSError:
                    continue
                if not name or any(token in name.lower() for token in _IGNORED_ADAPTERS):
                    continue
                if name not in gpus:
                    gpus[name] = GpuInfo(
                        name=name,
                        vendor=vendor_from_name(name),
                        vram_gb=_gb(memory) if memory > 0 else None,
                        driver_version=driver,
                        cuda_capable=False,
                    )
    except OSError:
        return []
    return list(gpus.values())


def merge_gpus(nvidia_gpus: list[GpuInfo], registry_gpus: list[GpuInfo]) -> list[GpuInfo]:
    """Les données nvidia-smi priment ; le registre complète avec les GPU non NVIDIA
    (ou les NVIDIA sans pilote fonctionnel lorsque nvidia-smi est absent)."""
    if nvidia_gpus:
        others = [gpu for gpu in registry_gpus if gpu.vendor != "nvidia"]
        return [*nvidia_gpus, *others]
    return registry_gpus


def detect_gpus() -> tuple[list[GpuInfo], str | None]:
    nvidia_gpus, cuda_version = _detect_nvidia()
    registry_gpus = _windows_registry_gpus() if sys.platform == "win32" else []
    return merge_gpus(nvidia_gpus, registry_gpus), cuda_version


# --- PyTorch et disque ------------------------------------------------------------------

def detect_torch() -> tuple[bool, str | None]:
    """PyTorch vit dans l'environnement du moteur (`engine/.venv`), séparé de celui du backend."""
    install = read_install()
    return install is not None, install.torch if install else None


def _nearest_existing(path: Path) -> Path:
    candidate = path.resolve()
    while not candidate.exists() and candidate != candidate.parent:
        candidate = candidate.parent
    return candidate


def detect_disk(data_dir: Path) -> DiskInfo:
    target = _nearest_existing(data_dir)
    usage = psutil.disk_usage(str(target))
    return DiskInfo(path=str(data_dir), total_gb=_gb(usage.total), free_gb=_gb(usage.free))


# --- Rapport complet ------------------------------------------------------------------

def detect_hardware(data_dir: Path) -> HardwareReport:
    os_info = detect_os()
    cpu = detect_cpu()
    memory = detect_memory()
    gpus, cuda_version = detect_gpus()
    primary_gpu = pick_primary_gpu(gpus)
    torch_installed, torch_version = detect_torch()
    disk = detect_disk(data_dir)

    cuda = CudaInfo(
        driver_cuda_version=cuda_version,
        nvidia_driver_version=primary_gpu.driver_version if primary_gpu else None,
        torch_installed=torch_installed,
        torch_version=torch_version,
    )

    return HardwareReport(
        os=os_info,
        cpu=cpu,
        memory=memory,
        gpus=gpus,
        primary_gpu=primary_gpu,
        cuda=cuda,
        disk=disk,
        profile=classify_profile(primary_gpu.vram_gb if primary_gpu else None, memory.total_gb),
        warnings=build_warnings(
            gpus=gpus,
            primary_gpu=primary_gpu,
            ram_total_gb=memory.total_gb,
            ram_available_gb=memory.available_gb,
            disk_free_gb=disk.free_gb,
            torch_installed=torch_installed,
        ),
        detected_at=datetime.now(timezone.utc),
    )


__all__ = ["detect_hardware", "parse_nvidia_smi_csv", "parse_cuda_version", "merge_gpus", "vendor_from_name"]
