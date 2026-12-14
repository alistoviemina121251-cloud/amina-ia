"""Client de l'API locale de ComfyUI : envoi d'un workflow, suivi en direct, annulation.

La progression vient uniquement des événements envoyés par ComfyUI. Rien n'est estimé ni simulé ici.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from app.engine.errors import EngineError, GenerationCancelled
from app.engine.workflows import Workflow

CANCEL_GRACE_S = 90.0


@dataclass(frozen=True)
class NodeStarted:
    node_id: str


@dataclass(frozen=True)
class NodeProgress:
    node_id: str
    value: int
    maximum: int


@dataclass(frozen=True)
class OutputFile:
    filename: str
    subfolder: str


Event = NodeStarted | NodeProgress
OnEvent = Callable[[Event], None]


def parse_message(raw: str | bytes, prompt_id: str) -> tuple[str, dict[str, Any]] | None:
    """Type et données d'un message concernant notre génération. Les aperçus binaires sont ignorés."""
    if isinstance(raw, bytes):
        return None
    try:
        message = json.loads(raw)
    except ValueError:
        return None
    data = message.get("data")
    if not isinstance(data, dict) or data.get("prompt_id") != prompt_id:
        return None
    return str(message.get("type")), data


def execution_error(data: dict[str, Any]) -> EngineError:
    kind = str(data.get("exception_type", ""))
    detail = str(data.get("exception_message", "")).strip().splitlines()
    if "outofmemory" in kind.replace("_", "").lower():
        return EngineError("OUT_OF_MEMORY")
    return EngineError("EXECUTION_ERROR", node=str(data.get("node_type", "")), detail=(detail[0] if detail else kind)[:300])


def rejection_detail(body: str) -> str:
    """Résumé lisible d'un refus de workflow : les erreurs de chaque nœud, sinon le message général."""
    try:
        answer = json.loads(body)
        details = [
            f"{node.get('class_type', node_id)} : {item.get('details') or item.get('message')}"
            for node_id, node in (answer.get("node_errors") or {}).items()
            for item in node.get("errors", [])
        ]
        return (" ; ".join(details) or str(answer["error"]["message"]))[:300]
    except (ValueError, KeyError, TypeError, AttributeError):
        return body.strip()[:300]


class ComfyClient:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        request = urllib.request.Request(  # noqa: S310
            f"{self.base_url}{path}", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            body = response.read()
        return json.loads(body) if body else {}

    def _submit(self, workflow: Workflow, prompt_id: str, client_id: str) -> None:
        try:
            self._post("/prompt", {"prompt": workflow, "prompt_id": prompt_id, "client_id": client_id})
        except urllib.error.HTTPError as error:
            detail = rejection_detail(error.read().decode(errors="replace"))
            raise EngineError("WORKFLOW_REJECTED", detail=detail) from error

    def run(self, workflow: Workflow, on_event: OnEvent, cancel: threading.Event) -> list[OutputFile]:
        """Exécute le workflow jusqu'au bout et renvoie les fichiers produits."""
        prompt_id, client_id = str(uuid.uuid4()), uuid.uuid4().hex
        outputs: list[OutputFile] = []
        cancel_started: float | None = None
        last_interrupt = 0.0
        try:
            with connect(f"{self.base_url.replace('http', 'ws', 1)}/ws?clientId={client_id}", max_size=None) as socket:
                self._submit(workflow, prompt_id, client_id)
                while True:
                    if cancel.is_set():
                        now = time.monotonic()
                        cancel_started = cancel_started or now
                        if now - cancel_started > CANCEL_GRACE_S:
                            raise EngineError("CANCEL_TIMEOUT")
                        if now - last_interrupt > 2:
                            # Répété : ComfyUI ignore l'arrêt tant que l'exécution n'a pas commencé.
                            self._post("/interrupt", {"prompt_id": prompt_id})
                            last_interrupt = now
                    try:
                        message = parse_message(socket.recv(timeout=0.5), prompt_id)
                    except TimeoutError:
                        continue
                    if message is None:
                        continue
                    kind, data = message
                    if kind == "executing" and data.get("node"):
                        on_event(NodeStarted(str(data["node"])))
                    elif kind == "progress":
                        on_event(NodeProgress(str(data.get("node")), int(data["value"]), int(data["max"])))
                    elif kind == "executed":
                        output = data.get("output") or {}
                        for item in [*output.get("images", []), *output.get("audio", [])]:
                            if item.get("type") == "output":
                                outputs.append(OutputFile(str(item["filename"]), str(item.get("subfolder", ""))))
                    elif kind == "execution_error":
                        raise execution_error(data)
                    elif kind == "execution_interrupted":
                        raise GenerationCancelled
                    elif kind == "execution_success":
                        return outputs
        except (ConnectionClosed, urllib.error.URLError, OSError) as error:
            if cancel.is_set():
                raise GenerationCancelled from error
            raise EngineError("ENGINE_STOPPED") from error
