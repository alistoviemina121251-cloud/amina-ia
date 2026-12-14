# AMINA IA

**Imagine. Create. Animate.**

Plateforme gratuite et open source de création vidéo par intelligence artificielle, exécutée localement sur l'ordinateur de l'utilisateur.

*Free and open-source AI video studio that runs locally on your Windows computer: text to video, editable 3D scenes, voices,
sound effects and editing. No account, no credits, no paid API. The app and its guide are in English and French; the technical
documentation is in French.*

> **État : version 0.8, première version publique (bêta) pour Windows.** Réel et testé :
> - la **vidéo à partir d'un texte** avec Wan 2.1 1.3B, calculée par la carte NVIDIA via ComfyUI ([mesures](docs/generation-phase4.md)) ;
> - le **studio 3D** : personnages animés, décors, objets, lumières et caméra modifiables, vidéo calculée par Blender, exports
>   `.blend` et `.glb` ([détails](docs/studio-3d-phase5.md)) ;
> - le **Voice Studio** : voix en français et en anglais, bruitages, son ajouté aux vidéos ([détails](docs/audio-phase6.md)) ;
> - le **Video Editor** : assemblage, transitions, sons, sous-titres, export MP4 ([détails](docs/montage-phase7.md)) ;
> - le diagnostic du matériel, les projets locaux, le gestionnaire de modèles, l'interface en français et en anglais ;
> - l'**application Windows installable**, avec son propre moteur ([détails](docs/publication-phase8.md)).
>
> **Pas encore disponible** : image→vidéo, installateur signé, mise à jour automatique, macOS et Linux.
> **Pas encore essayé** : Windows 10, et un autre ordinateur que celui du développement (Windows 11, RTX 2050 4 Go, 12 Go de RAM).

## Utiliser AMINA IA

1. Téléchargez l'installateur (18 Mo) sur le [site d'AMINA IA](https://alistoviemina121251-cloud.github.io/amina-ia/download/), puis
   lancez-le. Il n'est pas signé : Windows affiche un avertissement.
2. Dans l'application, ouvrez **Paramètres → Programmes d'AMINA** et installez ce dont vous avez besoin.
3. Suivez la page **Guide**.

Un essai réussi ou un problème ? Dites-le dans les [Issues](https://github.com/alistoviemina121251-cloud/amina-ia/issues/new/choose).

La suite de ce document s'adresse aux personnes qui veulent modifier ou construire AMINA IA.

## Pages

| Page | Route | État |
|---|---|---|
| Accueil | `/` | Fonctionnelle |
| Tableau de bord | `/dashboard` | Fonctionnel : diagnostic réel, compatibilité des modèles |
| Realistic Studio | `/studio/realistic` | Fonctionnel : préparation, vérification, génération, lecture |
| 3D Animation Studio | `/studio/animation-3d` | Idem, avec des styles d'animation 3D (vidéo inventée par l'IA, non modifiable) |
| Text to Video | `/studio/text-to-video` | Idem, avec tous les styles |
| Character Studio | `/characters` | Fonctionnel : personnages 3D, animations, exports |
| Scene Generator | `/scenes` | Fonctionnel : scènes 3D, caméra, vidéo calculée par Blender, exports |
| Voice Studio | `/voice` | Fonctionnel : voix, bruitages, sonorisation d'une vidéo |
| Video Editor | `/editor` | Fonctionnel : clips, transitions, sons, sous-titres, aperçu en direct, export MP4 |
| Mes projets | `/projects` | Fonctionnel : ouvrir, dupliquer, supprimer ; vidéos générées |
| Modèles IA | `/models` | Fonctionnel : état des fichiers, téléchargement vérifié, reprise, annulation, suppression |
| Paramètres | `/settings` | Fonctionnel : langue, programmes à installer, valeurs par défaut, dossier des modèles |
| Guide | `/guide` | Guide d'utilisation, le même que sur le site public |
| À propos | `/about` | Fonctionnel |
| Image to Video | `/studio/image-to-video` | « En développement » : fonctionnalités prévues, état réel de la machine |

## Structure

```
AMINA-IA/
├── frontend/        Next.js 16 + React 19 + TypeScript + Tailwind 4 : l'interface et le site public, FR/EN
├── backend/         FastAPI : API locale (matériel, modèles et téléchargements, studio, projets)
├── engine/          three_d/ et audio/ : scripts d'AMINA. Les programmes installés vont ici (non versionnés)
├── desktop/         Application de bureau Tauri 2 (voir desktop/README.md)
├── video_editor/    Programme de montage (FFmpeg) : assemblage, transitions, sous-titres, export
├── scripts/         installation, lancement, construction de l'installateur et du site
└── docs/            diagnostic, architecture, choix techniques
```

## Développement

Testé avec Python 3.12.10, Node.js 24.11 et npm, sous Windows 11.

```powershell
cd AMINA-IA
.\scripts\setup.ps1
```

Le script crée `backend\.venv`, puis installe les dépendances Python et npm. Les gros programmes s'installent depuis
l'interface (Paramètres → Programmes d'AMINA), ou avec ces raccourcis, qui utilisent le même code :

