# Feature Specification: Long chats are summarised so the model keeps them in mind

**Feature Directory**: `specs/012-auto-compact`

**Created**: 2026-12-02

**Status**: Implemented

**Input**: User description: "for long chat is there a compacting option to avoid the model from forgetting?"
Offered: (1) auto-compact, (2) a summarise-and-continue button, (3) more room for bonsai. Owner: "go ahead do
it" (1 and 3).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The model keeps a long chat in mind (Priority: P1)

The owner works in one chat for a long time. Before the model's room fills up, the app has the model write a
summary of the older part (goals, facts, decisions, names, paths, numbers, what was done, open tasks). From then
on the model gets that summary plus the recent messages, instead of silently losing the beginning. The owner
still sees the whole chat, with a line "Earlier part summarised for the model" that opens the summary.

**Independent Test**: Fill a chat past 70% of the model's room; a summary appears at the right place; ask about
a fact from the first message: the model still knows it.

**Acceptance Scenarios**:

1. **Given** a reply has used more than 70% of the model's room, **Then** the older messages (all but the newest
   part, cut at a message the owner wrote) are summarised and the summary is saved with the chat.
2. **Given** a summarised chat, **When** a message is sent, **Then** the model gets the summary in its
   instructions and only the messages after it.
3. **Given** a summarised chat grows again, **Then** the next summary includes the previous one.
4. **Given** summarising fails, **Then** the old "this chat is getting long" note is shown and nothing is lost.

### User Story 2 - The privacy rules still see the whole chat (Priority: P1)

A chat that read the owner's files before the summary still counts as a file chat afterwards (web asks first,
cloud refused), even though those messages are no longer sent to the model.

### User Story 3 - More room for the Thinker (Priority: P2)

bonsai-2:27b gets 32,768 tokens of room instead of 16,384 (measured: still 100% on the graphics card, 54 words
a second; 49,152 spilled to the CPU and fell to 17).

### Edge Cases

- A cloud model's chat is summarised by the Everyday model on this PC.
- The newest part alone is too big to leave anything to summarise: nothing is summarised; the note is shown.
- Old chats without a summary open and work as before.

## Requirements *(mandatory)*

- **FR-001**: After a reply that used more than 70% of the room, summarise the messages before the newest part
  (about a third of the room), cut at an owner message.
- **FR-002**: The summary is written by a model on this PC, from the conversation only, with no invented content.
- **FR-003**: The chat saves `summary: {text, upto}`; the screen shows every message and a divider at `upto`.
- **FR-004**: Requests send the messages from `upto` on, plus the summary text and an outline of the earlier
  steps; the server uses the outline for every privacy decision and puts the summary in the instructions.
- **FR-005**: bonsai-2:27b runs with a 32,768-token room.

## Success Criteria *(mandatory)*

- **SC-001**: In a chat summarised by the app, the model answers a question about its first message correctly.
- **SC-002**: Privacy tests pass with the earlier steps only in the outline.
