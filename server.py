#!/usr/bin/env python3
"""Ollama Chat - a small chat page for the Ollama models on this PC.

Start it with the "Ollama Chat" desktop shortcut (or: pythonw server.py).
It listens only on this computer (127.0.0.1) and keeps each chat as a JSON
file in the "chats" folder next to this file. Deleted chats are moved to
"chats/deleted", never erased. Nothing is sent to the internet, except what the owner
switches on: web search, and chats they give to the cloud model.

    pythonw server.py            start (or reuse) the server and open the window
    python  server.py --no-open  start the server only
    python  server.py --no-open --port 8771 --data-dir <folder>
                                 a separate test copy with its own chats and settings

What the assistant may do beyond chatting (files, web, commands) is in agent_tools.py.
"""
from __future__ import annotations

import argparse
import base64
import ctypes
import hashlib
import itertools
import http.client
import json
import logging
import logging.handlers
import math
import os
import re
import secrets
import select
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import access_center
import agent_tools
import background
import chat_memory
import pictures
import tidy
import doc_search
import engine
import fits
import free_pool
import learned
import helpers
import models as model_roles
import voice

APP_ID = "ollama-chat"
# Spec 038: the app's version, shown in Settings. The number is the newest spec in it; raise it (and PAGE_VERSION
# at the top of web/app.js, which must match) with every change that reaches the owner.
APP_VERSION = "46.1"
APP_DATE = "17 Dec 2026"
APP_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(APP_DIR, "web")

HOST = "127.0.0.1"
OLLAMA = "http://127.0.0.1:11434"
NUM_CTX = 16384  # measured on this PC: still fully on the GPU, same speed as Ollama's 4096 default
MAX_BODY = 64 * 1024 * 1024
CHAT_PATH = re.compile(r"^/api/chats/([a-z0-9]{8,32})(/restore|/model|/ready)?$")
CHAT_FILE = re.compile(r"^([a-z0-9]{8,32})\.json$")
CHAT_ID = re.compile(r"^[a-z0-9]{8,32}$")
COMMAND_PATH = re.compile(r"^/api/command/([0-9a-f]{32})(/stop)?$")
WEB_ASK_PATH = re.compile(r"^/api/web/([0-9a-f]{32})$")
LESSON_ASK_PATH = re.compile(r"^/api/lesson/([0-9a-f]{32})$")  # spec 034: Save / Don't save on a rule card
POOL_ASK_PATH = re.compile(r"^/api/pool/([0-9a-f]{32})$")  # spec 032: Send / Don't send on a free cloud card  # spec 010: the owner's answer to one web card
DOWNLOAD_PATH = re.compile(r"^/api/download/([0-9a-f]{32})(/stop)?$")  # spec 013: one download card

# Set by configure(): the port and the folder that holds chats and settings.
PORT = 8770
URL = ""
ALLOWED_HOSTS: set[str] = set()
ALLOWED_ORIGINS: set[str] = set()
DATA_DIR = APP_DIR
CHATS_DIR = ""
TRASH_DIR = ""


def configure(port: int, data_dir: str) -> None:
    global PORT, URL, ALLOWED_HOSTS, ALLOWED_ORIGINS, DATA_DIR, CHATS_DIR, TRASH_DIR
    PORT = port
    URL = f"http://{HOST}:{PORT}/"
    ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
    ALLOWED_ORIGINS = {f"http://{h}" for h in ALLOWED_HOSTS}
    DATA_DIR = os.path.abspath(data_dir)
    CHATS_DIR = os.path.join(DATA_DIR, "chats")
    TRASH_DIR = os.path.join(CHATS_DIR, "deleted")
    if "STORE" in globals():
        STORE.index = None  # spec 042: the list (and the fields only the server writes) of another folder
    agent_tools.configure(DATA_DIR)
    # spec 026; lambdas because this runs before those functions are defined
    chat_memory.configure(lambda chat_id: STORE.get(chat_id), lambda: _replying > 0)  # spec 039
    pictures.configure(DATA_DIR, lambda m: free_other_models(m), lambda: seer_model(),
                       lambda m: {"options": model_options(m), "keep_alive": keep_for(m)},  # spec 036
                       lambda m: not is_cloud(m) and "vision" in capabilities(m, m))  # never a cloud model
    # spec 043: a picture for a mode of Basalt is read by Basalt
    pictures.ROUTE = lambda m: (lambda payload, timeout: model_call(payload, timeout, kind="picture")) \
        if engine.is_mode(m) else None


configure(PORT, APP_DIR)

STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/access.css": ("access.css", "text/css; charset=utf-8"),
    "/budget.js": ("budget.js", "text/javascript; charset=utf-8"),  # how full a chat's memory is (spec 021)
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/theme.js": ("theme.js", "text/javascript; charset=utf-8"),  # spec 022: the owner's look, before the first paint
    "/icon.svg": ("icon.svg", "image/svg+xml"),
    # for "Add to Home Screen" on the phone
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
    "/icon-192.png": ("icon-192.png", "image/png"),
    "/icon-512.png": ("icon-512.png", "image/png"),
    "/apple-touch-icon.png": ("apple-touch-icon.png", "image/png"),
}
# The page may only load its own files and talk to this server.
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; "
    "connect-src 'self'; manifest-src 'self'; media-src 'self' blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)

log = logging.getLogger(APP_ID)
# Local calls must never go through a system proxy.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
DETACHED = 0x00000008 | 0x00000200 if os.name == "nt" else 0  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP


# ---------------------------------------------------------------- the two engines (spec 043)
#
# The app has two engines. Ollama runs the owner's models as before. Basalt runs one model, Qwen4, which the app
# offers as three modes with model names of their own (engine.py). Every request is routed by its model's name:
# a mode name goes to Basalt, any other name to Ollama. The "engine" setting decides which names the page is
# offered (status) and what a name of the other engine becomes (resolve_model).

BASALT = engine.Basalt()
MODE_CAPS = ["completion", "vision", "thinking", "tools"]
# each mode's name for the owner ("Qwen4 \u00b7 Coder"): the page names answers and notes with it, with either engine
MODE_TITLES = {engine.mode_name(role): engine.title(engine.mode_name(role)) for role in model_roles.ROLES}


def engine_kind(settings: dict | None = None) -> str:
    """The engine in use: "basalt" or "ollama"."""
    return (settings or agent_tools.load_settings())["engine"]


def basalt() -> "engine.Basalt":
    """Basalt with the owner's settings of this moment (its folder, model file and port)."""
    BASALT.configure(agent_tools.load_settings()["basalt"], DATA_DIR)
    BASALT.before_start = _free_ollama_models  # its model needs the card that Ollama's models hold
    return BASALT


def roles_now(settings: dict | None = None) -> dict:
    """Which model plays which part with the engine in use: Basalt's three modes (and the owner's cloud
    model), or the owner's models in Ollama."""
    settings = settings or agent_tools.load_settings()
    roles = settings["model_roles"]
    if engine_kind(settings) != "basalt":
        return roles
    out = {role: engine.mode_name(role) for role in model_roles.ROLES}
    if roles.get(model_roles.CLOUD):
        out[model_roles.CLOUD] = roles[model_roles.CLOUD]
    return out


def resolve_model(name: str, settings: dict | None = None) -> str:
    """The model that answers for `name` with the engine in use. A chat keeps the name of the model it was
    written with, and a page opened before the engine was switched still sends it: a name of the other engine
    becomes the model with the same part here (the Ollama Coder's chat goes on in Basalt's Coder mode)."""
    settings = settings or agent_tools.load_settings()
    roles = settings["model_roles"]
    if engine_kind(settings) == "basalt":
        if engine.is_mode(name) or model_roles.is_cloud_name(name) or (name and name == roles.get(model_roles.CLOUD)):
            return name
        role = model_roles.role_of(name, roles)
        return engine.mode_name(role if role in model_roles.ROLES else "everyday")
    role = engine.mode_of(name)
    return (roles.get(role) or roles.get("everyday") or name) if role else name


SPARE_WAIT = 20.0  # seconds Ollama gets to start when it is asked for a spare answer


def spare_model(mode: str) -> str:
    """Spec 046: the model in Ollama with the same part as this mode of Basalt's, for a message on which Basalt
    froze twice; '' if there is none. Only a model Ollama lists as installed on this PC, never a cloud one.
    Ollama is started if it is not running."""
    roles = agent_tools.load_settings()["model_roles"]
    name = roles.get(engine.mode_of(mode)) or ""
    if not name or model_roles.is_cloud_name(name) or name == roles.get(model_roles.CLOUD):
        return ""
    until, started = time.monotonic() + SPARE_WAIT, False
    while True:
        try:
            listed = ollama("api/tags").get("models", [])
            break
        except (OSError, ValueError):
            if not started:
                start_ollama()
                started = True
            if time.monotonic() > until:
                return ""
            time.sleep(0.5)
    for m in listed:
        _sizes[m.get("name") or m.get("model") or ""] = m.get("size") or 0  # its room and how long it stays loaded
    return name if _sizes.get(name, 0) >= MIN_LOCAL_BYTES else ""


def model_call(payload: dict, timeout: float = 600, stop=None, kind: str = "chat") -> dict:
    """One request to a model on this PC that is answered whole, in the shape of Ollama's reply, by the
    engine that has the model. `stop()`: the caller gives up (Basalt only). `kind`: what the request is for,
    for the log of freezes."""
    if engine.is_mode(payload.get("model")):
        return basalt().chat(payload, timeout, stop, kind)
    return ollama("api/chat", payload, timeout=timeout)


# ---------------------------------------------------------------- Ollama

def ollama(path: str, payload: dict | None = None, timeout: float = 5.0) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data else {}
    req = urllib.request.Request(f"{OLLAMA}/{path}", data=data, headers=headers)
    with OPENER.open(req, timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8"))


_caps: dict[str, list[str]] = {}
_levels: dict[str, tuple[list[str], str]] = {}  # spec 029: a model's thinking levels and its default one
_start_tried: float | None = None


def capabilities(name: str, key: str) -> list[str]:
    if engine.is_mode(name):
        return MODE_CAPS  # spec 043: Basalt's one model sees, thinks and uses tools in every mode
    if key not in _caps:
        try:
            shown = ollama("api/show", {"model": name})
        except (OSError, ValueError):
            return []
        _caps[key] = shown.get("capabilities") or []
        thinking = shown.get("thinking") if isinstance(shown.get("thinking"), dict) else {}
        values = [v for v in thinking.get("values") or [] if isinstance(v, str)]
        default = thinking.get("default") if isinstance(thinking.get("default"), str) else ""
        _levels[key] = _levels[name] = (values, default if default in values else "")
    return _caps[key]


def think_levels(name: str) -> tuple[list[str], str]:
    """Spec 029: the thinking levels a model on this PC offers ("low" to "max" for Qwen4) and its default one;
    ([], "") for a model that only thinks or does not. Known once its capabilities were asked for."""
    if engine.is_mode(name):
        return engine.LEVELS, engine.THINK[engine.mode_of(name)][1]
    if name not in _levels:
        capabilities(name, name)
    return _levels.get(name, ([], ""))


NO_WINDOW = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW: no console flashes up under pythonw
SETTLE_SECONDS = 90  # how long Ollama's own files must have been still before the app starts it
_waiting_for_install = False


def ollama_home() -> str:
    return os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama")


def _running(image: str) -> bool:
    """A program with this name is running (the name may end in *). False when that cannot be told."""
    if os.name != "nt":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + image, "/FO", "CSV", "/NH"], capture_output=True,
                             text=True, timeout=10, creationflags=NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return out.lstrip().startswith('"')  # one line per program found; otherwise a sentence saying there is none


def installing(now: float | None = None) -> bool:
    """Ollama's own update is being installed right now.

    Ollama updates itself: its installer closes it, copies about 3 GB of files for a minute and starts it
    again. On 10 Dec 2026 this app saw Ollama gone and started it 20 seconds into that minute. Ollama came up
    before its graphics-card files were there, found no graphics card and ran every model on the processor
    until it was restarted. So: while the installer runs, or Ollama's files changed a moment ago, wait.
    """
    newest = 0.0
    try:
        with os.scandir(os.path.join(ollama_home(), "lib", "ollama")) as entries:
            for entry in entries:
                info = entry.stat()
                newest = max(newest, info.st_mtime, info.st_ctime)
    except OSError:
        newest = 0.0  # no such folder: nothing of Ollama's is being copied there
    if newest and (time.time() if now is None else now) - newest < SETTLE_SECONDS:
        return True
    return _running("OllamaSetup*")


