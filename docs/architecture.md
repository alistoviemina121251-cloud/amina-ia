# AMINA IA — Architecture

Statut : proposée en Phase 1, complétée jusqu'à la Phase 8 (studio, modèles, application de bureau, génération, 3D, voix, montage, installateur). Adaptée à la machine de développement (profil STARTER, voir `diagnostic-phase1.md`).

## Vue d'ensemble

```
┌──────────────────────────┐       HTTP (127.0.0.1 uniquement)      ┌───────────────────────────┐
│ frontend/ (Next.js 16)   │ ─────────────────────────────────────▶ │ backend/ (FastAPI)        │
│ Studio                   │ ◀───────────────────────────────────── │ API locale AMINA          │
│ FR / EN                  │        JSON                            │ matériel, modèles, tâches │
└──────────────────────────┘                                         └─────────────┬─────────────┘
          ▲                                                                        │
          │ embarqué dans                                                          │ lance et pilote  
┌─────────┴────────────────┐                                         ┌─────────────▼─────────────┐
│ desktop/ (Tauri + Rust)  │  lance et surveille le backend Python   │ engine/                   │
│ installeur Windows       │                                         │ ComfyUI · Blender · voix  │
└──────────────────────────┘                                         │ modèles (dossier dédié)   │
                                                                     └───────────────────────────┘
```

## Choix techniques et justification

| Couche | Choix | Pourquoi |
|---|---|---|
| Interface | Next.js 16 + React 19 + TypeScript + Tailwind CSS 4 | Demandé. Le même projet produit l'interface de l'application et le site public, deux exports statiques séparés. |
| i18n | Dictionnaires TypeScript typés (`frontend/locales`) | Aucune dépendance. Une clé manquante en anglais casse la compilation, donc rien n'est oublié. |
| Icônes | `lucide-react` | Licence ISC, léger, cohérent. |
| API locale | FastAPI + Pydantic v2 + Uvicorn | Demandé. Les schémas sont typés et la doc OpenAPI est automatique (`/docs`). |
| Détection matériel | `psutil` + `nvidia-smi` + registre Windows | Pas besoin de PyTorch (~3 Go) pour diagnostiquer. Rapide (< 1 s). |
| Génération vidéo | ComfyUI 0.48 piloté par API, processus séparé | Les nouveaux modèles y arrivent vite, et sa mémoire vidéo dynamique fait tenir dans 4 Go un modèle plus gros que la carte. |
| 3D | Blender 5.2 LTS en processus séparé, piloté par des scripts Python | Demandé. Vraies scènes modifiables, rendu EEVEE rapide sur 4 Go de VRAM, encodage MP4 inclus. Version portable : rien dans Windows. |
| Voix | Pocket TTS 4.0.1 (Kyutai), programme Windows autonome | Français et anglais clairs, sur le processeur, sans PyTorch ni carte graphique. MIT, modèles CC BY 4.0. |
| Bruitages | Stable Audio 3 Small SFX, dans ComfyUI | Le moteur est déjà installé, et le modèle tient dans 4 Go de VRAM. Licence avec conditions, affichée avant le téléchargement. |
| Son et montage | PyAV (FFmpeg), avec ComfyUI ou seul | Petit composant de 41 Mo, utilisable sans carte NVIDIA. Recopie les images sans perte quand c'est possible. |
| Aperçu 3D | three.js (MIT), sans React Three Fiber | Une seule dépendance. Affiche les modèles GLB construits par Blender et suit le même plan de caméra. |
| Desktop | Tauri 2, installateur NSIS | Installateur de 18 Mo, par utilisateur, sans droits d'administrateur. |
| Moteur embarqué | Python autonome (python-build-standalone) | Le code Python reste lisible et identique au développement. Pas d'exécutable « gelé », souvent bloqué par les antivirus. |

## Studio et pré-vol (Phase 2)

- `GET /api/studio/options` fournit à l'interface tout ce qu'elle affiche : formats, résolutions possibles par modèle, styles par univers, mouvements de caméra, durées min/max. Le backend reste la seule source de vérité.
- `POST /api/generation/preflight` vérifie une requête avant toute génération. Il contrôle la compatibilité matérielle, l'espace disque, la résolution (multiple et surface maximale du modèle), le nombre d'images (règle `k×n+1`, par exemple 4n+1 pour Wan) et le prompt.
  Il renvoie aussi le **prompt final** : description, puis caméra, puis style, en anglais pour les modèles. Le studio l'appelle 300 ms après chaque modification.
