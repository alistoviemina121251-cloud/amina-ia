"""Les étapes d'installation de chaque programme : télécharger, vérifier, extraire, essayer, puis seulement déclarer installé.

Tout se passe dans `engine/`. Un programme n'est déclaré installé (fichier `amina-….json`) qu'après un vrai démarrage. Un
téléchargement interrompu reprend où il s'est arrêté ; une installation interrompue recommence proprement.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import time
import zipfile
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

from app.audio import media, pocket
from app.components import catalog
from app.components.git_tree import archive_tree_id
from app.core.config import get_settings
from app.engine.errors import EngineError, GenerationCancelled
from app.engine.install import MARKER_NAME as ENGINE_MARKER
from app.engine.install import comfyui_dir, engine_python
from app.engine.process import build_command
from app.engine.program import Program, Runner, clean_environment
from app.schemas.components import ComponentJobState
from app.services.fetch import DownloadCancelled, DownloadError, Fetcher, RemoteFile
from app.three_d import blender

# (étape, octets faits, octets en tout, débit). Total 0 : l'étape ne peut pas être mesurée.
Report = Callable[[ComponentJobState, int, int, float | None], None]

BUNDLED_PYTHON_MARKER = "amina-runtime.json"
COPY_BLOCK = 4 * 1024 * 1024
# L'antivirus ouvre souvent les fichiers qui viennent d'être écrits : Windows refuse alors de déplacer leur dossier un instant.
MOVE_ATTEMPTS = 20

CHECK_MEDIA = (
    "import av, numpy; av.codec.Codec('libx264', 'w'); av.codec.Codec('h264', 'r'); av.codec.Codec('aac', 'w'); print(av.__version__)"
)
# Un vrai calcul sur la carte : `is_available()` répond oui même pour une carte trop ancienne pour cette version de PyTorch.
CHECK_CUDA = (
    "import torch; assert torch.cuda.is_available(), 'CUDA indisponible'; "
    "x = torch.ones(64, 64, device='cuda'); assert (x @ x)[0, 0].item() == 64; "
    "print('PyTorch', torch.__version__, '-', torch.cuda.get_device_name(0))"
)


def engine_dir() -> Path:
    return get_settings().engine_dir


def downloads_dir(component: catalog.Component) -> Path:
    return engine_dir() / ".downloads" / component.id


def staging_dir(component: catalog.Component) -> Path:
    """Nom court : sous Windows, les chemins de plus de 260 caractères échouent."""
    return engine_dir() / ".tmp" / component.id


def log_path() -> Path:
    return get_settings().data_dir / "logs" / "components.log"


def move(source: Path, target: Path) -> None:
    for attempt in range(MOVE_ATTEMPTS):
        try:
            os.rename(source, target)
            return
        except PermissionError as error:
            if attempt == MOVE_ATTEMPTS - 1:
                raise EngineError("COMPONENT_IN_USE", folder=str(source if source.exists() else target)) from error
            time.sleep(0.5)


def delete_folder(folder: Path) -> None:
    """Écarte d'abord le dossier, pour ne jamais laisser un programme à moitié effacé mais encore utilisable."""
    if not folder.exists():
        return
    trash = folder.with_name(f".trash-{folder.name.lstrip('.')}-{os.getpid()}-{time.monotonic_ns()}")
    move(folder, trash)
    shutil.rmtree(trash, ignore_errors=True)


def clean_trash() -> None:
    for folder in engine_dir().glob(".trash-*"):
        shutil.rmtree(folder, ignore_errors=True)


