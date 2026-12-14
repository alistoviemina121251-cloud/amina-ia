# desktop/ — application de bureau AMINA IA (Tauri 2)

**État (version 0.8.0) : installée et testée sous Windows 11** (Rust 1.100.1, Build Tools Visual Studio 2022, SDK 10.0.26100).

## Ce que fait l'application

- Une fenêtre native (WebView2) affiche l'interface : `http://localhost:3100` en développement, l'export statique
  `frontend/out` une fois construite.
- Elle lance le moteur local sans console, et l'arrête en quittant. Si elle est fermée de force, Windows arrête aussi le moteur
  et tout ce qu'il a lancé (ComfyUI, Blender, Pocket TTS, montage).
- **Installée**, elle utilise toujours son propre moteur (`amina-runtime\`), sur le port 8100 ou un autre s'il est pris. Elle
  transmet l'adresse à la page avec `window.__AMINA_DESKTOP__`. Les données vont dans `%USERPROFILE%\AMINA IA`.
- **En développement**, elle utilise `backend/` du projet, ou le moteur qui tourne déjà sur le port 8100.
- Une seule fenêtre : un deuxième lancement ramène la première devant.
- Les liens externes s'ouvrent dans le navigateur par défaut (`http` et `https` seulement).

| Variable | Rôle |
|---|---|
| `AMINA_HOME` | Dossier personnel de l'application installée |
| `AMINA_BACKEND_DIR` | Utiliser un autre dossier `backend/` (développement) |

## Sécurité de la fenêtre

- La fenêtre refuse toute navigation hors de l'interface AMINA.
- La politique de contenu (CSP) limite les connexions au moteur local. Elle est définie dans `tauri.conf.json`.
- Aucune commande propre à AMINA n'est exposée à la page (permissions `core:default` seulement, pas de `window.__TAURI__`).

## Prérequis

| Outil | Rôle | Espace |
|---|---|---|
| WebView2 | Moteur d'affichage de la fenêtre | Déjà présent sous Windows 11 |
| Visual Studio Build Tools 2022, charge de travail C++ | Compilateur requis par Rust sous Windows | ~8 Go |
| Rust (rustup, chaîne `stable-msvc`) | Compilation de l'application | ~2 à 3 Go avec les dépendances |
| `src-tauri/target` | Fichiers intermédiaires de compilation | jusqu'à ~7,5 Go, effaçables avec `cargo clean` |

```powershell
winget install --id Rustlang.Rustup --exact --source winget
```

```powershell
winget install --id Microsoft.VisualStudio.2022.BuildTools --exact --source winget --override "--wait --passive --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
```

winget peut annoncer un succès alors que Visual Studio Installer travaille encore : attendez la fermeture de sa fenêtre.
Ouvrez ensuite un nouveau terminal pour que `cargo` soit trouvé.

## Commandes

```powershell
cd AMINA-IA\desktop
npm install          # CLI Tauri (local au dossier)
npm run info         # vérifie les prérequis
npm run dev          # fenêtre de développement (le port 3100 doit être libre)
npm run build        # moteur embarqué, licences, exécutable et installateur NSIS
npm run icons        # régénère les icônes depuis app-icon.svg
```

```powershell
cd AMINA-IA\desktop\src-tauri; cargo test; cargo clippy --all-targets
```

Résultats de `npm run build` :

- `src-tauri\target\release\amina-ia.exe` : l'application, avec `amina-runtime\` à côté ;
- `src-tauri\target\release\bundle\nsis\AMINA IA_0.8.0_x64-setup.exe` : l'installateur.

## Journaux

Dans `%LOCALAPPDATA%\com.aminaia.studio\logs` : `AMINA IA.log` (application) et `moteur.log` (moteur, dernière session).

## Limites connues

- L'exécutable n'est pas signé : Windows affiche un avertissement.
- Essayée sur un seul ordinateur, sous Windows 11. Autres limites dans
  [docs/publication-phase8.md](../docs/publication-phase8.md).

## Fichiers

- `src-tauri/tauri.conf.json` : nom, identifiant `com.aminaia.studio`, fenêtre, CSP, sources de l'interface.
- `src-tauri/tauri.release.conf.json` : ce qui s'ajoute pour l'installateur (moteur embarqué, langues, textes).
- `src-tauri/installer/` : textes français et anglais, et ajouts à l'installateur NSIS.
- `src-tauri/src/lib.rs` : fenêtre, règles de navigation, liens externes.
- `src-tauri/src/backend.rs` : recherche, lancement et arrêt du moteur local. `src-tauri/src/system.rs` : appels à Windows.
- `scripts/build.mjs` : construction de l'installateur.
- `src-tauri/capabilities/default.json` : permissions minimales.
- `app-icon.svg` : source des icônes de `src-tauri/icons`.