- Le bouton « Générer » reste désactivé tant que `can_generate` est faux : requête valide, moteur installé, modèle pris en charge et téléchargé. Aucune progression ni vidéo n'est simulée.
- Les trois studios partagent le même éditeur (`frontend/features/studio`). Seuls changent l'univers et ses styles.
  Le 3D Animation Studio produit des vidéos « au rendu 3D ». Les vraies scènes modifiables sont dans le Scene Generator (Blender), et l'interface le dit.

## Gestionnaire de modèles (Phase 3)

- **Catalogue des fichiers** (`backend/app/models/catalog.py`). Chaque fichier est décrit par :
  - son dépôt Hugging Face et un **commit épinglé** ;
  - sa taille exacte et son empreinte **SHA-256**, relevées via l'API Hugging Face ;
  - son dossier de destination au format ComfyUI.
  
  Un modèle dont la licence est « à vérifier » (LTX-Video) n'a aucun fichier : rien n'est proposé.
- **Téléchargement** (`services/downloads.py`) :
  - un seul à la fois, dans un fil d'exécution dédié ;
  - écriture dans `fichier.part`, puis renommage seulement si la taille et l'empreinte sont exactes ;
  - reprise par en-tête `Range` après annulation ou coupure, avec relecture de la partie reçue pour l'empreinte ;
  - débit mesuré sur des fenêtres de 0,5 s.
- **Coupures de réseau** : reprise automatique au même octet, après 2 s puis jusqu'à 60 s d'attente. Le téléchargement
  n'échoue qu'après 8 tentatives de suite sans recevoir un seul octet. Les données reçues sont toujours gardées.
- **Sécurité des téléchargements** :
  - HTTPS obligatoire, redirections non chiffrées refusées ;
  - HTTP accepté uniquement vers `127.0.0.1` (tests) ;
  - les tests pointent vers un port fermé et ne contactent jamais Internet.
- **Règles avant téléchargement** (`services/model_manager.py`) :
  - espace libre ≥ octets manquants + 2 Gio de réserve pour Windows ;
  - licence conditionnelle acceptée explicitement (OpenRAIL-M de SD 1.5) ;
  - confirmation explicite pour un modèle incompatible avec la machine.
- **État installé** : un fichier compte comme installé s'il a la taille attendue. Son empreinte a été vérifiée au
  téléchargement. La compatibilité et le pré-vol en tiennent compte : un modèle installé ne demande plus d'espace pour
  ses fichiers, et le studio signale `MODEL_NOT_DOWNLOADED` sinon.
- **Partage de fichiers** : certains fichiers servent à plusieurs modèles (VAE Wan 2.1, encodeur umt5 int8). Une suppression
  garde les fichiers utilisés par un autre modèle installé.

## Génération (Phase 4)

```
studio ──POST /api/generation──▶ GenerationManager ──démarre──▶ ComfyUI (127.0.0.1:8188)
   ▲                                   │  workflow JSON ─────────▶  /prompt
   └─GET /api/generation/current (1 s)─┘  ◀── étapes réelles ─────  /ws
                                       └─ déplace le MP4 dans data/outputs, l'inscrit dans SQLite
```

- **Installation** (`app/components`, voir plus bas) : versions épinglées, environnement Python séparé (`engine/.venv`). Le
  fichier `amina-engine.json` n'est écrit qu'une fois CUDA vérifié. Sans lui, le moteur est considéré comme absent.
- **Processus** (`app/engine/process.py`) : ComfyUI démarre à la première génération. Il s'arrête après 10 minutes
  d'inactivité ou avec AMINA, même si AMINA est tuée (Job Object Windows).
- **Workflows** (`app/engine/workflows.py`) : un par modèle réellement testé. Un modèle du catalogue sans workflow est
  refusé avec `MODEL_NOT_INTEGRATED`.
- **Progression** (`app/engine/client.py`) : elle vient uniquement des événements WebSocket de ComfyUI. Le temps restant
  est calculé sur la durée des étapes déjà faites.
- **Une génération à la fois.** Supprimer un modèle ou changer de dossier est refusé pendant le calcul (`GENERATION_RUNNING`).
- **Reproductibilité** : chaque vidéo garde sa requête, le prompt final et la graine réellement utilisée.
- **Licence** : ComfyUI est sous GPL-3.0. AMINA ne l'importe pas : elle le lance comme programme séparé et lui parle en HTTP.

## Studio 3D (Phase 5)

Fonctionnement, mesures et limites : [studio-3d-phase5.md](studio-3d-phase5.md). Les choix importants :

