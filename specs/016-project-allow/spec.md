# Feature Specification: Allow for this project

**Feature Directory**: `specs/016-project-allow`

**Created**: 2026-12-03

**Status**: Implemented

**Input**: User description: "can you add option allow for this project to avoid clicking on allow too many times"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Stop asking in one project (Priority: P1)

The owner works on a project: a chat with its own folder (for example `E:\Games\Foxhound`). Every command,
download and web step shows a card, and the owner clicks Allow again and again. Each card now has a third
button, **Allow for this project**. It allows this step, and from then on steps *of the same kind* in chats that
have this folder as their first folder run without a card. The step still shows in the chat ("Allowed for
Foxhound: ...") and Stop still stops it.

**Independent Test**: In a chat with a folder, allow a command for the project; the next command runs with no
card; in a chat without that folder the card still shows.

**Acceptance Scenarios**:

1. **Given** a chat whose first folder is F, **When** the owner clicks Allow for this project on a command card,
   **Then** it runs, and later commands in any chat with first folder F run without a card.
2. **Given** commands are allowed for F, **When** a download or a web step comes, **Then** its card still shows
   (each kind is allowed on its own card).
3. **Given** the owner removes F's allowance in Access, **Then** cards show again.
4. **Given** a chat without its own folder, **Then** the button is not offered (the work folder is not a project).

### Edge Cases

- Commands that are refused without asking (wiping disks, switching protection off, hidden code, ...) stay refused.
- On the phone: the button is not offered, and nothing runs without a card there.
- The access switches still apply: a switch turned off refuses the step, allowance or not.
- A cloud model never gets the owner's folders, so it never runs without a card.
- Only the server writes an allowance, and only from the owner's answer to a real card; the page can only remove one.

## Requirements *(mandatory)*

- **FR-001**: `settings.json` `project_allow`: `{folder: ["commands" | "downloads" | "web"]}`.
- **FR-002**: Granted only by `answer_command` / `answer_download` / `answer_web` with `project: true`, at the PC,
  when the card was made in a chat with its own folder; the card's folder is the one allowed.
- **FR-003**: When the chat's first folder allows the kind and the step is not from the phone, the tool answers with
  `auto: true`; the page then answers the step itself, without a card, and labels it "Allowed for <folder>".
- **FR-004**: Access lists every allowed folder with its kinds and a "Stop allowing" button (`remove_project_allow`).

## Success Criteria *(mandatory)*

- **SC-001**: In the running app, after one "Allow for this project", a second command in the same project runs
  with zero clicks.
- **SC-002**: Automated tests: no allowance from the phone, none without a chat folder, hard refusals unchanged,
  kinds kept apart, removal works.
