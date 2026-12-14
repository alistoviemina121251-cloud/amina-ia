# Génération vidéo locale (Phase 4)

Moteur : ComfyUI 0.48.0, PyTorch 2.14.1 (CUDA 13.0). Modèle : Wan 2.1 T2V 1.3B, fichiers officiels de Comfy-Org.
Le fonctionnement interne est décrit dans [architecture.md](architecture.md).

## Fichiers du modèle (8,2 Go, Apache 2.0)

| Fichier | Rôle | Taille |
|---|---|---|
| `wan2.1_t2v_1.3B_fp16.safetensors` | Modèle vidéo | 2,8 Go |
| `umt5_xxl_int8_convrot.safetensors` | Lecture du texte | 5,7 Go |
| `wan_2.1_vae.safetensors` | Images | 0,25 Go |

Source : `Comfy-Org/Wan-2.1` sur Hugging Face, commit et empreintes SHA-256 épinglés dans `backend/app/models/catalog.py`.

Le diagnostic de la Phase 1 prévoyait une version GGUF. ComfyUI 0.48 recommande maintenant ses formats natifs : le format
GGUF demandait un module tiers sans maintenance depuis janvier 2026. Le modèle officiel est plus lourd sur le disque, mais
ComfyUI ne charge dans la carte que ce qui tient.

## Mesures sur la machine de développement

RTX 2050 (4 Go de VRAM), i5-12450HX, 12 Go de RAM, Windows 11. Mesuré le 13 décembre 2026.

| Réglages | Par étape | Durée totale | VRAM max |
|---|---|---|---|
| 640×352, 1 s (17 images), 10 étapes | 2,8 s | 1 min 13 s, démarrage de ComfyUI compris | 3,2 Go |
| 640×352, 1 s (17 images), 30 étapes | 2,8 s | 1 min 40 s | 3,3 Go |
| 832×480, 2 s (33 images), 30 étapes | 13,4 s | 7 min 14 s et 7 min 20 s (deux clips) | 3,2 Go |
| 832×480, 3 s (49 images), 30 étapes, **réglages par défaut** | 22,8 s | 12 min 48 s, démarrage de ComfyUI compris | 3,2 Go |

Une annulation en plein calcul prend environ 1 seconde. La durée maximale (5 s, 81 images) n'a pas été mesurée : elle sera
nettement plus longue, car le temps augmente plus vite que le nombre d'images.

Démarrage de ComfyUI : environ 20 s, seulement pour la première génération. Il reste ensuite prêt pendant 10 minutes.

## Ce que les essais ont montré

Essais avec la même graine (42) et le même texte (« vagues turquoise au coucher du soleil ») :

- **10 étapes** : scène reconnaissable, mais couleurs fausses. AMINA prévient sous 20 étapes.
- **640×352** : rendu proche du dessin, presque immobile, même avec 30 étapes. Le modèle est entraîné en 480p : AMINA le signale.
- **Prompt négatif conseillé par Wan** : couleurs plus justes qu'avec la liste générique de départ. C'est le réglage par
  défaut. Les termes contre le dessin et la peinture sont retirés pour les styles d'animation 3D.
- **832×480, 30 étapes** : scène cohérente, vrai mouvement. Ce sont les réglages par défaut.

## Limites connues

- Les vidéos sortent sans son. Le Voice Studio en ajoute ensuite ([audio-phase6.md](audio-phase6.md)).
- 5 secondes au maximum par clip. Le Video Editor permet d'en assembler plusieurs ([montage-phase7.md](montage-phase7.md)).
- Les détails ne sont pas toujours stables (dans les essais : yeux du robot qui s'effacent, enseignes illisibles).
- Pendant le calcul, la RAM libre est descendue entre 0,5 et 1 Go : fermez les applications lourdes.
- Le format vertical, le carré et les mouvements de caméra passent par le même calcul, mais n'ont pas été essayés en vrai.
- Seul Wan 2.1 1.3B a un workflow. Les autres modèles du catalogue sont signalés comme non pris en charge.
- Image→vidéo : aucun modèle du catalogue qui le permet ne tient dans 4 Go de VRAM.

## Dépannage

| Message | Que faire |
|---|---|
| Moteur non installé | Paramètres → Programmes d'AMINA → Moteur vidéo (ou `.\scripts\setup-engine.ps1`) |
| Adresse déjà utilisée | Fermer l'autre ComfyUI ouvert sur le port 8188 |
| Mémoire insuffisante | Réduire la durée ou la résolution, fermer les autres applications |
| Le moteur s'est arrêté | Lire `data\logs\comfyui.log` |
