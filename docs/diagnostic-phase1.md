# AMINA IA — Diagnostic Phase 1

Date du diagnostic : 11 décembre 2026
Méthode : commandes PowerShell (WMI/CIM, registre Windows, `nvidia-smi`) exécutées sur la machine de développement.
Le même diagnostic est désormais disponible en direct dans l'application (`GET /api/hardware`).

## 1. Matériel détecté

| Élément | Valeur | Verdict |
|---|---|---|
| Système | Windows 11 Famille Unilingue, build 26300, 64 bits | OK |
| Processeur | Intel Core i5-12450HX, 8 cœurs / 12 threads | OK |
| RAM | 12 Go DDR5-4800 (11,7 Go visibles), un seul module | Juste |
| GPU dédié | NVIDIA GeForce RTX 2050, **4 Go VRAM**, compute capability 8.6 (Ampere) | Très limité pour la vidéo IA |
| GPU intégré | Intel UHD Graphics | Inutilisable pour CUDA |
| Pilote NVIDIA | 610.62, CUDA (pilote) 13.3 | OK, PyTorch CUDA utilisable |
| CUDA Toolkit (`nvcc`) | Absent | Pas nécessaire : les wheels PyTorch embarquent CUDA |
| Disque C: | SSD 512 Go, **14,6 Go libres** | **Bloquant** pour les modèles |
| Fichier d'échange | ~12 Go | OK |
| Chemins longs Windows | Désactivés (`LongPathsEnabled = 0`) | À activer plus tard (admin) |

### Logiciels

| Outil | Version | Statut |
|---|---|---|
| Python | 3.12.10 (Microsoft Store) | OK pour PyTorch / FastAPI |
| Node.js | 24.11.0 | OK |
| npm | 11.6.1 | OK |
| Git | 2.55.0 | OK |
| Rust / Cargo | absent | Requis en Phase 3 (Tauri) |
| FFmpeg | absent | Requis en Phase 4/7 |
| Blender | absent | Requis en Phase 5 |
| PyTorch | absent | Requis en Phase 4 (~3 Go) |

## 2. Profil AMINA

**STARTER.** Le GPU NVIDIA a 4 Go de VRAM, sous le seuil CREATOR (8 Go).

Règles de classement (code : `backend/app/hardware/profiles.py`) :

