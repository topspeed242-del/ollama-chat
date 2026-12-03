# Feature Specification: A folder for each chat

**Feature Directory**: `specs/007-chat-folders`

**Created**: 2026-11-29

**Status**: Implemented 2026-11-29 (114 tests pass; live check with two chats on a test copy). The folder window itself was not clicked in the test: only a person can answer it

**Input**: The owner's words: "i want to be able to share folders with it", then "it is there but i want it like
claude to use different folders for different sessions".

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Give a chat its own folder (Priority: P1)

In a chat, the owner clicks a folder button next to the message box and picks a folder. That chat can now
read the files in it, save text files in it, and its commands start in it. Another chat has another
folder, or none. The folder shows as a small label above the message box.

**Why this priority**: Like Claude Code: each piece of work has its own folder, and the assistant does not
see unrelated files.

**Independent Test**: Chat A gets folder X, chat B gets folder Y. Chat A can read and save in X and is
refused in Y; chat B the reverse.

**Acceptance Scenarios**:

1. **Given** a chat with folder X, **When** the assistant reads or lists files in X, **Then** it works.
2. **Given** the same chat, **When** it asks for a file in another chat's folder, **Then** it is refused.
3. **Given** a chat with a folder and "Create and edit files" on, **When** it saves a text file, **Then** the
   file goes into that folder, and a replaced file's old version is kept in the app's own data folder.
4. **Given** a chat with a folder, **When** the owner allows a command, **Then** it starts in that folder.
5. **Given** a new chat with no messages yet, **When** a folder is picked, **Then** it belongs to that chat
   once the first message is sent.
6. **Given** a chat with folders, **When** it is reopened later, **Then** its folders are still there.

---

### User Story 2 - Folders for every chat stay as they are (Priority: P2)

The folders already listed in Access under "Read my files" keep working in every chat, and the work
folder stays where chats without a folder save.

### Edge Cases

- A chat folder is removed from the disk or renamed: the chat says it cannot be found; nothing else breaks.
- The same folder in several chats: allowed.
- From the phone: folders can be seen but not added (only a person at the PC can pick a folder).
- The page cannot add a folder by sending a path: only the folder window, answered by a person, adds one.
- A chat folder is private material: it counts as files for "keep my files away from the web" and Cloud.
- "Read my files" switched off: chat folders are not used, and the button says so.
- Saving into a chat folder: only text file types, as now; never Office files, programs or scripts that run.

## Requirements *(mandatory)*

- **FR-001**: Each chat MUST be able to have up to 20 folders of its own, added only with the folder window.
- **FR-002**: The file tools MUST allow, in a chat, the folders for every chat, the work folder, and that
  chat's own folders; never another chat's folders.
- **FR-003**: In a chat with folders, saving MUST go to its first folder, and commands MUST start there.
- **FR-004**: Old versions of replaced files MUST be kept in the app's data folder, not in the owner's folder.
- **FR-005**: The model MUST be told which folders the chat has.
- **FR-006**: The folders MUST show above the message box, each with a way to take it off the chat.
- **FR-007**: The same folder limits as Access apply (no whole drive, user folder, Windows or private folders).

## Success Criteria *(mandatory)*

- **SC-001**: In tests, every file tool refuses another chat's folder.
- **SC-002**: Adding a folder to a chat takes two clicks and the folder window.

## Assumptions

- "Like Claude" means the folder belongs to the conversation, as a project folder belongs to a Claude Code
  session: read, save and run commands there.
- Saving into the owner's folders is accepted because the owner picks each folder for a chat and turned on
  "Create and edit files"; only text files can be written and nothing can be deleted.
