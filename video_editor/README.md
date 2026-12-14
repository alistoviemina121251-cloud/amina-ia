# video_editor/ : montage (Phase 7)

`amina_montage.py` écrit la vidéo finale d'un montage : assemblage, cadrage, transitions, sous-titres, son et export MP4 en
16:9, 9:16 ou 1:1. Le moteur local le lance comme programme séparé, avec le Python du moteur de génération (`engine/.venv`).

Il reçoit le chemin d'une tâche JSON et répond par des lignes `AMINA {json}` : c'est la seule source de la progression affichée.
Il réutilise la lecture et l'écriture du son de `engine/audio/amina_audio.py`.

Les décisions (place de chaque clip, vérifications, sous-titres) sont prises dans `backend/app/montage/`. L'aperçu est dans
`frontend/features/montage/`. Fonctionnement, mesures et limites : [docs/montage-phase7.md](../docs/montage-phase7.md).
