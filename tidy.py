"""Spec 042: background work that waits until it costs the owner nothing.

By day a long chat's handoff note is written ahead of time, only while the model that writes notes is loaded
already and the app is idle (server.ready_tick). By night (01:00 to 06:00, the app unused for 30 minutes and
the graphics card quiet) the app tidies up long chats (server.night_work). This module only decides *when*;
the work itself is passed in, so it is tested with a fake clock and a fake graphics card.
"""
from __future__ import annotations

import logging
import threading

log = logging.getLogger("ollama-chat")


class Loop:
    """Calls `tick()` every `every` seconds on a background thread, until stop(). A tick that fails is logged;
    the next one runs as usual."""

    def __init__(self, tick, every: float) -> None:
        self.tick, self.every = tick, every
        self._stop = threading.Event()

    def start(self) -> "Loop":
        threading.Thread(target=self._run, name="tidy", daemon=True).start()
        return self

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.wait(self.every):
            try:
                self.tick()
            except Exception:  # noqa: BLE001  a background helper must never take the app down
                log.exception("background work failed")
