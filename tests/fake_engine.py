"""Spec 043: a stand-in for the Basalt engine, for tests. It speaks the few calls the app uses (/health,
/v1/models, /v1/chat/completions as a stream) from a script, on this PC only, on a port of its own.

FakeEngine is one running engine. FakeHost stands in for the PC: it "starts" and "kills" FakeEngines where the
app would start and kill basalt.exe, and every engine it starts plays from the same script, so a test can say
"freeze, then (after the restart) answer".
"""
from __future__ import annotations

import json
import random
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def free_port() -> int:
    """A port nothing listens on, among those the app's settings accept (1024 to 65000). Not one the system
    picks: Windows hands those out upwards to 65535, and a port above 65000 in a test's settings is read as
    the default 8091, so the test and the app would speak of two engines (seen 15 Dec 2026)."""
    while True:
        port = random.randrange(20000, 48000)
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue


# ---- what one request is answered with

def say(text: str = "ok", thinking: str = "", calls=None, prompt: int = 10, reply: int = 5, speed: float = 100.0,
        reason: str = "", gap: float = 0.0, pieces: int = 0) -> dict:
    """An answer: thinking, then text (in `pieces` parts, `gap` seconds apart), then tool calls."""
    return {"kind": "say", "text": text, "thinking": thinking, "calls": calls or [], "prompt": prompt, "reply": reply,
            "speed": speed, "reason": reason, "gap": gap, "pieces": pieces}


def freeze(first: str = "") -> dict:
    """The engine stops making progress: optional first words, then only keep-alive lines."""
    return {"kind": "freeze", "first": first}


def silent(seconds: float, text: str = "ok") -> dict:
    """Nothing but keep-alive lines for `seconds` (the engine reads a long chat), then an answer."""
    return {"kind": "silent", "seconds": seconds, "text": text}


def refuse(tokens: int, room: int) -> dict:
    """Basalt's refusal of a request that does not fit its room."""
    return {"kind": "refuse", "tokens": tokens, "room": room}


def drop(first: str = "") -> dict:
    """The connection ends in the middle of the answer (the engine died)."""
    return {"kind": "drop", "first": first}


def fail(status: int = 503, message: str = "the engine exited") -> dict:
    return {"kind": "fail", "status": status, "message": message}


