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