class Installer:
    """Une installation. `runner` permet l'annulation depuis un autre fil."""

    def __init__(self, component: catalog.Component, runner: Runner, report: Report, fetcher: Fetcher | None = None) -> None:
        self.component = component
        self.runner = runner
        self.report = report
        self.fetcher = fetcher or Fetcher()
        self.downloads = downloads_dir(component)
        self.staging = staging_dir(component)

    def run(self) -> None:
        try:
            log_path().unlink(missing_ok=True)
            delete_folder(self.staging)
            self.staging.mkdir(parents=True)
            getattr(self, f"_install_{self.component.id}")(self._download())
            shutil.rmtree(self.downloads, ignore_errors=True)
        except DownloadCancelled as error:
            raise GenerationCancelled from error
        except DownloadError as error:
            raise EngineError(error.code, **error.params) from error
        except zipfile.BadZipFile as error:
            raise EngineError("COMPONENT_INSTALL_FAILED", detail=str(error)) from error
        except OSError as error:
            self.runner.check()
            code = "DISK_FULL" if error.errno == 28 else "COMPONENT_INSTALL_FAILED"
            raise EngineError(code, detail=str(error)[:300]) from error
        finally:
            shutil.rmtree(self.staging, ignore_errors=True)

    # --- Étapes communes --------------------------------------------------------------------------------

    def _download(self) -> dict[str, Path]:
        """Reçoit tous les fichiers. La progression est celle de l'ensemble, en octets réellement reçus."""
        total, before = self.component.download_bytes, 0
        paths: dict[str, Path] = {}
        for file in self.component.files:
            target = paths[file.filename] = self.downloads / file.filename
            size = catalog.size_of(file)

            def report(_: object, done: int, speed: float | None, *, before: int = before, size: int = size) -> None:
                self.report("downloading", before + min(done, size), total, speed)

            if not self._already_received(file, target, report):
                self.fetcher.fetch(file, target, self.runner.cancelled, report)
            before += size
        return paths

    def _already_received(self, file: RemoteFile, target: Path, report: Callable[[object, int, float | None], None]) -> bool:
        """Un fichier d'un essai précédent est relu en entier avant d'être réutilisé."""
        if file.sha256 is None or not target.is_file() or target.stat().st_size != file.size_bytes:
            target.unlink(missing_ok=True)
            return False
        hasher, read = hashlib.sha256(), 0
        with target.open("rb") as handle:
            while chunk := handle.read(COPY_BLOCK):
                self.runner.check()
                hasher.update(chunk)
                read += len(chunk)
                report(None, read, None)
        if hasher.hexdigest() != file.sha256:
            target.unlink()
            return False
        return True

    def _extract(self, archives: Iterable[Path], folder: Path, *, strip_root: bool = False) -> None:
        """`strip_root` : retire le dossier qui enveloppe tout le contenu de l'archive."""
        opened = [zipfile.ZipFile(path) for path in archives]
        try:
            entries = [(archive, entry) for archive in opened for entry in archive.infolist() if not entry.is_dir()]
            total, done = sum(entry.file_size for _, entry in entries), 0
            self.report("extracting", 0, total, None)
            for archive, entry in entries:
                name = entry.filename.split("/", 1)[1] if strip_root else entry.filename
                target = (folder / name).resolve()
                if not target.is_relative_to(folder.resolve()):
                    raise EngineError("COMPONENT_INSTALL_FAILED", detail=f"chemin refusé : {entry.filename}")
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(entry) as source, target.open("wb") as out:
                    while chunk := source.read(COPY_BLOCK):
                        self.runner.check()
                        out.write(chunk)
                        done += len(chunk)
                        self.report("extracting", done, total, None)
        finally:
            for archive in opened:
                archive.close()

    def _execute(self, command: Sequence[str | Path], failure_code: str, *, cwd: Path | None = None) -> str:
        """Lance un programme jusqu'au bout et renvoie sa sortie. Lève EngineError avec la fin de cette sortie s'il échoue."""
        program = self.runner.start(
            lambda: Program([str(part) for part in command], failure_code=failure_code, log=log_path(), env=clean_environment(), cwd=cwd)
        )
        try:
            output = "".join(program.lines())
            succeeded = program.succeeded()
        finally:
            program.close()
        self.runner.check()
        if not succeeded:
            raise program.failure()
        return output

    def _place(self, source: Path, folder: str) -> Path:
        target = engine_dir() / folder
        delete_folder(target)
        move(source, target)
        return target

    # --- Montage et son : PyAV, avec FFmpeg --------------------------------------------------------------

    def _install_media(self, files: dict[str, Path]) -> None:
        packages = self.staging / "media"
        self._extract(files.values(), packages)
        self.report("verifying", 0, 0, None)
        self._execute(media.check_command(packages, CHECK_MEDIA), "COMPONENT_CHECK_FAILED")
        _write_marker(packages / media.MARKER_NAME, pyav=self.component.version)
        self._place(packages, "media")

    # --- Blender ----------------------------------------------------------------------------------------

    def _install_blender(self, files: dict[str, Path]) -> None:
        folder = self.staging / "blender"
        self._extract(files.values(), folder, strip_root=True)
        self.report("verifying", 0, 0, None)
        executable = folder / blender.blender_executable().name
        output = self._execute([executable, "--background", "--factory-startup", "--version"], "COMPONENT_CHECK_FAILED")
        if self.component.version not in output:
            raise EngineError("COMPONENT_CHECK_FAILED", detail=output.strip()[:200])
        _write_marker(folder / blender.MARKER_NAME, blender=self.component.version)
        self._place(folder, "blender")

    # --- Voix : Pocket TTS --------------------------------------------------------------------------------

    def _install_voice(self, files: dict[str, Path]) -> None:
        unpacked = self.staging / "unpacked"
        self._extract([files[catalog.VOICE_ARCHIVE.filename]], unpacked)
        executable = next(unpacked.rglob(pocket.executable().name), None)
        if executable is None:
            raise EngineError("COMPONENT_INSTALL_FAILED", detail=f"{pocket.executable().name} absent de l'archive")
        shutil.copyfile(files[catalog.VOICE_LICENSE.filename], executable.with_name("LICENSE"))
        self.report("verifying", 0, 0, None)
        # Échoue sur un processeur sans instructions AVX2 (PC d'avant 2013 environ).
        output = self._execute([executable, "--version"], "VOICE_START_FAILED")
        if "pocket-tts" not in output:
            raise EngineError("VOICE_START_FAILED", detail=output.strip()[:200])
        _write_marker(executable.with_name(pocket.MARKER_NAME), pocket_tts=self.component.version)
        self._place(executable.parent, "voice")

    # --- Moteur de génération : PyTorch et ComfyUI ----------------------------------------------------------

    def _install_engine(self, files: dict[str, Path]) -> None:
        archive = files[catalog.COMFYUI_ARCHIVE.filename]
        self.report("extracting", 0, 0, None)
        with zipfile.ZipFile(archive) as opened:
            if archive_tree_id(opened) != catalog.COMFYUI_TREE:
                raise EngineError("HASH_MISMATCH", file=archive.name)
        comfyui = self.staging / "comfyui"
        self._extract([archive], comfyui, strip_root=True)

        for folder in (".venv", "python"):
            delete_folder(engine_dir() / folder)
        self._place(comfyui, "comfyui")
        self.report("installing", 0, 0, None)
        self._execute([self._base_python(files), "-m", "venv", engine_python().parents[1]], "COMPONENT_INSTALL_FAILED")
        # La documentation et les exemples de l'interface web de ComfyUI, qu'AMINA n'utilise pas, ne sont pas dans la liste.
        requirements = self.staging / "requirements.txt"
        requirements.write_text(
            "\n".join(f"{item['name']}=={item['version']} --hash=sha256:{item['sha256']}" for item in catalog.engine_packages()),
            encoding="utf-8",
        )
        self._execute(
            [
                engine_python(), "-m", "pip", "install", "--disable-pip-version-check", "--no-cache-dir", "--no-index", "--no-deps",
                "--require-hashes", "--find-links", self.downloads, "-r", requirements,
            ],
            "COMPONENT_INSTALL_FAILED",
        )  # fmt: skip

        self.report("verifying", 0, 0, None)
        self._execute([engine_python(), "-I", "-c", CHECK_MEDIA], "COMPONENT_CHECK_FAILED")
        self._execute([engine_python(), "-I", "-c", CHECK_CUDA], "CUDA_CHECK_FAILED")
        self._check_comfyui()
        _write_marker(
            engine_python().parents[1] / ENGINE_MARKER, comfyui=catalog.COMFYUI_VERSION, torch=catalog.torch_version()
        )

    def _base_python(self, files: dict[str, Path]) -> Path:
        """Le Python qui porte le moteur.

        Celui de l'application est copié : une mise à jour ou une désinstallation d'AMINA ne casse pas les moteurs, qui pèsent
        plusieurs gigaoctets. En développement, c'est le Python de l'ordinateur, par l'environnement du backend.
        """
        bundled = Path(sys.prefix)
        if not (bundled / BUNDLED_PYTHON_MARKER).is_file():
            return Path(sys.executable)
        copy = self.staging / "python"
        shutil.copytree(bundled, copy, ignore=shutil.ignore_patterns("site-packages", BUNDLED_PYTHON_MARKER))
        with zipfile.ZipFile(files[catalog.msvc_runtime().filename]) as wheel:
            for entry in wheel.infolist():
                name = Path(entry.filename).name
                # À côté de python.exe : Windows y cherche les bibliothèques avant son propre dossier système.
                if name.lower().endswith(".dll") and not (copy / name).exists():
                    (copy / name).write_bytes(wheel.read(entry))
        return self._place(copy, "python") / Path(sys.executable).name

    def _check_comfyui(self) -> None:
        """ComfyUI charge tous ses composants puis s'arrête : la même commande que celle d'une génération."""
        scratch = self.staging / "comfyui-check"
        command = build_command(8188, scratch / "models", scratch)
        for name in ("models", "output", "input", "temp", "user"):
            (scratch / name).mkdir(parents=True)
        self._execute([*command, "--quick-test-for-ci"], "COMPONENT_CHECK_FAILED", cwd=comfyui_dir())


def _write_marker(path: Path, **content: str) -> None:
    path.write_text(json.dumps(content) + "\n", encoding="ascii")


def remove(component: catalog.Component) -> int:
    """Efface le programme et ses téléchargements interrompus. Renvoie la place libérée, en octets."""
    folders = [*(engine_dir() / name for name in component.folders), downloads_dir(component)]
    freed = sum(folder_size(folder) for folder in folders)
    for folder in folders:
        delete_folder(folder)
    return freed


def folder_size(folder: Path) -> int:
    total = 0
    for root, _, names in os.walk(folder):
        for name in names:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total
