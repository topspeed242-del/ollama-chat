"""Ollama Chat - the second engine: one model on Basalt (spec 043).

Basalt serves one model, the full Qwen4, through an OpenAI-style API. The app offers it as three modes that
differ only in how much the model thinks: Everyday, Coder, Big thinker. Each mode has a model name of its own
("qwen4:coder"), so the page, a saved chat and Auto treat it like any model; the server sends a request with
such a name here and every other name to Ollama, as before.

This module is the only place that speaks Basalt's language. The rest of the app keeps Ollama's shapes:
to_openai() turns a request of the app into Basalt's, and Stream turns Basalt's reply into the lines the page
already reads.
"""
from __future__ import annotations

import json
import re

import models as model_roles

MODEL = "qwen4"   # the name the engine is told to give its model (the "alias" in its config file)
TITLE = "Qwen4"   # the model's name for the owner
ROOM = 128000     # tokens of a chat the page plans with
ENGINE_CTX = 131072  # the room the engine is started with: ROOM and a margin for the app's own counting
KEEP_MINUTES = 30
LEVELS = ["low", "high", "max"]  # how long it may think; the page offers them as short, long, longest
# Each mode: whether it thinks when the owner has not said, and the level it thinks at.
THINK = {"everyday": (False, "low"), "coder": (True, "high"), "thinker": (True, "max")}
# Basalt's Qwen4 knows off, low, high and its highest; the app's other names fall on those.
_EFFORT = {"low": "low", "medium": "high", "high": "high", "xhigh": "max", "max": "max"}


def mode_name(role: str) -> str:
    """The model name of a mode: "qwen4:coder"."""
    return f"{MODEL}:{role}"


def mode_of(name) -> str:
    """The mode ("everyday", "coder", "thinker") a model name stands for, or '' for any other name."""
    if not isinstance(name, str) or not name.startswith(MODEL + ":"):
        return ""
    role = name[len(MODEL) + 1:]
    return role if role in THINK else ""


def is_mode(name) -> bool:
    return bool(mode_of(name))


def title(name: str) -> str:
    """A mode's name for the owner: "Qwen4 · Coder"."""
    role = mode_of(name)
    return f"{TITLE} · {model_roles.LABELS[role]}" if role else name


# ---------------------------------------------------------------- the app's request, in Basalt's shape

_PICTURE = (("iVBOR", "png"), ("/9j/", "jpeg"), ("R0lG", "gif"), ("UklG", "webp"))


def _picture_url(b64: str) -> str:
    kind = next((k for start, k in _PICTURE if b64.startswith(start)), "png")
    return f"data:image/{kind};base64,{b64}"


def _effort(role: str, think) -> str:
    """The reasoning effort for a request: the page's switch (True/False), a level, or nothing said."""
    on, level = THINK.get(role, THINK["everyday"])
    if think is None:
        return _EFFORT[level] if on else "none"
    if think is False:
        return "none"
    if isinstance(think, str):
        return _EFFORT.get(think, _EFFORT[level])
    return _EFFORT[level]


def to_openai(payload: dict) -> dict:
    """A chat request of the app (Ollama's shape) as a request to Basalt.

    Tool calls get ids here, because Ollama's shape has none. The id is the call's number in the request, and a
    result takes the oldest call of its tool that has no result yet, so the same chat gives the same text on
    every request and the engine goes on from what it has already read."""
    messages, calls, waiting = [], 0, {}
    for m in payload.get("messages") or []:
        role = m.get("role")
        if role == "assistant" and m.get("tool_calls"):
            out = {"role": "assistant", "content": m.get("content") or "", "tool_calls": []}
            for c in m["tool_calls"]:
                fn = c.get("function") or {}
                calls += 1
                call_id = f"call_{calls}"
                waiting.setdefault(fn.get("name"), []).append(call_id)
                args = fn.get("arguments")
                out["tool_calls"].append({"id": call_id, "type": "function", "function": {
                    "name": fn.get("name") or "",
                    "arguments": args if isinstance(args, str) else json.dumps(args or {}, ensure_ascii=False)}})
            messages.append(out)
        elif role == "tool":
            queue = waiting.get(m.get("tool_name")) or []
            if queue:
                call_id = queue.pop(0)
            else:  # its call is in the summarised part of the chat: the result still needs an id
                calls += 1
                call_id = f"call_{calls}"
            messages.append({"role": "tool", "tool_call_id": call_id, "name": m.get("tool_name") or "",
                             "content": m.get("content") or ""})
        elif role == "user" and m.get("images"):
            messages.append({"role": "user", "content": [{"type": "text", "text": m.get("content") or ""}] + [
                {"type": "image_url", "image_url": {"url": _picture_url(b)}} for b in m["images"]]})
        else:
            messages.append({"role": role, "content": m.get("content") or ""})
    options = payload.get("options") or {}
    out = {"model": MODEL, "messages": messages, "stream": True, "stream_options": {"include_usage": True},
           "reasoning_effort": _effort(mode_of(payload.get("model")), payload.get("think")),
           # -1: the rest of the room. A number the engine cannot fit is refused, never shortened.
           "max_tokens": options["num_predict"] if isinstance(options.get("num_predict"), int) else -1}
    if isinstance(options.get("temperature"), (int, float)):
        out["temperature"] = options["temperature"]
    if payload.get("tools"):
        out["tools"] = payload["tools"]
    return out


