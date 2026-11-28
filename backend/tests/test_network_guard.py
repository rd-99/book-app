import socket

import pytest

from tests.conftest import NetworkAccessError


def test_outside_connections_are_blocked() -> None:
    with socket.socket() as sock, pytest.raises(NetworkAccessError):
        sock.connect(("192.0.2.1", 80))  # TEST-NET-1, never routable


def test_loopback_is_allowed() -> None:
    with socket.socket() as sock, pytest.raises(ConnectionRefusedError):
        sock.connect(("127.0.0.1", 1))  # reaches the OS, which refuses: not blocked by the guard
