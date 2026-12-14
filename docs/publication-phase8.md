# Phase 8 — Installateur, site public et première version

Version 0.8.0, première version publique (bêta) pour Windows. **Rien n'est publié automatiquement** : l'installateur et le
site sont préparés dans `release/`, sur l'ordinateur qui les construit.

## Construire

```powershell
cd AMINA-IA; .\backend\.venv\Scripts\python.exe scripts\build-release.py
```

| Fichier | Contenu |
|---|---|
| `release\AMINA-IA_0.8.0_x64-setup.exe` | L'installateur Windows (18 Mo) |
| `release\SHA256SUMS.txt` | Son empreinte |
| `release\site\` | Le site public : fichiers statiques, installateur compris |

Options : `--keep-installer` refait seulement le site ; `--base-path /amina-ia` pour un site dans un sous-dossier ;
`--source-url https://…` ajoute le lien vers le code source.

## Ce que contient l'installateur

- la fenêtre (Tauri) et l'interface ;
- `amina-runtime\python` : Python 3.12.16 autonome et les bibliothèques du moteur local, versions et empreintes fixées dans
  `scripts/runtime-lock.json` ;
- `amina-runtime\app` : le code d'AMINA, lisible ;
- `amina-runtime\licenses` : les licences de tout ce qui est fourni.

Il ne contient ni PyTorch, ni ComfyUI, ni Blender, ni Pocket TTS, ni PyAV, ni modèle IA. L'application les installe à la demande.

| Où | Quoi | Mise à jour | Désinstallation |
|---|---|---|---|
| `%LOCALAPPDATA%\AMINA IA` | Le programme | Remplacé en entier | Supprimé |
| `%USERPROFILE%\AMINA IA` | Projets, vidéos, modèles, programmes téléchargés | Gardé | Gardé, l'utilisateur est prévenu |
| `%LOCALAPPDATA%\com.aminaia.studio` | Réglages d'affichage et journaux | Gardé | Effacé seulement si la case est cochée |

`AMINA_HOME` change le dossier personnel. Pour qu'une application installée reprenne les données et les programmes d'un dossier
de projet, donnez-lui ce dossier, puis rouvrez l'application :

```powershell
[Environment]::SetEnvironmentVariable("AMINA_HOME", "C:\chemin\vers\AMINA-IA", "User")
```

Windows garde aussi, dans le registre, le dossier et la langue choisis à l'installation. La case « Effacer aussi les réglages
d'affichage » du désinstallateur les efface.

## Programmes installés depuis l'application

Code : `backend/app/components/`. Écran : Paramètres → Programmes d'AMINA, et dans chaque studio concerné.

| Programme | Téléchargement | Sur le disque | Source | Conditions |
|---|---|---|---|---|
| Montage et son (PyAV 19.1.0) | 41 Mo | 131 Mo | pypi.org | Aucune |
| Voix (Pocket TTS 4.0.1) | 8 Mo | 21 Mo | github.com | Aucune |
| Studio 3D (Blender 5.2.5) | 387 Mo | 916 Mo | download.blender.org | Aucune |
| Moteur vidéo (PyTorch 2.14.1, ComfyUI 0.48.0) | 2,1 Go | 4 Go | pytorch.org, pypi.org, github.com | NVIDIA GTX 16xx, RTX 20xx ou plus récente, pilote compatible CUDA 13.0 |

- Chaque fichier est vérifié par son empreinte SHA-256. GitHub n'en publie pas pour l'archive de ComfyUI : AMINA recalcule
  l'identifiant Git de son contenu et le compare à celui de la version testée.
- Un programme est préparé dans un dossier provisoire, essayé, puis mis en place en une seule fois.
- Le moteur vidéo reçoit une copie de Python et les bibliothèques C++ de Microsoft : rien n'est attendu de Windows.
- AMINA refuse avant le téléchargement si la carte, le pilote ou la place ne conviennent pas, et dit pourquoi.

## Mesures et essais

Un seul ordinateur : Windows 11, i5-12450HX, 12 Go de RAM, RTX 2050 4 Go. Application installée dans un dossier avec espaces et
accents, lancée sans Python, Node.js ni Git accessibles.

| Essai | Résultat |
|---|---|
| Installation du programme | 7 s, 71 Mo |
| Installation de « Montage et son », de la voix, de Blender, du moteur vidéo | 18 s, 9 s, 90 s, 10 min 33 s |
| Scène 3D de 2 s, voix, sonorisation, montage avec sous-titre | 32 s en tout |
| Vidéo IA de 1 s, 640 × 352, 10 étapes | 75 s, démarrage de ComfyUI compris |
| Port 8100 déjà pris | Un autre port est choisi |
| Deuxième lancement | La fenêtre déjà ouverte revient devant |
| Fermeture forcée pendant une génération | Tous les programmes s'arrêtent, la carte graphique est libérée |
| Nouvelle version installée par-dessus, application ouverte | Application fermée, ancien moteur retiré, données gardées |
| Désinstallation, application ouverte | Application fermée après accord, programme et raccourcis supprimés, dossier personnel gardé |
| Désinstallation d'un programme depuis l'application | Place libérée, installation de nouveau proposée |
| Reprise d'un dossier de projet existant | Vidéos, sons, montages, scènes et programmes retrouvés (lecture seulement) |
| Interface en français et en anglais | Application et site ; l'installateur a été vu en français seulement |

Tests automatiques : 394 réussis (backend, avec le vrai Blender, de vraies voix et de vrais exports), 9 réussis (Rust).

## Publier

1. Relire le site en local : `cd AMINA-IA\release\site; python -m http.server 3200`, puis http://localhost:3200.
2. Faire essayer l'installateur sur d'autres ordinateurs avec la [fiche d'essai](fiche-essai.md).
3. Préparer le site pour GitHub Pages, puis envoyer le code et le site (`compte` est votre nom d'utilisateur GitHub) :

```powershell
cd AMINA-IA; .\backend\.venv\Scripts\python.exe scripts\build-release.py --keep-installer --github compte/amina-ia
```

```powershell
git push origin main
```

```powershell
git push --force origin gh-pages
```

La branche `gh-pages` contient le site et l'installateur, en un seul commit remplacé à chaque version : `--force` est donc normal
pour elle, et jamais pour `main`. La première fois, choisir cette branche dans GitHub : Settings → Pages → Deploy from a branch.
GitHub Pages accepte des fichiers de 100 Mo au plus : l'installateur convient.

Pour un autre hébergeur, mettre en ligne le contenu de `release\site`.

Les retours arrivent dans les « Issues » du dépôt, avec le formulaire `.github/ISSUE_TEMPLATE/retour.yml`.

Avant chaque version : changer le numéro dans les six fichiers listés dans `scripts/build-release.py` (il vérifie qu'ils
concordent), `package-lock.json` et `Cargo.lock`, puis lancer tous les tests.

## Limites connues

- **Installateur non signé.** Windows affiche un avertissement, et le « Contrôle intelligent des applications » de Windows 11
  peut le bloquer sans exception possible. Un certificat de signature est payant ; SignPath en propose un gratuit aux projets
  open source, sur dossier.
- **Essayé sur un seul ordinateur**, sous Windows 11. Windows 10, les cartes AMD et Intel et les PC sans carte graphique ne
  sont pas encore essayés.
- **Pas de mise à jour automatique** : l'utilisateur télécharge et lance le nouvel installateur.
- Windows sur processeur ARM, macOS et Linux ne sont pas pris en charge.
- La première ouverture demande Internet seulement si WebView2 est absent (Windows 10 ancien) : l'installateur le télécharge
  chez Microsoft.
