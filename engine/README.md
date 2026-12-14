# engine/ : moteurs de génération, de 3D et de voix

Ce dossier reçoit les programmes installés depuis AMINA (Paramètres → Programmes d'AMINA). Seuls `three_d/` et `audio/` sont
versionnés. Avec l'application installée, les programmes vont dans `%USERPROFILE%\AMINA IA\engine`.

| Élément | Contenu | Licence |
|---|---|---|
| `comfyui/` | ComfyUI 0.48.0, version épinglée | GPL-3.0 (programme séparé, lancé par AMINA) |
| `.venv/` | PyTorch 2.14.1 + CUDA 13.0 et les dépendances de ComfyUI | voir chaque paquet |
| `python/` | Copie du Python embarqué, avec l'application installée seulement | PSF-2.0 |
| `media/` | PyAV et NumPy, quand le moteur vidéo n'est pas installé | BSD-3-Clause, FFmpeg GPL-3.0 |
| `blender/` | Blender 5.2.5 LTS, version portable officielle | GPL-3.0 (programme séparé, lancé par AMINA) |
| `three_d/` | Scripts d'AMINA exécutés dans Blender : personnages, animations, objets, décors, rendu | GPL-3.0-or-later |
| `voice/` | Pocket TTS 4.0.1 (Kyutai), programme Windows autonome | MIT |
| `audio/` | Script d'AMINA qui règle les sons et les ajoute aux vidéos, lancé avec PyAV et NumPy | Apache-2.0, comme AMINA |
| `.venv/amina-engine.json` | Versions installées, écrit seulement quand CUDA est vérifié | |

Pour réinstaller un programme, désinstallez-le dans les paramètres, puis installez-le de nouveau. Les modèles ne sont pas ici
mais dans `data/models/`, ou dans le dossier choisi : ils ne sont pas touchés.

Le code qui pilote ComfyUI est dans `backend/app/engine/`, celui qui pilote Blender dans
`backend/app/three_d/`, et celui qui pilote la voix et le son dans `backend/app/audio/`.
