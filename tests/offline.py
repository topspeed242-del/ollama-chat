"""Spec 029: no test may reach the real Ollama on this PC (spec 043: nor the real Basalt).

On 11 Dec 2026 a test reached the app's real "unload the other models" step and Ollama unloaded the owner's
model in the middle of their work, four times. Every test module imports this first: any connection to
Ollama's port then fails at once, as if Ollama were not running, so a test that forgot a stand-in fails
instead of touching the owner's models.

Spec 043: nor may a test stop or start a real program. On 15 Dec 2026 a new test asked the app's "restart the
engine" route before that route knew Basalt, and the owner's Ollama was stopped and started four times. Starting
Ollama or Basalt from a test, or stopping programs by their name (taskkill /IM), now fails the test
(ProgramBlocked); a test that means to check such a step gives the app a stand-in for subprocess, as
tests/test_engine.py does. Stopping a process by its id stays allowed: the commands tool ends the command a
test started that way.
"""
import os
import socket
import subprocess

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


class ProgramBlocked(AssertionError):
    """Not an OSError: code that takes "the program is missing" in its stride must not hide this."""


ENGINES = ("ollama", "basalt")
_real_popen = subprocess.Popen


def _words(args) -> list[str]:
    if isinstance(args, (str, bytes, os.PathLike)):
        return os.fsdecode(args).split()
    return [os.fsdecode(a) for a in args]


def _refused(args) -> str:
    """Why a test may not start this program; '' when it may."""
    words = _words(args)
    name = os.path.basename(words[0].replace("\\", "/")).lower() if words else ""
    if name.startswith(ENGINES):
        return f"tests may not start {name!r}: that is a real engine on this PC"
    if name.startswith("taskkill") and any(w.lower() == "/im" for w in words):
        return "tests may not stop programs by name (taskkill /IM): that stops the owner's own programs"
    return ""


class _Popen(_real_popen):  # subprocess.run, call and check_output all start their program through Popen
    def __init__(self, args, *more, **kwargs):
        why = _refused(args)
        if why:
            raise ProgramBlocked(why)
        super().__init__(args, *more, **kwargs)


subprocess.Popen = _Popen
