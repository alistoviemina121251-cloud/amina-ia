"""Téléchargements réels contre un serveur HTTP local : progression, reprise, vérification, annulation.

Aucun test ne contacte Internet : le serveur tourne sur 127.0.0.1 avec un port choisi par le système.
"""

from __future__ import annotations

import hashlib
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from app.models.catalog import MODEL_CATALOG
from app.schemas.models import ModelFile, ModelSpec
from app.services.downloads import DownloadError, DownloadManager, is_allowed_url, target_paths

REVISION = "a" * 40


class _FileHandler(BaseHTTPRequestHandler):
    server: "_FileServer"

    def log_message(self, *args: object) -> None:  # silence
        pass

    def do_GET(self) -> None:  # noqa: N802
        self.server.requests.append((self.path, self.headers.get("Range")))
        data = self.server.files.get(self.path)
        if data is None:
            self.send_error(404)
            return
        start = 0
        range_header = self.headers.get("Range")
        if range_header and self.server.support_range:
            start = int(range_header.removeprefix("bytes=").split("-")[0])
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
        else:
            self.send_response(200)
        body = data[start:]
        self.send_header("Content-Length", str(len(body) + self.server.length_offset))
        self.end_headers()
        if self.server.drops > 0:
            # Coupure en cours de transfert : le serveur annonce la bonne taille puis ferme trop tôt.
            self.server.drops -= 1
            body = body[: self.server.drop_after]
        try:
            for index in range(0, len(body), 4096):
                self.wfile.write(body[index : index + 4096])
                if self.server.delay:
                    time.sleep(self.server.delay)
        except (ConnectionError, OSError):
            pass  # le client a annulé


class _FileServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _FileHandler)
        self.files: dict[str, bytes] = {}
        self.requests: list[tuple[str, str | None]] = []
        self.delay = 0.0
        self.support_range = True
        self.length_offset = 0
        self.drops = 0
        self.drop_after = 0

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"


@pytest.fixture
def file_server():
    server = _FileServer()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()


def _model(server: _FileServer, payloads: dict[str, bytes], *, wrong_hash: bool = False) -> ModelSpec:
    files = []
    for name, data in payloads.items():
        files.append(
            ModelFile(
                role="vae",
                repo="test/repo",
                revision=REVISION,
                path=f"split/{name}",
                folder="vae",
                size_bytes=len(data),
                sha256="0" * 64 if wrong_hash else hashlib.sha256(data).hexdigest(),
            )
        )
        server.files[f"/test/repo/resolve/{REVISION}/split/{name}"] = data
    return MODEL_CATALOG[1].model_copy(update={"id": "test-model", "name": "Test", "files": files})


def _payload(size: int, seed: int = 1) -> bytes:
    return bytes((index * 31 + seed) % 251 for index in range(size))


def _manager(server: _FileServer) -> DownloadManager:
    return DownloadManager(server.endpoint, chunk_size=8192, timeout_s=5, retry_delays_s=(0.01, 0.01))


def test_download_writes_verified_files(file_server: _FileServer, tmp_path: Path) -> None:
    payloads = {"a.safetensors": _payload(200_000), "b.gguf": _payload(150_000, seed=7)}
    model = _model(file_server, payloads)
    manager = _manager(file_server)

    manager.start(model, tmp_path)
    manager.wait(10)
    snapshot = manager.job.snapshot()

    assert snapshot.state == "completed", snapshot.error
    assert snapshot.done_bytes == snapshot.total_bytes == 350_000
    assert [item.state for item in snapshot.files] == ["done", "done"]
    for file in model.files:
        target, part = target_paths(tmp_path, file)
        assert target.read_bytes() == payloads[file.filename]
        assert not part.exists()


def test_files_already_present_are_not_downloaded_again(file_server: _FileServer, tmp_path: Path) -> None:
    payloads = {"a.safetensors": _payload(50_000)}
    model = _model(file_server, payloads)
    target, _ = target_paths(tmp_path, model.files[0])
    target.parent.mkdir(parents=True)
    target.write_bytes(payloads["a.safetensors"])

    manager = _manager(file_server)
    manager.start(model, tmp_path)
    manager.wait(10)

    assert manager.job.snapshot().files[0].state == "already_present"
    assert file_server.requests == []


def test_resume_uses_range_and_verifies_whole_file(file_server: _FileServer, tmp_path: Path) -> None:
    data = _payload(120_000)
    model = _model(file_server, {"a.safetensors": data})
    _, part = target_paths(tmp_path, model.files[0])
    part.parent.mkdir(parents=True)
    part.write_bytes(data[:50_000])

    manager = _manager(file_server)
    manager.start(model, tmp_path)
    manager.wait(10)

    assert manager.job.snapshot().state == "completed"
    assert file_server.requests[0][1] == "bytes=50000-"
    assert target_paths(tmp_path, model.files[0])[0].read_bytes() == data


def test_resume_restarts_when_server_ignores_range(file_server: _FileServer, tmp_path: Path) -> None:
    data = _payload(80_000)
    model = _model(file_server, {"a.safetensors": data})
    _, part = target_paths(tmp_path, model.files[0])
    part.parent.mkdir(parents=True)
    part.write_bytes(data[:30_000])
    file_server.support_range = False

    manager = _manager(file_server)
    manager.start(model, tmp_path)
    manager.wait(10)

    assert manager.job.snapshot().state == "completed"
    assert target_paths(tmp_path, model.files[0])[0].read_bytes() == data