| Commande | Installe | Téléchargement |
|---|---|---|
| `.\scripts\setup-media.ps1` | PyAV (FFmpeg) : montage et son | 41 Mo |
| `.\scripts\setup-voice.ps1` | Pocket TTS : voix | 8 Mo |
| `.\scripts\setup-blender.ps1` | Blender : studio 3D | 390 Mo |
| `.\scripts\setup-engine.ps1` | PyTorch et ComfyUI : vidéo et bruitages par IA, carte NVIDIA nécessaire | 2,1 Go |

Les versions et les empreintes SHA-256 sont fixées dans `backend/app/components/`. Tout va dans `engine\`, rien dans Windows.

## Lancement

```powershell
.\scripts\dev.ps1
```

Le script ouvre deux fenêtres PowerShell :

| Service | Adresse |
|---|---|
| Interface | http://localhost:3100 |
| API locale | http://127.0.0.1:8100 (documentation interactive : http://127.0.0.1:8100/docs) |

Lancement manuel, dans deux terminaux :

```powershell
cd AMINA-IA\backend; .\.venv\Scripts\python.exe -m app
```

```powershell
cd AMINA-IA\frontend; npm run dev
```

## Tests

```powershell
cd AMINA-IA\backend; .\.venv\Scripts\python.exe -m pytest
```

Avec le vrai Blender en plus (environ 1 min 30) :

```powershell
cd AMINA-IA\backend; $env:AMINA_TEST_BLENDER = "1"; .\.venv\Scripts\python.exe -m pytest; $env:AMINA_TEST_BLENDER = $null
```

Avec le vrai Pocket TTS et les voix téléchargées (environ une minute) :

```powershell
cd AMINA-IA\backend; $env:AMINA_TEST_AUDIO = "1"; .\.venv\Scripts\python.exe -m pytest; $env:AMINA_TEST_AUDIO = $null
```

Avec de vrais exports du Video Editor (environ une minute) :

```powershell
cd AMINA-IA\backend; $env:AMINA_TEST_MONTAGE = "1"; .\.venv\Scripts\python.exe -m pytest; $env:AMINA_TEST_MONTAGE = $null
```

```powershell
cd AMINA-IA\frontend; npm run typecheck; npm run lint; npm run build
```

## Construire l'installateur et le site public

Prérequis : Rust et Visual Studio Build Tools 2022 (voir [desktop/README.md](desktop/README.md)).

```powershell
cd AMINA-IA; .\backend\.venv\Scripts\python.exe scripts\build-release.py
```

Le dossier `release\` contient ensuite l'installateur, son empreinte et le site prêt à mettre en ligne. Rien n'est envoyé
sur Internet. Détails dans [docs/publication-phase8.md](docs/publication-phase8.md).

## API locale (v1)

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/health` | Le moteur local répond-il ? |
| GET | `/api/hardware?refresh=true` | Diagnostic : OS, CPU, RAM, GPU/VRAM, CUDA, disque, profil, avertissements |
| GET | `/api/models` | Catalogue des modèles vidéo (licences, exigences) |
| GET | `/api/models/compatibility` | Compatibilité de chaque modèle avec cette machine, et modèle recommandé |
| GET | `/api/studio/options` | Formats, résolutions, styles, mouvements de caméra, limites de chaque modèle |
| POST | `/api/generation/preflight` | Vérifie une requête (modèle, matériel, résolution, durée, prompt) et compose le prompt final. Ne génère rien |
| GET | `/api/engine` | Moteur de génération : installé, en marche, versions, modèles pris en charge |
| POST | `/api/generation` | Lance une génération (`request`, `project_id`). Refus si le pré-vol échoue ou si une autre tourne |
| GET | `/api/generation/current` | Progression réelle : étape, temps restant mesuré, erreur, vidéo produite |
| POST | `/api/generation/cancel` | Annule la génération en cours |
| GET | `/api/videos?project_id=` | Vidéos produites, avec leurs réglages exacts (graine comprise) |
| GET, DELETE | `/api/videos/{id}/file`, `/api/videos/{id}` | Lecture du MP4, suppression |
| POST | `/api/videos/{id}/reveal` | Affiche le fichier dans l'Explorateur |
| GET | `/api/3d/options` | État de Blender, choix proposés par les studios 3D, personnages de départ |
| POST, GET | `/api/3d/assets`, `/api/3d/assets/{id}` | Construit un personnage, un objet ou un décor, puis sert son fichier GLB |
| GET, POST, PUT, DELETE | `/api/3d/characters`, `/api/3d/characters/{id}` | Personnages. Suppression refusée s'ils jouent dans une scène |
| GET, POST, PUT, DELETE | `/api/3d/scenes`, `/api/3d/scenes/{id}` | Scènes |
| POST | `/api/3d/scenes/plan` | Plan de tournage : caméra, déplacements, lumières, vérifications, durée estimée |
| POST | `/api/3d/scenes/{id}/render` | Calcule la vidéo avec Blender |
| GET, POST | `/api/3d/render/current`, `/api/3d/render/cancel` | Progression réelle, annulation |
| POST | `/api/3d/scenes/{id}/export`, `/api/3d/characters/{id}/export` | Crée un `.blend` ou un `.glb`, et l'ouvre dans Blender sur demande |
| POST | `/api/3d/exports/{fichier}/reveal` | Affiche l'export dans l'Explorateur |
| GET | `/api/audio/options` | Voix, langues, idées de bruitages, limites, et ce qui est installé |
| POST | `/api/audio/voice/text` | Texte exact envoyé à la voix (nombres en toutes lettres) |
| POST | `/api/audio/voice`, `/api/audio/sound`, `/api/audio/mix` | Crée une voix, un bruitage, ou une vidéo avec du son |
| GET, POST | `/api/audio/job`, `/api/audio/job/cancel` | Progression réelle, annulation |
| GET, DELETE | `/api/audio/clips`, `/api/audio/clips/{id}`, `/api/audio/clips/{id}/file` | Sons créés : liste, écoute, suppression |
| POST | `/api/audio/clips/{id}/reveal` | Affiche le son dans l'Explorateur |
| GET | `/api/montage/options` | Formats, tailles, limites, et présence de FFmpeg |
| POST | `/api/montage/plan` | Durée, place des clips et vérifications d'un montage. N'écrit rien |
| POST | `/api/montage/subtitles` | Propose des sous-titres à partir des voix du montage |
| GET, POST, PUT, DELETE | `/api/montage/montages`, `/api/montage/montages/{id}` | Montages enregistrés |
| POST | `/api/montage/montages/{id}/export` | Écrit la vidéo finale |
| POST | `/api/montage/montages/{id}/srt` | Crée un fichier `.srt` et l'affiche dans l'Explorateur |
| GET, POST | `/api/montage/job`, `/api/montage/job/cancel` | Progression réelle, annulation |
| GET, POST | `/api/projects` | Liste et création des projets |
| GET, PUT, DELETE | `/api/projects/{id}` | Lecture, modification, suppression d'un projet |
| GET, PUT | `/api/settings` | Préférences (valeurs par défaut du studio) |
| GET | `/api/system` | Versions, chemins locaux, présence de PyTorch, ComfyUI, FFmpeg, Blender et Pocket TTS |
| GET | `/api/components` | Programmes d'AMINA : état, tailles, licence, raison d'un refus |
| POST, DELETE | `/api/components/{id}/install`, `/api/components/{id}` | Installe ou désinstalle un programme (`media`, `voice`, `blender`, `engine`) |
| GET, POST | `/api/components/job`, `/api/components/cancel` | Progression réelle, annulation |
| GET | `/api/models/manager` | Dossier des modèles, espace libre, état de chaque fichier, téléchargement en cours |
| POST | `/api/models/{id}/download` | Démarre le téléchargement des fichiers manquants (`accept_license`, `accept_incompatible`) |
| DELETE | `/api/models/{id}/files` | Supprime les fichiers du modèle (garde ceux partagés avec un autre modèle installé) |
| GET | `/api/downloads/current` | Progression réelle (octets, débit, temps restant, état de chaque fichier) |
| POST | `/api/downloads/cancel` | Annule ; les octets reçus sont gardés pour reprendre |
| GET, PUT | `/api/storage` | Dossier des modèles (`null` = dossier par défaut) |

