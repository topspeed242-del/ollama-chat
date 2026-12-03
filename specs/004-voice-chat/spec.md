# Feature Specification: Talk to the assistant

**Feature Directory**: `specs/004-voice-chat`

**Created**: 2026-11-29

**Status**: Built and tested without a real microphone. Listening takes about 5 s (target was 3). Waiting for the owner to try it on the PC and the iPhone

**Input**: User description (relayed by the owner's side session, their words: "Yes, pass it on"): voice
chat in Ollama Chat, fully on this PC: press a microphone button, speak, the assistant answers and reads
the reply aloud. Arabic and English.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Speak instead of typing (Priority: P1)

The owner holds or taps a microphone button, speaks in Arabic or English, and sees their words appear as
the message. They can correct the text before it is sent, or have it sent at once.

**Why this priority**: Speaking is the half of voice chat that saves the most effort, and it works on
its own.

**Independent Test**: Say a short sentence in English and one in Arabic; each appears as text within a few
seconds and matches what was said.

**Acceptance Scenarios**:

1. **Given** the microphone button, **When** the owner speaks and stops, **Then** the words appear in the
   message box within about 3 seconds for a short sentence.
2. **Given** the owner speaks Arabic, **When** it is written down, **Then** it is in Arabic script.
3. **Given** the microphone is blocked or missing, **When** the button is pressed, **Then** a plain message
   says how to allow it.

---

### User Story 2 - Hear the answer (Priority: P2)

With "read replies aloud" on, the assistant's reply is spoken in a natural voice, in the language of the
reply. The owner can stop the voice at any moment.

**Why this priority**: Makes it a conversation, hands free.

**Independent Test**: Ask a spoken question; the reply is heard, starts within a few seconds, and stops
when Stop is pressed.

**Acceptance Scenarios**:

1. **Given** read-aloud is on, **When** a reply arrives, **Then** it is spoken, sentence by sentence, while
   the rest is still being written.
2. **Given** the reply is in Arabic, **When** it is spoken, **Then** an Arabic voice is used.
3. **Given** the voice is speaking, **When** the owner presses Stop or starts speaking, **Then** it stops.
4. **Given** a reply with a table, code or a long list, **When** it is spoken, **Then** only the readable
   sentences are spoken.

---

### User Story 3 - Nothing I say leaves the PC (Priority: P1)

Speech is turned into text, and text into speech, on this PC. The browser's built-in speech service is not
used, because it sends the audio to its maker.

**Why this priority**: The owner talks about staff and shops.

**Independent Test**: With the internet unplugged, speaking and read-aloud still work.

### Edge Cases

- Dialect Arabic (Jordanian, Egyptian): accuracy is lower than for formal Arabic; the text can be corrected
  before sending.
- Mixed Arabic and English in one sentence.
- Background noise, very long speech, silence only.
- The graphics card is nearly full: the speech parts must not push the chat model off it.
- Used from the iPhone: the microphone only works on the https address from feature 003.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The message box MUST have a microphone button; speech MUST become text on this PC only.
- **FR-002**: Speech in Arabic and in English MUST be written in its own script, without choosing a
  language first.
- **FR-003**: The owner MUST be able to choose between "put the words in the box" and "send at once".
- **FR-004**: A "read replies aloud" switch MUST speak replies on this PC only, with a voice that fits the
  reply's language, and MUST be stoppable at once.
- **FR-005**: The browser's own speech recognition and speech output MUST NOT be used.
- **FR-006**: The speech parts MUST NOT slow the chat model or unload it.
- **FR-007**: Without the speech parts installed, the app MUST work as before and say what is missing.
- **FR-008**: It MUST work in the PC window and, through feature 003, on the iPhone.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A spoken sentence of about 5 seconds is written down in under 3 seconds.
- **SC-002**: Read-aloud starts within 2 seconds of the first sentence of a reply.
- **SC-003**: Chat reply speed stays within 10% of the speed before this feature.
- **SC-004**: In a test of 10 clear formal-Arabic and 10 English sentences, at least 9 of each are written
  down with the meaning intact.

## Assumptions

- Needs downloads that only the owner can agree to: a speech-to-text part (faster-whisper with a model,
  about 1 to 2 GB) and voices for speaking (Piper with an Arabic and an English voice, about 0.2 GB). They
  go into the app's `vendor` folder, not into Windows.
- Which speech model size is used is decided by measuring on this PC (the graphics card has about 1.5 GB
  free next to the chat model; the processor may be the better place, as it was for document search).
- Push to talk only: no always-listening, no interrupting the assistant by voice.
