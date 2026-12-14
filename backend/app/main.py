"""Point d'entrée FastAPI du moteur local AMINA IA."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.audio import router as audio_router
from app.api.components import router as components_router
from app.api.montage import router as montage_router
from app.api.routes import router
from app.api.three_d import router as three_d_router
from app.audio.jobs import get_audio_manager
from app.components.manager import get_component_manager
from app.core.config import APP_NAME, APP_VERSION, get_settings
from app.core.security import LocalOnlyMiddleware
from app.montage.jobs import get_montage_manager
from app.services.generation import get_generation_manager
from app.three_d.blender import build_worker
from app.three_d.renders import get_render_manager


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    get_component_manager().shutdown()
    get_montage_manager().shutdown()
    get_audio_manager().shutdown()
    get_render_manager().shutdown()
    build_worker.kill()
    get_generation_manager().shutdown()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=f"{APP_NAME} — API locale",
        version=APP_VERSION,
        description=(
            "Imagine. Create. Animate. — moteur local : diagnostic matériel, catalogue de modèles, studio "
            "(pré-vol des requêtes), projets, préférences, gestionnaire de modèles (téléchargements vérifiés), "
            "génération vidéo locale avec ComfyUI, scènes 3D modifiables avec Blender, voix et bruitages locaux, montage avec FFmpeg."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(
        LocalOnlyMiddleware, host=settings.host, port=settings.port, allowed_origins=settings.allowed_origins
    )
    app.include_router(router)
    app.include_router(three_d_router)
    app.include_router(audio_router)
    app.include_router(montage_router)
    app.include_router(components_router)

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {"app": APP_NAME, "version": APP_VERSION, "docs": "/docs"}

    return app


app = create_app()
