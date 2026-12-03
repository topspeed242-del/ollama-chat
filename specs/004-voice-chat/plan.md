# Implementation Plan: Talk to the assistant

**Feature Directory**: `specs/004-voice-chat` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

## Summary

A microphone button records in the page and sends the sound to the app on this PC, which writes it down
with a local speech model. With "read replies aloud" on, the app turns reply sentences into sound with a
local voice and the page plays them. The owner agreed to the downloads on 2026-11-29 ("Yes, build voice").

## Technical Context

**Language/Version**: Python 3.11; plain JavaScript page (MediaRecorder, Web Audio)

**Primary Dependencies** (all in `vendor/`, installed with pip from PyPI, binary wheels only):
`faster-whisper` (speech to text; brings ctranslate2, onnxruntime, av, tokenizers, numpy, huggingface_hub)
and `piper-tts` (text to speech). Models: Whisper `large-v3-turbo` in `vendor/models/whisper`; Piper voices
`ar_JO-kareem-medium` and `en_US-lessac-medium` in `vendor/voices` (from Hugging Face).

**Testing**: `unittest` for text preparation and request checks with the speech parts faked; a live
round trip (a voice speaks a sentence, the speech model writes it down, the text is compared)

**Constraints**: the chat model keeps the graphics card, so speech runs on the processor unless measurement
shows room; nothing leaves the PC; the browser's own speech services are not used

## Design

- **`voice.py`** (new): loaded only when voice is first used. `transcribe(audio bytes)` gives text and
  language; `speak(text)` gives WAV sound, choosing the Arabic or the English voice by the letters of the
  text; `readable(text)` drops code, tables, links and marks before speaking. One lock per engine.
- **Server**: `GET /api/voice/status` (what is installed), `POST /api/voice/transcribe` (`{audio: base64}`),
  `POST /api/voice/speak` (`{text}`, answers `audio/wav`). Same gate as every other request, so they also
  work from the phone. Content-Security-Policy gains `media-src 'self' blob:`.
- **Page**: microphone button (tap to start, tap to stop, time shown); the words go into the message box, or
  are sent at once when "send when I stop" is on; a speaker switch for read-aloud. Replies are spoken
  sentence by sentence while they are written. Stop also silences the voice. Sound is unlocked on the first
  tap, which iPhones require.
- **Without the speech parts** the buttons are not shown and `status` says what is missing.

## Constitution Check

| Principle | How this plan meets it |
|---|---|
| I. Local and private | Speech models run on this PC; no browser speech service; nothing is uploaded |
| II. Owner approves | The owner agreed to the downloads; the microphone needs the browser's own permission |
| III. Friendly | One button to talk, one switch to listen; plain messages when the microphone is blocked |
| IV. Small | Extra components live in `vendor/` with the owner's agreement; the server core stays standard library |
| V. Verified | Round trip test with real sound; speed measured on this PC |

## Measurements

Filled in below after installing (see "Measured on this PC").

## Measured on this PC (2026-11-29)

Installed into `vendor/`: faster-whisper 1.2.1, ctranslate2 4.9.1, piper-tts 1.8.0, onnxruntime 1.32.0,
av 18.1.1, numpy 2.4.6; Whisper `large-v3-turbo`; voices `ar_JO-kareem-medium`, `en_US-lessac-medium`.
The folder is 1.96 GiB.

| What | Result |
|---|---|
| Speaking one sentence (after the voice is loaded) | 0.04 to 0.1 s |
| Writing down one sentence, `large-v3-turbo`, processor, int8 | about 5.1 s, whatever its length |
| The same with 16 threads, beam 1, no silence filter, 8 to 15 s windows, AVX512, float32 | no better (4.8 to 7.2 s) |
| `medium` on the processor | 3.9 s, same accuracy on the test sentences |
| `small` on the processor | 1.3 s, but Arabic errors ("ملخسا", "يبله") |
| Chat speed with the speech parts loaded | 75.3 tokens/s, chat model still 100% on the graphics card |
| Server memory with both voices and the speech model loaded | 1.28 GB |

Round trip (a voice speaks, the model writes it down): English and Arabic sentences came back right,
through the app on this PC and through the phone's https address.

**Decision**: `large-v3-turbo` on the processor. Accuracy in Arabic matters more than the wait, and the
graphics card stays with the chat model. **SC-001 (under 3 seconds) is not met: it is about 5 seconds.**
The way to meet it is the graphics card (cuDNN, about 0.7 GB more to download, about 1.5 GB of graphics
memory in use next to the chat model); that is the owner's decision and is not done.
