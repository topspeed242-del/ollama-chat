"""Spec 029: no test may reach the real Ollama on this PC (spec 043: nor the real Basalt).

On 11 Dec 2026 a test reached the app's real "unload the other models" step and Ollama unloaded the owner's
model in the middle of their work, four times. Every test module imports this first: any connection to
Ollama's port then fails at once, as if Ollama were not running, so a test that forgot a stand-in fails
instead of touching the owner's models.
"""
import socket

PORT = 11434
PORTS = (PORT, 8091)  # Ollama's port, and the one Basalt gets by default (engine.PORT)
_real_create = socket.create_connection
_real_connect = socket.socket.connect


class EngineBlocked(ConnectionRefusedError):
    pass


def _port(address) -> int | None:
    try:
        return int(address[1])
    except (TypeError, ValueError, IndexError):
        return None


def _create(address, *args, **kwargs):
    if _port(address) in PORTS:
        raise EngineBlocked(f"tests may not reach {'Ollama' if _port(address) == PORT else 'Basalt'} "
                            f"({address[0]}:{_port(address)})")
    return _real_create(address, *args, **kwargs)


def _connect(self, address):
    if _port(address) in PORTS:
        raise EngineBlocked(f"tests may not reach {'Ollama' if _port(address) == PORT else 'Basalt'} "
                            f"({address[0]}:{_port(address)})")
    return _real_connect(self, address)


socket.create_connection = _create
socket.socket.connect = _connect
