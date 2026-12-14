"""Fichiers remis à l'utilisateur : noms lisibles et affichage dans l'explorateur de l'ordinateur."""

from __future__ import annotations

import platform
import re
import subprocess
from datetime import datetime
from pathlib import Path


def reveal(path: Path) -> None:
    """Ouvre l'explorateur avec le fichier sélectionné. `path` doit venir d'AMINA, jamais d'une saisie directe."""
    system = platform.system()
    if system == "Windows":
        # Chaîne et non liste : l'Explorateur n'accepte les guillemets qu'autour du chemin.
        subprocess.Popen(f'explorer /select,"{path}"')  # noqa: S603
    else:
        subprocess.Popen(["open", "-R", path] if system == "Darwin" else ["xdg-open", path.parent])  # noqa: S603


def export_path(folder: Path, name: str, extension: str) -> Path:
    """Nom lisible et toujours nouveau : un fichier déjà exporté, peut-être retouché ailleurs, n'est jamais écrasé."""
    clean = re.sub(r"[^\w\- ]+", "", name).strip()[:60].strip() or "AMINA"
    stem = f"{clean} {datetime.now():%Y-%m-%d %Hh%M}"
    candidate, number = folder / f"{stem}.{extension}", 2
    while candidate.exists():
        candidate, number = folder / f"{stem} ({number}).{extension}", number + 1
    return candidate
