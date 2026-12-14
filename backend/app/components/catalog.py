"""Programmes qu'AMINA installe à la demande, dans son propre dossier : rien n'est ajouté à Windows.

Chaque version est épinglée et a été essayée avec AMINA. Les fichiers viennent des sites officiels de chaque projet, et leur
empreinte SHA-256 est vérifiée avant toute utilisation. AMINA ne les redistribue pas : ils gardent leur propre licence.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from app.schemas.components import ComponentId
from app.services.fetch import RemoteFile

LOCK_FILE = Path(__file__).with_name("engine-lock.json")

# PyTorch 2.14 pour CUDA 13.0 : architectures prises en charge (GTX 16xx et RTX 20xx au minimum) et pilote nécessaire.
MIN_COMPUTE_CAPABILITY = 7.5
MIN_DRIVER_CUDA = 13.0

BLENDER_VERSION = "5.2.5"
# Empreinte publiée sur https://download.blender.org/release/Blender5.2/blender-5.2.5.sha256
BLENDER_ARCHIVE = RemoteFile(
    f"https://download.blender.org/release/Blender5.2/blender-{BLENDER_VERSION}-windows-x64.zip",
    f"blender-{BLENDER_VERSION}-windows-x64.zip",
    405_726_688,
    "1fad54a676c3bb08fdcb5a2ae1eaaf02f8c492af02bd5ca292bcdbb28b6bb29a",
)

# L'archive de la version 4.0.1 porte le numéro 3.3.0 dans son nom : c'est bien le fichier publié par Kyutai sur
# https://github.com/kyutai-labs/pocket-tts/releases/tag/v4.0.1
VOICE_VERSION = "4.0.1"
VOICE_ARCHIVE = RemoteFile(
    f"https://github.com/kyutai-labs/pocket-tts/releases/download/v{VOICE_VERSION}/pocket-tts-3.3.0-x86_64-pc-windows-msvc.zip",
    "pocket-tts-3.3.0-x86_64-pc-windows-msvc.zip",
    7_914_990,
    "98753041f2e65744b989776f87bccb93f1f574a08afe1890c5427ec94cd6309c",
)
# La licence MIT demande de garder son texte avec le programme.
VOICE_LICENSE = RemoteFile(
    f"https://raw.githubusercontent.com/kyutai-labs/pocket-tts/v{VOICE_VERSION}/LICENSE",
    "LICENSE",
    1023,
    "23f18e03dc49df91622fe2a76176497404e46ced8a715d9d2b67a7446571cca3",
)

COMFYUI_VERSION = "0.48.0"
COMFYUI_COMMIT = "96489a738aa2b10cf8505d63348543d5d9e0595a"
# GitHub fabrique cette archive à la demande, sans empreinte publiée. AMINA recalcule l'identifiant Git du contenu reçu et le
# compare à celui de la version testée : c'est la même vérification que celle d'un `git clone`.
COMFYUI_TREE = "e87c7fc916086ba542a355521ad27d8ba4a81e7c"
COMFYUI_ARCHIVE = RemoteFile(f"https://codeload.github.com/Comfy-Org/ComfyUI/zip/{COMFYUI_COMMIT}", f"comfyui-{COMFYUI_COMMIT[:12]}.zip")
COMFYUI_ARCHIVE_BYTES = 13_900_000  # taille approximative, pour l'affichage

MEDIA_PACKAGES = ("av", "numpy")


@dataclass(frozen=True)
class Component:
    """`installed_bytes` : place occupée une fois installé, mesurée. `folders` : dossiers créés dans `engine/`."""

    id: ComponentId
    name: str
    version: str
    license: str
    source_url: str
    hosts: tuple[str, ...]
    files: tuple[RemoteFile, ...]
    installed_bytes: int
    folders: tuple[str, ...]
    needs_nvidia: bool = False

    @property
    def download_bytes(self) -> int:
        return sum(size_of(file) for file in self.files)


def size_of(file: RemoteFile) -> int:
    return COMFYUI_ARCHIVE_BYTES if file.size_bytes is None else file.size_bytes


@cache
def read_lock() -> dict[str, Any]:
    return json.loads(LOCK_FILE.read_text(encoding="utf-8"))


def _wheel(package: dict[str, Any]) -> RemoteFile:
    return RemoteFile(package["url"], unquote(package["url"].rsplit("/", 1)[-1]), package["size_bytes"], package["sha256"])


def engine_packages() -> list[dict[str, Any]]:
    return read_lock()["packages"]


def msvc_runtime() -> RemoteFile:
    """Bibliothèques C++ de Microsoft, demandées par PyTorch et absentes d'un Windows neuf."""
    return _wheel(read_lock()["msvc_runtime"])


def torch_version() -> str:
    return next(package["version"] for package in engine_packages() if package["name"] == "torch")


def _media_files() -> tuple[RemoteFile, ...]:
    return tuple(_wheel(package) for package in engine_packages() if package["name"] in MEDIA_PACKAGES)


@cache
def catalog() -> tuple[Component, ...]:
    media_version = next(package["version"] for package in engine_packages() if package["name"] == "av")
    return (
        Component(
            id="media",
            name="PyAV · FFmpeg",
            version=media_version,
            license="BSD-3-Clause · GPL-3.0",
            source_url="https://github.com/PyAV-Org/PyAV",
            hosts=("pypi.org",),
            files=_media_files(),
            installed_bytes=137_000_000,
            folders=("media",),
        ),
        Component(
            id="blender",
            name="Blender",
            version=BLENDER_VERSION,
            license="GPL-3.0",
            source_url="https://www.blender.org",
            hosts=("download.blender.org",),
            files=(BLENDER_ARCHIVE,),
            installed_bytes=960_000_000,
            folders=("blender",),
        ),
        Component(
            id="voice",
            name="Pocket TTS",
            version=VOICE_VERSION,
            license="MIT",
            source_url="https://github.com/kyutai-labs/pocket-tts",
            hosts=("github.com",),
            files=(VOICE_ARCHIVE, VOICE_LICENSE),
            installed_bytes=22_100_000,
            folders=("voice",),
        ),
        Component(
            id="engine",
            name="PyTorch · ComfyUI",
            version=f"{torch_version()} · {COMFYUI_VERSION}",
            license="BSD-3-Clause · GPL-3.0 · NVIDIA CUDA EULA",
            source_url="https://github.com/Comfy-Org/ComfyUI",
            hosts=("download.pytorch.org", "pypi.org", "github.com"),
            # Le plus gros fichier d'abord : si la connexion lâche, c'est lui qui profite le plus de la reprise.
            files=(
                *sorted((_wheel(package) for package in engine_packages()), key=size_of, reverse=True),
                msvc_runtime(),
                COMFYUI_ARCHIVE,
            ),
            installed_bytes=4_320_000_000,
            folders=(".venv", "python", "comfyui"),
            needs_nvidia=True,
        ),
    )


def get_component(component_id: str) -> Component | None:
    return next((item for item in catalog() if item.id == component_id), None)
