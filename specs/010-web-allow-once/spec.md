# Feature Specification: Allow the web once, in a chat that read my files

**Feature Directory**: `specs/010-web-allow-once`

**Created**: 2026-12-02

**Status**: Implemented

**Input**: User description: "so if i want to give access temporarily to access the web what do i do?" then
"can you give the AI a question to access the web and i click allow only?" Today a chat that has read the
owner's files refuses every web step ("keep my files away from the web"); the only ways round it are a new
chat or switching the protection off for everything.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Allow one web step with a click (Priority: P1)

The owner works on their files in a chat, then asks for something that needs the web (open a GitHub link,
search a term). Instead of a refusal, the chat shows a card: "This chat has read your files. Let it use the
web for this step?" with exactly what would leave the PC (the search words, or the page address), and the
buttons **Allow once** and **Don't allow**. Allow runs that one step; Don't allow refuses it and the assistant
carries on without it.

**Why this priority**: It is the request.

**Independent Test**: In a chat that listed a folder, ask it to open a link. The card shows the exact
address; Allow opens it, Don't allow refuses it, and nothing is sent before a click.

**Acceptance Scenarios**:

1. **Given** keep-private is on and the chat has read the owner's files, **When** the assistant wants to
   search or open a page, **Then** nothing is sent; a card shows the exact search words or address and waits.
2. **Given** the card, **When** the owner clicks Allow once, **Then** that one step runs and the chat records
   "You allowed: ..."; the next web step asks again.
3. **Given** the card, **When** the owner clicks Don't allow or Stop, **Then** nothing is sent and the
   assistant is told the owner said no.
4. **Given** an allowed web step, **When** the assistant then reads another file in the same chat, **Then**
   that works (an owner-approved web step does not close the files).

### User Story 2 - The protection itself stays as it was (Priority: P1)

Keep-private still keeps files and the web apart by default: no web step in a file chat happens without a
click on that exact step, a chat that used the web on its own (without a click) still cannot read files, and
cloud models still get nothing from this PC.

**Independent Test**: The existing privacy tests still pass, with the web refusal replaced by the card.

### Edge Cases

- The card is answered after 10 minutes, or twice: refused ("That approval is no longer valid").
- Web access is switched off between the card and the click: refused.
- The page address was not given by the owner or found by a search: still refused after Allow (the
  existing open_page rule).
- Answered on the phone: allowed (the owner is the one tapping); the card is the same.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: With keep-private on, a web step (search or open page) in a chat that has read the owner's
  files MUST NOT run until the owner clicks Allow on that exact step; each click allows one step.
- **FR-002**: The card MUST show exactly what leaves the PC: the search words as they will be sent, or the
  page address; and say that only this leaves the PC.
- **FR-003**: Don't allow, Stop, expiry (10 minutes) or reuse MUST refuse the step and send nothing.
- **FR-004**: The switches are checked again at the click (web access off wins).
- **FR-005**: A web step the owner allowed MUST NOT close the owner's files in that chat; web steps taken
  without a click still do.
- **FR-006**: In a file chat the model MUST be offered the web tools and be told each web step needs the
  owner's click and must not carry private details.
- **FR-007**: The saved chat MUST record that a step was allowed by the owner; old chats stay readable.
- **FR-008**: Cloud-model rules are unchanged.

## Success Criteria *(mandatory)*

- **SC-001**: In a chat that read a folder, the owner opens a web link in one click without a new chat or
  switching the protection off.
- **SC-002**: Zero web requests are made in a file chat before an Allow click (automated test).

## Assumptions

- "Temporarily" means per step, not per chat or per time window: the narrowest permission that answers the
  request, matching how commands work.
