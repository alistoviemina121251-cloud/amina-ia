"""Protection de l'API locale contre les pages web ouvertes dans un navigateur.

Le backend n'écoute que sur 127.0.0.1, mais n'importe quel site visité peut tenter de lui envoyer des requêtes :
- l'en-tête `Host` doit désigner la machine locale (attaque par « DNS rebinding ») ;
- une requête qui modifie quelque chose ne peut venir que de l'interface AMINA (en-tête `Origin`).
Les outils sans navigateur (PowerShell, curl) n'envoient pas d'en-tête `Origin` et restent acceptés.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class LocalOnlyMiddleware:
    def __init__(self, app: ASGIApp, *, host: str, port: int, allowed_origins: list[str]) -> None:
        self.app = app
        self.hosts = LOCAL_HOSTS | {host}
        # La documentation interactive (/docs) est servie par le backend lui-même.
        self.origins = {*allowed_origins, f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = Headers(scope=scope)
            code = None
            if urlsplit(f"//{headers.get('host', '')}").hostname not in self.hosts:
                code = "HOST_NOT_ALLOWED"
            elif scope["method"] not in SAFE_METHODS and headers.get("origin", next(iter(self.origins))) not in self.origins:
                code = "ORIGIN_NOT_ALLOWED"
            if code is not None:
                await JSONResponse({"detail": {"code": code, "params": {}}}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)