def start_ollama() -> bool:
    """Start Ollama if it is installed. Tries at most once a minute, and never while its update installs."""
    global _start_tried, _waiting_for_install
    now = time.monotonic()
    if _start_tried is not None and now - _start_tried < 60:
        return True
    base = ollama_home()
    if installing():
        if not _waiting_for_install:
            log.info("Ollama is installing an update: waiting for it instead of starting Ollama")
        _waiting_for_install = True
        return True  # its installer starts it; this is looked at again at the next check
    _waiting_for_install = False
    for exe, args in ((os.path.join(base, "ollama app.exe"), []), (os.path.join(base, "ollama.exe"), ["serve"])):
        if not os.path.isfile(exe):
            continue
        try:
            subprocess.Popen(
                [exe, *args], creationflags=DETACHED, close_fds=True,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            log.warning("could not start %s: %s", exe, exc)
            continue
        _start_tried = now
        log.info("started %s", exe)
        return True
    return False


ENGINE_LOG = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Ollama", "server.log")
_COMPUTE = re.compile(r'msg="inference compute".*?\blibrary=(\w+)')
_card: bool | None = None


def engine_found(path: str | None = None) -> str:
    """What Ollama found to run models on when it started: "card", "processor", or "" while that is not known.

    Read from the top of Ollama's own log: it writes one "inference compute" line for each graphics card it
    will use, or a single one for the processor. Ollama starts a new log each time it starts.
    """
    try:
        with open(path or ENGINE_LOG, "r", encoding="utf-8", errors="replace") as f:
            head = f.read(64 * 1024)
    except OSError:
        return ""
    found = _COMPUTE.findall(head)
    if not found:
        return ""
    return "processor" if all(lib.lower() == "cpu" for lib in found) else "card"


_CARD_TOTAL = re.compile(r'msg="inference compute" id=(\S+).*?\blibrary=(\w+).*?\btotal="([\d.]+) GiB"')


def card_bytes(path: str | None = None) -> int:
    """The memory of the graphics cards Ollama runs models on, in bytes, from the same lines of its log
    (`total="11.9 GiB"`); 0 while that is not known. A model that needs more than this can never be on the
    card as a whole, whatever else is running."""
    try:
        with open(path or ENGINE_LOG, "r", encoding="utf-8", errors="replace") as f:
            head = f.read(64 * 1024)
    except OSError:
        return 0
    cards = {card: int(float(total) * 1024 ** 3) for card, lib, total in _CARD_TOTAL.findall(head) if lib.lower() != "cpu"}
    return sum(cards.values())  # each card once, however often the log names it


def has_card() -> bool:
    """This PC has an NVIDIA graphics card with its driver (the driver brings the nvidia-smi program)."""
    global _card
    if _card is None:
        _card = shutil.which("nvidia-smi") is not None
    return _card


def card_state() -> str:
    """"lost": the PC has a graphics card, but Ollama started without it and runs every model on the
    processor, many times slower. "" when all is well, or when it cannot be told."""
    return "lost" if has_card() and engine_found() == "processor" else ""


def restart_ollama() -> dict:
    """Stop Ollama (its window app, its server, and the models that server started) and start it again, so it
    looks for the graphics card afresh. Another program's model server is left alone."""
    global _start_tried
    if os.name != "nt":
        return {"ok": False, "error": "Restarting Ollama from the app works on Windows only."}
    if installing():
        return {"ok": False, "error": "Ollama is updating itself right now. Wait a minute, then try again."}
    log.info("restarting Ollama at the owner's request")
    for image in ("ollama app.exe", "ollama.exe"):
        try:  # /T: with everything it started, so no model of its own stays behind in memory
            subprocess.run(["taskkill", "/IM", image, "/F", "/T"], capture_output=True, timeout=20, creationflags=NO_WINDOW)
        except (OSError, subprocess.SubprocessError) as exc:
            log.warning("could not stop %s: %s", image, exc)
    time.sleep(2)
    _start_tried = None
    if not start_ollama():
        return {"ok": False, "error": "Ollama was stopped but could not be started. Open Ollama from the Start menu."}
    return {"ok": True}


def status() -> dict:
    settings = agent_tools.load_settings()
    if engine_kind(settings) == "basalt":
        return basalt_status(settings)
    # spec 043: which engine this is, and what a chat's model of the other engine is called here
    same = {"kind": "ollama", "engine_name": "Ollama", "titles": MODE_TITLES,
            "aliases": {engine.mode_name(role): settings["model_roles"][role] for role in model_roles.ROLES
                        if settings["model_roles"].get(role)}}
    try:
        version = ollama("api/version", timeout=2.5).get("version", "")
    except (OSError, ValueError):
        return dict({"engine": "starting" if start_ollama() else "down", "models": [], "loaded": {},
                     "waking": warming(), "app": APP_VERSION, "app_date": APP_DATE}, **same)
    models: list[dict] = []
    loaded: dict[str, int] = {}
    on_card: dict[str, int] = {}  # each loaded chat model: how many percent of it sits on the graphics card
    too_big: list[str] = []       # those of them that need more memory than the card has
    card = card_bytes()
    roles = settings["model_roles"]
    try:
        for m in ollama("api/tags").get("models", []):
            name = m.get("name") or m.get("model")
            if not name:
                continue
            caps = capabilities(name, m.get("digest") or name)
            if caps and "completion" not in caps:
                continue  # not a chat model (the search model, for example)
            _sizes[name] = m.get("size") or 0
            role = model_roles.role_of(name, roles)
            models.append({
                "name": name,
                "vision": "vision" in caps,
                "thinking": "thinking" in caps,
                "size": (m.get("details") or {}).get("parameter_size", ""),
                "gb": round((m.get("size") or 0) / 1e9, 1),
                "role": role,
                "label": model_roles.LABELS.get(role, ""),
                "hint": model_roles.HINTS.get(role, ""),
                # the room this model gets for a chat: the page keeps every request inside it (spec 021)
                "ctx": model_roles.context_for(m.get("size") or 0, name),
                "keep": model_roles.keep_minutes(m.get("size") or 0),  # minutes it stays loaded (spec 029)
                # spec 029: how long it may think, for a model that offers levels; the page offers them
                "levels": think_levels(name)[0], "level": think_levels(name)[1],
            })
        for m in ollama("api/ps").get("models", []):
            name = m.get("name") or m.get("model")
            if name:
                loaded[name] = m.get("context_length") or 0
                size = m.get("size") or 0
                caps = capabilities(name, m.get("digest") or name)
                if size and not (caps and "completion" not in caps):
                    # Under 100, part of the model runs on the processor and answers come several times slower.
                    on_card[name] = round(100 * min(m.get("size_vram") or 0, size) / size)
                    if card and size > card:
                        too_big.append(name)  # closing other programs would not bring it onto the card
    except (OSError, ValueError) as exc:
        log.warning("status: %s", exc)
    # The model new chats start with. Without this the newest installed model would win, even one
    # that is too large for the graphics card and therefore slow.
    names = [m["name"] for m in models]
    wanted = settings["default_model"] or roles.get("everyday", "")
    default = wanted if wanted in names and not model_roles.is_cloud_name(wanted) else ""
    auto = len(model_roles.available(roles, names)) >= 2  # Auto needs a choice to make
    cloud = cloud_state(settings)
    if cloud["model"] and models:
        # One model on Ollama's servers, last in the list and never the default. `ready`: this PC is signed in.
        models.append({
            "name": cloud["model"], "vision": "vision" in cloud["caps"], "thinking": "thinking" in cloud["caps"],
            "size": "", "gb": 0, "role": model_roles.CLOUD, "label": model_roles.LABELS[model_roles.CLOUD],
            "hint": model_roles.HINTS[model_roles.CLOUD], "cloud": True, "ready": cloud["signed_in"] is True,
            # Its room: without one the page took 4,096 and summarised a cloud chat after nearly every reply.
            "ctx": cloud["ctx"],
        })
    return dict({"engine": "up", "version": version, "models": models, "loaded": loaded, "default": default,
                 "auto": auto, "card": card_state(), "on_card": on_card, "too_big": too_big, "waking": warming(),
                 "app": APP_VERSION, "app_date": APP_DATE}, **same)


_ollama_looked = 0.0  # when Ollama was last looked for while Basalt answers the chats


def keep_ollama_up() -> None:
    """Spec 043 FR-14: document search, recall and the cloud model still go to Ollama while Basalt answers the
    chats. Once a minute it is looked for, and started when it does not run (as status() does with Ollama)."""
    global _ollama_looked
    if time.monotonic() - _ollama_looked < 60:
        return
    _ollama_looked = time.monotonic()
    try:
        ollama("api/version", timeout=1.5)
    except (OSError, ValueError):
        start_ollama()


def basalt_status(settings: dict) -> dict:
    """status() with Basalt: its one model as three modes. The engine is the app's own child, so its state is
    the app's own knowledge and nothing is asked of it. Looking at the status starts nothing."""
    b = basalt()
    problem = b.problem()
    ready = not problem and b.ready()
    state = b.state()
    roles = settings["model_roles"]
    try:
        gb = round(os.path.getsize(settings["basalt"]["model"]) / 1e9, 1)
    except OSError:
        gb = 0
    models = [{
        "name": engine.mode_name(role), "title": engine.title(engine.mode_name(role)),
        "vision": True, "thinking": True,
        "think": engine.THINK[role][0],  # whether this mode thinks unless the owner says otherwise
        "size": "", "gb": gb, "role": role,
        "label": model_roles.LABELS.get(role, ""), "hint": model_roles.HINTS.get(role, ""),
        "ctx": engine.ROOM, "keep": engine.KEEP_MINUTES,
        "levels": engine.LEVELS, "level": engine.THINK[role][1],
    } for role in model_roles.ROLES]
    names = [m["name"] for m in models]
    # The model new chats start with: the saved one keeps its part (the Coder stays the Coder), else Everyday.
    default = resolve_model(settings["default_model"], settings) if settings["default_model"] else ""
    if default not in names:
        default = engine.mode_name("everyday")
    cloud = cloud_state(settings)
    if cloud["model"]:
        models.append({
            "name": cloud["model"], "vision": "vision" in cloud["caps"], "thinking": "thinking" in cloud["caps"],
            "size": "", "gb": 0, "role": model_roles.CLOUD, "label": model_roles.LABELS[model_roles.CLOUD],
            "hint": model_roles.HINTS[model_roles.CLOUD], "cloud": True, "ready": cloud["signed_in"] is True,
            "ctx": cloud["ctx"],
        })
    keep_ollama_up()
    return {"engine": "down" if problem else "up", "version": "", "models": models,
            "loaded": {name: engine.ROOM for name in names} if ready else {}, "default": default, "auto": True,
            "card": "", "on_card": {name: 100 for name in names} if ready else {}, "too_big": [],
            "waking": warming(), "app": APP_VERSION, "app_date": APP_DATE,
            "kind": "basalt", "engine_name": "Basalt", "titles": MODE_TITLES,
            "aliases": {roles[role]: engine.mode_name(role) for role in model_roles.ROLES if roles.get(role)},
            # stopped, starting (with percent) or ready; the note says why it is down or why a start failed
            "engine_state": state["state"], "engine_percent": state["percent"],
            "engine_note": problem or state["note"],
            # 43.3: the PC's free memory for the line under the model's name; None when there is nothing to say
            "free": None if problem else b.memory()}


def low_memory(exc: "engine.LowMemory") -> dict:
    """FR-7: what the owner is told when the model cannot start for lack of memory: how much is free and the
    three programs that hold the most. The page offers "Start anyway"."""
    most = sorted(((background.pc() or {}).get("programs") or []), key=lambda p: p.get("mem") or 0, reverse=True)[:3]
    return {"error": str(exc), "code": "low_memory", "free_gb": exc.free_gb,
            "programs": [{"name": p.get("name"), "mem": p.get("mem")} for p in most]}


def start_engine(force: bool = False) -> tuple[int, dict]:
    """Start Basalt at the owner's word (the page's "Start anyway", a restart), in the background. Answers when
    the start is under way or has failed, so the page's next request finds the engine starting. `force`: start
    although little memory is free. (status code, answer)."""
    if engine_kind() != "basalt":
        return 409, {"ok": False, "error": "The engine in use is Ollama."}
    b = basalt()
    failed: list[OSError] = []
    done = threading.Event()

    def run() -> None:
        try:
            b.ensure(force=force)
        except OSError as exc:
            failed.append(exc)
        finally:
            done.set()

    threading.Thread(target=run, name="engine-start", daemon=True).start()
    until = time.monotonic() + 10
    while not done.is_set() and b.state()["state"] == "stopped" and time.monotonic() < until:
        time.sleep(0.02)
    if failed and isinstance(failed[0], engine.LowMemory):
        return 503, low_memory(failed[0])
    if failed:
        log.warning("Basalt could not be started: %s", failed[0])
        return 502, {"ok": False, "error": str(failed[0]), "code": "engine_down"}
    return 200, {"ok": True, "state": b.state()["state"]}


_sizes: dict[str, int] = {}  # model name -> bytes on disk, learned from Ollama's list


def installed_chat_models() -> list[str]:
    if engine_kind() == "basalt":
        return [engine.mode_name(role) for role in model_roles.ROLES]  # spec 043: the one model's modes
    if not _sizes:
        status()
    return [name for name in _sizes if not is_cloud(name)]


# ---------------------------------------------------------------- the cloud model

MIN_LOCAL_BYTES = 100 * 1024 ** 2  # a model on this PC is at least this large on disk; a pointer to a cloud model is not
CLOUD_FRESH = 600                  # seconds a "signed in" answer is trusted
CLOUD_RETRY = 30                   # seconds before asking again while signed out or not reachable
_cloud_lock = threading.Lock()
_signin = {"at": 0.0, "signed_in": None, "url": "", "busy": False}
_cloud_models: dict[str, dict] = {}  # cloud model name -> {"caps": [...], "think": values or None}


class Refused(Exception):
    """This request is not passed on to a model. str() is a sentence for the owner."""


def is_cloud(name: str) -> bool:
    """True unless Ollama lists this model as installed on this PC: then its chat is answered somewhere else."""
    if engine.is_mode(name):
        return False  # spec 043: a mode of the model Basalt runs on this PC
    if model_roles.is_cloud_name(name):
        return True
    settings = agent_tools.load_settings()
    if engine_kind(settings) == "basalt":
        # Ollama's list is not read while Basalt answers: the cloud model is the one the owner set as such
        return bool(name) and name == settings["model_roles"].get(model_roles.CLOUD)
    if not _sizes:
        status()
    return bool(_sizes) and _sizes.get(name, 0) < MIN_LOCAL_BYTES


def check_cloud(settings: dict | None = None) -> dict:
    """Ask Ollama whether this PC is signed in and what the owner's cloud model can do. This uses the internet."""
    settings = settings or agent_tools.load_settings()
    model = settings["model_roles"].get(model_roles.CLOUD, "") if settings["cloud_on"] else ""
    signed_in, url = None, ""
    try:
        if model:
            req = urllib.request.Request(f"{OLLAMA}/api/me", data=b"{}", headers={"Content-Type": "application/json"})
            try:
                with OPENER.open(req, timeout=8) as res:
                    res.read()
                signed_in = True
            except urllib.error.HTTPError as exc:
                if exc.code == 401:
                    signed_in = False
                    try:
                        link = json.loads(exc.read().decode("utf-8")).get("signin_url")
                    except (ValueError, OSError):
                        link = ""
                    if isinstance(link, str) and link.startswith("https://ollama.com/"):
                        url = link  # the page shows it as a link: only ever Ollama's own site
            except (OSError, ValueError):
                pass  # no internet, or Ollama is not running: not known
            if model not in _cloud_models:
                try:
                    shown = ollama("api/show", {"model": model}, timeout=8)
                    thinking = shown.get("thinking")
                    info = shown.get("model_info") if isinstance(shown.get("model_info"), dict) else {}
                    rooms = [v for k, v in info.items() if k.endswith("context_length")
                             and isinstance(v, int) and not isinstance(v, bool) and v >= 4096]
                    _cloud_models[model] = {"caps": shown.get("capabilities") or [],
                                            "think": thinking.get("values") if isinstance(thinking, dict) else None,
                                            "ctx": max(rooms) if rooms else 0}
                except (OSError, ValueError):
                    pass
    finally:
        with _cloud_lock:
            _signin.update(at=time.monotonic(), signed_in=signed_in, url=url, busy=False)
    return cloud_state(settings)


def cloud_state(settings: dict | None = None) -> dict:
    """What is known about the cloud model, without waiting: an old answer starts a new check in the background,
    so a chat with a model on this PC never waits for the internet."""
    settings = settings or agent_tools.load_settings()
    model = settings["model_roles"].get(model_roles.CLOUD, "") if settings["cloud_on"] else ""
    with _cloud_lock:
        age = time.monotonic() - _signin["at"]
        stale = _signin["at"] == 0 or age > (CLOUD_FRESH if _signin["signed_in"] else CLOUD_RETRY)
        if model and stale and not _signin["busy"]:
            _signin["busy"] = True
            threading.Thread(target=check_cloud, daemon=True).start()
        known = _cloud_models.get(model, {})
        return {"model": model, "signed_in": _signin["signed_in"] if model else None, "signin_url": _signin["url"],
                "caps": known.get("caps", []), "think": known.get("think"),
                "ctx": known.get("ctx") or model_roles.CLOUD_CTX}


def cloud_refusal(model: str, settings: dict, messages) -> str:
    """'' if this cloud model may answer this chat, else the sentence that says why not."""
    if not settings["cloud_on"]:
        return "The cloud model is switched off in Access. Pick a model that runs on this PC."
    if model != settings["model_roles"].get(model_roles.CLOUD):
        return "That model is not on this PC, and it is not the cloud model set for this app. Pick a model from the list."
    why = agent_tools.cloud_block(settings, messages)
    if why:
        return (agent_tools.CLOUD_REASONS[why] + " Pick a model that runs on this PC for it, "
                "or start a new chat for the cloud model.")
    return ""


def keep_for(model: str) -> str:
    """How long Ollama keeps `model` loaded after a request, as Ollama writes it ("30m"). Spec 029."""
    if engine.is_mode(model):
        return f"{engine.KEEP_MINUTES}m"  # Basalt is stopped by the app itself after that long (BASALT.tick)
    return f"{model_roles.keep_minutes(_sizes.get(model))}m"


def unload_all() -> list[str]:
    """Spec 029, "Unload now": every chat model leaves the graphics card and memory. Returns their names."""
    stop_warm()
    gone = [engine.TITLE] if BASALT.stop("the owner pressed Unload") else []  # spec 043
    try:
        running = [m.get("name") or m.get("model") for m in ollama("api/ps", timeout=3).get("models", [])]
    except (OSError, ValueError):
        return gone
    _free_ollama_models("")  # "" is no model's name: all of them go (the small search model stays)
    return gone + [n for n in running if n]


def room_for(model: str) -> int:
    """The room (context length) a request to this model on this PC gets. The page reads it from status()."""
    if engine.is_mode(model):
        return engine.ROOM
    return model_roles.context_for(_sizes.get(model), model)


def model_options(model: str, **more) -> dict:
    """The options of every request to a model on this PC: its room and, for some, the read batch (spec 036).
    They must be the same in each request (a chat, a wake-up, a summary, a helper): Ollama loads the model
    again when they differ."""
    options = {"num_ctx": room_for(model)}
    batch = model_roles.batch_for(model)
    if batch:
        options["num_batch"] = batch
    options.update(more)
    return options


def seer_model() -> str:
    """Spec 026: the model on this PC that looks at pictures for a model that cannot: the Everyday model if it
    can see, otherwise the smallest installed one that can. '' if none can."""
    if engine_kind() == "basalt":
        return engine.mode_name("everyday")  # spec 043 FR-9: the one model reads pictures itself
    try:
        installed = [(m.get("name") or m.get("model"), m.get("size") or 0, m.get("digest") or "")
                     for m in ollama("api/tags").get("models", [])]
    except (OSError, ValueError):
        return ""
    sees = [(size, name) for name, size, digest in installed
            if name and not is_cloud(name) and "vision" in capabilities(name, digest or name)]
    everyday = agent_tools.load_settings()["model_roles"].get("everyday") or ""
    if any(name == everyday for _, name in sees):
        return everyday
    return min(sees)[1] if sees else ""


def sees(model: str) -> bool:
    return is_cloud(model) or "vision" in capabilities(model, model)


def describe_pictures(payload: dict, new: bool = True) -> bool:
    """Spec 026: for a model that cannot see, each message's pictures become a description by the picture reader.
    `new`: describe pictures not described yet (slow: a model is loaded); otherwise only use descriptions already
    made, and say False if one is missing. A picture that cannot be described becomes a note saying so."""
    model = payload.get("model") or ""
    if sees(model):
        return True
    seer = None
    for m in payload.get("messages", []):
        images = m.get("images")
        if not images:
            continue
        text = pictures.cached(images)
        if text is None:
            if not new:
                return False
            if seer is None:
                seer = seer_model()
            try:
                text = pictures.describe(images, seer)
            except pictures.PictureError as exc:
                text = None
                note = f"[The user attached {len(images)} picture(s), but they could not be described: {exc}]"
        if text is not None:
            note = (f"[The user attached {len(images)} picture(s). You cannot see pictures, so the app's picture "
                    f"reader looked at {'them' if len(images) > 1 else 'it'} for you and wrote this:]\n{text}\n"
                    "[End of the description.]")
        m["content"] = (m.get("content") or "") + "\n\n" + note
        del m["images"]
    return True


def free_other_models(model: str) -> None:
    """Keep one chat model in memory: unload the others, so this one gets the whole graphics card. Spec 043:
    the two engines never hold the card together. A model of Ollama's is about to be asked: Basalt is stopped.
    A mode of Basalt's: Ollama's models go when Basalt starts (BASALT.before_start), so nothing is asked of
    Ollama while Basalt already runs."""
    if engine.is_mode(model):
        return
    BASALT.stop("a model in Ollama was asked")
    _free_ollama_models(model)


def _free_ollama_models(model: str = "") -> None:
    """Unload Ollama's chat models other than `model` ('' = all of them)."""
    try:
        running = ollama("api/ps", timeout=3).get("models", [])
    except (OSError, ValueError):
        return
    for m in running:
        name = m.get("name") or m.get("model")
        if not name or name == model:
            continue
        caps = capabilities(name, m.get("digest") or name)
        if caps and "completion" not in caps:
            continue  # the search model is small and runs on the processor: it stays
        try:
            ollama("api/generate", {"model": name, "keep_alive": 0}, timeout=30)
            log.info("unloaded %s to make room for %s", name, model)
        except (OSError, ValueError) as exc:
            log.warning("could not unload %s: %s", name, exc)


# ---------------------------------------------------------------- waking the model while the owner types (spec 021)
#
# As soon as the owner starts to write, the page asks for the model to be loaded and to read the chat so far.
# The request that follows starts with exactly what the wake-up read, so the engine keeps it and goes on from
# there. Measured 11 Dec 2026, chat of 18,800 tokens after a rest, seconds to the first word without and with:
# Everyday 9.2 to 20.1 / 0.2, Coder 7.1 to 11.4 / 0.1, Thinker 16.4 to 39.4 / 0.2. A new chat: 3 to 4 / 0.1 to 0.5.

_warm_lock = threading.Lock()
_warm_state = {"model": "", "stop": None}
_replying = 0  # chat and summary requests running right now


def warm_payload(data, blank: bool = False, remote: bool = False) -> dict | None:
    """The request that wakes the model: the chat's next request up to where the owner's new message will
    start, which writes one token and is not streamed. None if `data` is not a valid chat.

    Nothing follows the chat so far. Some models (Qwen4, Big thinker) can only go back to points the engine
    saved now and then, the last one just before the end of what it read; an empty message of the owner at the
    end made the real request start before that point and read up to 2,048 tokens again (measured 11 Dec
    2026: 9.6 s on Qwen4). `blank`: with an empty message of the owner after all, for a new chat of a model
    that refuses a chat without one ("no user query found"). `remote`: the page is the phone, which gets fewer
    tools; the wake-up must have the same ones as the real request, or that one reads the whole chat again
    (code review, 12 Dec 2026: every phone message did)."""
    if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
        return None
    ask = dict(data, messages=data["messages"] + ([{"role": "user", "content": ""}] if blank else []))
    ask["tools"] = data.get("tools") is True
    try:
        payload = chat_payload(ask, remote=remote)
    except Refused:
        return None
    if payload is None or "options" not in payload:  # a cloud model has no room here: it is never woken
        return None
    if not describe_pictures(payload, new=False):  # spec 026: a picture not described yet is described on send
        return None
    payload["stream"] = False
    payload["options"]["num_predict"] = 1
    return payload


def _warm_call(payload: dict, stop: threading.Event) -> bool:
    """Send the wake-up to Ollama and wait for it; given up as soon as `stop` is set (closing the connection
    makes Ollama stop reading). True if Ollama answered it."""
    if engine.is_mode(payload["model"]):
        # spec 043: with Basalt the wake-up also starts the engine (about 15 seconds) before the chat is read
        try:
            model_call(payload, 600, stop.is_set, kind="wake-up")
            return True
        except OSError as exc:
            if not isinstance(exc, engine.Stopped):
                log.info("could not wake %s: %s", payload["model"], exc)
            return False
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=600)
    try:
        conn.request("POST", "/api/chat", json.dumps(payload).encode("utf-8"), {"Content-Type": "application/json"})
        conn.sock.settimeout(0.25)
        deadline = time.monotonic() + 600
        while time.monotonic() < deadline:
            if stop.is_set():
                return False
            try:
                res = conn.getresponse()
            except socket.timeout:
                continue
            res.read()
            if res.status != 200:
                log.info("waking %s: Ollama answered %s", payload["model"], res.status)
            return res.status == 200
    except (OSError, http.client.HTTPException) as exc:
        log.info("could not wake %s: %s", payload["model"], exc)
    finally:
        conn.close()
    return False


def warming() -> str:
    """The model being woken right now, or ''."""
    with _warm_lock:
        return _warm_state["model"]


def stop_warm(unless: str = "") -> None:
    """Give up the wake-up, unless it is for `unless`: a reply by that model simply comes after it in Ollama's
    queue and finds the chat read already. Another model would wait for it for nothing."""
    with _warm_lock:
        if _warm_state["stop"] is not None and _warm_state["model"] != unless:
            _warm_state["stop"].set()


class replying:
    """Around a chat or summary request: no wake-up starts meanwhile."""

    def __enter__(self):
        global _replying
        with _warm_lock:
            _replying += 1

    def __exit__(self, *exc):
        global _replying
        with _warm_lock:
            _replying -= 1


# ---------------------------------------------------------------- spec 042: when the app was last asked something

_asked_at = time.monotonic()  # the app's start counts as being asked
NOT_ASKING = ("/api/ping", "/api/warm")  # a wake-up is not the owner asking for anything yet
READY_IDLE = 60       # FR-2: seconds without a request before a ready note is written


def mark_asked() -> None:
    global _asked_at
    _asked_at = time.monotonic()


def idle_seconds() -> float:
    """Seconds since the app was last asked something (polls of the page are not counted)."""
    return time.monotonic() - _asked_at