_TOO_LONG = "exceeds the context"
_SIZE_SAID = re.compile(r"prompt \((\d+) tokens\).*?context \((\d+)\)", re.S)


def too_long(text: str) -> dict | None:
    """What Basalt's refusal says when a request did not fit the room: {"tokens", "room"} (0 when it gave no
    numbers); None for any other refusal."""
    if _TOO_LONG not in (text or ""):
        return None
    said = _SIZE_SAID.search(text)
    return {"tokens": int(said.group(1)), "room": int(said.group(2))} if said else {"tokens": 0, "room": 0}


# ---------------------------------------------------------------- Basalt's reply, in the app's shape

class Stream:
    """Turns the lines of one streamed reply of Basalt into the lines Ollama would have sent.

    feed() takes one line as it came and returns the lines to pass on (often none). `progress` becomes true
    with every line that carried text, thinking or a piece of a tool call: the caller's sign that the engine is
    alive. The engine's keep-alive lines are not: it sends them while it is frozen too."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.progress = False
        self.done = False
        self._calls: dict[int, dict] = {}
        self._reason = "stop"
        self._usage: dict = {}
        self._timings: dict = {}

    def _line(self, **message) -> dict:
        return {"model": self.name, "message": dict({"role": "assistant", "content": ""}, **message), "done": False}

    def _end(self) -> list[dict]:
        if self.done:
            return []
        self.done = True
        out = []
        if self._calls:
            calls = []
            for index in sorted(self._calls):
                call = self._calls[index]
                try:
                    args = json.loads(call["arguments"] or "{}")
                except ValueError:
                    args = {}
                calls.append({"function": {"name": call["name"], "arguments": args if isinstance(args, dict) else {}}})
            out.append(self._line(tool_calls=calls))
        reply = int(self._usage.get("completion_tokens") or 0)
        speed = float(self._timings.get("predicted_per_second") or 0)
        last = self._line()
        last.update(done=True, done_reason="length" if self._reason == "length" else "stop",
                    prompt_eval_count=int(self._usage.get("prompt_tokens") or 0), eval_count=reply,
                    eval_duration=int(reply / speed * 1e9) if speed > 0 else 0)
        out.append(last)
        return out

    def feed(self, line: bytes) -> list[dict]:
        line = line.strip()
        if not line.startswith(b"data:"):
            return []  # an empty line, or a comment such as ": keep-alive"
        data = line[5:].strip()
        if data == b"[DONE]":
            return self._end()
        try:
            part = json.loads(data)
        except ValueError:
            return []
        if not isinstance(part, dict):
            return []
        if part.get("error"):
            err = part["error"]
            self.done = True
            return [{"error": str(err.get("message") if isinstance(err, dict) else err)}]
        if isinstance(part.get("usage"), dict):
            self._usage = part["usage"]
        if isinstance(part.get("timings"), dict):
            self._timings = part["timings"]
        out = []
        for choice in part.get("choices") or []:
            d = choice.get("delta") or {}
            if d.get("reasoning_content"):
                self.progress = True
                out.append(self._line(thinking=d["reasoning_content"]))
            if d.get("content"):
                self.progress = True
                out.append(self._line(content=d["content"]))
            for c in d.get("tool_calls") or []:
                fn = c.get("function") or {}
                call = self._calls.setdefault(int(c.get("index") or 0), {"name": "", "arguments": ""})
                if fn.get("name"):
                    call["name"] = fn["name"]
                if fn.get("arguments"):
                    call["arguments"] += fn["arguments"]
                self.progress = True
            if choice.get("finish_reason"):
                self._reason = choice["finish_reason"]
        return out


# ---------------------------------------------------------------- the engine itself
#
# The app runs Basalt as its own child: it starts it when a request needs it, waits until the model is loaded,
# and stops it when the card is wanted for something else or nothing was asked for half an hour. One request
# runs at a time. Measured on the owner's PC (15 Dec 2026): the engine sometimes stops making progress in the
# middle of a request and only notices a minute later. So every request is watched here: without progress for
# FREEZE seconds the engine is killed and started again and the request is sent once more.

import http.client  # noqa: E402
import logging  # noqa: E402
import os  # noqa: E402
import queue  # noqa: E402
import socket  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402

log = logging.getLogger("ollama-chat")

PORT = 8091
EXE = "basalt.exe" if os.name == "nt" else "basalt"
NO_WINDOW = 0x08000000 | 0x00000200 if os.name == "nt" else 0  # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP


class EngineError(OSError):
    """The engine could not answer. str() is a sentence for the owner."""


class NotSetUp(EngineError):
    pass


class LowMemory(EngineError):
    def __init__(self, free: int) -> None:
        self.free_gb = round(free / 1024 ** 3, 1)
        super().__init__(f"Only {self.free_gb} GB of this PC's memory is free. The model needs more to start.")


class TooLong(EngineError):
    """The request did not fit the model's room."""

    def __init__(self, text: str, tokens: int, room: int) -> None:
        self.tokens, self.room = tokens, room
        super().__init__(text)


