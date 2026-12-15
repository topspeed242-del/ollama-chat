"""Spec 026: pictures and videos for models that cannot see.

Some models are text only (Qwen4 uncensored: its maker left out the part that sees). For them a model on this PC
that can see (the Everyday model, Gemma) looks at the picture first and writes what is in it; the text-only model
gets that description in place of the picture. A video is a few still frames taken with FFmpeg, described together.

Both models do not fit on the graphics card at once, so the one that sees is loaded, asked, and unloaded at once
(keep_alive 0); the chat model loads again for its answer. Descriptions are kept by the picture's fingerprint,
so a picture is described once, not on every round of a reply.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import urllib.request

log = logging.getLogger("ollama-chat")

OLLAMA = "http://127.0.0.1:11434"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
NO_WINDOW = 0x08000000 if os.name == "nt" else 0

PICTURE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv"}
VIDEO_FRAMES = 6
PICTURE_BYTES = 20 * 1024 * 1024
VIDEO_BYTES = 4 * 1024 * 1024 * 1024

ASK = ("Describe this picture for someone who cannot see it. Say what it shows, then everything readable in it, "
       "word for word (text, numbers, names, buttons, menus), then the layout and anything unusual. Plain text, "
       "no guessing: say when something is too small or unclear to read.")
ASK_VIDEO = ("These are {n} still frames taken evenly from a video of {length}, in order. Describe the video for "
             "someone who cannot see it: what happens from start to end, what is on screen, and every readable "
             "text, word for word. Plain text, no guessing.")

# set by the server: unloads the other chat models (so the one that sees gets the card), and names the model
# on this PC that can see (the Everyday model if it can)
free_others = None
# Spec 036: the picture reader asks with the same options and keep time as the model's chats. With its own
# (a room of 8,192 and unloaded right after) a chat whose own model looked at a picture loaded that model twice
# and read the whole chat again (code review, 12 Dec 2026).
request_for = None
sees_itself = None
seer_for = None
_cache: dict[str, str] = {}
busy = ""  # spec 027: the model looking at pictures right now, for the Background section
_lock = threading.Lock()
_path = ""


class PictureError(Exception):
    pass


def configure(data_dir: str, free=None, seer=None, settings_for=None, can_see=None) -> None:
    """`settings_for(model)`: the options and keep time of the model's chats (spec 036); `can_see(model)`: a
    model on this PC that sees pictures itself."""
    global _path, free_others, seer_for, request_for, sees_itself
    _path = os.path.join(data_dir, "picture-notes.json")
    free_others, seer_for = free, seer
    request_for, sees_itself = settings_for, can_see
    try:
        with open(_path, encoding="utf-8") as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            _cache.update({k: v for k, v in saved.items() if isinstance(k, str) and isinstance(v, str)})
    except (OSError, ValueError):
        pass


def _save() -> None:
    if not _path:
        return
    keep = dict(list(_cache.items())[-300:])  # the newest 300 descriptions
    try:
        tmp = _path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(keep, f, ensure_ascii=False)
        os.replace(tmp, _path)
    except OSError as exc:
        log.warning("could not save picture notes: %s", exc)


def fingerprint(images: list[str], ask: str = "") -> str:
    h = hashlib.sha256(ask.encode("utf-8"))
    for b64 in images:
        h.update(b64.encode("ascii", "ignore"))
    return h.hexdigest()


def cached(images: list[str], ask: str = "") -> str | None:
    with _lock:
        return _cache.get(fingerprint(images, ask))


ROUTE = None  # set by the server (spec 043): model -> a function (payload, timeout) that asks it, or None for Ollama


def _post(path: str, payload: dict, timeout: float) -> dict:
    req = urllib.request.Request(f"{OLLAMA}/{path}", data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with OPENER.open(req, timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8"))


def describe(images: list[str], seer: str, ask: str = ASK) -> str:
    """What `seer` (a model that can see) finds in `images` (base64), described together. Kept for next time."""
    key = fingerprint(images, ask)
    with _lock:
        if key in _cache:
            return _cache[key]
    if not seer:
        raise PictureError("No model on this PC can see pictures.")
    global busy
    if free_others:
        free_others(seer)
    busy = seer
    usual = request_for(seer) if request_for else None
    other = ROUTE(seer) if ROUTE else None  # spec 043: a model of the app's other engine is asked there
    try:
        payload = {
            "model": seer, "stream": False, "think": False,
            "keep_alive": usual["keep_alive"] if usual else 0,
            "options": dict(usual["options"], temperature=0.2) if usual else {"num_ctx": 8192, "temperature": 0.2},
            "messages": [{"role": "user", "content": ask, "images": images}],
        }
        res = other(payload, 600) if other else _post("api/chat", payload, timeout=600)
    except Exception as exc:  # noqa: BLE001 - said to the model and the owner in words
        log.warning("picture reader %s failed: %s", seer, exc)
        raise PictureError(f"The picture reader ({seer}) did not answer: {exc}") from None
    finally:
        busy = ""
    text = ((res.get("message") or {}).get("content") or "").strip()
    if not text:
        raise PictureError(f"The picture reader ({seer}) gave no description.")
    with _lock:
        _cache[key] = text
        _save()
    log.info("%s described %d picture(s)", seer, len(images))
    return text


def ffmpeg() -> str:
    return shutil.which("ffmpeg") or ""


def video_frames(path: str, n: int = VIDEO_FRAMES) -> tuple[list[str], float]:
    """`n` frames taken evenly across the video, as base64 JPEGs 768 pixels wide, and its length in seconds."""
    tool = ffmpeg()
    if not tool:
        raise PictureError("FFmpeg is not installed on this PC, so videos cannot be looked at.")
    probe = shutil.which("ffprobe")
    length = 0.0
    if probe:
        try:
            out = subprocess.run([probe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                                 capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
            length = float(out.stdout.strip() or 0)
        except (OSError, ValueError, subprocess.SubprocessError):
            length = 0.0
    frames: list[str] = []
    with tempfile.TemporaryDirectory(prefix="ollama-chat-frames-") as tmp:
        for i in range(n):
            at = length * (i + 0.5) / n if length else i * 2.0
            target = os.path.join(tmp, f"{i}.jpg")
            try:
                subprocess.run([tool, "-v", "error", "-ss", f"{at:.2f}", "-i", path, "-frames:v", "1",
                                "-vf", "scale=768:-2", "-q:v", "4", "-y", target],
                               capture_output=True, timeout=60, creationflags=NO_WINDOW)
            except (OSError, subprocess.SubprocessError):
                continue
            if os.path.isfile(target):
                with open(target, "rb") as f:
                    frames.append(base64.b64encode(f.read()).decode("ascii"))
    if not frames:
        raise PictureError("No frames could be taken from that video.")
    return frames, length


def _length(seconds: float) -> str:
    if not seconds:
        return "unknown length"
    m, s = divmod(int(round(seconds)), 60)
    return f"{m} min {s} s" if m else f"{s} s"


def look_at(path: str, seer: str, question: str = "") -> str:
    """The description of a picture or video file."""
    ext = os.path.splitext(path)[1].lower()
    extra = ("\n\nThe user also asks: " + question.strip()[:500]) if question and question.strip() else ""
    if ext in PICTURE_EXT:
        if os.path.getsize(path) > PICTURE_BYTES:
            raise PictureError("That picture is too large to look at (over 20 MB).")
        with open(path, "rb") as f:
            data = base64.b64encode(f.read()).decode("ascii")
        return describe([data], seer, ASK + extra)
    if ext in VIDEO_EXT:
        if os.path.getsize(path) > VIDEO_BYTES:
            raise PictureError("That video is too large to look at (over 4 GB).")
        frames, length = video_frames(path)
        return describe(frames, seer, ASK_VIDEO.format(n=len(frames), length=_length(length)) + extra)
    raise PictureError("That is not a picture or video file this app can look at "
                       "(pictures: " + ", ".join(sorted(PICTURE_EXT)) + "; videos: " + ", ".join(sorted(VIDEO_EXT)) + ").")
