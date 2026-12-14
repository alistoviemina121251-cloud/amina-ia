# Studio 3D (Phase 5)

Moteur : Blender 5.2.5 LTS (GPL-3.0), version portable officielle. Aperçu dans l'interface : three.js 0.187 (MIT).

## Deux choses différentes

| | 3D Animation Studio | Character Studio et Scene Generator |
|---|---|---|
| Qui crée l'image | Une IA (Wan 2.1), à partir d'un texte | Blender, à partir d'objets 3D |
| Résultat | Une vidéo qui a l'apparence de la 3D | Une vraie scène : personnages, objets, lumières et caméra |
| Modifiable ensuite | Non, il faut régénérer | Oui : dans AMINA, ou dans Blender (`.blend`) et d'autres logiciels (`.glb`) |
| Même personnage dans plusieurs vidéos | Non garanti | Oui, toujours identique |

Les personnages et décors sont modélisés par les scripts d'AMINA (`engine/three_d/`). Aucun modèle 3D n'est téléchargé, et
**aucune IA n'intervient dans ces deux pages** : on ne décrit pas la scène avec un texte, on la compose.

## Installation (une seule fois)

Dans l'application : **Paramètres → Programmes d'AMINA → Studio 3D** (ou `.\scripts\setup-blender.ps1`).

AMINA télécharge 387 Mo depuis `download.blender.org`, vérifie l'empreinte SHA-256, puis installe Blender dans
`engine\blender\` (916 Mo). Rien n'est ajouté à Windows : supprimer ce dossier désinstalle tout.

## Ce qu'on peut créer

| Élément | Choix |
|---|---|
| Personnages | Humain, robot ou créature ; 4 silhouettes, taille, tête ; coiffures, tenues, accessoires, oreilles ; couleurs ; 6 modèles de départ |
| Animations | Au repos, marcher, courir, saluer, sauter, danser. La marche et la course peuvent avancer dans le décor |
| Décors | Forêt, ville, désert, montagne enneigée, autre planète, studio photo ; jour, coucher de soleil, nuit ; densité et disposition |
| Objets | 14 : arbre, sapin, palmier, cactus, rocher, cristal, champignon, lampadaire, banc, maison, voiture, feu de camp, bonhomme de neige, caisse |
| Caméra | Fixe, zoom avant et arrière, travelling, panoramiques, rotation, gros plan, plan large, vue aérienne ; distance, hauteur, angle, flou d'arrière-plan |
| Vidéo | 1 à 20 s, 24 images/s ; 480p, 720p ou 1080p ; 16:9, 9:16 ou 1:1 ; 3 qualités |

Une scène accepte 6 personnages et 40 objets au maximum.

## Fonctionnement

```
Scene Generator ──POST /api/3d/scenes/plan──▶ plan de tournage (positions, caméra, lumières, vérifications)
      │                                              │ le même plan sert à l'aperçu et au rendu
      ├── /api/3d/assets ──▶ Blender gardé ouvert ──▶ modèles GLB ──▶ aperçu three.js
      └── /scenes/{id}/render ──▶ Blender (processus séparé) ──▶ images calculées une à une ──▶ MP4 dans data/outputs
