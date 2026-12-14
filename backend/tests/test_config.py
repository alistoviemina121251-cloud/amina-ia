from __future__ import annotations

import socket

from app.core.config import _available_port


def test_another_port_is_chosen_when_the_usual_one_is_taken() -> None:
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        port = taken.getsockname()[1]
        assert _available_port(port) != port
    assert _available_port(port) == port
