"""Schémas des projets (brouillons de génération enregistrés localement)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.studio import GenerationRequest, Universe


class ProjectInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    universe: Universe
    request: GenerationRequest


class Project(ProjectInput):
    id: str
    created_at: datetime
    updated_at: datetime
