# Voice Studio : voix, bruitages et son des vidéos (Phase 6)

Tout est calculé sur l'ordinateur, sans compte, sans abonnement et sans envoyer de texte ou de son sur Internet.

| Onglet | Ce qu'il fait | Outil | Calcul |
|---|---|---|---|
| Voix et narration | Lit un texte, avec une ou plusieurs voix | Pocket TTS 4.0.1 (Kyutai) | Processeur |
| Bruitages | Crée un bruitage ou une ambiance à partir d'une description en anglais | Stable Audio 3 Small SFX (Stability AI), dans ComfyUI | Carte NVIDIA |
| Sonoriser une vidéo | Pose des voix et des bruitages sur une vidéo, et écrit un nouveau MP4 | FFmpeg, par la bibliothèque PyAV | Processeur |

## Installation (une seule fois)

Dans l'application : **Paramètres → Programmes d'AMINA → Voix** (ou `.\scripts\setup-voice.ps1`).

AMINA télécharge Pocket TTS (8 Mo) depuis le dépôt GitHub de Kyutai, vérifie son empreinte SHA-256 et l'installe dans
`engine\voice\`. Rien n'est ajouté à Windows : supprimer ce dossier désinstalle tout.

Les voix et le modèle de bruitages se téléchargent ensuite dans la page **Modèles IA** :

| Modèle | Taille | Essayé avec AMINA |
|---|---|---|
| Voix · Français (7 voix) | 0,85 Go | Oui |
| Voix · Anglais (10 voix) | 0,28 Go | Oui |
| Voix · Espagnol, italien, allemand, portugais, néerlandais | environ 0,24 Go chacune | **Non** : l'interface le signale |
| Bruitages · Stable Audio 3 Small SFX | 3,5 Go | Oui |

Les bruitages demandent aussi le **Moteur vidéo**. La sonorisation des vidéos et le changement de vitesse d'une voix demandent
le composant **Montage et son** (41 Mo, sans carte NVIDIA), déjà fourni avec le moteur vidéo.

## Ce qu'on peut faire

- **Voix** : 5 000 caractères par réplique, 40 répliques au plus. Une ligne vide crée une pause. Vitesse de ×0,75 à ×1,35 sans changer la
  hauteur de la voix. Même texte, même voix et même graine donnent le même résultat.
- **Texte réellement lu** : Pocket TTS lit mal les chiffres. En français et en anglais, AMINA écrit donc en lettres les
  nombres, heures, prix, unités, siècles (« XVIe ») et abréviations. Le bouton « Voir le texte lu » montre le résultat exact.
- **Bruitages** : de 1 à 30 s, avec 16 idées prêtes à l'emploi. Le modèle ne comprend que l'anglais. Il ne fait ni paroles ni musique.
- **Sonorisation** : 8 sons au plus par vidéo, avec début, volume, fondus et répétition. Si le son est plus long que la vidéo,
  on peut le couper, garder la dernière image ou répéter la vidéo. **L'originale n'est jamais modifiée.**

## Fonctionnement

```
Voice Studio ──POST /api/audio/voice──▶ texte en toutes lettres ──▶ Pocket TTS, un passage à la fois ──▶ assemblage ──▶ WAV
             ├─POST /api/audio/sound──▶ ComfyUI (8 étapes) ──▶ coupe, infrasons retirés, volume ──▶ WAV
             └─POST /api/audio/mix────▶ PyAV : vidéo + sons ──▶ nouveau MP4 dans data/outputs
