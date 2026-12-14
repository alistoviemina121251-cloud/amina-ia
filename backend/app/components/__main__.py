"""Installation en ligne de commande, pour le développement : `python -m app.components engine` (depuis `backend/`).

Même code que le bouton « Installer » de l'application : mêmes versions, mêmes vérifications, même dossier `engine/`.
"""

from __future__ import annotations

import sys
import time

from app.components.catalog import catalog, get_component
from app.components.manager import ComponentManager
from app.engine.errors import EngineError
from app.services.hardware_service import get_hardware_report

STATES = {
    "downloading": "Téléchargement",
    "extracting": "Extraction",
    "installing": "Installation (plusieurs minutes)",
    "verifying": "Vérification du démarrage",
}


def main(arguments: list[str]) -> int:
    component = get_component(arguments[0]) if len(arguments) == 1 else None
    if component is None:
        print("Usage : python -m app.components", "|".join(item.id for item in catalog()))
        return 2
    manager = ComponentManager()
    try:
        manager.start(component, get_hardware_report())
    except EngineError as error:
        if error.code == "COMPONENT_ALREADY_INSTALLED":
            print(f"{component.name} {component.version} est déjà installé.")
            return 0
        print(f"Installation impossible : {error.code} {error.params}")
        return 1
    print(f"{component.name} {component.version} : {component.download_bytes / 1e6:,.0f} Mo à télécharger".replace(",", " "))
    shown = ""
    try:
        while manager.is_busy():
            job = manager.job
            assert job is not None
            percent = f" {100 * job.step // job.total_steps} %" if job.total_steps else ""
            line = f"{STATES.get(job.state, job.state)}{percent}"
            if line != shown:
                print(f"\r{line:<60}", end="", flush=True)
                shown = line
            time.sleep(0.5)
    except KeyboardInterrupt:
        manager.cancel()
        manager.wait()
    print()
    job = manager.job
    assert job is not None
    if job.state == "completed":
        print(f"{component.name} est installé et vérifié.")
        return 0
    if job.state == "cancelled":
        print("Installation annulée. Relancez la même commande pour reprendre.")
    elif job.error is not None:
        print(f"Échec : {job.error.code} {job.error.params}")
    return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.exit(main(sys.argv[1:]))
