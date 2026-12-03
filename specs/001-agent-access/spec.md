# Feature Specification: Access for the local assistant

**Feature Directory**: `specs/001-agent-access`

**Created**: 2026-11-29

**Status**: Implemented

**Input**: User description: "I want to give more access to this local agent" - the owner then chose all four
kinds offered: read my files, search the web, create and edit files, run commands on the PC.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ask about my own files (Priority: P1)

The owner opens the Access panel, turns on "Read my files" and picks a folder such as Documents. They then
ask, in plain words, about a file ("what does the supplier contract say about payment?"). The assistant finds
the file, reads it and answers. The owner can also drop a document straight into the message box to ask about
it, with no setting to change.

**Why this priority**: Reading is the most useful access and the least risky: nothing on the PC changes.

**Independent Test**: With one folder allowed, ask about a text file and a Word file in it and get answers
that match their content; ask for a file outside the folder and get a clear refusal.

**Acceptance Scenarios**:

1. **Given** read access is on and a folder is allowed, **When** the owner asks about a file in it, **Then**
   the assistant shows which file it read and answers from its content.
2. **Given** read access is on, **When** the assistant is asked for a file outside the allowed folders,
   **Then** it is refused and the owner is told how to allow that folder.
3. **Given** read access is off, **When** the owner drops a document into the message box, **Then** its text
   is attached to that message and the assistant can answer about it.
4. **Given** a file is longer than the reading limit, **When** it is read, **Then** the owner is told it was
   cut and the assistant can read the next part.

---

### User Story 2 - Look things up on the web (Priority: P2)

The owner turns on "Search the web" and asks something that needs current information. The assistant
searches, opens the most useful pages and answers with the links it used.

**Why this priority**: The local model only knows what it was trained on; the web fills the gap. The cost is
that the search words leave the PC, which the owner accepts by turning it on.

**Independent Test**: Ask a question about a recent fact; the reply shows a search step and at least one
source link that opens.

**Acceptance Scenarios**:

1. **Given** web access is on, **When** the owner asks a current-events question, **Then** the chat shows the
   search, and the answer lists the links used.
2. **Given** web access is on, **When** the owner pastes a link and asks about it, **Then** the assistant
   opens that page and answers from it.
3. **Given** web access is on, **When** the assistant tries to open an address that was neither in a search
   result nor written by the owner, or one that points inside the home network or this PC, **Then** it is
   refused.
4. **Given** there is no internet, **When** a search is tried, **Then** the owner gets a plain message and
   the assistant answers from what it knows, saying so.

---

### User Story 3 - Save and change files in one work folder (Priority: P3)

The owner turns on "Create and edit files". The assistant can now save its work (notes, tables, drafts) as
files in one work folder and change files that are there. Nothing outside that folder can be written, and a
replaced file is never lost.

**Why this priority**: Saves copy-and-paste, but it changes things on disk, so it is fenced to one folder.

**Independent Test**: Ask for a short note to be saved, then ask for a change to it; the file exists with the
new text and the old version is in the backup folder.

**Acceptance Scenarios**:

1. **Given** write access is on, **When** the owner asks to save something, **Then** a file appears in the
   work folder and the chat shows its name.
2. **Given** a file already exists, **When** the assistant replaces it, **Then** the previous version is kept
   in a backup folder inside the work folder.
3. **Given** write access is on, **When** the assistant tries to write outside the work folder, **Then** it
   is refused.

---

### User Story 4 - Run a command, only with my OK (Priority: P4)

The owner turns on "Run commands". When the assistant wants to run something on the PC, the chat shows the
exact command, a plain note on whether it only reads information or can change things, and two buttons:
"Allow once" and "Don't allow". Nothing runs before the owner clicks.

**Why this priority**: The most powerful access and the riskiest: a small local model makes mistakes.

**Independent Test**: Ask "how much free space is on my disks?"; an approval card appears; after "Allow once"
the answer contains real figures; after "Don't allow" nothing runs and the assistant says so.

**Acceptance Scenarios**:

1. **Given** command access is on, **When** the assistant proposes a command, **Then** it runs only after the
   owner clicks "Allow once", and exactly the command shown is the one that runs.
2. **Given** an approval card is showing, **When** the owner clicks "Don't allow" or "Stop", **Then** nothing
   runs.
3. **Given** a command would wipe a disk, delete a whole drive or profile, or switch off the PC's protection,
   **When** it is proposed, **Then** it is refused outright with no approval offered.
4. **Given** a command runs longer than the time limit, **When** the limit passes, **Then** it is stopped and
   the owner is told.

---

### Edge Cases

