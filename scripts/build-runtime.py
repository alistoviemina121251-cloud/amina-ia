"""Prépare `desktop/src-tauri/amina-runtime/` : tout ce dont l'application installée a besoin pour lancer son moteur local.

    python scripts/build-runtime.py

    python/    Python autonome + bibliothèques du backend (versions et empreintes de runtime-lock.json)
    app/       le code d'AMINA : backend/app, engine/audio, engine/three_d, video_editor

    licenses/  les licences d'AMINA et de tout ce qui est fourni avec elle

Appelé automatiquement par `npm run build` dans `desktop/`. Les fichiers téléchargés (27 Mo) sont gardés dans `desktop/.cache/`.
PyTorch, ComfyUI, PyAV, Blender et Pocket TTS n'y sont pas : l'utilisateur les installe depuis l'application.
"""

from __future__ import annotations

import compileall
import hashlib
import json
import py_compile
import shutil
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import unquote

from licenses import write_licenses

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / "scripts" / "runtime-lock.json").read_text(encoding="utf-8"))
CACHE = ROOT / "desktop" / ".cache"
RUNTIME = ROOT / "desktop" / "src-tauri" / "amina-runtime"
PYTHON = RUNTIME / "python"
APP = RUNTIME / "app"

# Parties de Python dont le moteur ne se sert pas : fenêtres Tk, éditeur IDLE, tests, en-têtes C, et pip (celui d'ensurepip suffit).
UNUSED = (
    "Scripts", "include", "libs", "tcl", "share",
    "Lib/site-packages", "Lib/test", "Lib/idlelib", "Lib/tkinter", "Lib/turtledemo", "Lib/turtle.py", "Lib/lib2to3", "Lib/pydoc_data",
)  # fmt: skip
UNUSED_DLLS = ("tcl*.dll", "tk*.dll", "_tkinter*", "_test*", "_ctypes_test*", "zlib1.dll")
APP_FOLDERS = ("backend/app", "engine/audio", "engine/three_d", "video_editor")


def download(url: str, sha256: str) -> Path:
    target = CACHE / unquote(url.rsplit("/", 1)[-1])
    if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != sha256:
        print("Téléchargement :", target.name)
        CACHE.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=60) as response:  # noqa: S310 - adresses HTTPS du fichier de verrouillage
            data = response.read()
        if hashlib.sha256(data).hexdigest() != sha256:
            raise SystemExit(f"{target.name} : le fichier reçu ne correspond pas à son empreinte. Rien n'a été gardé.")
        target.write_bytes(data)
    return target


def add_python() -> None:
    with tarfile.open(download(LOCK["python"]["url"], LOCK["python"]["sha256"])) as archive:
        archive.extractall(RUNTIME, filter="data")  # dossier « python/ »
    for name in UNUSED:
        path = PYTHON / name
        shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True)
    for pattern in UNUSED_DLLS:
        for path in (*PYTHON.glob(pattern), *(PYTHON / "DLLs").glob(pattern)):
            path.unlink()
    packages = PYTHON / "Lib" / "site-packages"
    for package in LOCK["packages"]:
        with zipfile.ZipFile(download(package["url"], package["sha256"])) as wheel:
            wheel.extractall(packages)
    # Lu par le backend pour savoir qu'il tourne avec le Python embarqué.
    (PYTHON / "amina-runtime.json").write_text(json.dumps({"python": LOCK["python"]["version"]}) + "\n", encoding="ascii")


def add_app() -> None:
    for folder in APP_FOLDERS:
        shutil.copytree(ROOT / folder, APP / folder, ignore=shutil.ignore_patterns("__pycache__", "README.md", "*.pyc"))


def compile_python() -> None:
    """Fichiers .pyc prêts à l'emploi : l'application n'écrit jamais dans son dossier d'installation.

    Ils ne dépendent ni des dates des fichiers, que l'installateur pourrait changer, ni du dossier de construction.
    """
    for folder in (PYTHON / "Lib", APP):
        done = compileall.compile_dir(
            folder, quiet=1, stripdir=str(RUNTIME), invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH, workers=0
        )
        if not done:
            raise SystemExit(f"Compilation incomplète dans {folder}")


def main() -> None:
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("Lancez ce script avec Python 3.12 : les fichiers compilés doivent correspondre au Python embarqué.")
    shutil.rmtree(RUNTIME, ignore_errors=True)
    RUNTIME.mkdir(parents=True)
    add_python()
    add_app()
    compile_python()
    write_licenses(RUNTIME / "licenses", PYTHON, LOCK["python"]["version"], LOCK["packages"])
    files = [path for path in RUNTIME.rglob("*") if path.is_file()]
    print(f"amina-runtime/ : {len(files)} fichiers, {sum(path.stat().st_size for path in files) / 1e6:.0f} Mo")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