class FakeEngine:
    def __init__(self, port: int = 0, script: list | None = None, slow_start: float = 0.0, service: str = "basalt",
                 alias: str = "qwen4", log: dict | None = None) -> None:
        self.script = script if script is not None else []
        self.slow_start, self.service, self.alias = slow_start, service, alias
        # shared by every engine of one FakeHost: what was asked, and how many requests ran at once
        self.log = log if log is not None else {"requests": [], "now": 0, "most": 0, "left_early": 0}
        self.began = time.monotonic()
        self.closing = threading.Event()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"  # no length: the reply ends when the connection closes

            def log_message(self, *args):  # noqa: D401 - quiet
                pass

            def _json(self, code: int, body: dict) -> None:
                data = json.dumps(body).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path == "/health":
                    waited = time.monotonic() - fake.began
                    loading = waited < fake.slow_start
                    self._json(200, {"status": "ok", "service": fake.service, "loaded": not loading, "loading": loading,
                                     "percent": int(100 * waited / fake.slow_start) if loading else None})
                elif self.path == "/v1/models":
                    self._json(200, {"object": "list", "data": [{"id": fake.alias}]})
                else:
                    self._json(404, {"error": "not found"})

            def _sse(self, obj) -> None:
                if fake.closing.is_set():
                    raise OSError("the engine was killed")  # a dead process writes nothing more
                self.wfile.write(b"data: " + (obj if isinstance(obj, bytes) else json.dumps(obj).encode("utf-8")) + b"\n\n")
                self.wfile.flush()

            def _delta(self, **fields) -> None:
                self._sse({"choices": [{"index": 0, "delta": fields, "finish_reason": None}]})

            def _wait(self, seconds: float) -> bool:
                """Keep-alive lines for `seconds` (None: until the app hangs up or the engine is killed).
                False when the app hung up."""
                until = None if seconds is None else time.monotonic() + seconds
                while not fake.closing.is_set() and (until is None or time.monotonic() < until):
                    self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
                    time.sleep(0.02)
                return not fake.closing.is_set()

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                if self.path != "/v1/chat/completions":
                    return self._json(404, {"error": "not found"})
                log = fake.log
                log["requests"].append(body)
                log["now"] += 1
                log["most"] = max(log["most"], log["now"])
                play = fake.script.pop(0) if fake.script else say()
                try:
                    self._play(play)
                except OSError:
                    log["left_early"] += 1  # the app hung up before the end
                finally:
                    log["now"] -= 1

            def _play(self, play: dict) -> None:
                kind = play["kind"]
                if kind == "refuse":
                    return self._json(400, {"error": {"message": (
                        f"request exceeds the context window: prompt ({play['tokens']} tokens) leaves no room to "
                        f"answer in the context ({play['room']}); requests are never truncated")}})
                if kind == "fail":
                    return self._json(play["status"], {"error": {"message": play["message"]}})
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self._delta(role="assistant", content="")
                if kind == "freeze":
                    if play["first"]:
                        self._delta(content=play["first"])
                    self._wait(None)
                    return
                if kind == "drop":
                    if play["first"]:
                        self._delta(content=play["first"])
                    self.connection.shutdown(socket.SHUT_RDWR)
                    return
                if kind == "silent":
                    if not self._wait(play["seconds"]):
                        return
                    play = say(play["text"])
                if play["thinking"]:
                    self._delta(reasoning_content=play["thinking"])
                text, n = play["text"], play["pieces"] or 1
                size = max(1, -(-len(text) // n))
                for i in range(0, len(text), size):
                    if play["gap"]:
                        time.sleep(play["gap"])
                    self._delta(content=text[i:i + size])
                for i, (name, args) in enumerate(play["calls"]):
                    self._delta(tool_calls=[{"index": i, "id": f"call_f{i}", "type": "function",
                                             "function": {"name": name, "arguments": ""}}])
                    whole = json.dumps(args)
                    half = len(whole) // 2
                    for piece in (whole[:half], whole[half:]):
                        self._delta(tool_calls=[{"index": i, "function": {"arguments": piece}}])
                reason = play["reason"] or ("tool_calls" if play["calls"] else "stop")
                self._sse({"choices": [{"index": 0, "delta": {}, "finish_reason": reason}]})
                self._sse({"choices": [], "usage": {"prompt_tokens": play["prompt"], "completion_tokens": play["reply"]},
                           "timings": {"predicted_per_second": play["speed"]}})
                self._sse(b"[DONE]")

        class Server(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = False

        self.server = Server(("127.0.0.1", port), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def stop(self) -> None:
        self.closing.set()
        self.server.shutdown()
        self.server.server_close()


class FakeProcess:
    def __init__(self, host: "FakeHost", pid: int) -> None:
        self.host, self.pid = host, pid

    def poll(self):
        return None if self.host.alive(self.pid) else 1


class FakeHost:
    """In place of the PC: popen() starts a FakeEngine on the port its config file names, kill() stops it."""

    def __init__(self, **engine) -> None:
        self.engine = engine          # how the engines it starts behave (slow_start=...)
        self.script: list = []        # played by whichever engine runs, in order
        self.log = {"requests": [], "now": 0, "most": 0, "left_early": 0}
        self.engines: dict[int, FakeEngine] = {}
        self.started = 0              # how many times the engine was started
        self.commands: list = []      # (cmd, kwargs) of each start
        self.dies_at_start = False
        self.births: dict[int, float] = {}   # when each process began: a pid alone does not say whose it is

    def popen(self, cmd, **kwargs):
        self.commands.append((cmd, kwargs))
        self.started += 1
        pid = 40000 + self.started
        self.births[pid] = 1000.0 + self.started
        if not self.dies_at_start:
            with open(cmd[cmd.index("--config") + 1], encoding="utf-8") as f:
                port = json.load(f)["server"]["port"]
            self.engines[pid] = FakeEngine(port=port, script=self.script, log=self.log, **self.engine)
        return FakeProcess(self, pid)

    def kill(self, pid: int) -> None:
        fake = self.engines.pop(pid, None)
        if fake:
            fake.stop()

    def alive(self, pid: int) -> bool:
        return pid in self.engines

    def born(self, pid: int):
        return self.births.get(pid) if pid in self.engines else None

    def stop_all(self) -> None:
        for pid in list(self.engines):
            self.kill(pid)