def asking(command: str, path: str) -> bool:
    """Whether a request counts as the owner using the app: anything but a GET (the page polls with those)
    except opening a chat, and anything but a ping or a wake-up."""
    if path in NOT_ASKING:
        return False
    if command == "GET":
        m = CHAT_PATH.match(path)
        return bool(m and not m.group(2))
    return True


def loaded_models() -> list[str]:
    """The chat models Ollama has loaded right now (not the small search model). With Basalt: the three modes
    of its model while it is loaded (the app's own knowledge, spec 043 FR-11)."""
    if engine_kind() == "basalt":
        return [engine.mode_name(role) for role in model_roles.ROLES] if BASALT.ready() else []
    try:
        running = ollama("api/ps", timeout=3).get("models", [])
    except (OSError, ValueError):
        return []
    out = []
    for m in running:
        name = m.get("name") or m.get("model")
        caps = capabilities(name, m.get("digest") or name) if name else []
        if name and not (caps and "completion" not in caps):
            out.append(name)
    return out


def ready_due(chat: dict) -> bool:
    """Spec 042 FR-2: a chat with a summary whose ready note is missing or READY_AFTER messages old."""
    s = chat.get("summary")
    if not (isinstance(s, dict) and s.get("text")):
        return False
    ready = clean_ready(chat.get("ready"), chat.get("messages") or [])
    return not ready or len(chat.get("messages") or []) - ready["upto"] >= READY_AFTER


def ready_tick() -> str:
    """Spec 042 FR-2: write one ready note when it costs nothing: no reply runs, nothing was asked for
    READY_IDLE seconds, and the note model of the chat is loaded already (never loaded or unloaded for it). A
    reply that starts, or anything asked, stops it before its next request; then nothing is kept. Returns the
    chat's id, or ''."""
    if _replying or idle_seconds() < READY_IDLE:
        return ""
    candidates = STORE.due()
    if not candidates:
        return ""
    loaded = loaded_models()
    if not loaded:
        return ""
    for cid in candidates:
        chat = STORE.get(cid)
        if not chat or not ready_due(chat) or note_model(chat.get("model") or "") not in loaded:
            continue
        began = _asked_at
        out = write_note(chat, lambda: _replying > 0 or _asked_at != began, quiet=True)
        if "error" in out:
            log.info("ready note for %s stopped: %s", cid, out["error"])
            return ""
        log.info("wrote a ready note for %s with %s", cid, out["model"])
        return cid
    return ""


# ---------------------------------------------------------------- spec 042 FR-6: the night tidy-up

_night_on = ""          # the date of the last night tidy-up: once a night
_card_next = None       # after a busy graphics card, the card is read again from this time
FORCE_NIGHT = False     # --tidy-now: the window is open whatever the hour (the live check)
CARD_AGAIN = timedelta(minutes=5)


def night_summary(chat_id: str, stop, used: set | None = None) -> bool:
    """A fresh summary of what a chat's summary stands for, written by the note model (it may load it: this is
    night work). It replaces the summary only when it keeps more fact lines and the chat did not change
    meanwhile; the old one stays in `night` for Undo. A chat tidied already, or one whose tidy-up was undone,
    is left alone. `used` collects the models asked, to unload them at the end."""
    chat = STORE.get(chat_id)
    s = chat.get("summary") if chat else None
    if not s:
        return False
    night = chat.get("night")
    if night and s in (night["new"], night["old"]):
        return False
    upto = s["upto"]
    lines = _talk_lines(chat["messages"][:upto])
    if not lines:
        return False
    out = _summarise(lines, note_model(chat.get("model") or ""), "", SUMMARY_PROMPT, gone=stop)
    if "error" in out:
        log.info("night summary of %s: %s", chat_id, out["error"])
        return False
    if used is not None:
        used.add(out["model"])
    facts = chat_memory.fact_lines(chat, upto=upto)
    before, after = chat_memory.kept_facts(s["text"], facts), chat_memory.kept_facts(out["summary"], facts)
    if after <= before:
        log.info("night summary of %s kept %d fact lines, the old one %d: left as it was", chat_id, after, before)
        return False
    new = {"text": out["summary"].strip()[:SUMMARY_CHARS], "upto": upto}
    n, updated = len(chat["messages"]), chat.get("updated")

    def change(c):
        if len(c["messages"]) != n or c.get("updated") != updated or c.get("summary") != s:
            return False  # the chat changed while the summary was written: left as it is
        c["summary"] = new
        c["night"] = {"old": s, "new": new, "at": time.time()}
        return None

    if not STORE._rewrite(chat_id, change):
        log.info("night summary of %s: the chat changed meanwhile, left as it was", chat_id)
        return False
    log.info("night summary of %s: %d fact lines instead of %d (Undo in its panel)", chat_id, after, before)
    return True


def undo_night(chat_id: str) -> dict | None:
    """Undo last night's summary of a chat: the old one comes back. None when there is nothing to undo."""
    kept = []

    def change(c):
        n = c.get("night")
        if not n or n.get("undone") or c.get("summary") != n["new"]:
            return False
        c["summary"] = dict(n["old"])
        n["undone"] = True
        kept.append(dict(n["old"]))
        return None

    STORE._rewrite(chat_id, change)
    return kept[0] if kept else None


def night_work(stop) -> list[str]:
    """FR-6, in order: the recall index of every chat, ready notes of chats with a summary, fresh summaries of
    chats with a summary; the largest chats first. `stop()` (anything asked, a reply) is checked before each
    step; then the rest waits for the next night. At the end the models it asked are unloaded. Returns what it
    did, for the log."""
    done, used = [], set()
    was_loaded = BASALT.ready()  # spec 043: a model the night loads, the night unloads
    chats = sorted((c for c in (STORE.get(m["id"]) for m in STORE.list()) if c),
                   key=lambda c: len(c["messages"]), reverse=True)
    for chat in chats:
        if chat.get("summary") or chat.get("handoff") or any(m.get("trimmed") for m in chat["messages"]):
            if stop():
                return done
            n = chat_memory.index(chat["id"], patient=True)
            if n:
                done.append(f"indexed {n} passages of {chat['id']}")
    for chat in chats:
        if ready_due(chat):
            if stop():
                return done
            out = write_note(chat, stop)
            if "error" not in out:
                used.add(out.get("model") or "")
                done.append(f"wrote a ready note for {chat['id']}")
    for chat in chats:
        if chat.get("summary"):
            if stop():
                return done
            if night_summary(chat["id"], stop, used):
                done.append(f"a new summary for {chat['id']}")
    for name in sorted(x for x in used if x and not engine.is_mode(x)):
        try:
            ollama("api/generate", {"model": name, "keep_alive": 0}, timeout=30)
            done.append(f"unloaded {name}")
        except (OSError, ValueError) as exc:
            log.info("could not unload %s: %s", name, exc)
    if any(engine.is_mode(x) for x in used) and not was_loaded and BASALT.stop("the night tidy-up is over"):
        done.append("stopped the model")
    return done


def night_tick(now=None, quiet=None) -> bool:
    """Runs the night tidy-up once a night, when it is on, between 01:00 and 06:00, the app unused for 30
    minutes (one minute with --tidy-now), no reply runs and the graphics card is quiet. True when it ran."""
    global _night_on, _card_next
    now = now or datetime.now()
    if _night_on == now.date().isoformat() or not tidy.night_open(now, FORCE_NIGHT):
        return False
    if agent_tools.load_settings().get("night_tidy") is False:
        return False
    if _replying or idle_seconds() < (READY_IDLE if FORCE_NIGHT else tidy.IDLE_NIGHT):
        return False
    if _card_next is not None and now < _card_next:
        return False
    began = _asked_at
    if not (quiet or (lambda: tidy.card_quiet(tidy.card_use, tidy.card_others, time.sleep)))():
        _card_next = now + CARD_AGAIN
        return False
    if _replying or _asked_at != began:
        return False  # asked while the card was read
    _night_on = now.date().isoformat()
    log.info("night tidy-up begins")
    # Anything asked, a reply, or the end of the night window stops it before its next step (final review).
    for line in night_work(lambda: _replying > 0 or _asked_at != began
                           or not tidy.night_open(datetime.now(), FORCE_NIGHT)):
        log.info("night tidy-up: %s", line)
    log.info("night tidy-up ends")
    return True


ENGINE_UNUSED = 60   # seconds without a request before the card guard may stop Basalt
_guard_seen = 0      # readings in a row in which another program wanted the card


def card_wanted() -> bool:
    """Another program is using the graphics card (the model is idle, so the use is not its own) and holds more
    of it than the desktop usually does: a game. A video in the browser holds less; a paused game does not use
    the card. The programs are read only when the card is in use (that reading takes a second)."""
    use = tidy.card_use()
    if use is None or use < tidy.CARD_BUSY:
        return False
    others = tidy.card_others()
    return others is not None and others > background.OTHERS_ON_CARD


def engine_guard(wanted=None) -> bool:
    """Spec 043 FR-5, every 15 seconds. Basalt holds most of the card while it is loaded. When another program
    wants the card in two readings in a row, no reply runs and the model was not asked anything for
    ENGINE_UNUSED seconds, the engine is stopped: the card and its memory are free. The owner's next message
    starts it again. Also stops it after 30 minutes without a request. True when the guard stopped it."""
    global _guard_seen
    basalt()  # its settings of this moment: the tick below finds an engine that a closed app left running
    if not BASALT.ready() or _replying or BASALT.working() or BASALT.idle_seconds() < ENGINE_UNUSED:
        _guard_seen = 0
    elif (wanted or card_wanted)():
        _guard_seen += 1
        if _guard_seen >= 2:
            _guard_seen = 0
            return BASALT.stop("another program needs the graphics card")
    else:
        _guard_seen = 0
    BASALT.tick(_replying > 0)
    return False


def background_tick() -> None:
    """Spec 042: the background work, every 15 seconds: the night tidy-up when it is due, else a ready note.
    Spec 043: first the card guard and the 30 minutes of Basalt."""
    engine_guard()
    if not night_tick():
        ready_tick()


# ---------------------------------------------------------------- spec 031: helpers
#
# A helper (helpers.py) talks to Ollama one round at a time, between the lead's own rounds. Each round gets the
# model's room and keep time like a chat, stops a wake-up of another model, and counts as a reply, so no
# wake-up starts meanwhile.


def _ollama_chat(body: dict) -> dict:
    if engine.is_mode(body.get("model")):
        return model_call(body, 300, kind="helper")  # spec 043
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=300)
    try:
        conn.request("POST", "/api/chat", json.dumps(body).encode("utf-8"), {"Content-Type": "application/json"})
        res = conn.getresponse()
        data = res.read()
    finally:
        conn.close()
    if res.status != 200:
        raise OSError(f"Ollama answered {res.status}: {data[:200].decode('utf-8', 'replace')}")
    return json.loads(data)


def helper_call(payload: dict) -> dict:
    """One round of a helper: Ollama's reply message ({"content", "tool_calls"})."""
    model = payload["model"]
    stop_warm(unless=model)
    free_other_models(model)
    body = dict(payload, options=model_options(model), keep_alive=keep_for(model), **WHOLE)
    with replying():
        return _ollama_chat(body).get("message") or {}


helpers.CALL = helper_call
helpers.ROLES = roles_now  # spec 043: "thinker" is the Thinker of the engine in use
helpers.ROOM = room_for  # the helper's talk stays inside the model's room


def page_gone(sock) -> bool:
    """The page closed its connection (Stop, or the page was closed) while a step was running."""
    try:
        ready, _, _ = select.select([sock], [], [], 0)
        return bool(ready) and sock.recv(1, socket.MSG_PEEK) == b""
    except OSError:
        return True


def card_busy() -> bool:
    """Spec 036: no chat model is on the graphics card and other programs hold more of it than the desktop
    usually does: a game or a video is running. A wake-up the owner did not ask for in words would push it aside.
    With Basalt (spec 043 FR-11) the app knows itself whether its model is on the card; Ollama is not asked."""
    if engine_kind() == "basalt":
        if BASALT.state()["state"] != "stopped":
            return False  # the model is on the card already, or on its way there
        used, total = background._card()
        return bool(total) and used > background.OTHERS_ON_CARD
    try:
        if any(int(m.get("size_vram") or 0) > 0 for m in ollama("api/ps", timeout=3).get("models", [])):
            return False  # a model is on the card already
    except (OSError, ValueError, TypeError):
        return False
    used, total = background._card()
    return bool(total) and used > background.OTHERS_ON_CARD


IN_USE_SECONDS = 600


def in_use_elsewhere(model: str) -> str:
    """Spec 038: another chat model on the graphics card that was asked something in the last 10 minutes, or ''.
    Read from Ollama (its keep time ends `keep_for` after the last request), so it also counts work started by
    another page, the phone or a test copy of the app. Watched 12 Dec 2026: opening a page (a new chat, a test
    copy) woke the Everyday model and pushed aside Qwen4, which was waiting for the owner's answer.
    A mode of Basalt pushes nothing aside: every mode is the same loaded model (spec 043 FR-11)."""
    if engine.is_mode(model):
        return ""
    try:
        running = ollama("api/ps", timeout=3).get("models", [])
    except (OSError, ValueError, TypeError):
        return ""
    now = time.time()
    for m in running:
        name = m.get("name") or m.get("model") or ""
        if not name or name == model or not int(m.get("size_vram") or 0):
            continue  # this model, or one on the processor only (the search model)
        until = re.sub(r"(\.\d{6})\d+", r"\1", str(m.get("expires_at") or ""))  # Go writes nanoseconds
        try:
            ends = datetime.fromisoformat(until.replace("Z", "+00:00")).timestamp()
        except ValueError:
            continue
        minutes = int(keep_for(name).rstrip("m") or 5)
        if ends - minutes * 60 > now - IN_USE_SECONDS:
            return name
    return ""


def warm(data, remote: bool = False) -> dict:
    """Wake a model on this PC for the chat the owner is writing in (in the background).

    {"started": True} when it began; else {"started": False, "why": ...}. Never while a reply is being written,
    never two at once, never the cloud model.

    `soft` (spec 036): the owner opened the chat, clicked into the message box or came back to the app, and has
    not written yet. That wakes the model too, unless a game or video holds the graphics card (card_busy): then
    the wake-up waits for the owner's first words."""
    model = data.get("model") if isinstance(data, dict) else None
    if isinstance(model, str) and model:
        model = resolve_model(model)  # spec 043: the model of the engine in use (chat_payload does the same)
    if not isinstance(model, str) or not model or is_cloud(model):
        return {"started": False, "why": "not a model on this PC"}
    payload = warm_payload(data, remote=remote)
    if payload is None:
        return {"started": False, "why": "bad request"}
    soft = data.get("soft") is True
    if soft and card_busy():
        return {"started": False, "why": "card busy"}
    saved = STORE.model_of(data.get("chat")) if soft else ""
    if saved and saved != model:
        # Spec 038: this page shows the chat with an older model (it was opened before the owner picked another
        # one, here or on the phone). Waking that one would push the model in use off the card (watched 12 Dec
        # 2026: Qwen4 and the Big thinker swapped four times in a minute). The owner's first words still wake it.
        return {"started": False, "why": "the chat uses another model now"}
    busy = in_use_elsewhere(model) if soft else ""
    if busy:
        # Spec 038: opening a page is a guess; it does not push aside a model at work. Words still wake.
        return {"started": False, "why": busy + " is in use"}
    sig = hashlib.sha1(json.dumps([model, payload["messages"], payload.get("tools")], sort_keys=True,
                                  ensure_ascii=False).encode("utf-8")).hexdigest()  # what the engine will read
    stop = threading.Event()
    before: list = []  # a wake-up this one replaces (spec 036)

    def run():
        try:
            for thread in before:
                thread.join(timeout=30)  # it gives up at once; then its model goes like any other
            free_other_models(model)
            if not stop.is_set() and not _warm_call(payload, stop) and not data["messages"] and not stop.is_set():
                again = warm_payload(data, blank=True, remote=remote)  # a new chat this model refuses without a message
                if again is not None:
                    _warm_call(again, stop)
        finally:
            with _warm_lock:
                if _warm_state["stop"] is stop:
                    _warm_state.update(model="", stop=None, soft=False, thread=None, sig="")

    with _warm_lock:
        if _replying:
            return {"started": False, "why": "replying"}
        if _warm_state["stop"] is not None:
            if _warm_state.get("sig") == sig:  # this very chat is being read already
                return {"started": False, "why": "already waking " + _warm_state["model"], "same": True}
            if not _warm_state.get("soft"):
                return {"started": False, "why": "already waking " + _warm_state["model"]}
            # Spec 036: a wake-up made when a chat was opened (soft) gives way to one for another chat or model:
            # the owner opened another chat, or their first words go to another model (Auto guessed from no words
            # at all). It is given up; this one starts when it has ended.
            _warm_state["stop"].set()
            if _warm_state.get("thread") is not None:
                before.append(_warm_state["thread"])
        thread = threading.Thread(target=run, daemon=True)
        _warm_state.update(model=model, stop=stop, soft=soft, thread=thread, sig=sig)
        thread.start()
    return {"started": True}


def _images(value) -> list[str]:
    return value if isinstance(value, list) and value and all(isinstance(x, str) for x in value) else []


def _tool_calls(value) -> list[dict]:
    """Tool calls as they are saved with a chat: [{name, arguments}], and `cut` once its result was taken out."""
    calls = []
    for c in value if isinstance(value, list) else []:
        if isinstance(c, dict) and isinstance(c.get("name"), str) and isinstance(c.get("arguments"), dict):
            call = {"name": c["name"][:100], "arguments": c["arguments"]}
            if c.get("cut") is True:
                call["cut"] = True  # spec 029
            calls.append(call)
    return calls


# Spec 029: a step whose result was taken out of the model's memory (`trimmed`) is made smaller too: each text
# in its arguments longer than CUT_ARG keeps its start and CUT_MARK. web/budget.js counts it the same way.
CUT_ARG = 200
CUT_MARK = " ...[cut]"


def cut_args(value):
    if isinstance(value, str):
        return value[:CUT_ARG] + CUT_MARK if len(value) > CUT_ARG + len(CUT_MARK) else value
    if isinstance(value, list):
        return [cut_args(v) for v in value]
    if isinstance(value, dict):
        return {k: cut_args(v) for k, v in value.items()}
    return value


TRIM_KEEP = 300  # characters of a step's result the model keeps once the app took that result out of its memory
TRIM_NOTE = ("\n[The app took the rest of this result out of your memory to make room in a long chat. "
             "If you need it again, take the step again.]")
# Spec 039: with the chat's saved memory, the note says which step it was and how to get it back. As long as
# TRIM_NOTE for a step below 1,000, so the page's count of a trimmed result (budget.js) holds for both.
TRIM_RECALL = ("\n[Step {n}. The app took the rest of this result out of your memory to make room. It is saved: "
               "recall(step={n}) gives it back.{pad}]")


def trim_note(step: int) -> str:
    note = TRIM_RECALL.format(n=step, pad="")
    return TRIM_RECALL.format(n=step, pad=" " * max(0, len(TRIM_NOTE) - len(note)))


def _stamp(at) -> str:
    """'[Thursday 10 December 2026, 22:41]' for a message sent at `at` (milliseconds); '' if that is no time.

    The model learns the time of day from this line on the user's messages, not from its instructions:
    agent_tools.today_line says why. The same message always gets the same line, so the engine can keep
    what it has already read."""
    if isinstance(at, bool) or not isinstance(at, (int, float)) or not 1_000_000_000_000 < at < 4_000_000_000_000:
        return ""
    try:
        return time.strftime("[%A %d %B %Y, %H:%M]", time.localtime(at / 1000))
    except (OverflowError, OSError, ValueError):
        return ""