Les erreurs du gestionnaire et de la génération suivent le format `{"detail": {"code": "...", "params": {...}}}`, traduit par l'interface.

Les données locales (base `amina.db`) sont dans `AMINA-IA\data\`, ou dans `AMINA_DATA_DIR` si cette variable est définie. Avec
l'application installée, elles sont dans `%USERPROFILE%\AMINA IA\data\` (`AMINA_HOME` change ce dossier).
Les modèles vont par défaut dans `AMINA-IA\data\models\`, rangés comme ComfyUI (`diffusion_models`, `text_encoders`, `vae`,
`checkpoints`, `animatediff_models`), avec les voix dans `voices`. On peut choisir un autre dossier dans les Paramètres, ou l'imposer avec `AMINA_MODELS_DIR`.
Les vidéos sont dans `AMINA-IA\data\outputs\`, les sons dans `AMINA-IA\data\outputs\audio\`, les exports 3D dans `AMINA-IA\data\exports-3d\`
et les fichiers de sous-titres dans `AMINA-IA\data\exports-montage\`.
Les journaux de ComfyUI, de Blender, de la voix et du montage sont dans `AMINA-IA\data\logs\`.
`AMINA_ENGINE_DIR` permet d'utiliser un moteur installé ailleurs.
Ces dossiers ne sont jamais versionnés.

## Documentation

- [Diagnostic Phase 1 et choix des modèles](docs/diagnostic-phase1.md)
- [Architecture](docs/architecture.md)
- [Génération : fonctionnement et mesures (Phase 4)](docs/generation-phase4.md)
- [Studio 3D : fonctionnement, mesures et limites (Phase 5)](docs/studio-3d-phase5.md)
- [Voice Studio : fonctionnement, mesures et limites (Phase 6)](docs/audio-phase6.md)
- [Video Editor : fonctionnement, mesures et limites (Phase 7)](docs/montage-phase7.md)
- [Installateur, site public et première version (Phase 8)](docs/publication-phase8.md)
- [Fiche d'essai sur un autre ordinateur](docs/fiche-essai.md)

## Licence

Code d'AMINA IA : [Apache-2.0](LICENSE), sauf `engine/three_d/` : [GPL-3.0-or-later](licenses/GPL-3.0.txt). Ces scripts
s'exécutent à l'intérieur de Blender, lui-même sous GPL-3.0. Voir [NOTICE](NOTICE).
Les programmes et les modèles téléchargés gardent leur propre licence, affichée dans l'application avant le téléchargement.