```

- **Trois programmes séparés.** AMINA lance Pocket TTS, ComfyUI et `engine/audio/amina_audio.py` (avec le Python du moteur). Ils
  s'arrêtent avec elle, même si elle est tuée (Job Object Windows).
- **Progression réelle** : secondes de voix produites, étapes de calcul du bruitage, images de vidéo écrites. Aucune estimation déguisée.
- **Une tâche lourde à la fois** : une voix, un bruitage ou un mixage refuse de démarrer pendant une génération vidéo ou un
  rendu 3D, et inversement (`AUDIO_RUNNING`, `GENERATION_RUNNING`, `RENDER_RUNNING`).
- **Hors ligne** : Pocket TTS reçoit des fichiers déjà téléchargés, et son adresse de téléchargement est neutralisée.
- **Voix qui s'emballe** : le modèle oublie parfois de s'arrêter. Le passage est alors recalculé avec une autre graine, trois essais au plus.
- **Images intactes** : sans allongement, la vidéo est recopiée telle quelle, sans perte. Avec « garder la dernière image » ou
  « répéter », elle est recompressée (H.264, CRF 16). Le son est en AAC 192 kbit/s.

### Trois corrections issues des essais

1. **Durée des bruitages.** Le modèle termine son effet avant la fin demandée (vers 84 %). AMINA calcule un peu plus long, coupe à la
   durée voulue et retire le silence final. Un bruit bref peut donc être plus court que demandé.
2. **Infrasons.** Certaines ambiances contenaient surtout des fréquences inaudibles (76 % de l'énergie sous 20 Hz pour des grillons),
   qui empêchaient de monter le volume. Tout ce qui est sous 30 Hz est retiré.
3. **Volume des voix.** Chaque passage est ramené au même niveau, pour que deux voix d'un dialogue s'entendent pareil.

## Mesures sur la machine de développement

RTX 2050 (4 Go), i5-12450HX, 12 Go de RAM, Windows 11. Mesuré le 13 décembre 2026, avec d'autres logiciels ouverts.

| Calcul | Durée | Mémoire |
|---|---|---|
| Voix française, 9 s | 8 à 19 s | 1,1 Go de RAM |
| Voix anglaise, 9,5 s | 3,5 s | 1,1 Go de RAM au plus |
| Narration française de 57 s (1 100 caractères) | 34 à 66 s selon la charge du PC | 1,1 Go de RAM |
| Premier bruitage (démarrage du moteur compris) | 33 à 60 s | 2,4 Go de VRAM, 2,3 Go de RAM |
| Bruitages suivants | 6 à 7 s | idem |
| Sonoriser une vidéo de 3 s, images recopiées | 2 s | |
| Sonoriser une vidéo 720p et l'allonger à 9 s | 9 s | |

Pendant un bruitage, la mémoire libre est descendue à 0,4 Go sur ce PC. AMINA prévient s'il reste moins de 2,5 Go.

### Clarté des voix françaises

Une transcription automatique (dictée vocale de Windows, hors ligne) a servi d'oreille de contrôle. La colonne « Long texte » donne la part
des mots retrouvés dans une narration de 1 100 caractères. Cette dictée est ancienne et se trompe aussi : même la voix de synthèse de Windows,
très articulée mais robotique, n'atteint que 88 %. Ces chiffres servent à comparer les voix entre elles, pas à les noter.

| Voix | Long texte |
|---|---|
| **Estelle** (femme, française) | 71 % |
| Charles (homme) | 68 % |
| Éponine (femme) | 67 % |
| Javert (homme, voix grave et lente) | 60 % |
| Caro (femme) | 60 % |
| Fantine (femme) | 59 % |
| Paul (homme) | 59 % |
| *Voix de Windows, pour comparer* | 88 % |

Un texte découpé en courts paragraphes est un peu plus clair qu'un long paragraphe (71 % contre 65 % avec Estelle).

Le mode compact de Pocket TTS (`--quantize`) est utilisé partout : 1,1 Go de mémoire au lieu de 2 Go, 2,9 fois la vitesse de la parole
au lieu de 1,2, pour une clarté équivalente (Estelle : 0,70 contre 0,66 sur des phrases courtes).

## Tests

```powershell
cd AMINA-IA\backend; .\.venv\Scripts\python.exe -m pytest
```

Ces tests utilisent de faux programmes, en quelques secondes. Pour ajouter les essais avec le vrai Pocket TTS, toutes les voix
françaises et anglaises, et de vraies vidéos (environ une minute) :

```powershell
cd AMINA-IA\backend; $env:AMINA_TEST_AUDIO = "1"; .\.venv\Scripts\python.exe -m pytest tests/test_audio_real.py; $env:AMINA_TEST_AUDIO = $null
```

## Limites connues

- **Les sons n'ont pas été écoutés par une oreille humaine pendant le développement.** Les voix françaises ont été contrôlées par
  transcription automatique. Les voix anglaises et les bruitages ne l'ont été que par mesure : durée, volume, spectre. À vous d'en juger.
- Une seule voix a le français pour langue d'origine (Estelle). Les autres peuvent avoir un accent : l'interface l'indique.
- Les noms propres et les mots rares peuvent être mal prononcés. Les écrire comme ils se prononcent aide souvent.
- Pas d'imitation d'une voix à partir d'un enregistrement. Pocket TTS le permet avec un modèle à accès restreint, qu'AMINA n'utilise pas.
- Pas de réglage d'émotion : le ton suit le texte et la ponctuation.
- Pas de musique, et pas d'import de fichiers audio personnels.
- Les lèvres des personnages 3D ne bougent pas avec la voix.
- Une vidéo déjà sonorisée ne reçoit pas de son par-dessus : « Modifier le son » repart de la vidéo d'origine.
- L'assemblage de plusieurs vidéos, les transitions et les sous-titres se font dans le Video Editor ([montage-phase7.md](montage-phase7.md)).

## Licences

| Élément | Licence | En pratique |
|---|---|---|
| Pocket TTS (programme) | MIT | Libre |
| Modèles de voix Pocket TTS | CC BY 4.0 | Libre, usage commercial compris, **en citant Kyutai** |
| Voix | CC0 ou CC BY 4.0 selon la voix (crédits dans la page À propos) | Libre, en citant l'origine |
| Stable Audio 3 Small SFX | Stability AI Community License, et Gemma pour l'encodeur de texte | Gratuit, usage commercial compris, **tant que vos revenus annuels restent sous 1 million de dollars**. Poids publics, mais licence avec conditions : ce n'est pas du « logiciel libre » au sens strict |
| PyAV | BSD-3-Clause | Libre |
| FFmpeg et x264, fournis avec PyAV | GPL | Programme séparé, lancé par AMINA |

AMINA demande d'accepter les conditions de Stable Audio avant de le télécharger.
