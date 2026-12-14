"""Rassemble les licences de tout ce que l'installateur contient. Utilisé par build-runtime.py.

Le fichier produit décrit ce qui est réellement embarqué : Python et ses bibliothèques, les bibliothèques Rust de la fenêtre
(d'après `cargo metadata`), les bibliothèques JavaScript et les polices de l'interface.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE_MODULES = ROOT / "frontend" / "node_modules"
# Bibliothèques présentes dans les pages de l'application. Les autres servent seulement à construire celles-ci.
JAVASCRIPT = ("next", "react", "react-dom", "scheduler", "@swc/helpers", "lucide-react", "three")
TEXT_NAMES = ("license", "licence", "copying", "notice", "unlicense", "copyright")

Entry = tuple[str, str, str, list[str]]  # nom et version, licence, adresse, textes


def _texts(folder: Path) -> list[str]:
    files = [path for path in folder.iterdir() if path.is_file() and path.name.lower().startswith(TEXT_NAMES)]
    return [path.read_text(encoding="utf-8", errors="replace").strip() for path in sorted(files)]


def _python(site_packages: Path, packages: list[dict[str, object]]) -> list[Entry]:
    entries = []
    for package in packages:
        info = next(site_packages.glob(f"{str(package['name']).replace('-', '_')}-*.dist-info"))
        texts = _texts(info) + (_texts(info / "licenses") if (info / "licenses").is_dir() else [])
        entries.append((f"{package['name']} {package['version']}", str(package["license"]), f"https://pypi.org/project/{package['name']}/", texts))
    return entries


def _rust() -> list[Entry]:
    output = subprocess.run(
        ["cargo", "metadata", "--locked", "--format-version", "1", "--filter-platform", "x86_64-pc-windows-msvc"],
        cwd=ROOT / "desktop" / "src-tauri", capture_output=True, text=True, encoding="utf-8", check=True,
    ).stdout  # fmt: skip
    return [
        (
            f"{crate['name']} {crate['version']}",
            crate["license"] or "voir le texte",
            crate["repository"] or f"https://crates.io/crates/{crate['name']}",
            _texts(Path(crate["manifest_path"]).parent),
        )
        for crate in json.loads(output)["packages"]
        if crate["source"]  # sans source : AMINA elle-même
    ]


def _javascript() -> list[Entry]:
    entries = []
    for name in JAVASCRIPT:
        folder = NODE_MODULES / name
        package = json.loads((folder / "package.json").read_text(encoding="utf-8"))
        entries.append((f"{name} {package['version']}", package["license"], f"https://www.npmjs.com/package/{name}", _texts(folder)))
    return entries


def write_licenses(target: Path, python_folder: Path, python_version: str, packages: list[dict[str, object]]) -> None:
    target.mkdir(parents=True)
    for source in (ROOT / "LICENSE", ROOT / "NOTICE", ROOT / "licenses" / "GPL-3.0.txt"):
        shutil.copyfile(source, target / (source.name if source.suffix else f"{source.name}.txt"))

    sections: list[tuple[str, list[Entry]]] = [
        (
            "Python (python-build-standalone, includes OpenSSL, SQLite, zlib, bzip2, xz, libffi)",
            [(f"Python {python_version}", "PSF-2.0", "https://github.com/astral-sh/python-build-standalone", [(python_folder / "LICENSE.txt").read_text(encoding="utf-8").strip()])],
        ),
        ("Python packages", _python(python_folder / "Lib" / "site-packages", packages)),
        ("Interface (JavaScript)", _javascript()),
        (
            "Fonts",
            [("Geist, Geist Mono", "OFL-1.1", "https://github.com/vercel/geist-font", ["Copyright 2024 The Geist Project Authors (https://github.com/vercel/geist-font.git)\n\n" + (ROOT / "licenses" / "OFL-1.1.txt").read_text(encoding="utf-8").strip()])],
        ),
        ("Desktop window (Rust crates)", _rust()),
    ]  # fmt: skip

    # Un même texte sert souvent à des dizaines de bibliothèques : il est écrit une seule fois, avec leurs noms.
    users: dict[str, list[str]] = defaultdict(list)
    lines = ["THIRD-PARTY SOFTWARE INCLUDED IN AMINA IA FOR WINDOWS", ""]
    for title, entries in sections:
        lines += [title, "-" * len(title)]
        for name, license_name, address, texts in entries:
            lines.append(f"{name}  |  {license_name}  |  {address}")
            for text in texts:
                users[text].append(name)
        lines.append("")
    lines.append("The source code of the MPL-2.0 crates listed above is available, unmodified, at https://crates.io.")
    for text, names in users.items():
        lines += ["", "=" * 100, "Applies to: " + ", ".join(dict.fromkeys(names)), "=" * 100, "", text]
    (target / "THIRD-PARTY-LICENSES.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\r\n")

    without_text = [name for _, entries in sections for name, _, _, texts in entries if not texts]
    print(f"Licences : {sum(len(entries) for _, entries in sections)} éléments. Sans texte fourni par leur auteur : {', '.join(without_text) or 'aucun'}.")
