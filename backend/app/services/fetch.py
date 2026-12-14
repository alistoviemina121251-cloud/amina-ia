"""Téléchargement d'un fichier : reprise, progression mesurée, vérification SHA-256.

Le fichier est écrit en `.part`, puis renommé seulement après vérification de sa taille et de son empreinte : un fichier
incomplet ou altéré n'est jamais présenté comme reçu. Une annulation garde le `.part` pour reprendre plus tard (en-tête
Range). Une coupure de réseau déclenche une reprise automatique, au même endroit.

Sert aux modèles IA (`downloads.py`) et aux programmes du moteur (`app/components`).
"""

from __future__ import annotations

import errno
import hashlib
import http.client
import logging
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.core.config import APP_VERSION
from app.schemas.manager import FileState
from app.schemas.models import CompatibilityReason

logger = logging.getLogger("amina.downloads")
USER_AGENT = f"AMINA-IA/{APP_VERSION}"
CHUNK_SIZE = 1024 * 1024
# Attentes (en secondes) entre deux reprises automatiques. Le compteur repart de zéro dès que des données arrivent.
RETRY_DELAYS_S = (2.0, 5.0, 10.0, 20.0, 30.0, 60.0, 60.0, 60.0)
_TEMPORARY_HTTP_STATUS = frozenset({408, 429, 500, 502, 503, 504})
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}

# (état du fichier, octets reçus ou relus, débit en octets par seconde)
Report = Callable[[FileState, int, float | None], None]


class DownloadError(Exception):
    def __init__(self, code: str, **params: str | float) -> None:
        super().__init__(code)
        self.code = code
        self.params = params

    def as_reason(self) -> CompatibilityReason:
        return CompatibilityReason(code=self.code, params=self.params)


class DownloadCancelled(Exception):
    """L'utilisateur a annulé. Les octets reçus sont gardés."""


class _ConnectionLost(DownloadError):
    """Coupure passagère : le téléchargement reprend seul là où il s'est arrêté."""

    def __init__(self, detail: str) -> None:
        super().__init__("NETWORK_ERROR", detail=detail)


@dataclass(frozen=True)
class RemoteFile:
    """Un fichier publié, avec la taille et l'empreinte attendues.

    Sans elles (archive fabriquée à la demande par un serveur), c'est à l'appelant de vérifier le contenu reçu.
    """

    url: str
    filename: str
    size_bytes: int | None = None
    sha256: str | None = None


def is_allowed_url(url: str) -> bool:
    """HTTPS partout ; HTTP uniquement vers la machine locale (serveur de test)."""
    parsed = urlparse(url)
    if parsed.scheme == "https":
        return True
    return parsed.scheme == "http" and (parsed.hostname or "") in _LOCAL_HOSTS


class _SafeRedirectHandler(HTTPRedirectHandler):
    """Les serveurs redirigent vers leur CDN : on suit, mais jamais vers une adresse non chiffrée."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        if not is_allowed_url(newurl):
            raise DownloadError("INSECURE_REDIRECT", host=urlparse(newurl).netloc)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def partial_path(target: Path) -> Path:
    return target.with_name(target.name + ".part")


def error_detail(error: BaseException) -> str:
    reason = getattr(error, "reason", None) or getattr(error, "strerror", None) or error
    return str(reason)[:200]


class _SpeedMeter:
    """Débit réseau réel, lissé sur des fenêtres d'une demi-seconde."""

    def __init__(self) -> None:
        self._window_start = time.monotonic()
        self._window_bytes = 0
        self.speed: float | None = None

    def add(self, count: int) -> float | None:
        self._window_bytes += count
        now = time.monotonic()
        elapsed = now - self._window_start
        if elapsed >= 0.5:
            instant = self._window_bytes / elapsed
            self.speed = instant if self.speed is None else 0.7 * self.speed + 0.3 * instant
            self._window_start = now
            self._window_bytes = 0
        return self.speed