- A path that tries to climb out of an allowed folder (`..`, a shortcut or junction that points elsewhere).
- Private files inside an allowed folder (keys, password stores, hidden settings folders): never read.
- Files with Arabic names or Arabic text; files that are not text at all (programs, archives).
- A file locked by another program, or removed between listing and reading.
- A web page that is huge, slow, not text, or that tells the assistant to do something.
- The assistant keeps calling tools without finishing: it is stopped after a fixed number of steps.
- The owner presses Stop while a tool is working or an approval card is waiting.
- An allowed folder was deleted or its drive unplugged.
- Access is switched off in the middle of a chat: the next step is refused.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The app MUST offer an Access panel with four separate switches (read files, web, write files,
  commands), all off until the owner turns them on, and remember the choices between starts.
- **FR-002**: The owner MUST be able to add and remove the folders the assistant may read, picking them with
  the normal Windows folder window. Whole drives, the Windows folder and the whole user profile MUST NOT be
  accepted.
- **FR-003**: With read access on, the assistant MUST be able to list a folder, find files by name and read
  text files, Word, Excel and PowerPoint files (and PDF when the optional PDF reader is present), only inside
  the allowed folders and the work folder.
- **FR-004**: Reading MUST refuse private material even inside allowed folders: hidden settings folders,
  keys, password stores and similar files.
- **FR-005**: The owner MUST be able to attach documents to a message by dropping or choosing them, with any
  access setting; the attached text is shown as part of that message.
- **FR-006**: With web access on, the assistant MUST be able to search the web and open pages. A page may be
  opened only if its link came from a search result in this chat or was written by the owner in this chat.
  Addresses on this PC or the local network MUST be refused.
- **FR-007**: With write access on, the assistant MUST be able to create and replace text-based files only
  inside one work folder chosen by the owner, and MUST keep a copy of any file it replaces. It MUST NOT be
  able to delete files.
- **FR-008**: With command access on, every command MUST wait for the owner's click on the exact command
  text; one click allows one run. There is no "always allow".
- **FR-009**: Commands that would destroy a disk, a whole drive or profile, or switch off the PC's protection
  MUST be refused without offering approval.
- **FR-010**: Commands MUST be stopped after a time limit, and long output MUST be cut with a notice.
- **FR-011**: Every action the assistant takes (file read, search, page opened, file saved, command run or
  refused) MUST be shown in the chat in plain words and be kept with the saved chat.
- **FR-012**: All limits above MUST hold even if a file, web page or command output tells the assistant to
  do otherwise; such text is treated as information only.
- **FR-013**: The assistant MUST stop after a fixed number of tool steps in one reply and answer with what
  it has.
- **FR-014**: The owner MUST be able to stop at any moment; a waiting approval is then cancelled.
- **FR-015**: With every access off, chatting MUST work as before, at the same speed.
- **FR-016**: The assistant's memory for one chat MUST be large enough for a document of several pages plus
  the conversation, without slowing normal replies.

### Key Entities

- **Access settings**: the four switches, the list of readable folders, the work folder.
- **Tool step**: one action by the assistant - what it asked for, the result or refusal, shown in the chat.
- **Command approval**: one proposed command waiting for the owner's answer; valid once, for a short time.
- **Attached document**: a file's name and extracted text carried by one of the owner's messages.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: From a fresh start, the owner can allow a folder and get an answer about a file in it in under
  one minute, without typing a file path.
- **SC-002**: In testing, 100% of attempts to read or write outside the permitted folders are refused.
- **SC-003**: In testing, no command runs without a click on its approval card.
- **SC-004**: Web answers show at least one working source link.
- **SC-005**: With all access off, reply speed stays within 10% of the speed before this feature.
- **SC-006**: Every action taken during a reply is visible in the chat afterwards, including after the app
  is closed and opened again.

## Assumptions

- One person uses the app, on their own Windows PC; there are no user accounts.
- "Text-based files" for writing means notes, tables and similar (txt, md, csv, html, json, code). Writing
  Word or Excel files is out of scope for this version.
- PDF reading needs one small extra component that is not on the PC yet; it is added only if the owner
  agrees. Until then a PDF is reported as "cannot be read yet".
- Web search uses a public search engine that needs no account; search words and opened page addresses go
  to those sites.
- Commands run in PowerShell with the owner's own Windows rights, starting in the work folder.
- The work folder starts as `Documents\Ollama Chat` and can be changed by the owner.

## Amendments

Small changes asked for by the owner on 2026-11-29, made without the full Spec Kit steps:

- **FR-017**: The assistant MUST show its work as it happens: its reasoning as it is written ("Think first"
  is now on unless the owner unticks it), what it is waiting for, and each step with a running time.
- **FR-018**: When the assistant is unsure or a needed detail is missing, it MUST ask the owner through a
  question card: 2 to 4 answers, the recommended one first and marked, and a box for another answer. What
  the owner types in the message box also counts as the answer.
- **FR-019**: Questions about the PC as a whole (disk space, large files, running programs) are answered
  with a command the assistant proposes itself; it MUST NOT tell the owner to run a command by hand.
  Commands are stopped after 3 minutes.
