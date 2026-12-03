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
import http.client
import json
import logging
import logging.handlers
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import agent_tools
import doc_search
import models as model_roles
import voice

APP_ID = "ollama-chat"
APP_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(APP_DIR, "web")

HOST = "127.0.0.1"
OLLAMA = "http://127.0.0.1:11434"
NUM_CTX = 16384  # measured on this PC: still fully on the GPU, same speed as Ollama's 4096 default
MAX_BODY = 64 * 1024 * 1024
CHAT_PATH = re.compile(r"^/api/chats/([a-z0-9]{8,32})(/restore)?$")
CHAT_FILE = re.compile(r"^([a-z0-9]{8,32})\.json$")
COMMAND_PATH = re.compile(r"^/api/command/([0-9a-f]{32})(/stop)?$")
WEB_ASK_PATH = re.compile(r"^/api/web/([0-9a-f]{32})$")  # spec 010: the owner's answer to one web card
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
    agent_tools.configure(DATA_DIR)


configure(PORT, APP_DIR)

STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/access.css": ("access.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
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


# ---------------------------------------------------------------- Ollama

def ollama(path: str, payload: dict | None = None, timeout: float = 5.0) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data else {}
    req = urllib.request.Request(f"{OLLAMA}/{path}", data=data, headers=headers)
    with OPENER.open(req, timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8"))


_caps: dict[str, list[str]] = {}
_start_tried: float | None = None


def capabilities(name: str, key: str) -> list[str]:
    if key not in _caps:
        try:
            _caps[key] = ollama("api/show", {"model": name}).get("capabilities") or []
        except (OSError, ValueError):
            return []
    return _caps[key]


def start_ollama() -> bool:
    """Start Ollama if it is installed. Tries at most once a minute."""
    global _start_tried
    now = time.monotonic()
    if _start_tried is not None and now - _start_tried < 60:
        return True
    base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama")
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


def status() -> dict:
    try:
        version = ollama("api/version", timeout=2.5).get("version", "")
    except (OSError, ValueError):
        return {"engine": "starting" if start_ollama() else "down", "models": [], "loaded": {}}
    models: list[dict] = []
    loaded: dict[str, int] = {}
    settings = agent_tools.load_settings()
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
            })
        for m in ollama("api/ps").get("models", []):
            name = m.get("name") or m.get("model")
            if name:
                loaded[name] = m.get("context_length") or 0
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
        })
    return {"engine": "up", "version": version, "models": models, "loaded": loaded, "default": default, "auto": auto}


_sizes: dict[str, int] = {}  # model name -> bytes on disk, learned from Ollama's list


def installed_chat_models() -> list[str]:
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
    if model_roles.is_cloud_name(name):
        return True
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
                    _cloud_models[model] = {"caps": shown.get("capabilities") or [],
                                            "think": thinking.get("values") if isinstance(thinking, dict) else None}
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
                "caps": known.get("caps", []), "think": known.get("think")}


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


def free_other_models(model: str) -> None:
    """Keep one chat model in memory: unload the others, so this one gets the whole graphics card."""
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


def _images(value) -> list[str]:
    return value if isinstance(value, list) and value and all(isinstance(x, str) for x in value) else []


def _tool_calls(value) -> list[dict]:
    """Tool calls as they are saved with a chat: [{name, arguments}]."""
    calls = []
    for c in value if isinstance(value, list) else []:
        if isinstance(c, dict) and isinstance(c.get("name"), str) and isinstance(c.get("arguments"), dict):
            calls.append({"name": c["name"][:100], "arguments": c["arguments"]})
    return calls


def _wire_message(m) -> dict | None:
    """One message in the form Ollama expects; None if it is not valid."""
    if not isinstance(m, dict) or not isinstance(m.get("content"), str):
        return None
    role = m.get("role")
    if role == "user":
        out = {"role": "user", "content": m["content"]}
        if _images(m.get("images")):
            out["images"] = m["images"]
        return out
    if role == "assistant":
        out = {"role": "assistant", "content": m["content"]}
        calls = _tool_calls(m.get("tool_calls"))
        if calls:
            out["tool_calls"] = [{"function": {"name": c["name"], "arguments": c["arguments"]}} for c in calls]
        return out
    if role == "tool" and isinstance(m.get("tool_name"), str):
        return {"role": "tool", "tool_name": m["tool_name"], "content": m["content"]}
    return None


