"""Ollama Chat - voice: speech to text and text to speech, both on this PC.

Uses the components in vendor/ (faster-whisper for listening, piper-tts for speaking) and their models in
vendor/models/whisper and vendor/voices. They are loaded only when voice is first used, so the app starts as
fast as before, and it works without them (status() then says what is missing). Nothing here talks to the
internet: the models are opened from disk.
"""
from __future__ import annotations

import importlib.util
import io
import logging
import os
import re
import threading
import wave

log = logging.getLogger("ollama-chat")

APP_DIR = os.path.dirname(os.path.abspath(__file__))
VENDOR = os.path.join(APP_DIR, "vendor")
WHISPER_DIR = os.path.join(VENDOR, "models", "whisper")
VOICES_DIR = os.path.join(VENDOR, "voices")
VOICES = {"ar": "ar_JO-kareem-medium", "en": "en_US-lessac-medium"}

MAX_AUDIO_BYTES = 25 * 1024 * 1024
MAX_SPEAK_CHARS = 700
CPU_THREADS = 8


class VoiceError(Exception):
    """A problem worded for the owner."""


def _vendor_on_path() -> None:
    import sys
    if os.path.isdir(VENDOR) and VENDOR not in sys.path:
        sys.path.insert(0, VENDOR)


def _has(module: str) -> bool:
    _vendor_on_path()
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def whisper_path() -> str:
    """The folder of the speech model on disk ('' if it is not there)."""
    for root, _dirs, files in os.walk(WHISPER_DIR) if os.path.isdir(WHISPER_DIR) else []:
        if "model.bin" in files and "config.json" in files:
            return root
    return ""


def voice_path(lang: str) -> str:
    path = os.path.join(VOICES_DIR, VOICES.get(lang, "") + ".onnx")
    return path if os.path.isfile(path) and os.path.isfile(path + ".json") else ""


def status() -> dict:
    """What the page may offer: a microphone button, read-aloud, and in which languages."""
    listen = _has("faster_whisper") and bool(whisper_path())
    voices = [lang for lang in VOICES if voice_path(lang)] if _has("piper") else []
    missing = []
    if not listen:
        missing.append("the speech-to-text part")
    if not voices:
        missing.append("the voices")
    return {"listen": listen, "speak": bool(voices), "voices": voices, "missing": missing}


# ---------------------------------------------------------------- listening

_whisper = None
_whisper_lock = threading.Lock()


def transcribe(audio: bytes) -> dict:
    """Write down what was said in a recording (webm, mp4, wav...). Arabic and English, no hint needed."""
    global _whisper
    if not audio:
        raise VoiceError("Nothing was recorded.")
    if len(audio) > MAX_AUDIO_BYTES:
        raise VoiceError("That recording is too long.")
    path = whisper_path()
    if not _has("faster_whisper") or not path:
        raise VoiceError("The speech-to-text part is not installed on this PC.")
    with _whisper_lock:
        if _whisper is None:
            os.environ.setdefault("HF_HUB_OFFLINE", "1")  # the model is on disk: never ask the internet
            from faster_whisper import WhisperModel
            # On the processor on purpose: the chat model keeps the graphics card.
            _whisper = WhisperModel(path, device="cpu", compute_type="int8", cpu_threads=CPU_THREADS)
            log.info("speech-to-text model loaded")
        try:
            segments, info = _whisper.transcribe(io.BytesIO(audio), vad_filter=True, beam_size=5,
                                                 condition_on_previous_text=False)
            text = " ".join(s.text.strip() for s in segments).strip()
        except Exception as exc:  # noqa: BLE001 - a recording the decoder cannot read, for example
            log.warning("could not transcribe: %s", exc)
            raise VoiceError("That recording could not be understood. Try again.") from None
    return {"text": text, "language": getattr(info, "language", ""), "seconds": round(getattr(info, "duration", 0.0), 1)}


# ---------------------------------------------------------------- speaking

_voices: dict[str, object] = {}
_voice_lock = threading.Lock()

_ARABIC = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
_LATIN = re.compile(r"[A-Za-z]")


def language_of(text: str) -> str:
    """'ar' or 'en', by which letters the text mostly uses."""
    return "ar" if len(_ARABIC.findall(text)) > len(_LATIN.findall(text)) else "en"


def readable(text: str) -> str:
    """The parts of a reply that make sense spoken: no code, tables, links or formatting marks."""
    text = re.sub(r"```.*?(```|$)", " ", text, flags=re.S)            # code blocks
    lines = []
    for line in text.replace("\r", "").split("\n"):
        if line.count("|") >= 2 or re.fullmatch(r"\s*[-*_=]{3,}\s*", line):  # table rows, rules
            continue
        line = re.sub(r"^\s{0,3}(#{1,6}|>+|[-*+]|\d{1,3}[.)])\s+", "", line)  # heading, quote and list marks
        lines.append(line)
    text = "\n".join(lines)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)             # links: keep their words
    text = re.sub(r"https?://\S+", " ", text)                          # bare addresses
    text = re.sub(r"`([^`]*)`", r"\1", text)                           # inline code: keep the word
    text = re.sub(r"(\*\*|__|~~|\*|(?<!\w)_(?=\S)|(?<=\S)_(?!\w))", "", text)  # bold, italic, strike marks
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\s*\n\s*", "\n", text).strip()


def speak(text: str) -> bytes:
    """One or two sentences as WAV sound, in an Arabic or an English voice chosen by the text's letters."""
    text = readable(text or "")
    if not text:
        raise VoiceError("There is nothing to read aloud in that.")
    if len(text) > MAX_SPEAK_CHARS:
        raise VoiceError("That is too much to read aloud in one go.")
    if not _has("piper"):
        raise VoiceError("The voices are not installed on this PC.")
    lang = language_of(text)
    if not voice_path(lang):
        lang = next((other for other in VOICES if voice_path(other)), "")
    if not lang:
        raise VoiceError("The voices are not installed on this PC.")
    with _voice_lock:
        voice = _voices.get(lang)
        if voice is None:
            from piper import PiperVoice
            voice = _voices[lang] = PiperVoice.load(voice_path(lang))
            log.info("voice loaded: %s", VOICES[lang])
        out = io.BytesIO()
        try:
            with wave.open(out, "wb") as wav:
                # the method was renamed between versions of the voice component
                (getattr(voice, "synthesize_wav", None) or voice.synthesize)(text, wav)
        except Exception as exc:  # noqa: BLE001
            log.warning("could not speak: %s", exc)
            raise VoiceError("That could not be read aloud.") from None
    return out.getvalue()