def _wire_message(m, whole: bool = False) -> dict | None:
    """One message in the form Ollama expects; None if it is not valid.

    A step's result that the page marked `trimmed` (spec 021) reaches the model as its first lines and a note.
    `whole` is for the summary of a long chat, which still reads the result itself."""
    if not isinstance(m, dict) or not isinstance(m.get("content"), str):
        return None
    role = m.get("role")
    if role == "user":
        stamp = _stamp(m.get("at"))
        out = {"role": "user", "content": stamp + "\n" + m["content"] if stamp else m["content"]}
        if _images(m.get("images")):
            out["images"] = m["images"]
        return out
    if role == "assistant":
        out = {"role": "assistant", "content": m["content"]}
        calls = _tool_calls(m.get("tool_calls"))
        if calls:
            out["tool_calls"] = [{"function": {"name": c["name"], "arguments":
                                               cut_args(c["arguments"]) if c.get("cut") and not whole else c["arguments"]}}
                                 for c in calls]
        return out
    if role == "tool" and isinstance(m.get("tool_name"), str):
        content = m["content"]
        if m.get("trimmed") is True and not whole and len(content) > TRIM_KEEP + len(TRIM_NOTE):
            content = content[:TRIM_KEEP] + TRIM_NOTE
        return {"role": "tool", "tool_name": m["tool_name"], "content": content}
    return None


FINISH_NUDGE = ("(From the app: there are no more tool steps in this reply. Do not call any tool. Answer my question "
                "now in plain text with what you found, and say what you could not finish.)")