FINISH_NUDGE = ("(From the app: there are no more tool steps in this reply. Do not call any tool. Answer my question "
                "now in plain text with what you found, and say what you could not finish.)")


def chat_payload(data, remote: bool = False) -> dict | None:
    """Build the request for Ollama from what the page sent; None if it is not valid.

    `tools: true` asks for the tools the owner's settings allow: the settings decide, not the page.
    `tools: "finish"` is the last round of a reply: no more tools, answer with what there is.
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
    model = data["model"]
    # Spec 012: a long chat's older part arrives as a summary plus an outline of its steps. Every privacy
    # decision below looks at the outline too, so a chat that read files before the summary still did.
    earlier = earlier_part(data.get("summary"))
    history = earlier["outline"] + data["messages"]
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
        payload["options"] = {"num_ctx": model_roles.context_for(_sizes.get(model), model)}
    if isinstance(data.get("think"), bool):
        payload["think"] = data["think"]
        if cloud:  # a cloud model may take levels instead of on/off
            known = _cloud_models.get(model) or check_cloud(settings)
            payload["think"] = model_roles.think_value(data["think"], known.get("think"))
    if data.get("tools") in (True, "finish"):
        if any(settings["access"].values()):
            # The chat's earlier steps decide whether the web or the owner's files are closed in this chat.
            tools = agent_tools.tool_definitions(settings, history, remote, cloud)
            prompt = agent_tools.system_prompt(settings, history, cloud)
            if data["tools"] is True and tools:
                payload["tools"] = tools
            elif data["tools"] == "finish":
                prompt += "\n\nYou have used all the tool steps for this reply. Answer the user now with what you have."
            payload["messages"] = [{"role": "system", "content": prompt + summary_note(earlier["text"])}] + messages
            if data["tools"] == "finish":
                # Measured (3 Dec 2026): with only the system line, mimo-v2.6 still called a tool on the last round
                # and never answered; this closing line, as the user's words, made it answer 4 times out of 4.
                # It is sent for this round only, never kept in the chat.
                payload["messages"].append({"role": "user", "content": FINISH_NUDGE})
    if payload["messages"] is messages:
        # No tools in this chat: it still gets the honesty rules (spec 011: "not sure" beats a wrong answer).
        prompt = agent_tools.plain_prompt() + summary_note(earlier["text"])
        payload["messages"] = [{"role": "system", "content": prompt}] + messages
    return payload


# ---------------------------------------------------------------- long chats (spec 012)

SUMMARY_CHARS = 8000
OUTLINE_KEYS = ("tool_name", "ok", "allowed", "attached", "images")


def earlier_part(summary) -> dict:
    """The summary the page sent for a long chat's older part: its text, and an outline of its steps (which
    tools ran, which messages carried attachments) for the privacy rules. Anything malformed is ignored."""
    out = {"text": "", "outline": []}
    if not isinstance(summary, dict):
        return out
    if isinstance(summary.get("text"), str):
        out["text"] = summary["text"].strip()[:SUMMARY_CHARS]
    for m in summary.get("outline") if isinstance(summary.get("outline"), list) else []:
        if isinstance(m, dict) and m.get("role") in ("user", "tool", "assistant"):
            step = {"role": m["role"], "content": str(m.get("content") or "")[:200]}
            step.update({k: m[k] for k in OUTLINE_KEYS if k in m and isinstance(m[k], (str, bool))})
            out["outline"].append(step)
    return out


def summary_note(text: str) -> str:
    if not text:
        return ""
    return ("\n\nEarlier in this chat (the app summarised the older messages; you no longer see them):\n" + text
            + "\nIf the user refers to something that is in neither this summary nor the messages, say you no "
              "longer have it instead of guessing.")


SUMMARY_PROMPT = (
    "You keep the memory of a long conversation between a user and an assistant. Write a compact summary that "
    "lets the assistant continue the conversation without the old messages. Include: what the user wants, facts "
    "and decisions, names, file paths, numbers, links and settings that were mentioned, what was already done "
    "(and the results of tool steps that matter), and open questions or tasks. Use short bullet points, at most "
    "about 400 words, in the language of the conversation. Write only what is in the text below; never add, "
    "guess or improve anything. Reply with the summary only.")


def compact(data) -> dict:
    """Summarise the older part of a long chat with a model on this PC (spec 012)."""
    if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
        return {"error": "bad request"}
    lines = []
    for m in data["messages"]:
        wire = _wire_message(m)
        if wire is None:
            return {"error": "bad request"}
        if wire["role"] == "tool":
            lines.append(f"[Step {m.get('tool_name') or 'tool'}]: " + wire["content"][:1500])
        elif wire["content"]:
            lines.append(("User: " if wire["role"] == "user" else "Assistant: ") + wire["content"])
    if not lines:
        return {"error": "nothing to summarise"}
    model = data.get("model") if isinstance(data.get("model"), str) else ""
    if not model or is_cloud(model) or model not in installed_chat_models():
        model = agent_tools.load_settings()["model_roles"].get("everyday", "")  # the cloud gets nothing here
    before = data.get("summary") if isinstance(data.get("summary"), str) else ""
    text = ("Summary so far:\n" + before.strip()[:SUMMARY_CHARS] + "\n\nThe conversation that follows it:\n"
            if before.strip() else "The conversation:\n") + "\n\n".join(lines)
    payload = {"model": model, "stream": False, "keep_alive": "10m",
               "messages": [{"role": "system", "content": SUMMARY_PROMPT}, {"role": "user", "content": text}],
               "options": {"num_ctx": model_roles.context_for(_sizes.get(model), model)}}
    if "thinking" in capabilities(model, model):
        payload["think"] = False
    try:
        reply = ollama("api/chat", payload, timeout=600)
    except Exception as exc:  # noqa: BLE001 - the page shows the old note instead
        log.warning("could not summarise a long chat: %s", exc)
        return {"error": "The summary could not be made."}
    summary = str((reply.get("message") or {}).get("content") or "").strip()
    return {"summary": summary[:SUMMARY_CHARS], "model": model} if summary else {"error": "The summary was empty."}


# ---------------------------------------------------------------- saved chats

def _number(value, default: int) -> int:
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else default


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
            if _images(m.get("images")):
                out["images"] = m["images"]
            files = [
                {"name": f["name"][:200], "text": f["text"], "cut": f.get("cut") is True}
                for f in (m.get("files") if isinstance(m.get("files"), list) else [])
                if isinstance(f, dict) and isinstance(f.get("name"), str) and isinstance(f.get("text"), str)
            ]
            if files:
                out["files"] = files
        elif role == "assistant":
            out = {"role": "assistant", "content": m["content"]}
            if isinstance(m.get("thinking"), str) and m["thinking"]:
                out["thinking"] = m["thinking"]
            if m.get("stopped") is True:
                out["stopped"] = True
            if isinstance(m.get("model"), str) and m["model"]:
                out["model"] = m["model"][:200]  # which model wrote this reply
            calls = _tool_calls(m.get("tool_calls"))
            if calls:
                out["tool_calls"] = calls
        elif role == "tool" and isinstance(m.get("tool_name"), str):
            # one step the assistant took: `content` is what the model saw, `label` what the chat shows
            out = {"role": "tool", "tool_name": m["tool_name"][:100], "content": m["content"],
                   "label": str(m.get("label") or "")[:300], "ok": m.get("ok") is not False}
            if m.get("allowed") is True:
                out["allowed"] = True  # a web step the owner allowed on its card (spec 010)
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
    s = data.get("summary")
    if (isinstance(s, dict) and isinstance(s.get("text"), str) and s["text"].strip()
            and isinstance(s.get("upto"), int) and not isinstance(s["upto"], bool) and 0 < s["upto"] <= len(messages)):
        # spec 012: the model sees this summary instead of the messages before `upto`; the screen shows them all
        out["summary"] = {"text": s["text"].strip()[:SUMMARY_CHARS], "upto": s["upto"]}
    return out


class Store:
    """Chats on disk, one JSON file each, with a small in-memory list for the sidebar."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.index: dict[str, dict] | None = None

    @staticmethod
    def _path(chat_id: str, trash: bool = False) -> str:
        return os.path.join(TRASH_DIR if trash else CHATS_DIR, chat_id + ".json")

    @staticmethod
    def _meta(chat: dict) -> dict:
        return {k: chat.get(k) for k in ("id", "title", "model", "updated")}

    def _load(self) -> dict[str, dict]:
        if self.index is None:
            index = {}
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
                    index[chat["id"]] = self._meta(chat)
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
        with self.lock:
            index = self._load()
            tmp = self._path(chat_id) + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(chat, f, ensure_ascii=False)
            os.replace(tmp, self._path(chat_id))
            index[chat_id] = self._meta(chat)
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
                index[chat_id] = self._meta(chat)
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
        if path == "/api/documents/status":
            self.send_json(200, doc_search.status())
            return True
        if path == "/api/voice/status":
            self.send_json(200, voice.status())
            return True
        m = CHAT_PATH.match(path)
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
            result = agent_tools.update_settings(change)
            touched = isinstance(change, dict) and (
                "remove_doc_folder" in change or "documents" in (change.get("access") or {}))
            if touched and result["access"]["documents"]:
                doc_search.start_update()  # the library follows its folders
            self.send_json(200, result)
            return True
        m = CHAT_PATH.match(path)
        if not m or m.group(2):
            return False
        if STORE.put(m.group(1), self.read_json()):
            self.send_json(200, {"ok": True})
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
            self.chat()
            return True
        if path == "/api/compact":
            # A long chat's older part is summarised by a model on this PC (spec 012).
            result = compact(self.read_dict())
            self.send_json(200 if "summary" in result else 400, result)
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
            self.send_json(200, agent_tools.run_tool(body.get("name"), body.get("arguments"), body.get("messages"),
                                                     remote=self.remote, cloud=bool(model) and is_cloud(model),
                                                     chat=str(body.get("chat") or "")))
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
        if path in ("/api/documents/update", "/api/pick-folder") and self.pc_only():
            return True
        if path == "/api/documents/update":
            self.send_json(200, doc_search.start_update())
            return True
        if path == "/api/route":
            # Auto: which model should answer this message.
            body = self.read_dict()
            settings = agent_tools.load_settings()
            roles = settings["model_roles"]
            # Cloud only if it is on, this PC is signed in, and nothing in the chat has to stay here.
            # `messages` is the chat's outline (roles, tool names, attachments), enough for that rule.
            cloud = cloud_state(settings)
            cloud_ok = (bool(cloud["model"]) and cloud["signed_in"] is True
                        and not agent_tools.cloud_block(settings, body.get("messages")))
            model, role = model_roles.pick(str(body.get("text") or ""), str(body.get("current") or ""),
                                           roles, installed_chat_models(), cloud_ok)
            if body.get("vision") is True and "vision" not in capabilities(model, model):
                # the message carries a picture and this model cannot see: use the everyday model
                model, role = roles.get("everyday") or model, "everyday"
            self.send_json(200, {"model": model, "role": role, "label": model_roles.LABELS.get(role, "")})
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
        if m and m.group(2):
            if STORE.restore(m.group(1)):
                self.send_json(200, {"ok": True})
            else:
                self.send_json(404, {"error": "chat not found"})
            return True
        return False

    def chat(self) -> None:
        """Pass one chat request to Ollama and stream its reply back line by line."""
        try:
            payload = chat_payload(self.read_json(), remote=self.remote)
        except Refused as exc:
            log.info("kept a chat on this PC: %s", exc)
            self.send_json(409, {"error": str(exc), "code": "stays_here"})
            return
        if payload is None:
            self.send_json(400, {"error": "bad request"})
            return
        cloud = is_cloud(payload["model"])
        if cloud:
            # The model on this PC stays loaded: the cloud needs no room on the graphics card.
            log.info("cloud: %s answers a chat of %d messages", payload["model"], len(payload["messages"]))
        else:
            free_other_models(payload["model"])
        req = urllib.request.Request(
            f"{OLLAMA}/api/chat", data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            upstream = OPENER.open(req, timeout=900)
        except urllib.error.HTTPError as exc:
            try:
                message = json.loads(exc.read().decode("utf-8")).get("error") or ""
            except (ValueError, OSError):
                message = ""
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
    args = parser.parse_args()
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