class Fetcher:
    def __init__(
        self, *, chunk_size: int = CHUNK_SIZE, timeout_s: float = 30.0, retry_delays_s: tuple[float, ...] = RETRY_DELAYS_S
    ) -> None:
        self.chunk_size = chunk_size
        self.timeout_s = timeout_s
        self.retry_delays_s = retry_delays_s
        self._opener = build_opener(_SafeRedirectHandler)

    def fetch(self, file: RemoteFile, target: Path, cancel: threading.Event, report: Report) -> None:
        """Reçoit `file` dans `target`. Lève DownloadError (code stable) ou DownloadCancelled."""
        if not is_allowed_url(file.url):
            raise DownloadError("INSECURE_ENDPOINT", host=urlparse(file.url).netloc)
        _check(cancel)
        report("checking", 0, None)
        part = partial_path(target)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise DownloadError("WRITE_ERROR", detail=error_detail(error)) from error

        hasher = hashlib.sha256()
        offset = part.stat().st_size if part.exists() else 0
        if offset and (file.size_bytes is None or offset > file.size_bytes):
            part.unlink()
            offset = 0
        if offset:
            offset = self._hash_existing(part, offset, hasher, cancel, report)
        if file.size_bytes is None or offset < file.size_bytes:
            hasher = self._with_retries(file, part, offset, hasher, cancel, report)

        received = part.stat().st_size
        report("verifying", received, None)
        if file.size_bytes is not None and received != file.size_bytes:
            raise DownloadError("SIZE_MISMATCH", file=file.filename, expected=file.size_bytes, received=received)
        if file.sha256 is not None and hasher.hexdigest() != file.sha256:
            part.unlink(missing_ok=True)
            report("verifying", 0, None)
            raise DownloadError("HASH_MISMATCH", file=file.filename)
        os.replace(part, target)
        report("done", received, None)

    def _hash_existing(self, part: Path, offset: int, hasher: hashlib._Hash, cancel: threading.Event, report: Report) -> int:
        """Reprise : relit la partie déjà reçue pour que l'empreinte finale porte sur tout le fichier."""
        read = 0
        with open(part, "rb") as handle:
            while read < offset:
                _check(cancel)
                chunk = handle.read(min(self.chunk_size * 8, offset - read))
                if not chunk:
                    break
                hasher.update(chunk)
                read += len(chunk)
                report("checking", read, None)
        return read

    def _with_retries(
        self, file: RemoteFile, part: Path, offset: int, hasher: hashlib._Hash, cancel: threading.Event, report: Report
    ) -> hashlib._Hash:
        failures = 0
        while True:
            try:
                return self._receive(file, part, offset, hasher, cancel, report)
            except _ConnectionLost as error:
                # `_receive` n'ajoute à l'empreinte que les octets écrits : la reprise repart de la taille du fichier.
                received = part.stat().st_size if part.exists() else 0
                failures = 1 if received > offset else failures + 1
                if failures > len(self.retry_delays_s):
                    raise
                logger.warning("Connexion perdue à %d octets (%s) : reprise n° %d", received, error.params["detail"], failures)
                offset = received
                report("downloading", received, None)
                if cancel.wait(self.retry_delays_s[failures - 1]):
                    raise DownloadCancelled from error

    def _receive(
        self, file: RemoteFile, part: Path, offset: int, hasher: hashlib._Hash, cancel: threading.Event, report: Report
    ) -> hashlib._Hash:
        headers = {"User-Agent": USER_AGENT}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        try:
            response = self._opener.open(Request(file.url, headers=headers), timeout=self.timeout_s)
        except DownloadError:
            raise
        except HTTPError as error:
            if error.code in (401, 403):
                raise DownloadError("ACCESS_DENIED", status=error.code) from error
            if error.code == 404:
                raise DownloadError("FILE_NOT_FOUND", file=file.filename) from error
            if error.code in _TEMPORARY_HTTP_STATUS:
                raise _ConnectionLost(f"HTTP {error.code}") from error
            raise DownloadError("NETWORK_ERROR", detail=f"HTTP {error.code}") from error
        except (URLError, OSError, http.client.HTTPException) as error:
            raise _ConnectionLost(error_detail(error)) from error

        total = file.size_bytes
        with response:
            if offset and response.status != 206:
                # Le serveur ne sait pas reprendre : on repart proprement de zéro.
                offset = 0
                hasher = hashlib.sha256()
            length = response.headers.get("Content-Length")
            if length is not None and length.isdigit():
                if total is None:
                    total = offset + int(length)
                elif offset + int(length) != total:
                    raise DownloadError("SIZE_MISMATCH", file=file.filename, expected=total, received=offset + int(length))

            report("downloading", offset, None)
            meter = _SpeedMeter()
            received = offset
            try:
                out = open(part, "ab" if offset else "wb")  # noqa: SIM115 — fermé dans le finally
            except OSError as error:
                raise DownloadError("WRITE_ERROR", detail=error_detail(error)) from error
            try:
                while True:
                    _check(cancel)
                    try:
                        chunk = response.read(self.chunk_size)
                    except (OSError, http.client.HTTPException) as error:
                        raise _ConnectionLost(error_detail(error)) from error
                    if not chunk:
                        break
                    received += len(chunk)
                    if total is not None and received > total:
                        raise DownloadError("SIZE_MISMATCH", file=file.filename, expected=total, received=received)
                    try:
                        out.write(chunk)
                    except OSError as error:
                        code = "DISK_FULL" if error.errno == errno.ENOSPC else "WRITE_ERROR"
                        raise DownloadError(code, detail=error_detail(error)) from error
                    hasher.update(chunk)
                    report("downloading", received, meter.add(len(chunk)))
            finally:
                out.close()
        if total is not None and received < total:
            # `read()` ne signale pas une connexion fermée trop tôt par le serveur : il renvoie juste moins d'octets.
            raise _ConnectionLost("connexion fermée avant la fin du fichier")
        return hasher


def _check(cancel: threading.Event) -> None:
    if cancel.is_set():
        raise DownloadCancelled
