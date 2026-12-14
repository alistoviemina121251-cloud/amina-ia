"""Prépare `release/` : l'installateur Windows, son empreinte et le site public prêt à mettre en ligne.

    python scripts/build-release.py                         tout construire
    python scripts/build-release.py --keep-installer        garder l'installateur déjà construit, refaire le site

    release/AMINA-IA_<version>_x64-setup.exe
    release/SHA256SUMS.txt
    release/site/                                           site statique, installateur compris (dossier files/)

    python scripts/build-release.py --keep-installer --github compte/amina-ia

--github prépare le site pour https://compte.github.io/amina-ia/ et le range dans la branche locale `gh-pages`, que
GitHub Pages publie. Pour un autre hébergeur : --base-path dossier et --source-url https://….
Rien n'est envoyé sur Internet : l'envoi se fait ensuite avec `git push`.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "release"
BUNDLE = ROOT / "desktop" / "src-tauri" / "target" / "release" / "bundle" / "nsis"
# Le numéro de version est écrit à plusieurs endroits : ils doivent tous dire la même chose.
VERSIONS = {
    "desktop/src-tauri/tauri.conf.json": r'"version": "([^"]+)"',
    "desktop/src-tauri/Cargo.toml": r'^version = "([^"]+)"',
    "desktop/package.json": r'"version": "([^"]+)"',
    "frontend/package.json": r'"version": "([^"]+)"',
    "frontend/features/about/AboutView.tsx": r'INTERFACE_VERSION = "([^"]+)"',
    "backend/app/core/config.py": r'APP_VERSION = "([^"]+)"',
}


def read_version() -> str:
    found = {}
    for name, pattern in VERSIONS.items():
        match = re.search(pattern, (ROOT / name).read_text(encoding="utf-8"), re.MULTILINE)
        found[name] = match.group(1) if match else "?"
    if len(set(found.values())) != 1:
        raise SystemExit("Les numéros de version sont différents :\n" + "\n".join(f"  {value}  {name}" for name, value in found.items()))
    return next(iter(found.values()))


def npm(script: str, folder: str, env: dict[str, str] | None = None) -> None:
    subprocess.run([shutil.which("npm") or "npm", "run", script], cwd=ROOT / folder, env={**os.environ, **(env or {})}, check=True)


def check_private(folder: Path) -> None:
    """Le site ne doit rien dire de l'ordinateur qui l'a construit."""
    secrets = {str(Path.home()), str(Path.home()).replace("\\", "/"), str(Path.home()).replace("\\", "\\\\")}
    for path in folder.rglob("*"):
        if path.is_file() and path.suffix != ".exe":
            data = path.read_bytes()
            if any(secret.encode() in data for secret in secrets):
                raise SystemExit(f"Chemin personnel trouvé dans {path} : le site n'est pas prêt à être publié.")


def save_branch(site: Path, message: str) -> None:
    """Range le site dans `gh-pages`, en un seul commit remplacé à chaque version : l'installateur ne s'y accumule pas."""
    with tempfile.TemporaryDirectory() as folder:
        # Un index à part : les fichiers du projet et leur état dans Git ne changent pas.
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(folder) / "index")}
        command = ["git", "-c", "core.autocrlf=false", f"--git-dir={ROOT / '.git'}", f"--work-tree={site}"]

        def git(*arguments: str) -> str:
            return subprocess.run([*command, *arguments], cwd=site, env=env, check=True, capture_output=True, text=True).stdout.strip()

        git("add", "--all", "--force", ".")
        commit = git("commit-tree", git("write-tree"), "-m", message)
        git("update-ref", "refs/heads/gh-pages", commit)


def main() -> None:
    parser = argparse.ArgumentParser(description="Prépare l'installateur et le site public dans release/.")
    parser.add_argument("--keep-installer", action="store_true")
    parser.add_argument("--base-path", default="")
    parser.add_argument("--source-url", default="")
    parser.add_argument("--github", metavar="COMPTE/DEPOT", default="")
    options = parser.parse_args()
    if options.github:
        if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+", options.github):
            parser.error("--github attend « compte/depot »")
        options.base_path = options.github.split("/")[1]
        options.source_url = f"https://github.com/{options.github}"

    version = read_version()
    built = BUNDLE / f"AMINA IA_{version}_x64-setup.exe"
    if not options.keep_installer:
        npm("build", "desktop")
    if not built.is_file():
        raise SystemExit(f"Installateur introuvable : {built}")

    shutil.rmtree(RELEASE, ignore_errors=True)
    RELEASE.mkdir()
    installer = RELEASE / f"AMINA-IA_{version}_x64-setup.exe"
    shutil.copyfile(built, installer)
    sha256 = hashlib.sha256(installer.read_bytes()).hexdigest()
    (RELEASE / "SHA256SUMS.txt").write_text(f"{sha256}  {installer.name}\n", encoding="ascii", newline="\n")

    release = {
        "version": version,
        "file": installer.name,
        "size_bytes": installer.stat().st_size,
        "sha256": sha256,
        "date": datetime.date.today().isoformat(),
    }
    npm(
        "build:site",
        "frontend",
        {
            "NEXT_PUBLIC_AMINA_RELEASE": json.dumps(release),
            "NEXT_PUBLIC_AMINA_BASE_PATH": f"/{folder}" if (folder := options.base_path.strip("/")) else "",
            "NEXT_PUBLIC_AMINA_SOURCE_URL": options.source_url,
        },
    )
    site = RELEASE / "site"
    shutil.copytree(ROOT / "frontend" / "out-site", site)
    (site / "files").mkdir()
    shutil.copyfile(installer, site / "files" / installer.name)
    (site / ".nojekyll").touch()  # sans ce fichier, GitHub Pages ignore le dossier _next
    check_private(site)
    if options.github:
        save_branch(site, f"Site public, version {version}")

    print(f"\n{installer} : {release['size_bytes'] / 1e6:.0f} Mo\nSHA-256 : {sha256}\nSite : {site}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