class Stopped(EngineError):
    """The caller gave the request up (the page went away, a wake-up was replaced)."""


class _Failed(Exception):
    """The engine froze, dropped the connection or answered with a fault of its own: worth one more try."""


def _kill_tree(pid: int) -> None:
    """End a process and everything it started (basalt.exe starts the engine proper as its child)."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=20,
                           creationflags=0x08000000)
        else:
            os.kill(pid, 9)
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("could not stop the engine (process %s): %s", pid, exc)


def _pid_alive(pid: int) -> bool:
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes
    handle = ctypes.windll.kernel32.OpenProcess(0x00100000, False, int(pid))  # SYNCHRONIZE
    if not handle:
        return False
    try:
        return ctypes.windll.kernel32.WaitForSingleObject(handle, 0) == 0x102  # WAIT_TIMEOUT: still running
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def _born(pid: int) -> float | None:
    """When a process began (a number that only that process has), or None where that cannot be read. A pid
    alone does not say whose a process is: Windows gives the number of an ended process to a new one."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.windll.kernel32
    kernel32.OpenProcess.restype = wintypes.HANDLE
    handle = kernel32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        made, gone, kernel, user = (wintypes.FILETIME() for _ in range(4))
        if not kernel32.GetProcessTimes(wintypes.HANDLE(handle), *(ctypes.byref(t) for t in (made, gone, kernel, user))):
            return None
        return ((made.dwHighDateTime << 32) | made.dwLowDateTime) / 1e7
    finally:
        kernel32.CloseHandle(wintypes.HANDLE(handle))


def _free_memory() -> int | None:
    """Bytes of this PC's memory that are free right now; None where that cannot be read."""
    if os.name != "nt":
        return None
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong) for name in ("total", "avail", "page_total", "page_avail", "virt_total",
                                                    "virt_avail", "ext")]
    status = Status()
    status.length = ctypes.sizeof(Status)
    return int(status.avail) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) else None


