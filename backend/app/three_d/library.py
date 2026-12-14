"""Personnages et scènes 3D enregistrés localement."""

from __future__ import annotations

from app.schemas.three_d import Character, CharacterInput, Scene, SceneInput
from app.services.items import ItemStore

characters: ItemStore[CharacterInput, Character] = ItemStore("characters", Character)
scenes: ItemStore[SceneInput, Scene] = ItemStore("scenes", Scene)


def characters_by_id() -> dict[str, Character]:
    return {character.id: character for character in characters.all()}


def scenes_using(character_id: str) -> list[Scene]:
    return [scene for scene in scenes.all() if any(item.character_id == character_id for item in scene.spec.characters)]
