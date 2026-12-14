"""Montages enregistrés localement. Ils ne contiennent que des réglages : les vidéos et les sons restent dans la bibliothèque."""

from __future__ import annotations

from app.schemas.montage import Montage, MontageInput
from app.services.items import ItemStore

montages: ItemStore[MontageInput, Montage] = ItemStore("montages", Montage)


def montages_using(media_id: str) -> list[str]:
    """Noms des montages enregistrés qui utilisent cette vidéo ou ce son."""
    return [
        montage.name
        for montage in montages.all()
        if any(clip.video_id == media_id for clip in montage.spec.clips) or any(track.audio_id == media_id for track in montage.spec.tracks)
    ]