```

- **Un seul plan** (`backend/app/three_d/planning.py`). L'aperçu et Blender lisent les mêmes positions de caméra et de
  personnages : le cadrage affiché est celui de la vidéo. Les ombres, reflets, halos et flous sont meilleurs dans la vidéo.
- **Modèles en cache** (`data/three_d/assets/`, 300 Mo au plus). Une forme n'est construite qu'une fois. Un changement de
  couleur ou de position ne demande aucun calcul.
- **Blender gardé ouvert** pour l'aperçu (environ 250 Mo de mémoire). Il se ferme après 3 minutes sans demande, avant tout
  calcul lourd et avec AMINA.
- **Progression réelle** : Blender annonce chaque image terminée. Le temps restant est calculé sur ces images. La durée
  affichée avant un rendu vient de vos rendus précédents de même taille et même qualité ; sans mesure, AMINA le dit.
- **Un seul calcul lourd à la fois**, IA ou 3D. ComfyUI est fermé avant un rendu 3D pour libérer la mémoire. Pendant une
  génération IA, les modèles déjà construits restent affichables.
- **Exports** dans `data/exports-3d/`, sans jamais écraser un fichier. Le `.blend` s'ouvre sur la vue de la caméra, avec des
  collections rangées : décor, objets, personnages, caméra et lumières.

## Mesures sur la machine de développement

RTX 2050 (4 Go), i5-12450HX, 12 Go de RAM, Windows 11. Mesuré le 13 décembre 2026, avec d'autres logiciels ouverts.

| Vidéo | Durée du calcul |
|---|---|
| Forêt au coucher du soleil, 2 personnages, 2 objets, 720p standard, 4 s (96 images) | 1 min, puis environ 2 min avec le PC plus chargé |
| Ville de nuit, 6 personnages, 1080×1920 haute qualité, 1 s (24 images) | 2 min |

| Réglages (même ville de nuit) | Par image | Mémoire vive de Blender |
|---|---|---|
| 480p, brouillon | 0,6 s | 0,8 Go |
| 720p, standard | 2 s | 0,9 Go |
| 1080p, standard | 3,1 s | 0,9 Go |
| 720p, haute | 3,4 s | 0,9 Go |
| 1080p, haute | 5,8 s | 1,2 Go |

Il faut ajouter environ 10 s avant la première image. La carte graphique occupe au plus 1,9 Go en tout. AMINA prévient s'il
reste moins de 1,5 Go de mémoire vive.

Construction d'un personnage pour l'aperçu : 1 à 5 s selon la charge du PC, puis immédiat. L'aperçu tourne à 92 images/s
dans l'application de bureau, sur la puce graphique Intel.

## Tests

```powershell
cd AMINA-IA\backend; .\.venv\Scripts\python.exe -m pytest
```

Ces tests utilisent un faux Blender, en quelques secondes. Pour ajouter les essais avec le vrai Blender (tous les décors,
objets, tenues et animations, un fichier `.blend`, un `.glb` et une petite vidéo) :

```powershell
cd AMINA-IA\backend; $env:AMINA_TEST_BLENDER = "1"; .\.venv\Scripts\python.exe -m pytest; $env:AMINA_TEST_BLENDER = $null
```

Les images des pages (personnages de départ et décors) sont de vrais rendus. Après une modification de `engine/three_d/` :

```powershell
cd AMINA-IA\backend; .\.venv\Scripts\python.exe ..\scripts\render-3d-previews.py
```

Redémarrez aussi le moteur local : il garde en mémoire la version des scripts.

## Limites connues

- Style unique, cartoon, aux formes simples. Pas de personnage réaliste, ni d'import de modèles 3D extérieurs.
- Un personnage joue une seule animation par scène, en ligne droite. Il ne contourne pas les obstacles et peut traverser un
  objet ou un autre personnage : l'aperçu permet de le voir avant le calcul.
- Les visages ne bougent pas : ni paroles, ni expressions. La Phase 6 a ajouté la voix, mais pas la synchronisation des lèvres.
- Les modifications faites dans Blender restent dans le fichier `.blend` : AMINA ne les relit pas.
- Le fichier `.glb` garde objets, squelettes, déplacements, caméra animée et lumières, mais pas le ciel ni la brume, que ce
  format ne connaît pas. Son contenu est vérifié par un test ; il n'a pas été ouvert dans Unity, Unreal ou Godot.
- Les vidéos sortent sans son. Le Voice Studio en ajoute ensuite ([audio-phase6.md](audio-phase6.md)).
- Les scripts n'ont été essayés que sous Windows, avec une carte NVIDIA.

## Licences

Blender est sous GPL-3.0. AMINA le lance comme programme séparé. Les scripts exécutés à l'intérieur de Blender
(`engine/three_d/`) utilisent son interface Python : ils sont donc publiés sous GPL-3.0-or-later. Le reste d'AMINA garde sa
propre licence. Les vidéos et les fichiers créés avec Blender vous appartiennent.
