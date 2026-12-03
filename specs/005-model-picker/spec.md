# Feature Specification: Pick the model for the task

**Feature Directory**: `specs/005-model-picker`

**Created**: 2026-11-29

**Status**: Implemented

**Input**: User description (relayed by the owner's side session, their words: "Coder + big thinker", then
"Yes, download both"): a model picker in Ollama Chat to switch models for different tasks; optional auto
mode (code goes to the coder, "think hard" goes to the big thinker, everything else to the everyday model);
only one chat model loaded at a time; show that a model is loading.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Choose the model by hand (Priority: P1)

Next to the chat title the owner sees a list: Everyday, Coder, Big thinker, each with a word on what it is
good for and how fast it is. They pick one; the chat uses it from the next message on.

**Why this priority**: The simplest way to get the right model, and the base for Auto.

**Independent Test**: Pick Coder, ask for a small script; the reply comes from the coder model and says so.
Pick Everyday again; the next reply comes from the everyday model.

**Acceptance Scenarios**:

1. **Given** three chat models are installed, **When** the owner opens the list, **Then** each is shown by a
   plain name with its purpose, and the search model is not in the list.
2. **Given** a different model than the loaded one is picked, **When** a message is sent, **Then** the chat
   says the model is being loaded and about how long it takes.
3. **Given** a reply, **When** more than one model is installed, **Then** the reply shows which model wrote it.

---

### User Story 2 - Let the app choose (Priority: P2)

With "Auto" picked, each message goes to the model that fits: code questions to the Coder, requests to
think hard or reason something through to the Big thinker, everything else to the Everyday model. A short
follow-up stays with the model that answered last.

**Why this priority**: Saves choosing, but must not surprise with a slow model for a simple question.

**Independent Test**: In Auto, "write a Python function that..." is answered by the Coder; "think hard
about..." by the Big thinker; "translate this" by the Everyday model.

**Acceptance Scenarios**:

1. **Given** Auto, **When** the message is about code, **Then** the Coder answers.
2. **Given** Auto, **When** the message asks to think hard or reason step by step, **Then** the Big thinker
   answers.
3. **Given** Auto, **When** neither applies, **Then** the Everyday model answers.
4. **Given** Auto and a model other than Everyday answered last, **When** a short follow-up arrives,
   **Then** the same model answers it.

---

### User Story 3 - The PC stays quick (Priority: P1)

Only one chat model is in memory at a time, so each one gets the whole graphics card. The Everyday model
stays the default for new chats.

**Independent Test**: After switching models, only the new chat model (and the small search model) is
loaded; Everyday replies are as fast as before.

### Edge Cases

- A role's model is not installed: it is not offered; Auto falls back to Everyday.
- The owner installs another model later: it appears in the list under its own name.
- A model without picture reading is picked while a picture is attached.
- Tools (files, web, documents, commands) with each model.
- Arabic messages in Auto.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The model list MUST show installed chat models with a plain role name where one is set
  (Everyday, Coder, Big thinker), their size, and never the search model.
- **FR-002**: The choice MUST apply from the next message and be remembered.
- **FR-003**: "Auto" MUST be offered when at least two roles are installed, and MUST route by the message:
  code to the Coder, think-hard requests to the Big thinker, otherwise Everyday; a short follow-up stays
  with the model that answered last. Arabic wording MUST be understood too.
- **FR-004**: Before a model answers, other chat models MUST be unloaded, so one chat model is in memory.
- **FR-005**: While a model is being loaded, the chat MUST say so, with the expected wait.
- **FR-006**: Each reply MUST show which model wrote it when more than one is installed.
- **FR-007**: New chats MUST start with the Everyday model unless the owner picked another or Auto.
- **FR-008**: Files, web, documents and commands MUST work with every offered model, under the same limits.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In a test of 30 sample messages (10 code, 10 think-hard, 10 everyday; a third in Arabic), Auto
  picks the intended model for at least 27.
- **SC-002**: After any switch, exactly one chat model is loaded.
- **SC-003**: Everyday reply speed stays within 10% of the speed before this feature.
- **SC-004**: Each offered model completes a tool step (a document search) correctly in a live test.

## Assumptions

- Roles on this PC: Everyday `gemma4:12b-it-qat`, Coder `laguna-xs-2.1:q4_K_M`, Big thinker `qwen3.8:27b`
  (the side session downloaded the last two at the owner's request). Both are larger than the graphics
  card and run partly on the processor: the Coder at about 55 tokens/s, the Big thinker at about 12.
- Switching to a model that is not loaded takes about half a minute.
- Auto decides from the wording of the message; it does not ask a model to decide (that would itself need a
  model loaded).