def test_wrong_hash_is_rejected_and_never_installed(file_server: _FileServer, tmp_path: Path) -> None:
    model = _model(file_server, {"a.safetensors": _payload(40_000)}, wrong_hash=True)
    manager = _manager(file_server)
    manager.start(model, tmp_path)
    manager.wait(10)

    snapshot = manager.job.snapshot()
    assert snapshot.state == "failed"
    assert snapshot.error is not None and snapshot.error.code == "HASH_MISMATCH"
    target, part = target_paths(tmp_path, model.files[0])
    assert not target.exists() and not part.exists()


def test_unexpected_size_is_rejected(file_server: _FileServer, tmp_path: Path) -> None:
    model = _model(file_server, {"a.safetensors": _payload(40_000)})
    file_server.length_offset = 10
    manager = _manager(file_server)
    manager.start(model, tmp_path)
    manager.wait(10)

    snapshot = manager.job.snapshot()
    assert snapshot.state == "failed"
    assert snapshot.error is not None and snapshot.error.code == "SIZE_MISMATCH"
    assert not target_paths(tmp_path, model.files[0])[0].exists()


def test_cancel_keeps_partial_file_then_resume_completes(file_server: _FileServer, tmp_path: Path) -> None:
    data = _payload(1_000_000)
    model = _model(file_server, {"big.safetensors": data})
    file_server.delay = 0.003
    manager = _manager(file_server)

    manager.start(model, tmp_path)
    deadline = time.monotonic() + 5
    while manager.job.snapshot().done_bytes == 0 and time.monotonic() < deadline:
        time.sleep(0.01)
    manager.cancel()
    manager.wait(10)

    snapshot = manager.job.snapshot()
    assert snapshot.state == "cancelled"
    _, part = target_paths(tmp_path, model.files[0])
    partial = part.stat().st_size
    assert 0 < partial < len(data)

    file_server.delay = 0.0
    manager.start(model, tmp_path)
    manager.wait(10)
    assert manager.job.snapshot().state == "completed"
    assert file_server.requests[-1][1] == f"bytes={partial}-"
    assert target_paths(tmp_path, model.files[0])[0].read_bytes() == data


def test_lost_connection_resumes_by_itself(file_server: _FileServer, tmp_path: Path) -> None:
    """Le serveur coupe 5 fois, plus que le nombre d'échecs tolérés sans progrès : chaque reprise avance."""
    data = _payload(300_000)
    model = _model(file_server, {"a.safetensors": data})
    file_server.drops, file_server.drop_after = 5, 40_000
    manager = _manager(file_server)
    manager.start(model, tmp_path)
    manager.wait(10)

    assert manager.job.snapshot().state == "completed", manager.job.snapshot().error
    assert [range_ for _, range_ in file_server.requests] == [None, *(f"bytes={n * 40_000}-" for n in range(1, 6))]
    assert target_paths(tmp_path, model.files[0])[0].read_bytes() == data


def test_lost_connection_without_progress_gives_up_and_keeps_data(file_server: _FileServer, tmp_path: Path) -> None:
    data = _payload(100_000)
    model = _model(file_server, {"a.safetensors": data})
    _, part = target_paths(tmp_path, model.files[0])
    part.parent.mkdir(parents=True)
    part.write_bytes(data[:30_000])
    file_server.drops, file_server.drop_after = 100, 0
    manager = _manager(file_server)
    manager.start(model, tmp_path)
    manager.wait(10)

    snapshot = manager.job.snapshot()
    assert snapshot.state == "failed"
    assert snapshot.error is not None and snapshot.error.code == "NETWORK_ERROR"
    assert len(file_server.requests) == 3  # premier essai + deux reprises
    assert part.read_bytes() == data[:30_000]


def test_only_one_download_at_a_time(file_server: _FileServer, tmp_path: Path) -> None:
    model = _model(file_server, {"big.safetensors": _payload(400_000)})
    file_server.delay = 0.003
    manager = _manager(file_server)
    manager.start(model, tmp_path)
    try:
        with pytest.raises(DownloadError) as error:
            manager.start(model, tmp_path)
        assert error.value.code == "BUSY"
    finally:
        manager.cancel()
        manager.wait(10)


def test_missing_file_on_server(file_server: _FileServer, tmp_path: Path) -> None:
    model = _model(file_server, {"a.safetensors": _payload(1000)})
    file_server.files.clear()
    manager = _manager(file_server)
    manager.start(model, tmp_path)
    manager.wait(10)
    error = manager.job.snapshot().error
    assert error is not None and error.code == "FILE_NOT_FOUND"


def test_unreachable_server_reports_network_error(tmp_path: Path) -> None:
    file = ModelFile(
        role="vae", repo="x/y", revision=REVISION, path="f.bin", folder="vae", size_bytes=10, sha256="0" * 64
    )
    model = MODEL_CATALOG[1].model_copy(update={"files": [file]})
    manager = DownloadManager("http://127.0.0.1:9", timeout_s=3, retry_delays_s=(0.01,))
    manager.start(model, tmp_path)
    manager.wait(10)
    error = manager.job.snapshot().error
    assert error is not None and error.code == "NETWORK_ERROR"


def test_only_https_or_local_http_is_allowed(tmp_path: Path) -> None:
    assert is_allowed_url("https://huggingface.co/x")
    assert is_allowed_url("http://127.0.0.1:8000/x")
    assert not is_allowed_url("http://huggingface.co/x")
    assert not is_allowed_url("file:///C:/Windows/win.ini")
    with pytest.raises(DownloadError) as error:
        DownloadManager("http://example.com").start(MODEL_CATALOG[1], tmp_path)
    assert error.value.code == "INSECURE_ENDPOINT"
