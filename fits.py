"""Spec 044: what fits this PC.

llmfit (github.com/AlexsJones/llmfit) is a program the owner installs. It reads the processor, the memory and the
graphics card and ranks the open models in its own list. This module asks it for the app's three kinds of work and
keeps the answer for an hour. The app only reads: `llmfit recommend` has no side effects, gets nothing from a chat
and nothing the page sends, and what comes back is cut and cleaned before the page sees it.
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

USES = (("everyday", "general"), ("coder", "coding"), ("thinker", "reasoning"))  # the app's list: llmfit's use case
PER_LIST = 5
KEEP = 3600.0   # seconds an answer is kept
AGAIN = 20.0    # seconds before "Check again", or a look after a failure, asks llmfit anew
WAIT = 30       # seconds one call may take (a call takes about five)
MOST = 10_000_000  # no PC has more of anything llmfit counts: a bigger number is not shown
NO_WINDOW = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW: no console flashes up under pythonw

log = logging.getLogger("ollama-chat")


class Failed(Exception):
    """llmfit could not be asked, or did not answer what was expected."""


def program() -> str | None:
    """Where llmfit is: in a folder of the PATH, or in the user's own tools folder.

    Only the program itself counts, not a script of the same name, and never one in the folder the app was started
    in or in a relative folder: Settings must not run a file that was merely put beside the app.
    """
    name = "llmfit.exe" if os.name == "nt" else "llmfit"
    here = os.path.normcase(os.path.abspath(os.getcwd()))
    folders = [f.strip('"') for f in os.environ.get("PATH", "").split(os.pathsep)]
    folders.append(os.path.join(os.path.expanduser("~"), ".local", "bin"))
    for folder in folders:
        if not os.path.isabs(folder) or os.path.normcase(os.path.abspath(folder)) == here:
            continue
        path = os.path.join(folder, name)
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def command(exe: str, use: str) -> list[str]:
    return [exe, "recommend", "--json", "--use-case", use, "--min-fit", "good", "-n", str(PER_LIST)]


def _end(child) -> None:
    """End the program and all it started. A helper of it that hangs must not keep the look waiting."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"], capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=10, creationflags=NO_WINDOW)
        else:
            child.kill()
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        child.communicate(timeout=3)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass  # something still holds its output: given up, never waited for without a limit


def ask(exe: str, use: str) -> dict:
    """One call of llmfit: its best models for one use case, as it says them."""
    try:
        child = subprocess.Popen(command(exe, use), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    except OSError as exc:
        raise Failed(type(exc).__name__) from exc
    try:
        out, _ = child.communicate(timeout=WAIT)
    except subprocess.TimeoutExpired as exc:
        _end(child)
        raise Failed(f"no answer in {WAIT} seconds") from exc
    if child.returncode != 0:
        raise Failed(f"llmfit ended with code {child.returncode}")
    try:
        data = json.loads(out.decode("utf-8"))
    except ValueError as exc:
        raise Failed("llmfit did not answer in JSON") from exc
    if not isinstance(data, dict):
        raise Failed("llmfit did not answer with a list of models")
    return data


# what a look uses; a test gives stand-ins
find, run, clock = program, ask, time.time

_lock = threading.Lock()
_kept: dict | None = None


def forget() -> None:
    global _kept
    with _lock:
        _kept = None


def _text(value, most: int) -> str:
    """Plain words from llmfit: one line, nothing that is not printable, cut to `most` characters."""
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", "".join(c if c.isprintable() else " " for c in value)).strip()[:most]


def _number(value, digits: int = 1) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= MOST:
        return None  # also NaN (no comparison holds), infinity, and an integer too big for a float
    return round(float(value), digits)


def _row(m) -> dict | None:
    if not isinstance(m, dict) or not isinstance(m.get("name"), str):
        return None
    by, slash, name = m["name"].partition("/")  # "uploader/model"
    if not slash:
        by, name = "", by
    name = _text(name, 80)
    if not name:
        return None
    size = _text(m.get("parameter_count"), 12)
    if not size and _number(m.get("params_b")):
        size = f"{_number(m['params_b'])}B"
    context, speed = _number(m.get("effective_context_length"), 0), _number(m.get("estimated_tps"), 0)
    return {"name": name, "by": _text(m.get("provider"), 40) or _text(by, 40), "size": size,
            "kind": _text(m.get("best_quant"), 20), "needs_gb": _number(m.get("memory_required_gb")),
            "context": int(context) if context else None, "speed": int(speed) if speed else None,
            "fit": _text(m.get("fit_label"), 20) or _text(m.get("fit_level"), 20),
            "where": _text(m.get("run_mode_label"), 20) or _text(m.get("run_mode"), 20),
            "here": m.get("installed") is True}


def _rows(data) -> list:
    models = data.get("models") if isinstance(data, dict) else None
    rows = [_row(m) for m in models] if isinstance(models, list) else []
    return [r for r in rows if r][:PER_LIST]


def _pc(data) -> dict | None:
    s = data.get("system") if isinstance(data, dict) else None
    if not isinstance(s, dict):
        return None
    cpu = re.sub(r"\s+\d+-Core Processor$", "", _text(s.get("cpu_name"), 60))
    return {"cpu": cpu, "ram_gb": _number(s.get("total_ram_gb")), "gpu": _text(s.get("gpu_name"), 60),
            "vram_gb": _number(s.get("gpu_vram_gb"))}


def _one(exe: str, use: str) -> dict | None:
    """One list and the PC as that call read it, or None when the call failed."""
    try:
        data = run(exe, use)
        if not isinstance(data, dict) or not isinstance(data.get("models"), list):
            raise Failed("llmfit did not answer with a list of models")
        return {"rows": _rows(data), "pc": _pc(data)}
    except Exception as exc:  # noqa: BLE001 - a list that could not be read is a failed list, never a broken page
        log.warning("llmfit, use case %s: %s", use, _text(str(exc), 200) or type(exc).__name__)
        return None


def _whole(kept: dict) -> bool:
    return not kept["error"] and all(rows is not None for rows in kept["lists"].values())


def look(fresh: bool = False) -> dict:
    """What llmfit says fits this PC: {"found", "error", "at", "pc", "lists"}, or {"found": False} without it.

    A list is its rows, or None when its call failed. Only a look in which every call answered is kept for the hour.
    """
    global _kept
    with _lock:  # a second asker waits for the first and gets the answer it made
        if _kept is not None:
            age = clock() - _kept["at"]
            if age < AGAIN or (age < KEEP and not fresh and _whole(_kept)):
                return _kept
        exe = find()
        if not exe:
            return {"found": False}
        with ThreadPoolExecutor(max_workers=len(USES)) as pool:
            answers = list(pool.map(lambda pair: _one(exe, pair[1]), USES))
        said = [a for a in answers if a]
        _kept = {"found": True, "error": "" if said else "llmfit did not answer",
                 "at": int(clock()),  # counted from the end: calls that ran out of time are not asked again at once
                 "pc": next((a["pc"] for a in said if a["pc"]), None),
                 "lists": {key: a["rows"] if a else None for (key, _use), a in zip(USES, answers)}}
        return _kept
