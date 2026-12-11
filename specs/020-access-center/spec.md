# Feature Specification: Access center

**Feature Directory**: `specs/020-access-center`

**Created**: 2026-12-10

**Status**: Converged (11 Dec 2026)

**Input**: Owner, 3 Dec 2026: "the access page looks bad and not organized" (answered with a section list and
one panel). Owner, 10 Dec 2026: "redo the design make it more modern with useful buttons and features".

## What changes

The Access window becomes a place where the owner sees the real state of every kind of access at a glance and
can act from it: open a folder, try a search, see what the assistant did, set several switches at once.
It keeps the app's own look (colours, type sizes, corners from spec 014), light and dark.

## User Scenarios

### 1. See everything at a glance (P1)

The window opens on **Overview**: one tile for each kind of access with its switch and a live fact ("3
folders", "2,781 passages from 42 documents", "22 of 26 skills on", the Gmail account, the phone address).
A click on a tile opens its section. Three lines under them show the protection, the phone and the cloud
model, each with its state; a click opens the section. Under them are the newest steps the assistant took.

**Independent test**: open Access; every tile's fact matches its section; a tile's switch changes the same
setting as the switch in the section.

### 2. Set several switches at once, and take it back (P1)

**Quick set** on Overview: *Chat only* (all seven kinds off), *Read only* (files, documents, web, Gmail and
skills on; saving and commands off), *Everything* (all on). The set that matches the switches is marked. After
a click a bar in the window says what was set and offers **Undo** for a few seconds.

**Independent test**: Read only, then Undo: the switches are as before. "Keep my files away from the web and
the cloud", the phone and the cloud model never change.

### 3. Act from a section (P2)

- **Open** next to every folder shows that folder in Windows Explorer.
- **Try it** in Documents (type words, see the passages the assistant would get), Web (type words; they go to
  the search service only on the click) and Commands ("Show this PC's details").
- **Skills**: a filter box, *All on* and *All off* (with Undo); notes skills are marked "Your notes".
- **Phone**: the address with *Copy* and *Show QR code* for the iPhone camera.
- **Files** also lists the folders given to single chats, and **Commands** the chats that run without asking,
  each with the way to take it back that the chat itself has (Remove, Ask first again). A folder given to one
  chat names that chat; a click on the name opens the chat.
- **Remove** (a folder) and **Stop allowing** (a project) ask once more on the button itself ("Remove?"),
  because the page cannot put a folder or a project back.

### 4. See what the assistant did (P2)

**Activity** lists the steps the assistant took with its access, newest chat first, with the chat's title and
date, a mark on steps that were refused or did not work, filters by section, and a button that opens the
chat. Each section says how many such steps there were and links to them.

### 5. Find a setting (P3)

A box at the top of the section list finds a setting by its name or a related word ("folder", "qr", "pdf").
Enter opens the first match and marks it for a moment.

### 6. Know what leaves the PC (P3)

**Privacy** says which side the open chat is on, and lists what goes out and where (search words, pages, a
chat given to Cloud, Gmail, the phone), each with whether it is on.

## Requirements

- **FR-001**: Every limit stays on the server. The page only shows and asks; no switch, folder or skill can be
  set in a way `PUT /api/settings` did not already allow.
- **FR-002**: On the phone the window is view-only: where the PC has a switch the phone shows the word On or
  Off, the skill ticks are disabled, and there is no Quick set, no Undo, no Open, no Remove, no Try it, no
  All on / All off, no QR code. Activity can be read and a chat can be opened from it.
- **FR-003**: `POST /api/access/open-folder` works at the PC only and only for a folder that is in settings
  right now: folders it may read, the work folder, library folders, a chat's own folders, project folders that
  run without asking, and the `Downloads` folder inside the work folder or inside a chat's first folder. The
  folder that is opened is the one written in settings, not the text the page sent. A path that is not a folder
  is never opened.
- **FR-004**: `GET /api/access/activity` only reads. It returns steps from the newest 40 chats: at most 80
  steps, each with tool name, the label the chat shows, whether it worked, and its section; the content of a
  step is never returned. It also returns how many steps each section has in those chats.
- **FR-005**: `GET /api/access/phone-code` returns the QR code of `https://<this PC's Tailscale name>` only at
  the PC and only while phone access is on and set up. The page cannot ask for a code of other text.
- **FR-006**: Folders are still added only with the Windows folder window. `extra_skills` is not touched.
- **FR-007**: Quick set never changes `keep_private`, the phone switches or the cloud switch. Turning
  `keep_private` off still asks "Turn it off?" first.
- **FR-008**: Unchanged behaviour: Gmail connect (the tab opens inside the click), Gmail disconnect, the cloud
  sign-in check, the library status and "Update now", saving the skill ticks, the work folder change, what
  "Remove" and "Stop allowing" send (now after the second click, FR-013), the note shown on the phone.
- **FR-009**: Texts about what a kind of access does and what leaves the PC use only facts the window already
  stated. Nothing is claimed about voice.
- **FR-010**: Keyboard: arrow keys move in the section list, Tab reaches every control, Escape closes the
  window (in the find box it first clears the text). Works at phone width, in light and dark, and with
  reduced motion (no movement).
- **FR-011**: The window keeps its place: a change of a switch does not scroll the section back to the top
  or drop a Try it result or a filter text.
- **FR-012**: *Copy* in this window puts the text on the clipboard also when the browser refuses the
  clipboard call (the fallback text box is inside the window, where a modal window lets it be selected), and
  the button says "Could not copy" when nothing was copied.
- **FR-013**: *Remove* (a folder it may read, a library folder, a chat's folder) and *Stop allowing* need a
  second click on the same button, which reads "Remove?" / "Stop allowing?" meanwhile. Moving to another
  control, Escape (the window stays open) or six seconds leave it undone.
- **FR-014**: A section that has one switch (Documents, Web, Commands, Gmail, Skills, Privacy) shows that
  part's name, its state and its switch once, at the top of the window. Files and Phone and cloud have two
  parts and keep a head for each.
- **FR-015**: The section list never says "On" for a section of which only a part is on: Files says "1 of 2",
  Phone and cloud says "Phone" or "Cloud".
- **FR-016**: At phone width every control is at least 40px high, and the kinds of access on Overview are one
  list, not a column of boxes.

## Success Criteria

- **SC-001**: All earlier tests pass; new tests cover the three routes, the phone refusals and the QR code.
- **SC-002**: A QR code made by the app is read back by a QR reader on this PC (ffmpeg's `quirc`) as exactly
  the address, for every size the app can make.
- **SC-003**: Checked in the running app: wide and phone width, light and dark, keyboard; every new button
  clicked; real settings left as they were.
- **SC-004**: Text in the window has a contrast of 4.5:1 or more in both themes, measured in the running app.

## Not in this feature

- Removing a folder, disconnecting Gmail or changing the cloud switch during the check (the owner's settings).
- A time for each step in Activity: chats keep only when they were last changed.
- PDF reading (still needs the owner's yes to install the reader).
