# Tasks: Talk to the assistant

**Input**: `specs/004-voice-chat/spec.md`, `plan.md`

## Phase 1: Setup

- [X] T001 Install `faster-whisper` and `piper-tts` into `vendor/` (binary wheels only)
- [X] T002 Download the speech model and the two voices into `vendor/models/whisper` and `vendor/voices`
- [X] T003 Measure: time to write down a 5 second sentence (processor), time to speak a sentence; record in plan.md

## Phase 2: Foundational

- [X] T004 `voice.py`: lazy loading, `status()`, locks
- [X] T005 `server.py`: `/api/voice/status`, `/api/voice/transcribe`, `/api/voice/speak`; `media-src` in the Content-Security-Policy
- [X] T006 [P] `tests/test_voice.py` with the speech parts faked

## Phase 3: User Story 1 - Speak instead of typing (P1)

- [X] T007 [US1] `voice.py`: `transcribe()` for the browser's recordings (webm and mp4), silence removed
- [X] T008 [US1] `web/app.js`, `web/index.html`: microphone button, recording state, words into the box or sent at once
- [X] T009 [US1] Plain messages for a blocked or missing microphone

## Phase 4: User Story 2 - Hear the answer (P2)

- [X] T010 [US2] `voice.py`: `readable()` and `speak()` with the Arabic or English voice by script
- [X] T011 [US2] `web/app.js`: read-aloud switch, sentence queue while the reply is written, Stop silences it, sound unlocked on first tap
- [X] T012 [P] [US2] Tests: `readable()` on code, tables, links, lists; voice choice; long text refused

## Phase 5: User Story 3 and polish

- [X] T013 [US3] Live round trip: each voice speaks a sentence, the speech model writes it down, texts compared (English and Arabic)
- [X] T014 Chat speed unchanged with the speech parts loaded; one chat model still on the graphics card
- [ ] T015 Restart the real app; check the buttons on the PC; owner tries the microphone on PC and iPhone