def chat_payload(data, remote: bool = False, parts: dict | None = None, spare: str = "") -> dict | None:
    """Build the request for Ollama from what the page sent; None if it is not valid.

    `parts`: a dict to fill with the tokens of the app's own part, part by part (instructions, skills, rules,
    notes, memory, tools; 4 characters a token, as fixed_tokens). The memory panel shows them.

    `tools: true` asks for the tools the owner's settings allow: the settings decide, not the page.
    `tools: "finish"` is the last round of a reply: answer with what there is. Spec 029: the request is the same
    as an ordinary round (same instructions, same tool list) plus a closing line, so the engine goes on from
    what it already read instead of reading the whole chat again (measured 11 Dec 2026: 17.7 s to over a
    minute for Qwen4 in a 37,000-token chat). A model that still asks for a tool gets `tools: "final"`.
    `tools: "final"`: no tool list and a line in the instructions; for a chat too full for the tool list too.
    `spare`: the model in Ollama that answers in Basalt's place (spec 046, spare_model).
    Raises Refused for a cloud model that may not answer this chat (see cloud_refusal).
    """
    if not isinstance(data, dict) or not isinstance(data.get("model"), str) or not isinstance(data.get("messages"), list):
        return None
    messages = []
    for m in data["messages"]:
        wire = _wire_message(m)
        if wire is None:
            return None
        messages.append(wire)
    model = spare or resolve_model(data["model"])  # spec 043: a name of the other engine becomes this engine's
    # Spec 012: a long chat's older part arrives as a summary plus an outline of its steps. Every privacy
    # decision below looks at the outline too, so a chat that read files before the summary still did.
    earlier = earlier_part(data.get("summary"))
    # Spec 041: a continued chat brings the outline of the chats before it, so a chat that read the owner's
    # files is still such a chat after a handoff, whatever the new chat holds.
    before = handoff_part(STORE.handoff_of(data.get("chat")) or data.get("handoff"))  # the saved one wins
    history = before["outline"] + earlier["outline"] + data["messages"]
    pins = clean_pins(data.get("pins"))
    pinned = pins_note(pins)  # spec 042 FR-3: the owner's pinned facts, every request
    if pins and (data.get("pins_private") is True or STORE.owned_of(data.get("chat"), "pins_private")):
        history = [PINS_PRIVATE] + history  # pinned while the chat was private: the pins still are
    settings = agent_tools.load_settings()
    cloud = is_cloud(model)
    if not cloud:  # the chat's own folders (a cloud model is told about none)
        settings = agent_tools.for_chat(settings, data.get("chat"))
    if cloud:
        # Everything in this request would go to Ollama's servers. Decided here, whatever the page asked for.
        no = cloud_refusal(model, settings, history)
        if no:
            raise Refused(no)
    payload = {"model": model, "messages": messages, "stream": True}
    if not cloud:
        payload["options"] = model_options(model)
        payload.update(WHOLE)  # too large for the room: refused with its size, never cut by the engine
        payload["keep_alive"] = keep_for(model)  # spec 029: a model larger than the card stays longer
    if isinstance(data.get("think"), bool):
        payload["think"] = data["think"]
        if data["think"] and not cloud and isinstance(data.get("effort"), str) and data["effort"] in think_levels(model)[0]:
            payload["think"] = data["effort"]  # spec 029: the level the owner picked ("medium" thinks less than "high")
        if cloud:  # a cloud model may take levels instead of on/off
            known = _cloud_models.get(model) or check_cloud(settings)
            payload["think"] = model_roles.think_value(data["think"], known.get("think"))
        if spare and "thinking" not in capabilities(spare, spare):
            del payload["think"]  # the page asked for what Basalt's model can do
    if data.get("tools") in (True, "finish", "final"):
        if any(settings["access"].values()) or (not cloud and free_pool.state(settings.get("chat_id"))):
            # The chat's earlier steps decide whether the web or the owner's files are closed in this chat.
            tools = agent_tools.tool_definitions(settings, history, remote, cloud)
            prompt = agent_tools.system_prompt(settings, history, cloud)
            if data["tools"] in (True, "finish") and tools:
                payload["tools"] = tools
            elif data["tools"] == "final":
                prompt += "\n\nYou have used all the tool steps for this reply. Answer the user now with what you have."
            memory = ""
            if any(t["function"]["name"] == "recall" for t in tools):
                # Spec 039: this model can read the chat's saved memory. Each result that left its memory says
                # which step it was, and the steps of the summarised part are listed after the summary. Both
                # stay the same from request to request (until the next summary), so the engine keeps its place.
                step = sum(1 for m in earlier["outline"] if m["role"] == "tool")
                for m, wire in zip(data["messages"], messages):
                    if wire["role"] == "tool":
                        step += 1
                        if wire["content"].endswith(TRIM_NOTE) and m.get("trimmed") is True:
                            wire["content"] = m["content"][:TRIM_KEEP] + trim_note(step)
                if earlier["text"]:
                    memory = chat_memory.step_list(earlier["outline"]) + chat_memory.chapter_list(data.get("chat"))
            # The model's notes only for a model on this PC, as in the plain prompt below (a cloud model gets no
            # keep_notes tool, and its notes would go to Ollama's servers).
            notes = "" if cloud else agent_tools.notes_note(earlier["notes"] or before["notes"])
            recall = any(t["function"]["name"] == "recall" for t in tools)
            handoff = handoff_note(before, recall)
            payload["messages"] = [{"role": "system", "content": prompt + pinned + handoff
                                    + summary_note(earlier["text"]) + notes + memory}] + messages
            if parts is not None:
                grown = agent_tools.prompt_part_sizes(settings, history, cloud)
                tools_chars = len(json.dumps(payload["tools"])) if payload.get("tools") else 0
                parts.update({"instructions": max(0, len(prompt) - grown["skills"] - grown["rules"]) // 4,
                              "skills": grown["skills"] // 4, "rules": grown["rules"] // 4,
                              "notes": len(notes) // 4, "memory": len(memory) // 4, "tools": tools_chars // 4})
                if handoff:
                    parts["handoff"] = len(handoff) // 4  # spec 041 (FR-10): a line of its own in the panel
                if pinned:
                    parts["pins"] = len(pinned) // 4  # spec 042 FR-3: "Pinned facts" in the panel
            if data["tools"] in ("finish", "final"):
                # Measured (3 Dec 2026): with only the system line, mimo-v2.6 still called a tool on the last round
                # and never answered; this closing line, as the user's words, made it answer 4 times out of 4.
                # It is sent for this round only, never kept in the chat.
                payload["messages"].append({"role": "user", "content": FINISH_NUDGE})
    if payload["messages"] is messages:
        # No tools in this chat: it still gets the honesty rules (spec 011: "not sure" beats a wrong answer).
        prompt = (agent_tools.plain_prompt(cloud, history) + pinned + handoff_note(before)
                  + summary_note(earlier["text"]))
        if not cloud:
            prompt += agent_tools.notes_note(earlier["notes"] or before["notes"])
        payload["messages"] = [{"role": "system", "content": prompt}] + messages
    return payload


def fixed_tokens(payload: dict, summary_text: str = "") -> int:
    """About how many tokens the app's own part of a request takes: its instructions and the list of tools.

    The page adds this to what the chat itself holds when the engine has not counted the chat yet (a new chat,
    or right after a summary). Measured 10 Dec 2026 with every access on: 17,291 characters were 4,085 tokens
    on the Everyday model, 4,215 on the Coder and 4,406 on the Thinker, so 4 characters a token is close.
    """
    first = payload["messages"][0] if payload.get("messages") else {}
    chars = len(first.get("content") or "") - len(summary_note(summary_text)) if first.get("role") == "system" else 0
    if payload.get("tools"):
        chars += len(json.dumps(payload["tools"]))
    return max(0, chars) // 4 + 40


# ---------------------------------------------------------------- long chats (spec 012)

SUMMARY_CHARS = 8000
MAX_CHAPTERS = 200  # spec 040: the newest earlier summaries a chat keeps


def _whole(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def clean_chapters(chapters, summary_upto: int, n: int) -> list:
    """Spec 040: the summaries newer ones replaced, each {text, from, upto}: the messages it was the first to cover.
    Oldest first, each starting where the one before ended, none past the summary or the chat. A list that is
    not like that (a hand-edited file, an old page) is dropped whole; the chat is still saved."""
    if not isinstance(chapters, list):
        return []
    out, end = [], None
    for c in chapters[-MAX_CHAPTERS:]:
        if not (isinstance(c, dict) and isinstance(c.get("text"), str) and c["text"].strip()
                and _whole(c.get("from")) and _whole(c.get("upto"))):
            return []
        if not (0 <= c["from"] < c["upto"] <= min(summary_upto, n)) or (end is not None and c["from"] != end):
            return []
        out.append({"text": c["text"].strip()[:SUMMARY_CHARS], "from": c["from"], "upto": c["upto"]})
        end = c["upto"]
    return out


def cut_summary(chat: dict, limit: int) -> None:
    """As the page's Budget.cutSummary (spec 040): the summary and chapters that covered messages from `limit` on
    go; the newest chapter left becomes the summary again."""
    parts = [dict(c) for c in chat.get("chapters") or [] if c["upto"] <= limit]
    s = chat.get("summary")
    if s and s["upto"] > limit:
        chat.pop("summary", None)
        if parts:
            newest = parts.pop()
            chat["summary"] = {"text": newest["text"], "upto": newest["upto"]}
    if parts:
        chat["chapters"] = parts
    else:
        chat.pop("chapters", None)
OUTLINE_KEYS = ("tool_name", "ok", "allowed", "attached", "images", "private")  # private: spec 034
OUTLINE_LABEL = 80  # spec 039: what the chat shows for a step, for the list of earlier steps


def earlier_part(summary) -> dict:
    """The summary the page sent for a long chat's older part: its text, and an outline of its steps (which
    tools ran, which messages carried attachments) for the privacy rules. Anything malformed is ignored."""
    out = {"text": "", "outline": [], "notes": []}
    if not isinstance(summary, dict):
        return out
    if isinstance(summary.get("text"), str):
        out["text"] = summary["text"].strip()[:SUMMARY_CHARS]
    if out["text"]:
        # spec 039: the model's own notes, when the step that wrote them is in the summarised part
        out["notes"] = agent_tools.clean_notes(summary.get("notes"))
    for m in summary.get("outline") if isinstance(summary.get("outline"), list) else []:
        if isinstance(m, dict) and m.get("role") in ("user", "tool", "assistant"):
            step = {"role": m["role"], "content": str(m.get("content") or "")[:200]}
            step.update({k: m[k] for k in OUTLINE_KEYS if k in m and isinstance(m[k], (str, bool))})
            if m["role"] == "tool" and isinstance(m.get("label"), str) and m["label"]:
                step["label"] = m["label"][:OUTLINE_LABEL]
            out["outline"].append(step)
    return out


def handoff_part(h) -> dict:
    """The handoff of a continued chat as the page sends it with each reply (spec 041). The outline counts even
    without the text: it decides privacy. Anything malformed is ignored."""
    out = {"text": "", "title": "", "outline": [], "notes": [], "plan": []}
    if not isinstance(h, dict):
        return out
    out["outline"] = clean_outline(h.get("outline"), chars=200)
    if isinstance(h.get("text"), str) and h["text"].strip():
        out["text"] = h["text"].strip()[:HANDOFF_MOST]  # spec 042: lines Added by the owner, or two merged notes
        out["title"] = " ".join(str(h.get("title") or "").split())[:200]
        out["notes"] = agent_tools.clean_notes(h.get("notes"))
        out["plan"] = _clean_plan(h.get("plan"))
    return out


def handoff_note(part: dict, recall: bool = False) -> str:
    """What the model of a continued chat is told about the chat before it."""
    if not part["text"]:
        return ""
    named = f" (\u201c{part['title']}\u201d)" if part["title"] else ""
    plan = ("\nThe plan of the task it was on:\n" + "\n".join(f"- [{s['status']}] {s['step']}" for s in part["plan"])
            if part["plan"] else "")
    more = ("\nFor an exact detail of the earlier chat that is not in this note, use recall: it searches that chat "
            "too. A step number of the earlier chat is not a step of this chat: search for it by its words."
            if recall else "")
    return (f"\n\nThis chat continues an earlier chat{named}. You do not see its messages; the app wrote this "
            "handoff of it:\n" + part["text"] + plan + more)


PIN_CHARS = 500     # spec 042 FR-3: one pinned fact
PIN_MOST = 30       # pins in one chat
PINS_CHARS = 4000   # all the pins of one chat


def clean_pins(raw) -> list[str]:
    """Spec 042 FR-3: the facts the owner pinned in a chat: spaces folded on each line, each cut at PIN_CHARS,
    the same text once, at most PIN_MOST, stopping before PINS_CHARS in all."""
    out, used = [], 0
    for p in raw if isinstance(raw, list) else []:
        if not isinstance(p, str):
            continue
        text = "\n".join(x for x in (" ".join(line.split()) for line in p.splitlines()) if x)[:PIN_CHARS].strip()
        if not text or text in out:
            continue
        if len(out) >= PIN_MOST or used + len(text) > PINS_CHARS:
            break
        out.append(text)
        used += len(text)
    return out


# Spec 042 (final review): a pin saved while its chat counted as private keeps the chat private for the cloud and
# the web, also after the private step is edited away or the chat is forked before it. In the history it counts as
# a step that read a file.
PINS_PRIVATE = {"role": "tool", "tool_name": "read_file", "ok": True, "content": "",
                "label": "Pinned while the chat held private material"}


def pins_private_now(chat: dict) -> bool:
    """Whether a saved chat counts as private now: its steps, or the outline its handoff brought."""
    h = chat.get("handoff") if isinstance(chat.get("handoff"), dict) else {}
    return agent_tools.chat_kind((h.get("outline") or []) + (chat.get("messages") or []))[0]


def pins_note(pins: list[str]) -> str:
    """What the model is told of the pinned facts, word for word (FR-3), right after the instructions."""
    if not pins:
        return ""
    return ("\n\nFacts the user pinned in this chat; keep to them exactly:\n"
            + "\n".join("- " + p.replace("\n", "\n  ") for p in pins))


def summary_note(text: str) -> str:
    if not text:
        return ""
    return ("\n\nEarlier in this chat (the app summarised the older messages; you no longer see them):\n" + text
            + "\nIf the user refers to something that is in neither this summary nor the messages, say you no "
              "longer have it instead of guessing.")


SUMMARY_TOKENS = 1500  # a summary that runs on is stopped here (about 500 words are asked for)
SUMMARY_ROUNDS = 40    # at most this many requests for one summary
# What Ollama 0.40.21 does with a request that is larger than the model's room (measured 10 Dec 2026 with
# eight messages of about 10,000 tokens each in a room of 65,536):
# - left to itself, it drops the oldest messages without a word and reads the rest again from the start
#   (answered after 29.7 s: "I do not have report 1");
# - told "truncate": false, it refuses within 0.2 s and says the size:
#   "request (83151 tokens) exceeds the available context size (65536 tokens), try increasing it";
# - one message that is larger than the room by itself is refused either way:
#   "the prompt is longer than the context length currently available to the model; ...".
# So every request to a model on this PC carries WHOLE. A refusal goes to the page, which makes room (it
# summarises the older part, where the engine would only have thrown it away) and asks again.
WHOLE = {"truncate": False}
TOO_LONG = ("longer than the context", "exceeds the available context size")
_SIZE_SAID = re.compile(r"request \((\d+) tokens\) exceeds the available context size \((\d+) tokens\)")


def too_long(reason: str) -> dict | None:
    """What a refusal by Ollama says when the request did not fit the model's room; None for any other refusal.

    "tokens" is the size of the request as the engine counted it and "room" the model's room; both are 0 when
    the refusal gave no numbers.
    """
    if not any(text in reason for text in TOO_LONG):
        return None
    said = _SIZE_SAID.search(reason)
    return {"tokens": int(said.group(1)), "room": int(said.group(2))} if said else {"tokens": 0, "room": 0}


SUMMARY_PROMPT = (
    "You keep the memory of a long conversation between a user and an assistant. Write the notes that let the "
    "assistant go on without the old messages. Use these headings. Leave a heading out when it has nothing, "
    "and never write \"not specified\" or \"none\":\n"
    "Goal: what the user wants.\n"
    "Facts and decisions: names, numbers, dates, settings, choices that were made and why.\n"
    "Files and links: each path, file name and link that was used, and what it is.\n"
    "Done so far: what was done and what the tool steps found, only the results that matter.\n"
    "Still open: questions without an answer, tasks not finished, what the user asked for last.\n"
    "How the user wants answers: language, length, tone, things to avoid.\n"
    "Short bullet points, at most about 500 words, in the language of the conversation. Copy names, paths, "
    "numbers and code exactly. If a \"Summary so far\" comes first, keep everything in it that still matters and "
    "work the new part into it. Write only what is in the text below; never add, guess or improve anything. "
    "Reply with the notes only.")


def _refusal(exc) -> str:
    """Why Ollama refused a request, in its own words ('' when it did not say)."""
    try:
        return str(json.loads(exc.read().decode("utf-8")).get("error") or "")
    except (ValueError, OSError, AttributeError):
        return ""


def _pieces(lines: list[str], limit: int) -> list[str]:
    """The conversation as texts of at most `limit` characters each, cut between messages where that is possible."""
    out, now = [], ""
    for line in lines:
        while len(line) > limit:  # one message is longer than a piece: it is cut
            if now:
                out.append(now)
                now = ""
            out.append(line[:limit])
            line = line[limit:]
        if now and len(now) + len(line) + 2 > limit:
            out.append(now)
            now = ""
        now = now + "\n\n" + line if now else line
    return out + [now] if now else out


TALK_PART = 1500  # what a summary or a handoff reads of one step's result or attached document


def _talk_lines(messages) -> list[str] | None:
    """A conversation as the lines a summary is made from; None if a message is not valid. Attached documents
    of a saved message come with it; the hidden note to carry on (spec 025) does not."""
    lines = []
    for m in messages:
        if isinstance(m, dict) and m.get("role") == "user" and m.get("resume") is True:
            continue
        wire = _wire_message(m, whole=True)
        if wire is None:
            return None
        if wire["role"] == "tool":
            lines.append(f"[Step {m.get('tool_name') or 'tool'}]: " + wire["content"][:TALK_PART])
        elif wire["content"]:
            text = wire["content"]
            for f in m.get("files") if isinstance(m.get("files"), list) else []:
                if isinstance(f, dict):
                    text += f"\n[Attached {f.get('name')}]: " + str(f.get("text") or "")[:TALK_PART]
            lines.append(("User: " if wire["role"] == "user" else "Assistant: ") + text)
    return lines


def _summarise(lines: list[str], model: str, before: str, prompt: str, gone=None, what: str = "summary",
               tokens: int = 0, chars: int = SUMMARY_CHARS, quiet: bool = False) -> dict:
    """The notes a model on this PC writes about `lines`, in pieces that fit its room, each piece added to the
    notes so far (spec 021). A piece that turns out larger than the room is refused by Ollama (see WHOLE) and
    is then read in two halves. `gone()`: the page went away (Cancel), checked before each piece. `quiet`
    (spec 042, a ready note by day): no other model is unloaded and no wake-up is stopped for it.
    {"summary", "model", "asked"} or {"error"}."""
    model = resolve_model(model) if model else model  # spec 043
    if not model or is_cloud(model) or model not in installed_chat_models():
        model = roles_now().get("everyday", "")  # the cloud gets nothing here
    if not quiet:
        stop_warm(unless=model)
        free_other_models(model)
    room = room_for(model)
    summary = before
    # One piece may fill half the room, counted at 2.5 characters a token so that Arabic fits too. The other
    # half is for the summary so far, these instructions and the answer.
    todo = _pieces(lines, max(4000, int(room * 1.25)))
    asked = 0
    while todo:
        if gone is not None and gone():
            return {"error": "Cancelled."}
        piece = todo.pop(0)
        text = ("Summary so far:\n" + summary + "\n\nThe conversation that follows it:\n" if summary
                else "The conversation:\n") + piece
        # A low temperature: this is a record, not an answer (the Everyday model's own setting is 1.0).
        payload = {"model": model, "stream": False,
                   "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": text}],
                   "options": model_options(model, temperature=0.2, num_predict=tokens or SUMMARY_TOKENS),
                   "keep_alive": keep_for(model)}  # or this request would set Ollama's 5 minutes again
        payload.update(WHOLE)
        if "thinking" in capabilities(model, model):
            payload["think"] = False
        asked += 1
        try:
            reply = model_call(payload, 600, gone, kind=what)
        except Exception as exc:  # noqa: BLE001 - the page shows the old note instead
            if isinstance(exc, engine.Stopped):
                return {"error": "Cancelled."}
            full = isinstance(exc, engine.TooLong) or (  # spec 043: Basalt's refusal, or Ollama's
                isinstance(exc, urllib.error.HTTPError) and exc.code == 400 and too_long(_refusal(exc)) is not None)
            if full and len(piece) > 2000 and asked < SUMMARY_ROUNDS:
                half = len(piece) // 2  # it did not fit after all: the same text in two halves
                todo[:0] = [piece[:half], piece[half:]]
                continue
            log.warning("could not write the %s of a chat: %s", what, exc)
            return {"error": f"The {what} could not be made."}
        new = str((reply.get("message") or {}).get("content") or "").strip()
        if not new:
            return {"error": f"The {what} was empty."}
        summary = new[:chars]
    if asked > 1:
        log.info("wrote the %s of a chat in %d pieces with %s", what, asked, model)
    return {"summary": summary, "model": model, "asked": asked}


def compact(data) -> dict:
    """Summarise the older part of a long chat with a model on this PC (spec 012)."""
    if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
        return {"error": "bad request"}
    lines = _talk_lines(data["messages"])
    if lines is None:
        return {"error": "bad request"}
    if not lines:
        return {"error": "nothing to summarise"}
    model = data.get("model") if isinstance(data.get("model"), str) else ""
    before = data.get("summary") if isinstance(data.get("summary"), str) else ""
    out = _summarise(lines, model, before.strip()[:SUMMARY_CHARS], SUMMARY_PROMPT)
    out.pop("asked", None)
    return out


# ---------------------------------------------------------------- continue in a new chat (spec 041)

CONTINUED = "Continued: "
HANDOFF_CHARS = 4000      # the note: about 1,000 tokens (FR-10); about 500 words are asked for
HANDOFF_TOKENS = 2000     # a note that runs on is stopped here
HANDOFF_OUTLINE = 3000    # entries of the old chats' outline a continued chat keeps
HANDOFF_FACTS = 12000     # FR-12: the facts of what the note's writer does not read itself (about 3,000 tokens)
FACTS_HEAD = ("[From the app: lines of this chat that you would not read otherwise, from the part the summary "
              "stands for and from long results past what is shown of them. The user's own messages, and the lines "
              "that name something, oldest first. Keep in the note those that the goal, the open work and the "
              "user's instructions need, copied exactly.]")
FACTS_END = "[End of the lines found by the app. The messages after the summary:]"
HANDOFF_PROMPT = (
    "You hand a conversation between a user and an assistant over to a new chat. The assistant in the new chat "
    "sees none of the old messages, only your note, and must go on exactly where this one stopped. Use these "
    "headings. Leave a heading out when it has nothing, and never write \"not specified\" or \"none\":\n"
    "Goal: what the user wants.\n"
    "Facts and decisions: names, numbers, dates, settings, choices that were made and why.\n"
    "Files and links: each path, file name and link that was used, and what it is.\n"
    "Done so far: what was done and what the tool steps found, only the results that matter.\n"
    "Where it stopped: what was being done last, the step that was running or failed, and its result that "
    "matters.\n"
    "Next step: what the assistant was about to do, and the user's last request word for word.\n"
    "How the user wants answers: language, length, tone, things to avoid.\n"
    "Short bullet points, at most about 500 words, in the language of the conversation. Copy names, paths, "
    "numbers and code exactly. If a \"Summary so far\" comes first, keep everything in it that still matters and "
    "work the new part into it. Write only what is in the text below; never add, guess or improve anything. "
    "Reply with the note only.")
HANDOFF_MOST = 8400       # spec 042: a stored note, with lines Added by the owner or two merged notes
ADD_MOST = 6000           # FR-1: Add grows a note up to this
ADDED = "Added by you:"
READY_AFTER = 20          # FR-2: a ready note this many messages old is written again


def note_model(chat_model: str) -> str:
    """Spec 042 FR-4: the model that writes notes, briefs, merged notes and night summaries: the one set in
    Settings when it is on this PC, else the chat's own model when it is, else the everyday model. Never a cloud
    model."""
    if engine_kind() == "basalt":
        # spec 043: the one model writes the notes, in the chat's own mode (the mode only names the note)
        mode = resolve_model(chat_model or "")
        return mode if engine.is_mode(mode) else engine.mode_name("everyday")
    roles = agent_tools.load_settings()["model_roles"]
    local = installed_chat_models()
    for name in (roles.get("notes") or "", chat_model or ""):
        if name and not is_cloud(name) and name in local:
            return name
    return roles.get("everyday", "")


def ready_mark(messages: list, upto: int) -> str:
    """What a ready note checks that the messages it covers are still there: the last one's role and text."""
    if not 0 < upto <= len(messages) or not isinstance(messages[upto - 1], dict):
        return ""
    m = messages[upto - 1]
    return hashlib.sha1((str(m.get("role")) + "\n" + str(m.get("content") or "")).encode("utf-8")).hexdigest()[:16]


def _summary_of(s) -> dict | None:
    if not (isinstance(s, dict) and isinstance(s.get("text"), str) and s["text"].strip() and _whole(s.get("upto"))
            and s["upto"] > 0):
        return None
    return {"text": s["text"].strip()[:SUMMARY_CHARS], "upto": s["upto"]}


def clean_night(n) -> dict | None:
    """What the night tidy-up did to a chat's summary (FR-6): the old one, the new one, when, and whether the
    owner undid it."""
    if not isinstance(n, dict):
        return None
    old, new = _summary_of(n.get("old")), _summary_of(n.get("new"))
    if not old or not new:
        return None
    out = {"old": old, "new": new, "at": _number(n.get("at"), 0)}
    if n.get("undone") is True:
        out["undone"] = True
    return out


def night_rule(chat: dict) -> dict | None:
    """Spec 042 FR-6, for a save from the page: a page that still has the summary the night replaced (or, after
    Undo, the night's) gets the kept one instead, which is returned for the page to take. A summary of the
    page's own that is newer than both ends the night's record."""
    night = chat.get("night")
    if not night:
        return None
    gone_by, kept = (night["new"], night["old"]) if night.get("undone") else (night["old"], night["new"])
    s = chat.get("summary")
    if s == gone_by:
        chat["summary"] = dict(kept)
        return dict(kept)
    if s != kept:
        chat.pop("night", None)
    return None


def clean_ready(r, messages: list) -> dict | None:
    """A chat's ready note (FR-2) as saved; None when it is not one or the messages it covers changed."""
    if (not isinstance(r, dict) or not isinstance(r.get("text"), str) or not r["text"].strip()
            or not _whole(r.get("upto")) or not isinstance(r.get("mark"), str)
            or not r["mark"] or r["mark"] != ready_mark(messages, r["upto"])):
        return None
    out = {"text": r["text"].strip()[:HANDOFF_CHARS], "upto": r["upto"], "at": _number(r.get("at"), 0),
           "model": str(r.get("model") or "")[:200], "mark": r["mark"]}
    secs = note_secs(r.get("secs"))
    if secs is not None:
        out["secs"] = secs  # FR-9 (42.1)
    return out


NOTE_SECS_MOST = 24 * 3600
note_clock = time.monotonic  # FR-9: what a note's time is counted with (a test sets its own)


def note_secs(value) -> int | None:
    """Spec 042 FR-9 (42.1): how long a note took, in whole seconds; None when `value` is not such a time."""
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value < 0:
        return None
    return min(round(value), NOTE_SECS_MOST)


_note_guard = threading.Lock()
_note_locks: dict[str, threading.Lock] = {}


def _note_lock(chat_id: str) -> threading.Lock:
    with _note_guard:
        return _note_locks.setdefault(chat_id, threading.Lock())


def write_note(source: dict, gone=None, quiet: bool = False) -> dict:
    """Spec 042: the handoff note of `source`, written by the note model on this PC. A ready note that covers
    every message is used as it is (no request); an older one is the "Summary so far", and only the messages
    after it are read, with their facts. Without one, as spec 041: the old handoff and the summary, then the
    messages after the summary, with the facts of the summarised part (FR-12). A second call for the same chat
    waits for the first and uses its note. What is written is kept as the chat's ready note.
    {"text", "upto", "at", "model", "asked"} or {"error"}."""
    messages = source.get("messages") or []
    if not messages:
        return {"error": "This chat has nothing to hand over yet."}
    with _note_lock(source.get("id") or ""):
        ready = clean_ready(STORE.ready_of(source.get("id")), messages) or clean_ready(source.get("ready"), messages)
        if ready and ready["upto"] == len(messages):
            return dict(ready, asked=0)
        if ready:
            before, start, facts_from = ready["text"], ready["upto"], ready["upto"]
        else:
            h = source.get("handoff") if isinstance(source.get("handoff"), dict) else {}
            s = source.get("summary") if isinstance(source.get("summary"), dict) else {}
            start = s["upto"] if s.get("text") and isinstance(s.get("upto"), int) else 0
            before = "\n\n".join(x.strip() for x in (str(h.get("text") or ""), s.get("text", "") if start else "")
                                 if x.strip())
            facts_from = 0
        lines = _talk_lines(messages[start:]) or ["(Nothing came after the summary.)"]
        facts = chat_memory.handoff_facts(source, TALK_PART, HANDOFF_FACTS, start=facts_from)
        if facts:  # FR-12: no extra request, so a very long chat takes about as long as a short one
            lines = [FACTS_HEAD] + facts + [FACTS_END] + lines
        began = note_clock()
        note = _summarise(lines, note_model(source.get("model") or ""), before, HANDOFF_PROMPT, gone, "handoff",
                          HANDOFF_TOKENS, 2 * HANDOFF_CHARS, quiet=quiet)
        if "error" in note:
            return note
        secs = note_secs(note_clock() - began)  # FR-9: loading the model included
        text = note["summary"]
        if len(text) > HANDOFF_CHARS:  # a note that ran long ends at the end of a line
            cut = text[:HANDOFF_CHARS]
            end = cut.rfind("\n")
            text = cut[:end].rstrip() if end > HANDOFF_CHARS // 2 else cut
        out = {"text": text, "upto": len(messages), "at": int(time.time() * 1000), "model": note["model"],
               "mark": ready_mark(messages, len(messages))}
        if secs is not None:
            out["secs"] = secs
        if source.get("id"):
            # A whole note is kept as the ready note even when its caller went away meanwhile (a request came,
            # or Cancel): a Continue waiting for it uses it (final review of spec 042). A note cut off between
            # its pieces never gets here.
            STORE.set_owned(source["id"], ready=out)
        if gone is not None and gone():
            return {"error": "Cancelled."}  # Cancel while the model wrote (review of spec 041)
        return dict(out, asked=note["asked"])


def add_to_note(chat_id: str, lines) -> dict | None:
    """Spec 042 FR-1: lines the note left out go under "Added by you:" at the end of the note, while it stays
    within ADD_MOST (HANDOFF_MOST for two merged notes). Only lines that are listed as left out; they leave the
    list. The new handoff, or None for a chat without one."""
    h = STORE.handoff_of(chat_id)
    if not h:
        return None
    h = json.loads(json.dumps(h))
    asked = set(x for x in (lines if isinstance(lines, list) else []) if isinstance(x, str))
    most = HANDOFF_MOST if h.get("with") else ADD_MOST
    text, added = h["text"], []
    for line in [x for x in h.get("left_out") or [] if x in asked]:
        piece = ("" if ("\n" + ADDED + "\n") in ("\n" + text + "\n") else "\n\n" + ADDED) + "\n- " + line
        if len(text) + len(piece) > most:
            break
        text += piece
        added.append(line)
    h["text"] = text
    h["left_out"] = [x for x in h.get("left_out") or [] if x not in added]
    if not h["left_out"]:
        h.pop("left_out")
    STORE.set_handoff(chat_id, h)
    return h


def brief_text(chat: dict, note: str) -> str:
    """Spec 042 FR-5: a chat as one Markdown text to carry on elsewhere: Goal of the chat (its title), Handoff,
    Plan, Pinned facts, Notes and Last request (the owner's words). Empty sections are left out."""
    messages = chat.get("messages") or []
    h = chat.get("handoff") if isinstance(chat.get("handoff"), dict) else {}
    plan = _open_plan(messages) or h.get("plan") or []
    notes = next((m["notes"] for m in reversed(messages) if m.get("role") == "tool"
                  and m.get("tool_name") == "keep_notes" and isinstance(m.get("notes"), list)), h.get("notes") or [])
    last = next((m.get("content") or "" for m in reversed(messages) if m.get("role") == "user"
                 and m.get("resume") is not True and (m.get("content") or "").strip()), "")
    parts = [("Goal of the chat", chat.get("title") or ""), ("Handoff", note),
             ("Plan", "\n".join(f"- [{x.get('status')}] {x.get('step')}" for x in plan)),
             ("Pinned facts", "\n".join("- " + p for p in chat.get("pins") or [])),
             ("Notes", "\n".join("- " + str(n) for n in notes)), ("Last request", last.strip())]
    return "\n\n".join(f"## {head}\n{text.strip()}" for head, text in parts if text and text.strip())


def _outline_entry(m: dict) -> dict | None:
    """What one saved message passes on to a chat continued from it: only what decides privacy (spec 032) and
    which page links may be opened. None when it decides nothing."""
    role = m.get("role")
    if role == "user":
        links = " ".join(agent_tools.URL_RE.findall(m.get("content") or ""))[:4000]
        out = {"role": "user", "content": links}
        if m.get("files") or m.get("attached"):
            out["attached"] = True
        if m.get("images"):
            out["images"] = True
        return out if links or len(out) > 2 else None
    if role != "tool" or not isinstance(m.get("tool_name"), str):
        return None
    name, content, ok = m["tool_name"][:100], str(m.get("content") or ""), m.get("ok") is not False
    if name == "web_search":
        text = "\n".join("   " + u for u in re.findall(r"(?m)^ {3}(https?://\S+)$", content))[:4000]
    elif not ok and name in agent_tools.CLOUD_CLOSED and "Output so far:" in content:
        text = "Output so far:"  # a command that was stopped brought its output so far (cloud_block)
    else:
        text = ""
    out = {"role": "tool", "tool_name": name, "ok": ok, "allowed": m.get("allowed") is True, "content": text}
    if m.get("private") is True:
        out["private"] = True  # spec 034: an example kept from a chat that read the owner's files
    counts = text or out.get("private") or (ok and (name in agent_tools.CLOUD_CLOSED or name in agent_tools.WEB_TOOLS))
    return out if counts else None


def handoff_outline(chat: dict) -> list[dict]:
    """The outline a continued chat keeps of the chats before it: each entry that decides privacy or links,
    once. The old chat's own handoff outline comes first. Above HANDOFF_OUTLINE entries, the ones that make a
    chat private stay and the newest of the others."""
    h = chat.get("handoff") if isinstance(chat.get("handoff"), dict) else {}
    entries = [e for e in (h.get("outline") if isinstance(h.get("outline"), list) else []) if isinstance(e, dict)]
    entries += [e for e in (_outline_entry(m) for m in chat.get("messages") or [] if isinstance(m, dict)) if e]
    return _outline_once(entries)


def _outline_once(entries: list[dict]) -> list[dict]:
    """Each outline entry once; above HANDOFF_OUTLINE, those that make a chat private and the newest others."""
    out, seen = [], set()
    for e in entries:
        key = json.dumps(e, sort_keys=True)
        if key not in seen:
            seen.add(key)
            out.append(e)
    if len(out) > HANDOFF_OUTLINE:
        private = [i for i, e in enumerate(out) if agent_tools.chat_kind([e])[0]][:HANDOFF_OUTLINE]
        others = [i for i in range(len(out)) if i not in set(private)]
        keep = set(private) | set(others[len(others) - (HANDOFF_OUTLINE - len(private)):] if len(private) < HANDOFF_OUTLINE else [])
        out = [e for i, e in enumerate(out) if i in keep]
    return out


def _open_plan(messages) -> list[dict] | None:
    """The newest plan of the task the chat was on (spec 023), if a step of it is not done yet."""
    for m in reversed(messages):
        if m.get("role") == "user" and not m.get("mid"):
            return None
        if m.get("role") == "tool" and isinstance(m.get("plan"), list) and m["plan"]:
            return m["plan"] if any(s.get("status") != "done" for s in m["plan"]) else None
    return None


def carries_on(chat: dict) -> bool:
    """The chat stopped in the middle of a task: its last message is not a finished answer, or its plan has a
    step that is not done. A chat continued from it then goes on by itself (spec 041, FR-6)."""
    messages = chat.get("messages") or []
    if not messages:
        return False
    last = messages[-1]
    if last.get("role") != "assistant" or last.get("tool_calls") or last.get("stopped"):
        return True
    return _open_plan(messages) is not None


def continue_chat(source: dict, new_id: str, gone=None) -> dict:
    """Spec 041: a model on this PC writes the handoff note of `source`, and a new chat starts from it.
    {"chat", "carry_on"} or {"error"}. Nothing is saved here, and `source` is not changed."""
    messages = source.get("messages") or []
    if not messages:
        return {"error": "This chat has nothing to hand over yet."}
    h = source.get("handoff") if isinstance(source.get("handoff"), dict) else {}
    note = write_note(source, gone)  # spec 042: a ready note, topped up, or a new one
    if "error" in note:
        return note
    if gone is not None and gone():
        return {"error": "Cancelled."}
    text = note["text"]
    title = source.get("title") or "New chat"
    notes = _notes_of(source)
    line = _chain(source)
    handoff = {"text": text, "from": source["id"], "title": title[:200], "at": int(time.time() * 1000),
               "outline": handoff_outline(source), "line": line[:chat_memory.LINE_MOST]}
    if notes:
        handoff["notes"] = list(notes)
    handoff.update(_written_by([note]))  # FR-9 (42.1)
    plan = _open_plan(messages)
    if plan:
        handoff["plan"] = [dict(step) for step in plan]
    left = chat_memory.left_out(text, chat_memory.fact_lines(source))
    if left:
        handoff["left_out"] = left  # spec 042 FR-1: what the note did not keep, for the owner to Add
    now = int(time.time() * 1000)
    chat = {"id": new_id, "title": CONTINUED + (title[len(CONTINUED):] if title.startswith(CONTINUED) else title)[:180],
            "model": source.get("model", ""), "created": now, "updated": now, "messages": [], "kind": "continued",
            "parent": source["id"], "handoff": handoff}
    if source.get("pins"):
        chat["pins"] = list(source["pins"])  # spec 042 FR-3
        if source.get("pins_private"):
            chat["pins_private"] = True
    return {"chat": chat, "carry_on": carries_on(source)}


def _written_by(notes: list) -> dict:
    """Spec 042 FR-9 (42.1): the model(s) that wrote the notes of a handoff, and how long that took in all.
    A time only when every note has one."""
    models = []
    for n in notes:
        if n.get("model") and n["model"] not in models:
            models.append(n["model"])
    out = {"model": " + ".join(models)[:200]} if models else {}
    times = [n.get("secs") for n in notes]
    if all(isinstance(x, int) for x in times):
        out["secs"] = note_secs(sum(times))
    return out


def _notes_of(chat: dict) -> list:
    """The newest notes of a chat (spec 027), or those its handoff brought."""
    h = chat.get("handoff") if isinstance(chat.get("handoff"), dict) else {}
    return next((m["notes"] for m in reversed(chat.get("messages") or []) if m.get("role") == "tool"
                 and m.get("tool_name") == "keep_notes" and isinstance(m.get("notes"), list)), h.get("notes") or [])


def _chain(chat: dict) -> list[str]:
    """A chat and the chats before it, the newest first: recall still finds the others when one of them is
    deleted (spec 041)."""
    h = chat.get("handoff") if isinstance(chat.get("handoff"), dict) else {}
    line = [chat["id"]]
    for cid in h.get("line") or ([h["from"]] if isinstance(h.get("from"), str) else []):
        if isinstance(cid, str) and cid not in line:
            line.append(cid)
    return line


MERGE_PART = 4000   # spec 042 FR-7: each chat's part of a merged chat's note
MERGE_TITLE = 100   # a chat's title in its "From" line


def _cut_at_line(text: str, most: int) -> str:
    if len(text) <= most:
        return text
    cut = text[:most]
    end = cut.rfind("\n")
    return (cut[:end] if end > most // 2 else cut).rstrip()


def merge_chats(a: dict, b: dict, new_id: str, gone=None) -> dict:
    """Spec 042 FR-7: a new chat that goes on from two chats. Its note is both notes (each kept as its chat's
    ready note), each under its chat's title; recall searches both lines; it is private, used the web or
    allowed links if either chat did; pins and notes of both, no plan. {"chat"} or {"error"}. Nothing is saved
    here, and neither chat is changed (but for its ready note)."""
    if a["id"] == b["id"]:
        return {"error": "Pick another chat to continue with."}
    if not a.get("messages") or not b.get("messages"):
        return {"error": "This chat has nothing to hand over yet."}
    parts, written = [], []
    for chat in (a, b):
        note = write_note(chat, gone)
        if "error" in note:
            return note
        if gone is not None and gone():
            return {"error": "Cancelled."}
        parts.append(_cut_at_line(note["text"], MERGE_PART))
        written.append(note)
    title_a, title_b = (a.get("title") or "New chat"), (b.get("title") or "New chat")
    text = (f"From \u201c{title_a[:MERGE_TITLE]}\u201d:\n{parts[0]}\n\n"
            f"From \u201c{title_b[:MERGE_TITLE]}\u201d:\n{parts[1]}")
    la, lb = _chain(a), _chain(b)
    line = []
    for cid in la[:max(chat_memory.LINE_MOST - len(lb), chat_memory.LINE_MOST // 2)] + lb:
        if cid not in line:
            line.append(cid)  # both chats always; the chats before them as far as there is room
    notes = []
    for n in _notes_of(a) + _notes_of(b):
        if n not in notes:
            notes.append(n)
    handoff = {"text": text, "from": a["id"], "title": title_a[:200], "with": {"id": b["id"], "title": title_b[:200]},
               "at": int(time.time() * 1000), "outline": _outline_once(handoff_outline(a) + handoff_outline(b)),
               "line": line[:chat_memory.LINE_MOST]}
    if notes:
        handoff["notes"] = notes
    handoff.update(_written_by(written))  # FR-9 (42.1)
    fa, fb = chat_memory.fact_lines(a), chat_memory.fact_lines(b)
    both = [x for pair in itertools.zip_longest(fa, fb) for x in pair if x is not None]  # each chat in turn
    left = chat_memory.left_out(text, both)
    if left:
        handoff["left_out"] = left
    bare = lambda t: t[len(CONTINUED):] if t.startswith(CONTINUED) else t  # noqa: E731
    now = int(time.time() * 1000)
    chat = {"id": new_id, "title": (CONTINUED + bare(title_a) + " + " + bare(title_b))[:180],
            "model": a.get("model", ""), "created": now, "updated": now, "messages": [], "kind": "continued",
            "parent": a["id"], "handoff": handoff}
    pins = clean_pins((a.get("pins") or []) + (b.get("pins") or []))
    if pins:
        chat["pins"] = pins
        if a.get("pins_private") or b.get("pins_private"):
            chat["pins_private"] = True
    return {"chat": chat}


def _clean_plan(raw) -> list[dict]:
    return [
        {"step": str(s["step"])[:agent_tools.PLAN_TEXT], "status": s["status"]}
        for s in (raw if isinstance(raw, list) else [])
        if isinstance(s, dict) and isinstance(s.get("step"), str) and s.get("status") in ("done", "now", "todo")
    ][:agent_tools.PLAN_STEPS]


def clean_outline(raw, limit: int = HANDOFF_OUTLINE, chars: int = 4000) -> list[dict]:
    """Outline entries as they are kept or passed on; anything malformed is left out."""
    out = []
    for m in raw if isinstance(raw, list) else []:
        if isinstance(m, dict) and m.get("role") in ("user", "tool", "assistant"):
            step = {"role": m["role"], "content": str(m.get("content") or "")[:chars]}
            step.update({k: m[k] for k in OUTLINE_KEYS if k in m and isinstance(m[k], (str, bool))})
            out.append(step)
    return out[:limit]


def clean_handoff(h) -> dict | None:
    """A continued chat's handoff as it is saved (spec 041); None if it is not one."""
    if (not isinstance(h, dict) or not isinstance(h.get("text"), str) or not h["text"].strip()
            or not isinstance(h.get("from"), str) or not CHAT_ID.match(h["from"])):
        return None
    out = {"text": h["text"].strip()[:HANDOFF_MOST], "from": h["from"], "title": str(h.get("title") or "")[:200],
           "at": _number(h.get("at"), 0), "outline": clean_outline(h.get("outline"))}
    left = [" ".join(x.split())[:chat_memory.FACT_LINE] for x in (h.get("left_out") if isinstance(h.get("left_out"), list)
                                                                  else []) if isinstance(x, str) and x.strip()]
    if left:
        out["left_out"] = left[:chat_memory.LEFT_OUT_MOST]  # spec 042 FR-1
    w = h.get("with")
    if isinstance(w, dict) and isinstance(w.get("id"), str) and CHAT_ID.match(w["id"]):
        out["with"] = {"id": w["id"], "title": str(w.get("title") or "")[:200]}  # spec 042 FR-7: a merged chat
    line = [x for x in (h.get("line") if isinstance(h.get("line"), list) else [])
            if isinstance(x, str) and CHAT_ID.match(x)][:chat_memory.LINE_MOST]
    if line:
        out["line"] = line
    notes = agent_tools.clean_notes(h.get("notes"))
    if notes:
        out["notes"] = notes
    plan = _clean_plan(h.get("plan"))
    if plan:
        out["plan"] = plan
    if isinstance(h.get("model"), str) and h["model"].strip():
        out["model"] = h["model"].strip()[:200]  # FR-9 (42.1): who wrote the note
    secs = note_secs(h.get("secs"))
    if secs is not None:
        out["secs"] = secs
    return out


# ---------------------------------------------------------------- saved chats

def _number(value, default: int) -> int:
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else default


STUCK_WHY = ("steps", "limit", "unsure")  # spec 035: steps failed, ran out of steps, said it was not sure


def _thoughts(value) -> list[str]:
    """43.4 (spec 043 FR-19): the thinking of tries that stopped before their answer: text only, the newest six."""
    return [t for t in (value if isinstance(value, list) else []) if isinstance(t, str) and t.strip()][-6:]


def clean_chat(chat_id: str, data) -> dict | None:
    if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
        return None
    messages = []
    for m in data["messages"]:
        if not isinstance(m, dict) or not isinstance(m.get("content"), str):
            return None
        role = m.get("role")
        if role == "user":
            out = {"role": "user", "content": m["content"]}
            if _stamp(m.get("at")):
                out["at"] = int(m["at"])  # when it was sent: the model reads the time of day from it (spec 021)
            if _images(m.get("images")):
                out["images"] = m["images"]
            files = [
                {"name": f["name"][:200], "text": f["text"], "cut": f.get("cut") is True}
                for f in (m.get("files") if isinstance(m.get("files"), list) else [])
                if isinstance(f, dict) and isinstance(f.get("name"), str) and isinstance(f.get("text"), str)
            ]
            if files:
                out["files"] = files
            if m.get("mid") is True:
                out["mid"] = True  # spec 024: written while the assistant worked; the task goes on across it
            if m.get("resume") is True:
                out["resume"] = True  # spec 025: the note to carry on after an interruption, not shown in the chat
            r = m.get("recalled")
            if isinstance(r, dict) and isinstance(r.get("text"), str) and r["text"].strip():
                # spec 039: what the app found in the chat's saved memory for this message; the model gets it
                # with the message every time, so its memory of the chat does not change from request to request
                count = r.get("count")
                out["recalled"] = {"text": r["text"][:chat_memory.AUTO_CHARS + 200],
                                   "count": count if isinstance(count, int) and not isinstance(count, bool)
                                   and 0 < count <= 20 else 1}
        elif role == "assistant":
            out = {"role": "assistant", "content": m["content"]}
            if isinstance(m.get("thinking"), str) and m["thinking"]:
                out["thinking"] = m["thinking"]
            if m.get("stopped") is True:
                out["stopped"] = True
            if m.get("restarted") is True:
                out["restarted"] = True  # spec 043: the engine restarted while this was written; it was asked again
            if m.get("spare") is True:
                out["spare"] = True  # spec 046: Basalt froze twice, and Ollama wrote this
            earlier = _thoughts(m.get("earlier"))
            if earlier:
                out["earlier"] = earlier  # 43.4: what it thought in tries that stopped; shown, never sent to the model
            if isinstance(m.get("model"), str) and m["model"]:
                out["model"] = m["model"][:200]  # which model wrote this reply
            speed = m.get("speed")
            if isinstance(speed, (int, float)) and not isinstance(speed, bool) and 0 < speed < 100_000:
                out["speed"] = int(speed)  # spec 022: how fast it wrote, in tokens a second
            calls = _tool_calls(m.get("tool_calls"))
            if calls:
                out["tool_calls"] = calls
        elif role == "tool" and isinstance(m.get("tool_name"), str):
            # one step the assistant took: `content` is what the model saw, `label` what the chat shows
            out = {"role": "tool", "tool_name": m["tool_name"][:100], "content": m["content"],
                   "label": str(m.get("label") or "")[:300], "ok": m.get("ok") is not False}
            if m.get("allowed") is True:
                out["allowed"] = True  # a web step the owner allowed on its card (spec 010)
            if m.get("trimmed") is True:
                # spec 021: taken out of the model's memory to make room; the chat on screen still shows it all
                out["trimmed"] = True
            if m.get("private") is True:
                out["private"] = True  # spec 034: an example kept from a chat that read the owner's files
            plan = _clean_plan(m.get("plan"))
            if plan:
                out["plan"] = plan  # spec 023: the checklist as it was at this step
            if m["tool_name"] == "keep_notes" and isinstance(m.get("notes"), list):
                out["notes"] = agent_tools.clean_notes(m["notes"])  # spec 039: the model's notes from this step on
        else:
            return None
        messages.append(out)
    now = int(time.time() * 1000)
    out = {
        "id": chat_id,
        "title": str(data.get("title") or "New chat")[:200],
        "model": str(data.get("model") or "")[:200],
        "created": _number(data.get("created"), now),
        "updated": _number(data.get("updated"), now),
        "messages": messages,
    }
    if data.get("pinned") is True:
        out["pinned"] = True  # spec 022: kept at the top of the chat list
    if (data.get("kind") in ("fork", "side", "continued") and isinstance(data.get("parent"), str)
            and CHAT_ID.match(data["parent"])):
        # spec 028: a fork (a copy up to one message, going its own way) or a side chat (a question on the side);
        # spec 041: a chat continued from another one, with its handoff; a fork or side chat of one keeps it
        out["kind"], out["parent"] = data["kind"], data["parent"]
        handoff = clean_handoff(data.get("handoff"))
        if handoff:
            out["handoff"] = handoff
    s = data.get("summary")
    if (isinstance(s, dict) and isinstance(s.get("text"), str) and s["text"].strip()
            and isinstance(s.get("upto"), int) and not isinstance(s["upto"], bool) and 0 < s["upto"] <= len(messages)):
        # spec 012: the model sees this summary instead of the messages before `upto`; the screen shows them all
        out["summary"] = {"text": s["text"].strip()[:SUMMARY_CHARS], "upto": s["upto"]}
        chapters = clean_chapters(data.get("chapters"), s["upto"], len(messages))
        if chapters:
            out["chapters"] = chapters  # spec 040
    stuck = data.get("stuck")
    if (isinstance(stuck, dict) and isinstance(stuck.get("why"), list) and isinstance(stuck.get("n"), int)
            and not isinstance(stuck["n"], bool) and 0 < stuck["n"] <= len(messages)):
        # spec 035: the reply looked stuck; the card offering the Thinker or free cloud help stays until used
        why = [w for w in stuck["why"] if w in STUCK_WHY][:3]
        if why:
            out["stuck"] = {"why": why, "n": stuck["n"]}
    lost = data.get("lost")
    if (isinstance(lost, dict) and isinstance(lost.get("n"), int) and not isinstance(lost["n"], bool)
            and 0 < lost["n"] <= len(messages) and _thoughts(lost.get("texts"))):
        # 43.4: the newest reply ended without an answer; what the model thought stays above the line that says so
        out["lost"] = {"n": lost["n"], "texts": _thoughts(lost.get("texts"))}
    used = data.get("used")
    if isinstance(used, int) and not isinstance(used, bool) and 0 < used < 10_000_000:
        out["used"] = used  # tokens the last reply filled of the model's room: the memory bar shows it
    # spec 021: `counted` is how many messages `used` covers (what came later is worked out and added), and
    # `fixed` is the size of the app's own instructions and tools in this chat's requests (fixed_tokens).
    for key, top in (("counted", len(messages)), ("fixed", 1_000_000)):
        n = data.get(key)
        if isinstance(n, int) and not isinstance(n, bool) and 0 < n <= top:
            out[key] = n
    pins = clean_pins(data.get("pins"))
    if pins:
        out["pins"] = pins  # spec 042 FR-3
        if data.get("pins_private") is True:
            out["pins_private"] = True
    ready = clean_ready(data.get("ready"), messages)
    if ready:
        out["ready"] = ready  # spec 042 FR-2: written by the server only (Store.put keeps the stored one)
    night = clean_night(data.get("night"))
    if night:
        out["night"] = night  # spec 042 FR-6: written by the server only
    return out


def with_standing(chat_id, messages) -> list:
    """Spec 041: what the page sent of a chat, after the outline its saved handoff carries (the chats before it).
    Every privacy decision about a continued chat, or a fork or side chat of one, reads it this way."""
    h = STORE.handoff_of(chat_id) or {}
    return list(h.get("outline") or []) + (messages if isinstance(messages, list) else [])


def learn_change(body: dict) -> dict:
    """Spec 034: one change to what the assistant learned, from Access or Keep as example."""
    do = body.get("do")
    if do == "add_lesson":
        learned.add_lesson(body.get("text"))
    elif do == "edit_lesson":
        learned.edit_lesson(body.get("id"), body.get("text"))
    elif do == "remove_lesson":
        learned.remove_lesson(body.get("id"))
    elif do == "keep_example":
        # The owner's question and the answer they kept. The outline of the chat says whether it read the
        # owner's files: then the example is private (never given to a chat that used the web).
        private = agent_tools.chat_kind(with_standing(body.get("chat"), body.get("messages")))[0]
        learned.add_example(body.get("question"), body.get("answer"), "kept", str(body.get("model") or ""), private)
    elif do == "remove_example":
        learned.remove_example(body.get("id"))
    else:
        raise learned.LearnError("Unknown change.")
    return learned.public()


def fork_chat(source: dict, upto, kind: str, new_id: str) -> dict:
    """Spec 028: a new chat with the first `upto` messages of `source` (all of them if not given).

    It never ends halfway through a step: an answer that asked for tools whose results are not kept is left out.
    The summary of the older part stays if it covers only messages that are kept (else the newest earlier part
    that does, spec 040). The memory count is left out:
    it is worked out again."""
    messages = source["messages"]
    n = len(messages) if not isinstance(upto, int) or isinstance(upto, bool) else max(0, min(upto, len(messages)))
    kept = [dict(m) for m in messages[:n]]
    while kept and (kept[-1]["role"] == "tool" or (kept[-1]["role"] == "assistant" and kept[-1].get("tool_calls"))
                    or (kept[-1]["role"] == "user" and kept[-1].get("resume"))):
        kept.pop()  # an unfinished step, or the hidden note to continue one (spec 025)
    title = source.get("title") or "New chat"
    now = int(time.time() * 1000)
    out = {"id": new_id, "title": ("Side chat: " if kind == "side" else "Fork: ") + title[:180], "model": source.get("model", ""),
           "created": now, "updated": now, "messages": kept, "kind": kind, "parent": source["id"]}
    if source.get("handoff"):
        # spec 041: a fork or side chat of a continued chat goes on from the same handoff, and keeps its standing
        out["handoff"] = json.loads(json.dumps(source["handoff"]))
    if source.get("pins"):
        out["pins"] = list(source["pins"])  # spec 042 FR-3
        if source.get("pins_private"):
            out["pins_private"] = True
    if source.get("summary"):
        out["summary"] = dict(source["summary"])
        if source.get("chapters"):
            out["chapters"] = [dict(c) for c in source["chapters"]]
        cut_summary(out, len(kept))  # spec 040: before the summary's end, the chapter before the fork's end
    return out


class Store:
    """Chats on disk, one JSON file each, with a small in-memory list for the sidebar."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.index: dict[str, dict] | None = None
        self.handoffs: dict[str, dict] = {}  # spec 041: each continued chat's handoff, as saved
        self.owned: dict[str, dict] = {}  # spec 042: the fields only the server writes (OWNED), as saved
        self.shape: dict[str, dict] = {}  # spec 042: each chat's message count and summary, for the background work

    OWNED = ("ready", "night", "pins_private")

    def _keep(self, index: dict, chat: dict) -> None:
        index[chat["id"]] = self._meta(chat)
        if chat.get("handoff"):
            self.handoffs[chat["id"]] = chat["handoff"]
        else:
            self.handoffs.pop(chat["id"], None)
        self.shape[chat["id"]] = {"n": len(chat["messages"]), "summary": bool(chat.get("summary"))}
        owned = {k: chat[k] for k in self.OWNED if chat.get(k)}
        if owned:
            self.owned[chat["id"]] = owned
        else:
            self.owned.pop(chat["id"], None)

    @staticmethod
    def _path(chat_id: str, trash: bool = False) -> str:
        return os.path.join(TRASH_DIR if trash else CHATS_DIR, chat_id + ".json")

    @staticmethod
    def _meta(chat: dict) -> dict:
        meta = {k: chat.get(k) for k in ("id", "title", "model", "updated")}
        if chat.get("pinned"):
            meta["pinned"] = True  # spec 022
        if chat.get("kind"):
            meta["kind"], meta["parent"] = chat["kind"], chat["parent"]  # spec 028
        return meta

    def _load(self) -> dict[str, dict]:
        if self.index is None:
            index = {}
            self.handoffs = {}
            self.owned = {}
            self.shape = {}
            for name in os.listdir(CHATS_DIR):
                m = CHAT_FILE.match(name)
                if not m:
                    continue
                try:
                    with open(os.path.join(CHATS_DIR, name), encoding="utf-8") as f:
                        chat = clean_chat(m.group(1), json.load(f))
                except (OSError, ValueError) as exc:
                    log.warning("skipping %s: %s", name, exc)
                    continue
                if chat:
                    self._keep(index, chat)
            self.index = index
        return self.index

    def list(self) -> list[dict]:
        with self.lock:
            return sorted(self._load().values(), key=lambda c: c.get("updated") or 0, reverse=True)

    def get(self, chat_id: str) -> dict | None:
        with self.lock:
            try:
                with open(self._path(chat_id), encoding="utf-8") as f:
                    return clean_chat(chat_id, json.load(f))
            except (OSError, ValueError):
                return None

    def put(self, chat_id: str, data) -> bool:
        chat = clean_chat(chat_id, data)
        if chat is None:
            return False
        raised = chat.get("pins_private") is True  # the page (or a chat made from one) may raise it, never clear it
        for key in self.OWNED:
            chat.pop(key, None)  # spec 042: never from the page
        swapped = None
        with self.lock:
            index = self._load()
            if chat_id in index:
                chat.update(self.owned.get(chat_id) or {})
                swapped = night_rule(chat)  # spec 042 FR-6: a stale page does not bring back the old summary
                # spec 041: a handoff is fixed when the chat is made (continued, or forked from such a chat). The
                # page cannot drop, change or add one, or the chat's private standing with it.
                stored = self.handoffs.get(chat_id)
                if stored:
                    meta = index[chat_id]
                    chat.update(kind=meta.get("kind") or chat.get("kind"), parent=meta.get("parent") or chat.get("parent"),
                                handoff=stored)
                else:
                    chat.pop("handoff", None)
            if chat.get("pins") and (raised or chat.get("pins_private") or pins_private_now(chat)):
                chat["pins_private"] = True
            else:
                chat.pop("pins_private", None)
            tmp = self._path(chat_id) + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(chat, f, ensure_ascii=False)
            os.replace(tmp, self._path(chat_id))
            self._keep(index, chat)
        if chat.get("summary") or chat.get("handoff") or any(m.get("trimmed") for m in chat["messages"]):
            chat_memory.start_index(chat_id)  # spec 039: what the model no longer sees becomes searchable
        return swapped or True  # spec 042: the summary the server kept instead of the page's, for the page

    def _rewrite(self, chat_id: str, change) -> bool:
        """Read one saved chat, let `change(chat)` change it, write it back (like set_model). False when it is
        not saved, or when `change` returns False (nothing to write)."""
        with self.lock:
            try:
                index = self._load()
                with open(self._path(chat_id), encoding="utf-8") as f:
                    chat = clean_chat(chat_id, json.load(f))
            except (OSError, ValueError):
                return False
            if not chat:
                return False
            chat.update(self.owned.get(chat_id) or {})
            if self.handoffs.get(chat_id):
                chat["handoff"] = self.handoffs[chat_id]
            if change(chat) is False:
                return False
            tmp = self._path(chat_id) + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(chat, f, ensure_ascii=False)
            os.replace(tmp, self._path(chat_id))
            self._keep(index, chat)
        return True

    def set_owned(self, chat_id, **fields) -> bool:
        """Spec 042: write fields only the server writes (`ready`, `night`; `summary` for the night tidy-up). None
        removes a field."""
        if not isinstance(chat_id, str) or not CHAT_ID.match(chat_id):
            return False

        def change(chat):
            for key, value in fields.items():
                if value is None:
                    chat.pop(key, None)
                else:
                    chat[key] = value
        return self._rewrite(chat_id, change)

    def set_handoff(self, chat_id, handoff: dict) -> bool:
        """Spec 042: the server changes a saved handoff (Add on the handoff card)."""
        if not isinstance(chat_id, str) or not CHAT_ID.match(chat_id) or not self.handoff_of(chat_id):
            return False
        clean = clean_handoff(handoff)
        return bool(clean) and self._rewrite(chat_id, lambda chat: chat.update(handoff=clean))

    def due(self) -> list[str]:
        """Spec 042 FR-2: the chats that may want a ready note (a summary, and no ready note or one READY_AFTER
        messages old), the newest first. Worked out from the list, without reading the chats."""
        with self.lock:
            try:
                index = self._load()
            except OSError:
                return []
            out = []
            for cid, meta in sorted(index.items(), key=lambda kv: kv[1].get("updated") or 0, reverse=True):
                shape = self.shape.get(cid) or {}
                ready = (self.owned.get(cid) or {}).get("ready")
                if shape.get("summary") and (not ready or shape["n"] - ready["upto"] >= READY_AFTER):
                    out.append(cid)
            return out

    def ready_of(self, chat_id) -> dict | None:
        """Spec 042: the saved ready note of a chat, or None."""
        if not isinstance(chat_id, str) or not chat_id:
            return None
        with self.lock:
            try:
                self._load()
            except OSError:
                return None
            return (self.owned.get(chat_id) or {}).get("ready")

    def owned_of(self, chat_id, key: str):
        """A field only the server writes, of a saved chat; None when there is none."""
        if not isinstance(chat_id, str) or not chat_id:
            return None
        with self.lock:
            try:
                self._load()
            except OSError:
                return None
            return (self.owned.get(chat_id) or {}).get(key)

    def night_of(self, chat_id) -> dict | None:
        """Spec 042: what the night tidy-up did to a chat's summary, or None."""
        if not isinstance(chat_id, str) or not chat_id:
            return None
        with self.lock:
            try:
                self._load()
            except OSError:
                return None
            return (self.owned.get(chat_id) or {}).get("night")

    def handoff_of(self, chat_id) -> dict | None:
        """Spec 041: the saved handoff of a continued chat (or of a fork or side chat of one), or None."""
        if not isinstance(chat_id, str) or not chat_id:
            return None
        with self.lock:
            try:
                self._load()
            except OSError:
                return None  # no chats folder yet: no saved chat, so no handoff
            return self.handoffs.get(chat_id)

    def model_of(self, chat_id) -> str:
        """The model this chat's file names, or '' (no such chat)."""
        if not isinstance(chat_id, str) or not chat_id:
            return ""
        with self.lock:
            try:
                return (self._load().get(chat_id) or {}).get("model") or ""
            except OSError:
                return ""  # no chats folder yet: a wake-up does not fail for it

    def set_model(self, chat_id: str, model) -> bool:
        """Spec 037: the owner picked another model in the menu. Only the model is written, never the chat the
        page holds: another page (the phone) may have newer messages in it. The chat keeps its place in the list."""
        if not isinstance(model, str) or not model.strip():
            return False
        with self.lock:
            index = self._load()
            try:
                with open(self._path(chat_id), encoding="utf-8") as f:
                    chat = clean_chat(chat_id, json.load(f))
            except (OSError, ValueError):
                return False
            if not chat:
                return False
            chat["model"] = model[:200]
            tmp = self._path(chat_id) + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(chat, f, ensure_ascii=False)
            os.replace(tmp, self._path(chat_id))
            self._keep(index, chat)
        return True

    def delete(self, chat_id: str) -> bool:
        """Move the chat to chats/deleted (it can be restored)."""
        with self.lock:
            index = self._load()
            try:
                os.replace(self._path(chat_id), self._path(chat_id, trash=True))
            except OSError:
                return False
            index.pop(chat_id, None)
            self.handoffs.pop(chat_id, None)
            self.owned.pop(chat_id, None)
            self.shape.pop(chat_id, None)
        chat_memory.forget(chat_id)  # spec 039 (worked out again if the chat is restored and goes on)
        return True

    def restore(self, chat_id: str) -> bool:
        with self.lock:
            index = self._load()
            try:
                os.replace(self._path(chat_id, trash=True), self._path(chat_id))
                with open(self._path(chat_id), encoding="utf-8") as f:
                    chat = clean_chat(chat_id, json.load(f))
            except (OSError, ValueError):
                return False
            if chat:
                self._keep(index, chat)
        return bool(chat)


STORE = Store()


# ---------------------------------------------------------------- web server

class Handler(BaseHTTPRequestHandler):
    server_version = "OllamaChat"
    sys_version = ""

    def log_message(self, fmt, *args):  # no console under pythonw; problems go to server.log
        pass

    remote = False  # True while handling a request that came from the owner's phone through Tailscale

    def came_through(self) -> str | None:
        """The host name a forwarded request asked for; None for a request made on this PC itself.

        Tailscale's `serve` passes the phone's requests on from this PC, so they also arrive from
        127.0.0.1. What gives them away is the forwarding headers it adds, or a host name that is not
        this PC's local one. Anything that looks forwarded gets the stricter, remote treatment.
        """
        h = self.headers
        forwarded = any(h.get(k) for k in ("X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "Forwarded",
                                           "Tailscale-User-Login", "Tailscale-User-Name"))
        host = (h.get("X-Forwarded-Host") or h.get("Host") or "").split(",")[0].strip().lower()
        if forwarded or host not in ALLOWED_HOSTS:
            return host
        return None

    def allowed(self, mutating: bool) -> bool:
        """Only the page this server serves may use it: on this PC, or on the owner's phone when that is on."""
        self.remote = False
        host = self.came_through()
        site_ok = self.headers.get("Sec-Fetch-Site") in (None, "same-origin", "none")
        origin = self.headers.get("Origin")
        if host is None:
            if not site_ok:
                return False
            return origin in ALLOWED_ORIGINS if mutating else origin is None or origin in ALLOWED_ORIGINS
        # From outside this PC. Accept only: phone access on, this PC's own Tailscale name, and the one
        # sign-in the owner set. Tailscale adds the sign-in itself and removes any copy a client sent.
        self.remote = True
        phone = agent_tools.load_settings()["phone"]
        login = (self.headers.get("Tailscale-User-Login") or "").strip().lower()
        why = ""
        if not (phone["on"] and phone["host"] and phone["login"]):
            why = "phone access is off"
        elif host != phone["host"].lower():
            why = "unexpected host name"
        elif not login or login != phone["login"].lower():
            why = "not the owner's Tailscale sign-in"
        elif not site_ok:
            why = "request from another site"
        else:
            own = "https://" + phone["host"].lower()
            if not (origin == own if mutating else origin is None or origin == own):
                why = "request from another site"
        if why:
            log.info("refused a request from outside this PC: %s (%s %s)", why, self.command, self.path.split("?", 1)[0])
        return not why

    def send_body(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, code: int, obj) -> None:
        self.send_body(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return None
        if length < 0 or length > MAX_BODY:
            return None
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None

    def read_dict(self) -> dict:
        data = self.read_json()
        return data if isinstance(data, dict) else {}

    def handle_request(self, mutating: bool) -> None:
        try:
            if not self.allowed(mutating):
                self.send_json(403, {"error": "forbidden"})
                return
            path = self.path.split("?", 1)[0]
            if asking(self.command, path):
                mark_asked()  # spec 042: background work waits while the owner uses the app
            handler = getattr(self, "on_" + self.command.lower())
            if not handler(path):
                self.send_json(404, {"error": "not found"})
        except (ConnectionError, TimeoutError):
            pass  # the page went away
        except Exception:  # noqa: BLE001 - keep the server alive, record the problem
            log.exception("%s %s failed", self.command, self.path)
            try:
                self.send_json(500, {"error": "internal error"})
            except OSError:
                pass

    def do_GET(self):
        self.handle_request(False)

    def do_POST(self):
        self.handle_request(True)

    def do_PUT(self):
        self.handle_request(True)

    def do_DELETE(self):
        self.handle_request(True)

    # --- routes: each returns True when it answered

    def on_get(self, path: str) -> bool:
        if path in STATIC:
            name, ctype = STATIC[path]
            with open(os.path.join(WEB_DIR, name), "rb") as f:
                self.send_body(200, f.read(), ctype, {"Content-Security-Policy": CSP, "Referrer-Policy": "no-referrer"})
            return True
        if path == "/api/ping":
            self.send_json(200, {"app": APP_ID, "remote": self.remote})
            return True
        if path == "/api/status":
            self.send_json(200, status())
            return True
        if path == "/api/chats":
            self.send_json(200, {"chats": STORE.list()})
            return True
        if path == "/api/settings":
            self.send_json(200, agent_tools.public_settings(self.remote))
            return True
        if path == "/api/learned":
            self.send_json(200, learned.public(self.remote))  # spec 034: rules and examples, for Access
            return True
        if path == "/api/background":
            # spec 027: what runs besides the reply on screen, in the app and on this PC
            docs = doc_search.status()
            machine = dict(background.pc())
            if engine_kind() == "basalt":
                running, partly = BASALT.ready(), False  # spec 043: the app's own knowledge of its engine
            else:
                try:
                    running = [m for m in ollama("api/ps", timeout=3).get("models", [])
                               if "completion" in capabilities(m.get("name") or m.get("model") or "",
                                                               m.get("digest") or "")]
                except (OSError, ValueError):
                    running = []
                partly = any((m.get("size_vram") or 0) < (m.get("size") or 0) for m in running)
            machine["slow"] = background.slow_reasons(machine, bool(running), partly)  # spec 029
            self.send_json(200, {"app": {"waking": warming(), "pictures": pictures.busy,
                                         "documents": {k: docs.get(k) for k in ("state", "file", "done", "total")}},
                                 "pc": machine})
            return True
        if path == "/api/fits":
            self.send_json(200, fits.look())  # spec 044: what llmfit says fits this PC, kept for an hour
            return True
        if path == "/api/documents/status":
            self.send_json(200, doc_search.status())
            return True
        if path == "/api/voice/status":
            self.send_json(200, voice.status())
            return True
        if path == "/api/gmail/status":
            import gmail
            state = gmail.status()
            if self.remote:
                state["client_file"] = ""  # a path on the PC is of no use on the phone
            self.send_json(200, state)
            return True
        if path.startswith("/api/access/"):
            # Spec 020: what the Access window shows besides the settings (the steps taken lately, the
            # phone address as a QR code). It only reads; see access_center.py.
            answer = access_center.answer_get(path, self.remote, STORE)
            if answer is not None:
                self.send_json(200, answer)
                return True
        m = CHAT_PATH.match(path)
        if m and m.group(2) == "/ready":  # spec 042 FR-2: the page asks whether a ready note was written meanwhile
            self.send_json(200, {"ready": STORE.ready_of(m.group(1)), "night": STORE.night_of(m.group(1))})
            return True
        if m and not m.group(2):
            chat = STORE.get(m.group(1))
            if chat:
                self.send_json(200, chat)
            else:
                self.send_json(404, {"error": "chat not found"})
            return True
        return False

    def pc_only(self) -> bool:
        """What the assistant may do is changed at the PC, never from the phone. True if it refused."""
        if self.remote:
            self.send_json(403, {"error": "This can only be changed at the PC."})
        return self.remote

    def on_put(self, path: str) -> bool:
        if path == "/api/settings":
            if self.pc_only():
                return True
            change = self.read_json()
            pick = change.get("note_model") if isinstance(change, dict) else None
            if isinstance(pick, str) and pick and (is_cloud(pick) or pick not in installed_chat_models()):
                # spec 042 FR-4: notes are written on this PC, by a model that is here
                self.send_json(400, {"error": "That model is not on this PC."})
                return True
            was = engine_kind()
            result = agent_tools.update_settings(change)
            if result["engine"] != was:
                # spec 043 FR-12: the other engine answers from the next message on. What was known about the
                # old one's models is forgotten, and Basalt gives the card back when Ollama takes over.
                log.info("the engine is now %s", result["engine"])
                for known in (_sizes, _caps, _levels):
                    known.clear()
                stop_warm()
                if result["engine"] != "basalt":
                    BASALT.stop("the engine was switched to Ollama")
            touched = isinstance(change, dict) and (
                "remove_doc_folder" in change or "documents" in (change.get("access") or {}))
            if touched and result["access"]["documents"]:
                doc_search.start_update()  # the library follows its folders
            self.send_json(200, result)
            return True
        m = CHAT_PATH.match(path)
        if m and m.group(2) == "/model":  # spec 037: the model picked in the menu, saved at once
            body = self.read_dict()
            if STORE.set_model(m.group(1), body.get("model")):
                self.send_json(200, {"ok": True})
            else:
                self.send_json(404, {"error": "chat not found"})
            return True
        if not m or m.group(2):
            return False
        kept = STORE.put(m.group(1), self.read_json())
        if kept:
            self.send_json(200, {"ok": True, "summary": kept} if isinstance(kept, dict) else {"ok": True})
        else:
            self.send_json(400, {"error": "bad chat"})
        return True

    def on_delete(self, path: str) -> bool:
        m = CHAT_PATH.match(path)
        if not m or m.group(2):
            return False
        if STORE.delete(m.group(1)):
            self.send_json(200, {"ok": True})
        else:
            self.send_json(404, {"error": "chat not found"})
        return True

    def on_post(self, path: str) -> bool:
        if path == "/api/chat":
            with replying():  # no wake-up starts while a reply is written (spec 021)
                self.chat()
            return True
        if path == "/api/compact":
            # A long chat's older part is summarised by a model on this PC (spec 012).
            with replying():
                result = compact(self.read_dict())
            self.send_json(200 if "summary" in result else 400, result)
            return True
        if path == "/api/memory/recall":
            # Spec 039: what in this chat's hidden part belongs to the message the owner is sending. Read from
            # the saved chat on this PC; nothing leaves it.
            body = self.read_dict()
            chat_id = body.get("chat") if isinstance(body.get("chat"), str) and CHAT_ID.match(body["chat"]) else ""
            try:
                found = chat_memory.auto(chat_id, str(body.get("text") or "")[:4000]) if chat_id else {}
            except Exception:  # noqa: BLE001  the message is sent without it; never an error for the owner
                log.exception("chat memory: recall for %s failed", chat_id)
                found = {}
            self.send_json(200, {"text": found.get("text") or "", "count": found.get("count") or 0,
                                 "steps": found.get("steps") or []})
            return True
        if path == "/api/warm":
            # The owner started to write: load the model and let it read the chat so far (spec 021).
            result = warm(self.read_dict(), remote=self.remote)  # the phone's tools, as its real request
            self.send_json(400 if result.get("why") == "bad request" else 200, result)
            return True
        if path == "/api/engine/start":
            # spec 043 FR-7: start Basalt at the owner's word ("Start anyway" when memory is low). At the PC only.
            if self.pc_only():
                return True
            code, told = start_engine(self.read_dict().get("force") is True)
            self.send_json(code, told)
            return True
        if path == "/api/engine/restart":
            # Ollama came up without the graphics card (card_state): stop it and start it again. At the PC only.
            if self.pc_only():
                return True
            if engine_kind() == "basalt":  # spec 043: Basalt is stopped and started
                BASALT.stop("the owner asked for a restart")
                code, told = start_engine()
                self.send_json(code, told)
                return True
            result = restart_ollama()
            self.send_json(200 if result.get("ok") else 409, result)
            return True
        if path in ("/api/voice/transcribe", "/api/voice/speak"):
            # Speech is turned into text, and text into speech, on this PC (voice.py).
            body = self.read_dict()
            try:
                if path.endswith("transcribe"):
                    try:
                        audio = base64.b64decode(body.get("audio") or "", validate=True)
                    except (ValueError, TypeError):
                        raise voice.VoiceError("That recording could not be received.") from None
                    self.send_json(200, voice.transcribe(audio))
                else:
                    self.send_body(200, voice.speak(str(body.get("text") or "")), "audio/wav")
            except voice.VoiceError as exc:
                self.send_json(400, {"error": str(exc)})
            return True
        if path == "/api/tool":
            # One step for the assistant. agent_tools checks the owner's switches and every limit.
            body = self.read_dict()
            model = body.get("model") if isinstance(body.get("model"), str) else ""
            self.send_json(200, agent_tools.run_tool(body.get("name"), body.get("arguments"),
                                                     with_standing(body.get("chat"), body.get("messages")),
                                                     remote=self.remote, cloud=bool(model) and is_cloud(model),
                                                     chat=str(body.get("chat") or ""), model=model,
                                                     gone=lambda: page_gone(self.connection)))  # spec 031
            return True
        if path == "/api/cloud/check":
            # The Access window asks: is this PC signed in to Ollama right now? (Asks Ollama; a few seconds at most.)
            state = check_cloud()
            self.send_json(200, {"model": state["model"], "signed_in": state["signed_in"],
                                 "signin_url": "" if self.remote else state["signin_url"]})
            return True
        m = DOWNLOAD_PATH.match(path)
        if m:
            # Allow / Don't allow on a download card, or Stop while it downloads.
            if m.group(2):
                self.send_json(200, {"ok": agent_tools.stop_download(m.group(1))})
            else:
                body = self.read_dict()
                self.send_json(200, agent_tools.answer_download(m.group(1), body.get("allow") is True,
                                                                remote=self.remote, project=body.get("project") is True))
            return True
        m = WEB_ASK_PATH.match(path)
        if m:
            # A chat that read the owner's files wants the web for one step: Allow once or Don't allow.
            body = self.read_dict()
            self.send_json(200, agent_tools.answer_web(m.group(1), body.get("allow") is True,
                                                       remote=self.remote, project=body.get("project") is True))
            return True
        m = POOL_ASK_PATH.match(path)
        if m:
            # Spec 032: the owner's answer to one free cloud card. Only Send lets the question leave this PC.
            body = self.read_dict()
            self.send_json(200, free_pool.answer(m.group(1), body.get("allow") is True,
                                                 gone=lambda: page_gone(self.connection)))
            return True
        if path == "/api/pool/direct":
            # Spec 035: Send on the card offered when a model on this PC seems stuck; the owner wrote the text.
            body = self.read_dict()
            self.send_json(200, free_pool.direct(body.get("question"), with_standing(body.get("chat"), body.get("messages")),
                                                 gone=lambda: page_gone(self.connection)))
            return True
        m = LESSON_ASK_PATH.match(path)
        if m:
            # Spec 034: Save / Don't save on a rule the model proposed. Rules change at the PC only.
            if not self.pc_only():
                self.send_json(200, learned.answer(m.group(1), self.read_dict().get("allow") is True))
            return True
        if path == "/api/learned":
            # Spec 034: the owner adds, changes or removes a rule, keeps an answer as an example or removes one.
            if not self.pc_only():
                try:
                    self.send_json(200, learn_change(self.read_dict()))
                except learned.LearnError as exc:
                    self.send_json(400, {"error": str(exc)})
            return True
        if path in ("/api/pool/key", "/api/pool/check"):
            # Spec 032: the owner pastes a key, or checks one, at the PC only. A key is never sent back.
            if not self.pc_only():
                body = self.read_dict()
                try:
                    if path.endswith("key"):
                        free_pool.set_key(body.get("service"), body.get("key"))
                        self.send_json(200, agent_tools.public_settings(self.remote))
                    else:
                        self.send_json(200, free_pool.check(body.get("service")))
                except free_pool.PoolError as exc:
                    self.send_json(400, {"error": str(exc)})
            return True
        m = COMMAND_PATH.match(path)
        if m and m.group(2):
            # Stop was pressed while the command was running.
            self.send_json(200, {"ok": agent_tools.stop_command(m.group(1))})
            return True
        if m:
            # The owner's answer to one command that is waiting for approval.
            body = self.read_dict()
            self.send_json(200, agent_tools.answer_command(m.group(1), body.get("allow") is True,
                                                           remote=self.remote, project=body.get("project") is True))
            return True
        if path == "/api/access/open-folder":
            # Spec 020: show one of the owner's own folders in Explorer. At the PC only, and only a folder
            # that is in settings right now (access_center.open_folder); never a path the page made up.
            if not self.pc_only():
                try:
                    self.send_json(200, access_center.open_folder(self.read_dict().get("path")))
                except agent_tools.ToolError as exc:
                    self.send_json(400, {"error": str(exc)})
            return True
        if path in ("/api/documents/update", "/api/pick-folder", "/api/gmail/connect", "/api/gmail/disconnect") \
                and self.pc_only():
            return True
        if path in ("/api/gmail/connect", "/api/gmail/disconnect"):
            # Spec 019: the owner connects their Gmail (read only) at the PC, in their own browser.
            import gmail
            try:
                if path.endswith("/connect"):
                    self.send_json(200, {"url": gmail.start_connect()})
                else:
                    gmail.disconnect()
                    self.send_json(200, gmail.status())
            except gmail.MailError as exc:
                self.send_json(200, {"error": str(exc)})
            return True
        if path == "/api/documents/update":
            self.send_json(200, doc_search.start_update())
            return True
        if path == "/api/route":
            # Auto: which model should answer this message.
            body = self.read_dict()
            settings = agent_tools.load_settings()
            roles = roles_now(settings)  # spec 043: the modes of Basalt, or the owner's models in Ollama
            # Cloud only if it is on, this PC is signed in, and nothing in the chat has to stay here.
            # `messages` is the chat's outline (roles, tool names, attachments), enough for that rule.
            cloud = cloud_state(settings)
            cloud_ok = (bool(cloud["model"]) and cloud["signed_in"] is True
                        and not agent_tools.cloud_block(settings, with_standing(body.get("chat"), body.get("messages"))))
            model, role = model_roles.pick(str(body.get("text") or ""), str(body.get("current") or ""),
                                           roles, installed_chat_models(), cloud_ok)
            if body.get("vision") is True and "vision" not in capabilities(model, model):
                # the message carries a picture and this model cannot see: use the everyday model
                model, role = roles.get("everyday") or model, "everyday"
            self.send_json(200, {"model": model, "role": role, "label": model_roles.LABELS.get(role, "")})
            return True
        if path == "/api/fits":
            self.send_json(200, fits.look(fresh=not self.remote))  # spec 044: "Check again", at the PC only
            return True
        if path == "/api/unload":
            # spec 029: "Unload now" in the Background section; not while a reply is being written
            if _replying:
                self.send_json(409, {"error": "A reply is being written. Stop it first."})
                return True
            self.send_json(200, {"unloaded": unload_all()})
            return True
        if path == "/api/fork":
            # spec 028: fork a chat at one message, or start a side chat from all of it
            body = self.read_dict()
            source = STORE.get(str(body.get("chat") or "")) if CHAT_ID.match(str(body.get("chat") or "")) else None
            if source is None:
                self.send_json(404, {"error": "chat not found"})
                return True
            kind = "side" if body.get("kind") == "side" else "fork"
            new_id = secrets.token_hex(8)
            chat = fork_chat(source, body.get("upto"), kind, new_id)
            STORE.put(new_id, chat)
            agent_tools.copy_chat_folders(source["id"], new_id)
            self.send_json(200, STORE.get(new_id))
            return True
        if path == "/api/continue":
            # spec 041: a model on this PC writes a handoff, and a new chat starts from it. Cancel closes the
            # request: checked before each piece the model reads.
            body = self.read_dict()
            cid = str(body.get("chat") or "")
            source = STORE.get(cid) if CHAT_ID.match(cid) else None
            if source is None:
                self.send_json(404, {"error": "chat not found"})
                return True
            gone = (lambda: page_gone(self.connection)) if hasattr(self, "connection") else None
            new_id = secrets.token_hex(8)
            with replying():
                out = continue_chat(source, new_id, gone)
            if "error" not in out and gone is not None and gone():
                out = {"error": "Cancelled."}  # Cancel at the last moment: nothing is saved
            if "error" in out or not STORE.put(new_id, out["chat"]):
                self.send_json(400, {"error": out.get("error") or "The new chat could not be saved."})
                return True
            agent_tools.copy_chat_folders(cid, new_id)
            self.send_json(200, {"chat": STORE.get(new_id), "carry_on": out["carry_on"]})
            return True
        if path == "/api/merge":
            # spec 042 FR-7: continue with another chat. Progress and Cancel as /api/continue.
            body = self.read_dict()
            cid, wid = str(body.get("chat") or ""), str(body.get("with") or "")
            a = STORE.get(cid) if CHAT_ID.match(cid) else None
            b = STORE.get(wid) if CHAT_ID.match(wid) else None
            if a is None or b is None:
                self.send_json(404, {"error": "chat not found"})
                return True
            gone = (lambda: page_gone(self.connection)) if hasattr(self, "connection") else None
            new_id = secrets.token_hex(8)
            with replying():
                out = merge_chats(a, b, new_id, gone)
            if "error" not in out and gone is not None and gone():
                out = {"error": "Cancelled."}
            if "error" in out or not STORE.put(new_id, out["chat"]):
                self.send_json(400, {"error": out.get("error") or "The new chat could not be saved."})
                return True
            agent_tools.copy_chat_folders(cid, new_id)
            agent_tools.copy_chat_folders(wid, new_id, add=True)
            self.send_json(200, {"chat": STORE.get(new_id)})
            return True
        if path == "/api/night/undo":
            body = self.read_dict()
            cid = str(body.get("chat") or "")
            old = undo_night(cid) if CHAT_ID.match(cid) else None
            if old is None:
                self.send_json(404, {"error": "There is nothing to undo."})
            else:
                self.send_json(200, {"summary": old})
            return True
        if path == "/api/brief":
            # spec 042 FR-5: Copy as brief. The note comes from write_note (the ready note when it is fresh).
            body = self.read_dict()
            cid = str(body.get("chat") or "")
            source = STORE.get(cid) if CHAT_ID.match(cid) else None
            if source is None:
                self.send_json(404, {"error": "chat not found"})
                return True
            gone = (lambda: page_gone(self.connection)) if hasattr(self, "connection") else None
            with replying():
                note = write_note(source, gone)
            if "error" in note:
                self.send_json(400, {"error": note["error"]})
                return True
            self.send_json(200, {"text": brief_text(source, note["text"]), "ready": STORE.ready_of(cid)})
            return True
        if path == "/api/handoff/add":
            # spec 042 FR-1: Add on the handoff card puts lines the note left out into it
            body = self.read_dict()
            cid = str(body.get("chat") or "")
            h = add_to_note(cid, body.get("lines")) if CHAT_ID.match(cid) else None
            if h is None:
                self.send_json(404, {"error": "chat not found"})
            else:
                self.send_json(200, {"handoff": h})
            return True
        if path in ("/api/pick-folder", "/api/extract"):
            body = self.read_dict()
            try:
                if path == "/api/pick-folder":
                    purpose = body.get("purpose") if body.get("purpose") in ("work", "documents", "chat") else "read"
                    result = agent_tools.pick_folder(purpose, str(body.get("chat") or ""))
                    if purpose == "documents" and not result.get("cancelled"):
                        doc_search.start_update()
                else:
                    result = agent_tools.extract_upload(body.get("name"), body.get("data"))
            except agent_tools.ToolError as exc:
                self.send_json(400, {"error": str(exc)})
            else:
                self.send_json(200, result)
            return True
        m = CHAT_PATH.match(path)
        if m and m.group(2) == "/restore":
            if STORE.restore(m.group(1)):
                self.send_json(200, {"ok": True})
            else:
                self.send_json(404, {"error": "chat not found"})
            return True
        return False

    def chat(self) -> None:
        """Pass one chat request to Ollama and stream its reply back line by line."""
        data = self.read_json()
        parts, spare = {}, ""
        if isinstance(data, dict) and data.get("spare") is True and isinstance(data.get("model"), str):
            mode = resolve_model(data["model"])
            if engine.is_mode(mode):  # spec 046: Basalt froze twice on this message
                spare = spare_model(mode)
                if not spare:
                    self.send_json(503, {"error": "Ollama is not running or has no model for this part.", "code": "no_spare"})
                    return
                log.info("Basalt froze twice on a message: %s answers it in Ollama", spare)
        try:
            payload = chat_payload(data, remote=self.remote, parts=parts, spare=spare)
        except Refused as exc:
            log.info("kept a chat on this PC: %s", exc)
            self.send_json(409, {"error": str(exc), "code": "stays_here"})
            return
        if payload is None:
            self.send_json(400, {"error": "bad request"})
            return
        fixed = fixed_tokens(payload, earlier_part(data.get("summary"))["text"])
        if engine.is_mode(payload["model"]):
            self.chat_basalt(payload, fixed, parts)  # spec 043
            return
        cloud = is_cloud(payload["model"])
        if cloud:
            # The model on this PC stays loaded: the cloud needs no room on the graphics card.
            log.info("cloud: %s answers a chat of %d messages", payload["model"], len(payload["messages"]))
        else:
            stop_warm(unless=payload["model"])  # a wake-up for another model would only hold this reply up
            describe_pictures(payload)  # spec 026: a model that cannot see gets the pictures in words
            free_other_models(payload["model"])
        req = urllib.request.Request(
            f"{OLLAMA}/api/chat", data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            upstream = OPENER.open(req, timeout=900)
        except urllib.error.HTTPError as exc:
            message = _refusal(exc)
            size = too_long(message)
            if size is not None:
                # The chat is larger than the model's room. The page makes room and asks once more (spec 021).
                # It gets the engine's own count of this request, and the app's own part of it as with a reply.
                log.info("a chat did not fit %s's room: %s", payload["model"], message[:120])
                self.send_json(413, {"error": "This chat no longer fits in the model's memory.", "code": "too_long",
                                     "tokens": size["tokens"], "room": size["room"], "fixed": fixed})
                return
            if cloud and exc.code == 401:
                with _cloud_lock:
                    _signin.update(at=0.0, signed_in=False)  # ask again at the next look
                message = "This PC is not signed in to Ollama. Open Access and use Sign in to Ollama, then try again."
            elif cloud:
                message = ("Ollama's cloud did not take the message" + (f" ({message})" if message else "")
                           + ". Check your credits and plan on ollama.com, or pick a model that runs on this PC.")
            self.send_json(exc.code, {"error": message or f"Ollama error {exc.code}"})
            return
        except OSError:
            start_ollama()
            self.send_json(502, {"error": "ollama_unreachable"})
            return
        with upstream:
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Fixed-Tokens", str(fixed))  # the app's own part of this request (fixed_tokens)
            if parts:
                self.send_header("X-Fixed-Parts", json.dumps(parts, separators=(",", ":")))  # the same, part by part
            self.end_headers()
            try:
                while True:
                    line = upstream.readline()
                    if not line:
                        break
                    self.wfile.write(line)
            except (OSError, http.client.HTTPException):
                # The page stopped the reply (or Ollama dropped it). Leaving this
                # block closes the call to Ollama, which stops the generation.
                pass


    def chat_basalt(self, payload: dict, fixed: int, parts: dict) -> None:
        """Spec 043: one chat request answered by Basalt. The page gets the lines it gets from Ollama, written
        by engine.Stream, and two more: {"restart": true} when the engine failed and was started again (what
        came before it is void), and {"error", "code"} when that did not help."""
        model = payload["model"]
        stop_warm(unless=model)
        connection = getattr(self, "connection", None)
        lines = basalt().stream(payload, "chat", (lambda: page_gone(connection)) if connection is not None else None)
        try:
            try:
                first = next(lines, None)
            except engine.TooLong as exc:
                # The chat is larger than the room: the page makes room and asks once more, as with Ollama.
                log.info("a chat did not fit %s's room: %s", model, str(exc)[:120])
                self.send_json(413, {"error": "This chat no longer fits in the model's memory.", "code": "too_long",
                                     "tokens": exc.tokens, "room": exc.room, "fixed": fixed})
                return
            except engine.LowMemory as exc:
                # FR-7: the owner is told what holds the memory, and may start the model all the same
                self.send_json(503, low_memory(exc))
                return
            except engine.Stopped:
                return  # the page went away while the model was starting
            except engine.EngineError as exc:
                log.warning("Basalt could not answer: %s", exc)
                self.send_json(502, {"error": str(exc), "code": "engine_down"})
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Fixed-Tokens", str(fixed))  # the app's own part of this request (fixed_tokens)
            if parts:
                self.send_header("X-Fixed-Parts", json.dumps(parts, separators=(",", ":")))
            self.end_headers()
            try:
                while first is not None:
                    self.wfile.write(json.dumps(first, ensure_ascii=False).encode("utf-8") + b"\n")
                    self.wfile.flush()
                    first = next(lines, None)
            except (OSError, engine.Stopped):
                pass  # the page stopped the reply: closing the lines below ends the engine's work on it
        finally:
            lines.close()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # with the option below, a second copy cannot share the port

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


# ---------------------------------------------------------------- start-up

def already_running() -> bool:
    try:
        with OPENER.open(URL + "api/ping", timeout=3) as res:
            return json.loads(res.read().decode("utf-8")).get("app") == APP_ID
    except (OSError, ValueError):
        return False


def open_window() -> None:
    """Open the chat in its own window (Chrome or Edge app mode), else in the default browser."""
    env = os.environ
    candidates = [
        os.path.join(env.get("ProgramFiles", ""), "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(env.get("ProgramFiles(x86)", ""), "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(env.get("LOCALAPPDATA", ""), "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(env.get("ProgramFiles(x86)", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(env.get("ProgramFiles", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
    ]
    for exe in candidates:
        if os.path.isfile(exe):
            try:
                subprocess.Popen([exe, f"--app={URL}"], close_fds=True)
                return
            except OSError as exc:
                log.warning("could not open %s: %s", exe, exc)
    import webbrowser
    webbrowser.open(URL)


def alert(text: str) -> None:
    if os.name == "nt":
        ctypes.windll.user32.MessageBoxW(None, text, "Ollama Chat", 0x10)
    elif sys.stderr:
        print(text, file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description="Ollama Chat")
    parser.add_argument("--no-open", action="store_true", help="start the server without opening the window")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--data-dir", default=APP_DIR, help="folder for chats and settings")
    parser.add_argument("--tidy-now", action="store_true",
                        help="run the night tidy-up whatever the hour, after a minute unused (spec 042)")
    args = parser.parse_args()
    global FORCE_NIGHT
    FORCE_NIGHT = args.tidy_now
    no_open = args.no_open
    configure(args.port, args.data_dir)
    os.makedirs(TRASH_DIR, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        os.path.join(DATA_DIR, "server.log"), maxBytes=512_000, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    try:
        server = Server((HOST, PORT), Handler)
    except OSError as exc:
        if already_running():
            if not no_open:
                open_window()
            return 0
        log.error("cannot listen on %s:%s: %s", HOST, PORT, exc)
        alert(f"Ollama Chat could not start.\n\nAnother program is using port {PORT} on this PC.\n"
              "Close that program, or restart the PC, then try again.")
        return 1
    log.info("listening on %s", URL)
    tidy.Loop(background_tick, 15).start()  # spec 042: ready notes while idle, the tidy-up at night
    startup = agent_tools.load_settings()
    if startup["access"]["documents"] and startup["doc_folders"]:
        doc_search.start_update()  # catch up with documents that changed while the app was closed
    if sys.stdout:
        print(f"Ollama Chat is running at {URL}")
    if not no_open:
        open_window()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        BASALT.stop("the app is closing")  # spec 043 FR-5: the card and the memory are free again
    return 0


if __name__ == "__main__":
    sys.exit(main())
