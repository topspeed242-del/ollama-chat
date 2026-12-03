# Feature Specification: Search my documents

**Feature Directory**: `specs/002-document-search`

**Created**: 2026-11-29

**Status**: Implemented

**Input**: User description (relayed by the owner's side session, their words: "In Ollama Chat"): put
knowledge-base search over the work folders `Analysis\Framework`, `Analysis\Audit` and `Analysis\Agents Review`
into Ollama Chat as a "search my documents" tool; Gemma stays fast; answers name the files; the index is
stored on the PC; the staff reviews must stay local.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ask a question, get an answer from my own documents (Priority: P1)

The owner asks in plain words ("what do we do when a shop reports a missing order?"). The assistant searches
the owner's document library, answers from the passages it found and names the files.

**Why this priority**: It is the whole point: the model knows nothing about the owner's work until it can
look it up.

**Independent Test**: With the library built, ask about something that is written in one known file; the
answer matches that file and names it. Ask about something that is in no file; the assistant says it did
not find it.

**Acceptance Scenarios**:

1. **Given** the library is built, **When** the owner asks a work question, **Then** the chat shows a
   "Searched your documents" step and the answer names the file or files used.
2. **Given** the library is built, **When** the owner asks in Arabic about a document written in English
   (or the other way round), **Then** relevant passages are still found.
3. **Given** the owner asks for an exact code or name (a scenario number, a person), **When** the search
   runs, **Then** passages containing that exact word rank first.
4. **Given** nothing relevant exists, **When** the search runs, **Then** the assistant says the documents
   do not answer it and does not invent an answer.

---

### User Story 2 - Choose what is in the library and keep it current (Priority: P2)

In Access the owner sees "Search my documents": the folders in the library, how many files and passages it
holds, when it was last updated, and what was skipped and why. They can add or remove a folder and update
the library; progress is visible.

**Why this priority**: The owner must control and understand what the assistant can look up.

**Independent Test**: Add a folder: the library builds and the counts appear. Change a file and update: only
that file is read again. Remove the folder: its passages are gone.

**Acceptance Scenarios**:

1. **Given** a folder is added, **When** building finishes, **Then** the panel shows files, passages and
   the time, and lists skipped files with a reason.
2. **Given** a document changed, **When** the owner updates the library, **Then** only changed, new and
   removed files are processed.
3. **Given** the library is being built, **When** the owner chats, **Then** chatting still works.

---

### User Story 3 - My documents stay on this PC (Priority: P1)

Nothing from the library is sent anywhere to build or search it. And a chat that has read the owner's files
or documents cannot use the web, so text on a web page cannot talk the assistant into sending documents out.

**Why this priority**: The library holds named staff reviews.

**Independent Test**: Build and search with the internet unplugged: it works. In a chat that searched the
documents, ask for a web search: refused with a plain explanation. In a chat that used the web, ask for a
document search: refused the same way.

**Acceptance Scenarios**:

1. **Given** a chat has read files, attachments or library passages, **When** the assistant tries to use the
   web, **Then** it is refused and the owner is told to start a new chat for the web.
2. **Given** a chat has used the web, **When** the assistant tries to read files or search the library,
   **Then** it is refused in the same way.
3. **Given** the owner switches this protection off in Access, **When** both are used in one chat, **Then**
   both work.

### Edge Cases

- Old versions and archives inside a chosen folder (folders named "Archive..." or "superseded"): skipped.
- Program folders, hidden folders, lock files of open Office documents, private files: skipped.
- A huge data export (millions of characters): skipped and reported, not read for hours.
- PDF files while the PDF reader is not installed: skipped and counted.
- A damaged or password-protected document: skipped with the reason; the rest is still built.
- The search model is missing from Ollama, or Ollama is not running: a plain message, no crash.
- A search while the library is empty or still being built.
- Two updates started at once: the second one waits out or is ignored.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Access MUST have a "Search my documents" switch, with the list of library folders, added only
  through the Windows folder window and removable, under the same folder rules as file reading.
- **FR-002**: The library MUST be built from Word, Excel, PowerPoint, text, Markdown, CSV and web-page
  files (and PDF when the reader is present) in those folders and their sub-folders.
- **FR-003**: Building MUST skip archives and superseded versions, program and hidden folders, Office lock
  files, private files and oversized data exports, and MUST report what was skipped and why.
- **FR-004**: The panel MUST show progress while building, then files, passages, and the last update time.
- **FR-005**: An update MUST process only new, changed and removed files.
- **FR-006**: With the switch on, the assistant MUST be able to search the library and get the best
  passages with their file name and place in the file (sheet, slide, page or part).
- **FR-007**: Search MUST find passages by meaning across Arabic and English, and MUST rank exact word
  matches (codes, names) higher.
- **FR-008**: Building and searching MUST run entirely on this PC.
- **FR-009**: Search MUST NOT slow the chat model: replies keep their usual speed and the chat model is not
  unloaded to make room.
- **FR-010**: By default a chat that has read files, attachments or library passages MUST NOT be able to use
  the web, and a chat that has used the web MUST NOT be able to read them; the owner can switch this off.
- **FR-011**: Search steps MUST appear in the chat like other steps, and answers MUST name the files used.
- **FR-012**: The app MUST keep using the fast chat model by default when other, larger models are
  installed in Ollama.

### Key Entities

- **Library folder**: a folder the owner chose for searching.
- **Passage**: a piece of one document (about a paragraph or a few table rows) with its file and place.
- **Library status**: building or ready, counts, last update, skipped files with reasons.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For 8 of 10 test questions whose answer is in one known document, the right file is among the
  passages returned.
- **SC-002**: A search adds less than 2 seconds to a reply.
- **SC-003**: Reply speed of the chat model stays within 10% of the speed before this feature.
- **SC-004**: The three chosen folders are built in under 15 minutes, with chatting still possible.
- **SC-005**: In testing, 100% of web attempts in a chat that has read private material are refused.

## Assumptions

- The owner chose the three folders in their side session; they are added for them and can be removed in
  Access. "Archive - moved or left" stays out unless the owner adds it on purpose.
- The search model `bge-m3` is already installed in Ollama (the side session pulled it).
- Pictures and scanned pages are not read. PDFs wait for the PDF reader.
- The library is updated when the owner asks, when a folder is added or removed, and when the app starts.
