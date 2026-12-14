"""Fige les versions testées : écrit l'adresse, la taille et l'empreinte SHA-256 publiées de chaque paquet Python.

    python scripts/update-locks.py            (avec backend/.venv et engine/.venv installés)

- `backend/app/components/engine-lock.json` : ce que contient `engine/.venv` (PyTorch, ComfyUI, PyAV). L'application installe
  exactement ces fichiers.
- `scripts/runtime-lock.json` : Python et les bibliothèques du backend, embarqués dans l'installateur Windows.

Ne lit que des métadonnées (pypi.org et download.pytorch.org) : aucun paquet n'est téléchargé.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE_LOCK = ROOT / "backend" / "app" / "components" / "engine-lock.json"
RUNTIME_LOCK = ROOT / "scripts" / "runtime-lock.json"

# Python autonome et déplaçable (licence PSF), compilé par Astral : le seul qui fonctionne sans installation dans Windows.
PYTHON_BUILD = {
    "version": "3.12.16",
    "url": "https://github.com/astral-sh/python-build-standalone/releases/download/20261211/"
    "cpython-3.12.16%2B20261211-x86_64-pc-windows-msvc-install_only_stripped.tar.gz",
    "sha256": "7e10570ab4d0c7b21560f86ddf8b2214f4192a9ec4428c57b8250adab68755cd",
}
# Bibliothèques C++ de Microsoft demandées par PyTorch, absentes d'un Windows neuf.
MSVC_RUNTIME = ("msvc-runtime", "14.51.36231")
TORCH_INDEX = "https://download.pytorch.org/whl/cu130"
WHEEL_TAGS = ("cp312-cp312-win_amd64", "abi3-win_amd64", "none-win_amd64", "none-any")

# Lancé dans chaque environnement : nom, version, licence et dépendances des paquets installés.
INVENTORY = """
import json, re
from importlib.metadata import distributions
def licence(m):
    found = m.get("License-Expression") or ", ".join(c.split(" :: ")[-1] for c in m.get_all("Classifier") or [] if c.startswith("License ::"))
    return found or (m.get("License") or "").strip().splitlines()[:1] or ""
out = {}
for d in distributions():
    needs = [re.match(r"[\\w.-]+", r).group(0) for r in d.requires or [] if "extra ==" not in r]
    text = licence(d.metadata)
    out[re.sub(r"[-_.]+", "-", d.metadata["Name"]).lower()] = dict(version=d.version, license=text if isinstance(text, str) else text[0], needs=needs)
print(json.dumps(out))
"""


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def fetch(url: str, method: str = "GET"):
    return urllib.request.urlopen(urllib.request.Request(url, method=method, headers={"User-Agent": "update-locks"}), timeout=60)  # noqa: S310


def inventory(venv: Path) -> dict[str, dict]:
    result = subprocess.run([venv / "Scripts" / "python.exe", "-c", INVENTORY], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def locked(name: str, version: str, license_: str) -> dict[str, object]:
    if "+cu" in version:
        with fetch(f"{TORCH_INDEX}/{name}/") as page:
            links = re.findall(r'href="([^"]+)"', page.read().decode())
        wanted = version.replace("+", "%2B")
        link = next(item for item in links if f"-{wanted}-" in item and "cp312-cp312-win_amd64" in item)
        url, digest = (link if link.startswith("http") else f"https://download.pytorch.org{link}").split("#sha256=")
        with fetch(url, "HEAD") as head:
            size = int(head.headers["Content-Length"])
    else:
        with fetch(f"https://pypi.org/pypi/{name}/{version}/json") as page:
            files = [item for item in json.load(page)["urls"] if item["packagetype"] == "bdist_wheel"]
        wheel = next(item for tag in WHEEL_TAGS for item in files if item["filename"].endswith(f"{tag}.whl"))
        url, digest, size = wheel["url"], wheel["digests"]["sha256"], wheel["size"]
    return {"name": name, "version": version, "license": license_, "size_bytes": size, "sha256": digest, "url": url}


def write(path: Path, data: dict[str, object]) -> None:
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"{path.relative_to(ROOT)} : {len(data['packages'])} paquets")


def main() -> None:
    engine = inventory(ROOT / "engine" / ".venv")
    engine.pop("pip", None)
    write(ENGINE_LOCK, {
        "packages": [locked(name, item["version"], item["license"]) for name, item in sorted(engine.items())],
        "msvc_runtime": locked(*MSVC_RUNTIME, "Microsoft Visual C++ Redistributable"),
    })  # fmt: skip

    backend = inventory(ROOT / "backend" / ".venv")
    requirements = (ROOT / "backend" / "requirements.txt").read_text(encoding="utf-8")
    todo = [normalize(name) for name in re.findall(r"^([\w.-]+)>=", requirements, re.MULTILINE)]
    kept: set[str] = set()
    while todo:
        name = todo.pop()
        # Une dépendance absente de l'environnement testé ne concerne pas Windows (marqueurs de plateforme).
        if name in kept or name not in backend:
            continue
        kept.add(name)
        todo += [normalize(need) for need in backend[name]["needs"]]
    write(RUNTIME_LOCK, {
        "python": PYTHON_BUILD,
        "packages": [locked(name, backend[name]["version"], backend[name]["license"]) for name in sorted(kept)],
    })  # fmt: skip


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