- **Deux mondes séparés.** `backend/app/three_d/` décide (plan de tournage, vérifications, files d'attente) sans connaître
  Blender. `engine/three_d/` modélise, anime et calcule, sans connaître l'API. Ils s'échangent une tâche JSON, et Blender
  répond par des lignes `AMINA {json}` : c'est la seule source de la progression affichée.
- **Formes calculées par code** plutôt que bibliothèque de modèles 3D : aucune licence à vérifier, aucun téléchargement, et
  chaque option se combine avec les autres.
- **Couleurs sans recalcul** : chaque matière porte le nom du réglage qui la colore (`amina_field`, exporté dans le GLB).
  L'aperçu recolore donc directement le modèle.
- **Un seul calcul lourd** (`app/services/compute.py`) : la génération IA et le rendu 3D se partagent la carte graphique et
  la mémoire. L'un refuse de démarrer pendant l'autre (`GENERATION_RUNNING`, `RENDER_RUNNING`).
- **Blender** tourne sans fenêtre, hors ligne (`--offline-mode`), sans réglages personnels et sans exécuter les scripts
  contenus dans un fichier (`--disable-autoexec`). Il s'arrête avec AMINA, même si elle est tuée (Job Object).
- **Licence** : Blender est sous GPL-3.0 et AMINA le lance comme programme séparé. Les scripts de `engine/three_d/` utilisent
  son API Python : ils sont sous GPL-3.0-or-later.

## Voix et son (Phase 6)

Fonctionnement, mesures et limites : [audio-phase6.md](audio-phase6.md). Les choix importants :

- **`backend/app/audio/` décide, des programmes séparés calculent** : Pocket TTS pour la voix, ComfyUI pour les bruitages,
  `engine/audio/amina_audio.py` pour le traitement du son et l'écriture des vidéos. Le backend ne dépend ni de PyTorch, ni de PyAV.
- **Le texte est préparé par du code** (`audio/text.py`), pas par un modèle : le résultat est prévisible, testé et affiché à l'utilisateur.
- **Une seule file** pour les trois tâches (`AudioManager`), et la même règle que l'IA et la 3D : un seul calcul lourd à la fois.
- **La bibliothèque garde tout ce qui permet de refaire un son** : texte, voix, description, graine. Une vidéo sonorisée garde le
  lien vers l'originale et la liste de ses sons : « Modifier le son » recharge ces réglages.
- **Aucune dépendance ajoutée** au backend ni à l'interface.

## Montage (Phase 7)

Fonctionnement, mesures et limites : [montage-phase7.md](montage-phase7.md). Les choix importants :

- **`backend/app/montage/` décide, `video_editor/amina_montage.py` calcule** avec PyAV (FFmpeg) et NumPy, dans un programme séparé.
- **Le même placement des clips en Python et en TypeScript** : l'aperçu répond sans attendre le moteur, et un test vérifie que les
  deux versions donnent le même résultat.
- **Aperçu sans encodage** : le navigateur lit les vraies vidéos et dessine cadrage, transitions et sous-titres dans un canvas.
- **Tâches communes** (`services/tasks.py`) : le montage et le son partagent la même gestion (une tâche à la fois, annulation,
  attente). La règle « un seul calcul lourd » couvre maintenant les quatre moteurs (`services/compute.py`).
- **Bibliothèque commune** (`services/items.py`) : personnages, scènes et montages sont enregistrés de la même façon.
- **Aucune dépendance ajoutée.**

## Application de bureau (Phase 3)

- `desktop/` contient un projet Tauri 2 (généré par `tauri init` 2.13, puis adapté).
  - **Fenêtre** : charge `http://localhost:3100` en développement et `frontend/out` une fois construite.
  - **Moteur local** : l'application le lance au démarrage et l'arrête à la fermeture. Installée, elle utilise toujours son
    propre moteur, sur le port 8100 ou un autre s'il est pris. En développement, elle utilise aussi celui qui tourne déjà.
- `npm run build:desktop` construit l'interface en export statique (Next.js `output: "export"`, `trailingSlash`).
  - Cache Components et Partial Prefetching sont désactivés dans ce mode, que Next.js ne prend pas en charge.
  - Le script `scripts/export-aliases.mjs` ajoute les fichiers de préchargement sous le nom que demande le
    navigateur. Next 16 les écrit en dossiers imbriqués.
- **Navigation** : la fenêtre est créée en Rust (`create: false` dans la configuration) pour poser deux règles.
  - Elle ne quitte jamais l'interface AMINA.
  - Les liens externes partent dans le navigateur par défaut. Sans cette règle, Tauri ignore les liens `target="_blank"`.
- **CSP** : connexions limitées au moteur local. `style-src` garde `'unsafe-inline'`, nécessaire aux styles en ligne de React.
- **Sortie du moteur** : redirigée vers `moteur.log`, car l'application publiée n'a pas de console.
- **État** : testée sous Windows 11, en développement et installée. Limites dans `desktop/README.md`.

## Programmes et installateur (Phase 8)

Fonctionnement, mesures et limites : [publication-phase8.md](publication-phase8.md). Les choix importants :

- **L'installateur ne contient que ce dont AMINA a toujours besoin** : la fenêtre, l'interface, Python et le moteur local. Les
  gros programmes sont installés à la demande par `backend/app/components/`, depuis leurs sites officiels.
- **Un seul code d'installation** pour l'application et pour les scripts PowerShell : versions et empreintes SHA-256 fixées,
  reprise, vérification du démarrage, puis mise en place en une fois. Un programme à moitié installé n'est jamais utilisé.
- **Programme et données séparés** : une mise à jour remplace `amina-runtime` en entier et ne touche pas à
  `%USERPROFILE%\AMINA IA`. PyTorch reçoit sa propre copie de Python, qui survit donc aux mises à jour.
- **Le site public ne pilote rien** : il présente AMINA, donne l'installateur et le guide. Aucun site distant ne peut commander
  le moteur local.

## Stockage local

SQLite (bibliothèque standard Python) dans `data/amina.db`, avec sept tables :
- `projects` : nom, univers, requête JSON, dates ;
- `settings` : préférences et dossier des modèles, en JSON ;
- `characters`, `scenes` et `montages` : nom, description JSON, vignette, dates ;
- `videos` : une ligne par vidéo produite, par l'IA, par Blender ou par le montage. Le fichier est dans `data/outputs/<id>.mp4` ;
- `audios` : une ligne par voix ou bruitage. Le fichier est dans `data/outputs/audio/<id>.wav`.

Une connexion est ouverte par opération. Le schéma est créé au premier accès. Les tests utilisent une base temporaire (`AMINA_DATA_DIR`).

## Sécurité de l'exécution locale

- Le backend n'écoute que sur `127.0.0.1` (jamais `0.0.0.0`).
- Le CORS est limité aux origines locales du frontend (`AMINA_ALLOWED_ORIGINS`).
- Une page web ouverte dans le navigateur ne peut pas commander AMINA (`app/core/security.py`) : l'en-tête `Host` doit être
  local, et une requête qui modifie quelque chose doit venir de l'interface (`Origin`).
- ComfyUI tourne avec `--offline` et sans nœuds tiers (`--disable-all-custom-nodes`), et n'écoute que sur `127.0.0.1`.
- Toutes les entrées sont validées par Pydantic : longueurs maximales, plages numériques, valeurs autorisées. Les requêtes SQL sont paramétrées.
- La sonde ComfyUI n'interroge que des adresses locales (`127.0.0.1` ou `localhost`).
- Les processus externes (`nvidia-smi`, ComfyUI, Blender, Pocket TTS, traitement du son, montage) sont lancés sans shell, avec une liste d'arguments fixe.
- Les modèles téléchargés sont vérifiés par empreinte SHA-256 avant usage.

## Ajout d'un moteur ou d'un modèle

Le catalogue (`backend/app/models/catalog.py`) décrit chaque modèle : licence, tâches, VRAM/RAM/disque minimum et conseillés, moteur.
Le calcul de compatibilité (`backend/app/services/compatibility.py`) est générique.
Ajouter un modèle demande deux choses : une entrée du catalogue et son workflow dans `backend/app/engine/workflows.py`,
essayé sur une vraie génération. Sans workflow, l'interface indique que le modèle n'est pas encore pris en charge.

## Emplacement des modèles

ComfyUI, PyTorch et l'écriture des MP4 ont été essayés dans un chemin avec des espaces et un accent, sans problème.
En cas de souci avec un autre outil, `AMINA_ENGINE_DIR`, `AMINA_MODELS_DIR` et `AMINA_DATA_DIR` permettent un chemin court,
par exemple `C:\AMINA\` ou un SSD externe. Le dossier des modèles se change aussi dans les Paramètres.

## Ports de développement

| Service | Adresse |
|---|---|
| Frontend | http://localhost:3100 |
| Backend | http://127.0.0.1:8100 (doc : `/docs`) |
| ComfyUI (démarré par AMINA) | http://127.0.0.1:8188 |

Ces ports évitent les conflits avec les autres projets du dossier (3000, 5173, 8000).