| Profil | VRAM NVIDIA | RAM |
|---|---|---|
| STARTER | < 8 Go, ou pas de GPU CUDA | — |
| CREATOR | ≥ 8 Go | ≥ 16 Go (sinon rétrogradé d'un niveau) |
| STUDIO | ≥ 16 Go | ≥ 32 Go (sinon rétrogradé d'un niveau) |

## 3. Les trois contraintes à régler

1. **Disque (bloquant).** 14,6 Go libres. Il faut environ 6 Go pour PyTorch CUDA, ComfyUI et ses dépendances, puis 4 à 6 Go par modèle léger.
   Il faut aussi de la place pour les vidéos produites, sans compter Rust et les outils de build C++ (Phase 3).
   **Objectif : au moins 40 Go libres avant la Phase 4.** Un disque externe SSD est aussi une option.
2. **VRAM (4 Go).** Seuls les modèles légers, quantifiés (GGUF) ou déchargés vers la RAM (`--lowvram`) peuvent tourner.
   Il faut s'attendre à des clips courts (2 à 5 s), en basse résolution (480p maximum) et à plusieurs minutes de calcul par clip.
3. **RAM (12 Go, ~1 Go libre au moment du test).** Le déchargement GPU→RAM consomme beaucoup de mémoire vive.
   Fermez les applications lourdes (navigateurs, autres IA) pendant une génération.

## 4. Modèles vidéo : ce que cette machine peut réellement exécuter

> **Mise à jour (Phase 4).** Les choix « GGUF » et `--lowvram` ci-dessous ont été abandonnés. ComfyUI 0.48 déconseille le
> format GGUF, qui demande un module tiers sans maintenance, et gère la mémoire vidéo automatiquement. AMINA utilise les
> fichiers officiels de Comfy-Org (fp16 et int8). Voir [generation-phase4.md](generation-phase4.md).

Les exigences ci-dessous sont des ordres de grandeur issus des fiches des modèles et des retours de la communauté ComfyUI.
Elles seront **mesurées sur cette machine** en Phase 4 avant tout engagement.
Le même tableau est calculé automatiquement par le backend (`GET /api/models/compatibility`).

| Modèle | Licence | Tâches | VRAM min / conseillée | Verdict sur cette machine |
|---|---|---|---|---|
| **Wan 2.1 T2V 1.3B** (GGUF) | Apache 2.0 | Texte→vidéo | 4 / 8 Go | **Limité : candidat n°1.** 480p, ~3-5 s, lent |
| **AnimateDiff + SD 1.5** | Apache 2.0 + CreativeML OpenRAIL-M | Texte→vidéo stylisé | 4 / 6 Go | **Limité : solution de repli fiable.** 512 px, 16 images |
| LTX-Video 2B | Licence Lightricks (à vérifier selon la version) | Texte→vidéo, image→vidéo | 6 / 8 Go | Incompatible (VRAM) |
| Wan 2.2 TI2V 5B | Apache 2.0 | Texte→vidéo, image→vidéo | 8 / 12 Go | Incompatible (VRAM, RAM, disque) |
| Wan 2.2 A14B | Apache 2.0 | Texte→vidéo, image→vidéo | 12 / 24 Go | Incompatible (profil STUDIO) |

**Décision proposée pour la première vraie génération (Phase 4) :**

- Moteur : ComfyUI (open source, GPL-3.0), lancé en `--lowvram`, piloté par le backend AMINA via son API locale.
- Modèle principal : **Wan 2.1 T2V 1.3B** en GGUF (Q4/Q5, ~1 Go). Il s'accompagne de l'encodeur de texte umt5-xxl en GGUF (~3,5 Go) et du VAE Wan 2.1 (~0,25 Go). Licence Apache 2.0, usage commercial autorisé.
- Modèle de repli : **AnimateDiff + SD 1.5**, si Wan 1.3B s'avère trop lent ou manque de mémoire.
- Image→vidéo : aucun modèle I2V de qualité ne tient confortablement dans 4 Go. La fonction restera marquée « en développement » sur ce profil. Elle sera débloquée sur les profils CREATOR+ (LTX-Video 2B, Wan 2.2 TI2V 5B).

## 5. Ce qui n'a PAS été fait (volontairement)

- Aucun modèle téléchargé.
- PyTorch, ComfyUI, Rust, FFmpeg et Blender ne sont pas installés : rien n'a été installé au niveau du système.
- Seules les dépendances locales du projet ont été installées (`frontend/node_modules`, `backend/.venv`).

## Sources consultées

- [Wan2GP — documentation des modèles](https://huggingface.co/vidfom/wan2gp/blob/main/docs/MODELS.md)
- [Wan 2.1 1.3B GGUF (Apache 2.0)](https://huggingface.co/calcuis/wan-1.3b-gguf)
- [Guide VRAM vidéo IA 2026](https://dev.to/thurmon_demich/how-much-vram-for-ai-video-generation-in-2026-guide-3p16)
- [Wan 2.1 / 2.2 / 2.7 : quel GPU (2026)](https://dev.to/jovan_chan_9500711396d4e6/wan-21-22-and-27-for-local-ai-video-generation-which-gpu-can-actually-run-it-2026-guide-12ka)
- [LTX-Video FP8 pour 4-6 Go (communauté)](https://civarchive.com/articles/9402/ltx-video-fp8-lower-vram-4-6-gb-text-image-video-to-video-workflows)
- [GGUF de LTX-Video](https://huggingface.co/biali/ltxv-gguf)