class Basalt:
    FREEZE = 15.0          # seconds without progress that count as a freeze (the engine's own limit is 60)
    READ_SPEED = 2000.0    # tokens a second it reads at the least (measured: 7,400 to 8,500): see _ask
    START_WAIT = 180.0     # seconds a start may take (measured: 15 to 32)
    IDLE_STOP = 1800.0     # seconds without a request after which it is stopped
    MIN_FREE = 5 * 1024 ** 3   # of the PC's memory: left free by the engine, and needed free to start it
    # 43.2: with less than this free at a start, more of the model is read from the SSD as it writes and
    # answers are slower (measured 15 Dec 2026: 120 tokens a second with 15 GiB free, 164 with 18, 269 with
    # 22). They do not stop more often: 54 requests with 15 GiB free, no freeze. Said once under the next answer of the
    # chat; nothing is held back. The engine's own count is about 4 GiB under the app's (17.8 against 22.0).
    LOW_FREE = 18 * 1024 ** 3
    SETTLE = 5.0               # seconds at most a restart waits for the killed engine's memory (measured: 1.6)
    SETTLED = 256 * 1024 ** 2  # free memory that rises by less than this between two looks has stopped rising
    POLL = 0.25
    PORTS = 10             # how many ports from the configured one are tried

    def __init__(self) -> None:
        self.conf: dict = {}
        self.data_dir = ""
        self.popen, self.kill, self.alive, self.born = subprocess.Popen, _kill_tree, _pid_alive, _born
        self.free_memory, self.clock = _free_memory, time.monotonic
        self.before_start = None       # called before a start: the server frees Ollama's models there
        self._turn = threading.Lock()  # one request at a time
        self._starting = threading.Lock()
        self._proc = None
        self._pid = self._port = 0
        self._born_at = None           # when the engine's process began: tells it from a later one with its pid
        self._began = 0.0              # when its start began, for START_WAIT
        self._state, self._percent, self._note = "stopped", 0, ""
        self._looked = False           # whether an engine left running was looked for
        self._stops = 0                # counts deliberate stops: a request cut by one is not sent again
        self._busy = 0
        self._used = self.clock()
        self._free_at_start = None     # the PC's free memory just before the engine was started
        self._low_free = None          # that, in GiB, when it was under LOW_FREE
        self._low_told = True          # whether an answer said so yet

    # ---- settings

    def configure(self, conf: dict, data_dir: str) -> None:
        """The engine's folder, model file, port, the folder of its DLLs, and extra options for its config
        file. A change while it runs stops it: the next request starts it with the new values."""
        conf = dict({"folder": "", "model": "", "port": PORT, "dlls": "", "options": {}, "engine_options": {}}, **conf)
        if (conf, data_dir) == (self.conf, self.data_dir):
            return
        if self._pid:
            self.stop("its settings changed")
        self.conf, self.data_dir, self._looked = conf, data_dir, False

    def _exe(self) -> str:
        return os.path.join(self.conf.get("folder") or "", "bin", EXE)

    def _file(self, name: str) -> str:
        return os.path.join(self.data_dir, name)

    def problem(self) -> str:
        """Why Basalt cannot be started on this PC, in words for the owner; '' when it can."""
        folder, model = self.conf.get("folder"), self.conf.get("model")
        if not folder:
            return "Basalt's folder is not set in the app's settings."
        if not os.path.isfile(self._exe()):
            return f"Basalt was not found in {folder}."
        if not model or not os.path.isfile(model):
            return "The model file for Basalt was not found" + (f": {model}." if model else ": it is not set.")
        return ""

    # ---- state

    def state(self) -> dict:
        return {"state": self._state, "percent": self._percent, "note": self._note}

    def memory(self) -> dict | None:
        """43.3: the PC's free memory for the line under the model's name: {"gb", "at", "low"}. While the
        engine rests it is what is free now ("now"); while it starts or runs, what was free just before its
        start ("start"), because from then on it holds memory itself. "low": under LOW_FREE, answers are
        slower. None when it is not known: an engine found running, or memory that cannot be read."""
        resting = self._state == "stopped"
        free = self.free_memory() if resting else self._free_at_start
        if free is None:
            return None
        return {"gb": round(free / 1024 ** 3, 1), "at": "now" if resting else "start", "low": free < self.LOW_FREE}

    def ready(self) -> bool:
        if self._state == "ready" and not self._alive():
            log.warning("the engine is gone (process %s)", self._pid)
            self._forget()
        return self._state == "ready"

    def idle_seconds(self) -> float:
        return self.clock() - self._used

    def working(self) -> bool:
        """A request is being answered, or waits for its turn."""
        return self._busy > 0

    def _alive(self) -> bool:
        """The engine this app started or adopted still runs. One it adopted is known by its pid and by when
        that process began: the same number with another beginning is another program."""
        if self._proc is not None:
            return self._proc.poll() is None
        return bool(self._pid) and self.alive(self._pid) and self.born(self._pid) == self._born_at

    def _forget(self) -> None:
        self._proc, self._pid, self._state, self._percent = None, 0, "stopped", 0
        try:
            os.remove(self._file("basalt.pid"))
        except OSError:
            pass

    # ---- start and stop

    def _get(self, port: int, path: str, timeout: float = 2.0) -> dict | None:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        try:
            conn.request("GET", path)
            data = json.loads(conn.getresponse().read().decode("utf-8"))
            return data if isinstance(data, dict) else None
        except (OSError, ValueError, http.client.HTTPException):
            return None
        finally:
            conn.close()

    def _is_ours(self, port: int) -> bool:
        health = self._get(port, "/health") or {}
        if health.get("service") != "basalt":
            return False
        listed = (self._get(port, "/v1/models") or {}).get("data") or []
        return any(isinstance(m, dict) and m.get("id") == MODEL for m in listed) or health.get("status") == "starting"

    def _adopt(self) -> bool:
        """An engine this app started before it was closed without stopping it: used as it is."""
        self._looked = True
        try:
            with open(self._file("basalt.pid"), encoding="utf-8") as f:
                left = json.load(f)
            pid, port, born = int(left["pid"]), int(left["port"]), left["born"]
        except (OSError, ValueError, KeyError, TypeError):
            self._forget()  # a file that does not say when its process began is not trusted
            return False
        if not self.alive(pid) or self.born(pid) != born or not self._is_ours(port):
            self._forget()
            return False
        log.info("using the engine that was left running (process %s, port %s)", pid, port)
        self._free_at_start, self._low_free, self._low_told = None, None, True  # how it started is not known
        self._proc, self._pid, self._port, self._state = None, pid, port, "starting"
        self._born_at, self._began = born, time.monotonic()
        return True

    def _taken(self, port: int) -> bool:
        with socket.socket() as s:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                s.bind(("127.0.0.1", port))
            except OSError:
                return True
        return False

    def _start(self) -> None:
        port = next((p for p in range(int(self.conf["port"]), int(self.conf["port"]) + self.PORTS)
                     if not self._taken(p)), 0)
        if not port:
            raise EngineError(f"Ports {self.conf['port']} to {self.conf['port'] + self.PORTS - 1} on this PC are in use.")
        entry = {"model": self.conf["model"].replace("\\", "/"), "alias": MODEL, "gpu": 0, "kv": "int8",
                 "max-context": ENGINE_CTX, "vision": "dynamic"}
        entry.update(self.conf.get("options") or {})
        engine_block = {"ram-reserve-mib": self.MIN_FREE // 1024 ** 2}
        engine_block.update(self.conf.get("engine_options") or {})
        config = self._file("basalt.json")
        with open(config, "w", encoding="utf-8") as f:
            json.dump({"version": 2, "models": [entry], "engine": engine_block,
                       "server": {"host": "127.0.0.1", "port": port}}, f, indent=2)
        env = dict(os.environ)
        if self.conf.get("dlls"):
            env["PATH"] = self.conf["dlls"] + os.pathsep + env.get("PATH", "")
        if self.before_start:
            self.before_start()
        free = self.free_memory()  # after before_start: what Ollama gave back counts
        self._free_at_start = free
        self._low_free = round(free / 1024 ** 3, 1) if free is not None and free < self.LOW_FREE else None
        self._low_told = self._low_free is None
        out = open(self._file("basalt.log"), "w", encoding="utf-8", errors="replace")  # the engine's own words
        try:
            self._proc = self.popen([self._exe(), "serve", "--config", config], cwd=self.conf["folder"], env=env,
                                    stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                    creationflags=NO_WINDOW)
        except OSError as exc:
            raise EngineError(f"Basalt could not be started: {exc}") from None
        finally:
            out.close()  # the child has its own handle
        self._pid, self._port, self._state, self._percent, self._note = self._proc.pid, port, "starting", 0, ""
        self._born_at, self._began = self.born(self._pid), time.monotonic()
        with open(self._file("basalt.pid"), "w", encoding="utf-8") as f:
            json.dump({"pid": self._pid, "port": port, "born": self._born_at}, f)
        log.info("started the engine (process %s, port %s)", self._pid, port)

    def _look(self, mark: int) -> bool:
        """One look at an engine that is starting: True once its model is loaded. Raises Stopped when it was
        stopped on purpose meanwhile (`mark`: the count of such stops before the look), EngineError when it
        died or did not finish in START_WAIT seconds."""
        health = self._get(self._port, "/health") or {}
        alive = self._alive()
        if self._stops != mark:  # looked at after the engine: a stop on purpose is nothing to report
            raise Stopped("The model was unloaded while it was starting.")
        if health.get("loaded"):
            self._state, self._percent, self._used = "ready", 100, self.clock()
            return True
        if isinstance(health.get("percent"), (int, float)):
            self._percent = int(health["percent"])
        if not alive:
            self._forget()
            self._note = "Basalt stopped while it was starting. Its own words are in basalt.log."
            raise EngineError(self._note)
        if time.monotonic() > self._began + self.START_WAIT:
            self._kill_now()
            self._note = "Basalt did not finish starting in three minutes."
            raise EngineError(self._note)
        return False

    def _wait_loaded(self, stop=None) -> None:
        mark = self._stops
        while not self._look(mark):
            if stop is not None and stop():
                # The start itself goes on. The next request finds it under way; with no next request the
                # tick sees it through, so that the 30 minutes and the guard for games count for it too.
                raise Stopped("given up")
            time.sleep(self.POLL)

    def ensure(self, stop=None, force: bool = False) -> None:
        """Have the engine running with its model loaded; waits for that. Raises NotSetUp, LowMemory (unless
        `force`: the owner said start anyway) or EngineError."""
        with self._starting:
            if self.ready():
                return
            if self._state != "starting" or not self._alive():
                problem = self.problem()
                if problem:
                    raise NotSetUp(problem)
                if self._looked or not self._adopt():
                    free = self.free_memory()
                    if not force and free is not None and free < self.MIN_FREE and self.before_start:
                        # Spec 046: a model of Ollama's may hold it (Ollama answered after two freezes). It goes,
                        # and the memory is looked at again when it is back.
                        self.before_start()
                        until = time.monotonic() + self.SETTLE
                        while free is not None and free < self.MIN_FREE and time.monotonic() < until:
                            time.sleep(self.POLL)
                            free = self.free_memory()
                    if not force and free is not None and free < self.MIN_FREE:
                        raise LowMemory(free)
                    self._start()
            self._wait_loaded(stop)

    def _settle(self, stop=None) -> None:
        """After a kill: wait until the killed engine's memory is free again, SETTLE seconds at the most.

        Windows gives it back over a second or two (measured 15 Dec 2026: 7 GiB free for the first half second
        after the kill, 20.5 after 1.6 s). The engine counts its own memory later than that and loses nothing
        by an early start (measured: 16.5 GiB by its count at once, 16.6 after a wait). The wait is for the
        app: its reading for LOW_FREE would be 7 in place of 20.5, and the engine's port may still be taken.

        Back means: about as much as before that engine started, or free memory that rose and then stopped."""
        before, end = self._free_at_start, time.monotonic() + self.SETTLE
        last, rose, still = self.free_memory(), False, 0
        while last is not None and time.monotonic() < end:
            if before is not None and last >= before - 1024 ** 3:
                return
            if rose and still >= 2:
                return
            if stop is not None and stop():
                return
            time.sleep(self.POLL)
            free = self.free_memory()
            if free is None:
                return
            if free - last >= self.SETTLED:
                rose, still = True, 0
            else:
                still += 1
            last = free

    def _kill_now(self) -> None:
        """Forget the engine and end its processes, if it still is the one this app started or adopted: the
        pid of one that ended by itself may belong to any program by now, and is never killed."""
        pid, proc, ours = self._pid, self._proc, self._alive()  # `proc` is held until after the kill
        self._forget()
        if pid and ours:
            self.kill(pid)
        del proc

    def stop(self, why: str) -> bool:
        """Stop the engine: the card and the memory are free again. True when there was one to stop."""
        if not self._pid:
            return False
        self._stops += 1
        log.info("stopping the engine: %s", why)
        self._kill_now()
        return True

    def tick(self, busy: bool) -> bool:
        """Called every few seconds: stops the engine when nothing was asked of it for IDLE_STOP seconds.
        `busy`: the app is in the middle of a reply.

        It also looks after an engine nobody waits for: one whose start was given up (the owner pressed Stop
        while the model was starting) and one a closed app left running. Without that such an engine would
        hold the card with no 30 minutes and no guard for games counting for it."""
        if self._state != "ready" and self._starting.acquire(blocking=False):  # not while a request waits for it
            try:
                if self._state == "stopped" and not self._looked and self.data_dir and not self.problem():
                    self._adopt()
                if self._state == "starting":
                    self._look(self._stops)
            except EngineError:
                pass  # stopped on purpose, died or never finished: _look left the note
            finally:
                self._starting.release()
        if busy or self._busy or self._state != "ready" or self.idle_seconds() < self.IDLE_STOP:
            return False
        return self.stop(f"unused for {int(self.IDLE_STOP // 60)} minutes")

    # ---- requests

    def _note_freeze(self, kind: str, name: str, chars: int, what: str) -> None:
        """One line per freeze: when, what kind of request, which mode, how large, what happened. Never text."""
        line = "\t".join([time.strftime("%Y-%m-%d %H:%M:%S"), kind, mode_of(name) or str(name), f"{chars} characters", what])
        log.warning("the engine failed a request (%s): %s", kind, what)
        try:
            with open(self._file("freezes.log"), "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass

    def _ask(self, body: bytes, name: str, stop):
        """Send one request and give its lines as they come. Raises _Failed when the engine stops making
        progress, drops the connection or answers with a fault of its own.

        Progress is text, thinking or a piece of a tool call (Stream.progress). Before the first of those the
        engine reads the chat and sends nothing, so the limit there is FREEZE plus the time to read the request
        at READ_SPEED, counting three characters a token."""
        conn = http.client.HTTPConnection("127.0.0.1", self._port, timeout=900)
        try:
            conn.connect()
        except OSError as exc:
            raise _Failed(f"dropped the connection ({type(exc).__name__})") from None
        # The socket itself is kept: the engine's reply ends when the connection closes, and for such a reply
        # http.client hands the socket to the response and forgets it (conn.sock is None from then on). Hanging
        # up on this socket is the only thing that makes the engine stop working on a request (seen 15 Dec
        # 2026: without it the engine wrote a given-up answer to its end and the next message waited behind it).
        sock = conn.sock
        lines: queue.Queue = queue.Queue()

        def read() -> None:  # on a thread of its own: a blocked read cannot be timed from the inside
            res = None
            try:
                conn.request("POST", "/v1/chat/completions", body, {"Content-Type": "application/json"})
                res = conn.getresponse()
                if res.status != 200:
                    lines.put(("refused", res.status, res.read()))
                    return
                while True:
                    line = res.readline()
                    lines.put(("line", line))
                    if not line:
                        return
            except Exception as exc:  # noqa: BLE001 - said to the other thread
                lines.put(("gone", exc))
            finally:
                if res is not None:
                    res.close()

        threading.Thread(target=read, daemon=True).start()
        stream = Stream(name)
        first = self.FREEZE + len(body) / 3 / self.READ_SPEED
        last, begun = time.monotonic(), False
        try:
            while True:
                try:
                    item = lines.get(timeout=self.POLL)
                except queue.Empty:
                    item = None
                if stop is not None and stop():
                    raise Stopped("given up")
                if item is not None and item[0] == "refused":
                    try:
                        err = json.loads(item[2].decode("utf-8")).get("error")
                        text = str(err.get("message") if isinstance(err, dict) else err or "")
                    except (ValueError, AttributeError):
                        text = ""
                    size = too_long(text)
                    if size is not None:
                        raise TooLong(text, size["tokens"], size["room"])
                    if item[1] >= 500:
                        raise _Failed(f"answered {item[1]}" + (f": {text[:120]}" if text else ""))
                    raise EngineError(text or f"Basalt refused the request ({item[1]}).")
                if item is not None and item[0] == "gone":
                    raise _Failed(f"dropped the connection ({type(item[1]).__name__})")
                if item is not None:
                    if not item[1]:
                        if stream.done:
                            return
                        raise _Failed("dropped the connection")
                    for out in stream.feed(item[1]):
                        if "error" in out:
                            raise _Failed("stopped: " + out["error"][:120])
                        yield out
                    if stream.done:
                        return
                if stream.progress:
                    stream.progress, begun, last = False, True, time.monotonic()
                elif time.monotonic() - last > (self.FREEZE if begun else first):
                    raise _Failed("froze" if begun else "froze before its first word")
        finally:
            try:
                sock.shutdown(socket.SHUT_RDWR)  # hangs up on the engine, and ends the read on the other thread
            except OSError:
                pass  # the reply was read to its end and the socket is closed already
            conn.close()

    def stream(self, payload: dict, kind: str = "chat", stop=None, tell: bool = True):
        """One request of the app, answered as the lines Ollama would send, each a dict. Two more lines exist:
        {"restart": True}: the engine failed and was started again, what came before is void and the answer
        begins again; {"error", "code"}: it failed twice ("engine_froze"), could not be started again
        ("engine_down") or was stopped on purpose ("engine_stopped"). And one more key: the first line of a
        chat's answer after a start with little free memory carries "low_free", the GiB that were free (43.2);
        once for a start, and only with `tell` and the kind "chat", so that the page's answer is the one to say it.

        Before the first line it may raise NotSetUp, LowMemory, TooLong, Stopped or EngineError. `stop()`: the
        caller gives up (checked while waiting for the turn, the start and the answer)."""
        body = json.dumps(to_openai(payload), ensure_ascii=False).encode("utf-8")
        name = payload.get("model") or ""
        while not self._turn.acquire(timeout=self.POLL):  # waiting for the turn is not freeze time
            if stop is not None and stop():
                raise Stopped("given up")
        self._busy += 1
        try:
            tries = 0
            while True:
                if tries:
                    self._settle(stop)  # 43.2: the killed engine's memory is back before the next one is started
                try:
                    self.ensure(stop, force=tries > 0)  # the restart: its memory was just the engine's own
                except Stopped:
                    raise
                except EngineError as exc:
                    if not tries:
                        raise
                    yield {"error": str(exc), "code": "engine_down"}
                    return
                mark = self._stops
                answer = self._ask(body, name, stop)
                try:
                    for out in answer:
                        if tell and kind == "chat" and not self._low_told:
                            # 43.2: said with the first line of the answer, never before it: what the engine
                            # refuses (a chat that does not fit) must still reach the caller as it did
                            out, self._low_told = dict(out, low_free=self._low_free), True
                        yield out
                    return
                except _Failed as exc:
                    if self._stops != mark:  # stopped on purpose (Unload, the card was needed): not asked again
                        yield {"error": "The model was unloaded before it finished.", "code": "engine_stopped"}
                        return
                    self._note_freeze(kind, name, len(body), str(exc))
                    self._kill_now()
                    tries += 1
                    if tries > 1:
                        yield {"error": "The engine stopped twice on this request. Try again in a moment.",
                               "code": "engine_froze"}
                        return
                    yield {"restart": True}
                finally:
                    answer.close()  # the caller stopped reading: the engine is hung up on
        finally:
            self._busy -= 1
            self._used = self.clock()
            self._turn.release()

    def chat(self, payload: dict, timeout: float = 600, stop=None, kind: str = "chat") -> dict:
        """One request answered whole, in the shape of Ollama's reply: {"message": {"content", "thinking",
        "tool_calls"}, "done", the counts}. Raises as stream() does, and EngineError for its error lines."""
        until = time.monotonic() + timeout
        content, thinking, calls, last, late = [], [], [], {}, []

        def gone() -> bool:
            if stop is not None and stop():
                return True
            if time.monotonic() > until:
                late.append(True)
            return bool(late)

        lines = self.stream(payload, kind, gone, tell=False)  # nobody reads a note under a whole answer
        try:
            for line in lines:
                if line.get("restart"):
                    content, thinking, calls = [], [], []
                    continue
                if "error" in line:
                    raise EngineError(line["error"])
                m = line.get("message") or {}
                content.append(m.get("content") or "")
                thinking.append(m.get("thinking") or "")
                calls.extend(m.get("tool_calls") or [])
                if line.get("done"):
                    last = line
        except Stopped:
            if not late:
                raise
            limit = f"{timeout / 60:g} minutes" if timeout >= 120 else f"{timeout:g} seconds"
            raise EngineError(f"The model took longer than {limit}.") from None
        finally:
            lines.close()
        message = {"role": "assistant", "content": "".join(content)}
        if any(thinking):
            message["thinking"] = "".join(thinking)
        if calls:
            message["tool_calls"] = calls
        return dict(last, message=message)
