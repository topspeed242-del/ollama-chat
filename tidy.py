"""Spec 042: background work that waits until it costs the owner nothing.

By day a long chat's handoff note is written ahead of time, only while the model that writes notes is loaded
already and the app is idle (server.ready_tick). By night (01:00 to 06:00, the app unused for 30 minutes and
the graphics card quiet) the app tidies up long chats (server.night_work). This module only decides *when*;
the work itself is passed in, so it is tested with a fake clock and a fake graphics card.
"""
from __future__ import annotations

import logging
import subprocess
import threading

import background

log = logging.getLogger("ollama-chat")

NIGHT = (1, 6)                  # FR-6: from 01:00 to 06:00 local time
IDLE_NIGHT = 1800               # nothing asked of the app for 30 minutes
CARD_BUSY = 15                  # graphics card use (%) at or above which it counts as busy
CARD_OTHERS = 500 * 1024 ** 2   # the most of the card's memory another program may hold
READINGS = 3                    # readings of the card's use...
READING_GAP = 15                # ...this many seconds apart (30 seconds in all)
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def night_open(now, forced: bool) -> bool:
    """Whether the night tidy-up may run at `now` (a datetime): between 01:00 and 06:00, or `forced`
    (--tidy-now, for the live check)."""
    return forced or NIGHT[0] <= now.hour < NIGHT[1]


def card_use() -> int | None:
    """The graphics card's use in % (the busiest card), from nvidia-smi; None without it."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=15, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode:
        return None
    try:
        return max(int(x.strip()) for x in out.stdout.splitlines() if x.strip())
    except ValueError:
        return None


def card_others() -> int | None:
    """Bytes of the card's memory held by the biggest program other than the model and the Windows desktop;
    None when it cannot be read."""
    try:
        users = (background.pc() or {}).get("card_users") or []
    except Exception:  # noqa: BLE001  unknown counts as busy
        return None
    return max((int(u.get("card") or 0) for u in users if u.get("name") != "Windows desktop"), default=0)


def card_quiet(read_use, read_others, sleep) -> bool:
    """FR-6: the card is not in use: READINGS readings READING_GAP seconds apart all below CARD_BUSY, and no
    other program holds more than CARD_OTHERS of its memory. Without a reading (no nvidia-smi) it is not."""
    for i in range(READINGS):
        if i:
            sleep(READING_GAP)
        use = read_use()
        if use is None or use >= CARD_BUSY:
            return False
    others = read_others()
    return others is not None and others <= CARD_OTHERS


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
