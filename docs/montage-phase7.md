# Video Editor : montage, transitions, sous-titres et export (Phase 7)

Le Video Editor assemble les vidéos d'AMINA (IA, 3D, sonorisées ou déjà montées) en un seul fichier MP4. Tout est calculé sur
l'ordinateur par FFmpeg. **Les vidéos d'origine ne sont jamais modifiées.**

FFmpeg est fourni par la bibliothèque PyAV : composant **Montage et son** (41 Mo, Paramètres → Programmes d'AMINA), déjà inclus
dans le moteur vidéo. Aucune carte NVIDIA n'est nécessaire.

## Ce qu'on peut faire

| Onglet | Réglages |
|---|---|
| Clips | Ordre, début et fin de chaque extrait, coupe à la position de lecture, copie, cadrage, volume propre à la vidéo, transition vers le clip suivant |
| Sons | Voix et bruitages du Voice Studio : début, volume, fondus, répétition |
| Sous-titres | Création à partir des voix, ajout à la main, texte et horaires modifiables, 3 styles, 3 tailles, 3 positions, fichier `.srt` |
| Format | 16:9, 9:16 ou 1:1 ; 480p, 720p ou 1080p ; 24 ou 30 images/s ; ouverture depuis le noir et fermeture au noir |

- **Transitions** : coupe franche, fondu enchaîné, fondu au noir, fondu au blanc, volet, glissement, cercle (de 0,2 à 2 s).
- **Cadrage** d'une vidéo horizontale dans un format vertical, ou l'inverse : fond flou, image remplie (on choisit la partie gardée)
  ou bandes noires.
- **Sous-titres depuis les voix** : AMINA connaît le texte et l'heure de chaque passage lu par le Voice Studio. Elle le coupe en
  phrases courtes et cale chaque coupe sur un silence. Ce n'est pas de la reconnaissance vocale.
- **Annuler et rétablir** (Ctrl+Z, Ctrl+Y), barre d'espace pour lire, avertissement avant de quitter sans enregistrer.

| Limite | Valeur |
|---|---|
| Clips | 40 |
| Sons ajoutés | 12 |
| Sous-titres | 400, de 200 caractères |
| Durée | 10 minutes |

## Fonctionnement

```
Video Editor ──POST /api/montage/plan────────────────▶ place les clips, vérifie (aucun calcul lourd)
             ├─POST /api/montage/subtitles───────────▶ propose des sous-titres à partir des voix
             ├─PUT  /api/montage/montages/{id}───────▶ SQLite
             └─POST /api/montage/montages/{id}/export▶ video_editor/amina_montage.py ──▶ MP4 dans data/outputs
```

- **Trois rôles séparés.** `backend/app/montage/` place les clips et vérifie. `video_editor/amina_montage.py` calcule, dans un programme à
  part, avec le Python du moteur. `frontend/features/montage/` affiche l'aperçu et les réglages.
- **L'aperçu suit les mêmes règles que l'export.** Le placement des clips existe en Python (`timeline.py`) et en TypeScript
  (`timeline.ts`). Un test compare les deux sur 300 montages tirés au hasard.
- **Placement** : chaque clip dure un nombre entier d'images. Une transition fait se chevaucher deux clips, au plus sur la
  moitié de chacun : elle raccourcit donc le montage.
- **Vitesse gardée** : à chaque instant, l'export prend l'image que le lecteur vidéo afficherait. Une vidéo à 16 images/s n'est
  ni accélérée ni ralentie dans un montage à 24 : certaines images sont répétées, et l'interface le signale.
- **Transitions calculées par AMINA** (NumPy) plutôt que par le filtre `xfade` de FFmpeg, dont le fondu au noir n'atteint pas le noir complet.
- **Sous-titres dans l'image** par libass. Leur taille suit le petit côté de l'image. En vertical, ils sont placés plus haut,
  car les réseaux sociaux couvrent le bas.
- **Fichier produit** : H.264 (x264, CRF 18), AAC 192 kbit/s, couleurs BT.709, lecture possible pendant le téléchargement (`faststart`).
- **Progression réelle** : nombre d'images écrites. Une annulation ne garde aucun fichier.
- **Un seul calcul lourd à la fois** : un export refuse de démarrer pendant une génération, un rendu 3D ou un calcul audio, et
  inversement (`MONTAGE_RUNNING`).
- **Protection** : une vidéo ou un son utilisé dans un montage enregistré ne peut pas être supprimé. Le message nomme le montage.
- **Vidéo exportée** : elle apparaît dans « Mes projets », garde le lien vers son montage et peut resservir dans un autre.

## Mesures (Core i5-12450HX, 12 Go de mémoire)

| Montage | Export |
|---|---|
| 4 clips, 3 transitions, 2 sons, sous-titres : 12,8 s en 1280×720, 24 images/s | 6 s |
| Le même en 720×1280, 30 images/s, fond flou | 7 s |
| 40 clips, 40 sous-titres, 1 son : 2 min 09 s en 1080×1920, 30 images/s | 2 min 07 s à 2 min 19 s, fichier de 74 Mo |

La mémoire utilisée reste stable pendant l'export long : environ 600 Mo, 683 Mo au plus. Le calcul se fait sur le processeur : la carte
graphique n'est pas nécessaire.

## Vérifications faites

- Aperçu et fichier exporté comparés image par image : 29 instants en 16:9 et 14 en 9:16. L'aperçu montre la même image que le
  fichier, transitions et sous-titres compris. Les petites différences de couleur restantes (moins de 5 sur 255, en moyenne sur
  l'image) viennent de la compression et de l'agrandissement, calculés autrement par le navigateur.
- Tests automatiques : 31 sur les règles, et 14 qui exportent de vraies vidéos puis les relisent (durée, images, transitions,
  cadrage, sous-titres, son).

```powershell
cd AMINA-IA\backend; $env:AMINA_TEST_MONTAGE = "1"; .\.venv\Scripts\python.exe -m pytest; $env:AMINA_TEST_MONTAGE = $null
```

## Limites connues

- **Seules les vidéos et les sons créés dans AMINA peuvent être montés.** L'import de fichiers personnels (vidéo, musique) n'existe pas.
- **L'heure des sous-titres créés depuis les voix est exacte au début de chaque passage, estimée à l'intérieur.** Relisez-les avant d'exporter.
- Si la même voix est présente deux fois (dans la vidéo et dans l'onglet Sons), ses sous-titres s'entremêlent : baissez le volume
  de l'une à zéro, puis recréez-les.
- Une petite vidéo agrandie en 1080p ne gagne pas de détails. L'interface le signale.
- Pas de ralenti ni d'accéléré, pas de création d'images intermédiaires, pas de titres animés, pas de correction des couleurs.
- Les sons et les sous-titres se placent avec des réglages et des champs, pas en les faisant glisser sur la ligne de temps.
- L'aperçu lit les vraies vidéos en direct : sur un ordinateur très chargé, il peut attendre un instant. L'export n'est pas concerné.
- Le mélange du son (niveaux, fondus) a été contrôlé par mesure, pas par une oreille humaine.
- Le storyboard automatique et la cohérence des personnages d'un plan IA à l'autre ne font pas partie de cette phase.

## Licences

| Élément | Licence | En pratique |
|---|---|---|
| `video_editor/amina_montage.py` | Apache-2.0, comme AMINA | |
| PyAV | BSD-3-Clause | Bibliothèque du programme de montage |
| FFmpeg, libass et x264, fournis avec PyAV | LGPL-3.0, ISC, GPL-2.0 | Programme séparé, lancé par AMINA |
| Police Arial | Fournie avec Windows | Utilisée sur place, jamais copiée |
