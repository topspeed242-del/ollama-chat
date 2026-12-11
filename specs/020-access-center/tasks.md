# Tasks: Access center

**Input**: `specs/020-access-center/spec.md`, `plan.md`

## Phase 1: Server (tests first)

- [x] T001 `tests/test_access_center.py`: open-folder (known folders only, stored spelling, not a folder,
  phone refused), activity (sections, counts, limits, no content, damaged chat skipped), QR (known
  Reed-Solomon answer, sizes, read back by ffmpeg `quirc`), phone-code (PC only, phone access on)
- [x] T002 `access_center.py`: `known_folders`, `open_folder`, `activity`, `qr_rows`, `phone_code`, `answer_get`
- [x] T003 `server.py`: import, `GET /api/access/*`, `POST /api/access/open-folder`

## Phase 2: The window

- [x] T004 `web/index.html`: `#accessDialog` as rail + main, with `#accessNav` and `#accessSnack`
- [x] T005 `web/app.js`: sections, find box, Overview tiles, Quick set with Undo
- [x] T006 `web/app.js`: section heads with facts, grouped rows, Open, Try it, skills filter and All on / off
- [x] T007 `web/app.js`: Activity, Privacy ("this chat", what goes out), Phone (Copy, QR code) and cloud
- [x] T008 `web/access.css`: the new window, phone width, dark and light, reduced motion

## Phase 3: Check

- [x] T009 `node --check web/app.js`; all tests
- [x] T010 Running app: wide, phone width, dark, light, keyboard; every new button; settings left as they were
- [x] T011 Design review of the result (Impeccable finish reviewer, 10 Dec 2026): "ship after fixes". Fixed:
  - a section's name was printed twice: the head of a one-switch section is now at the top of the window
  - Remove and Stop allowing acted at once: they ask first on the button
  - a folder's chat was a cut-off label: it is a link that opens the chat
  - Privacy, Phone and Cloud model looked like switches: they are lines that open a section
  - the section list said "On" for Phone and cloud while the cloud model was off: it says "Phone" or "Cloud"
  - the accent colour was on every icon: icons are quiet, amber when a tile needs the owner's eye
  - "Everything is off until you turn it on" under "7 of 7 kinds on": shown only while everything is off
  - on the phone seven faded switches in a column of boxes: one list with the words On / Off
  - the count on a filter chip was too faint; controls under 40px high at phone width
  - the latest steps were under the fold: lower tiles, a window up to 800 high
- [x] T012 Every requirement checked against the code (list below)
- [x] T013 Running app after the review fixes: 1024, 1280 by 900 and 375 wide, dark and light, the phone's
  view (settings answered as on the phone), keyboard; settings left as they were

## Converged

11 Dec 2026. `python -m unittest discover -s tests`: 219 tests OK. `node --check web/app.js`: OK.
`node tests/budget_test.js`: 11 passed. `server.log`: no error since the app was started with the new routes.

| Requirement | Checked how |
|---|---|
| FR-001 | The Access code calls only `/api/settings` (GET, PUT), `/api/pick-folder`, `/api/tool`, `/api/access/*`, `/api/documents/*`, `/api/gmail/*`, `/api/cloud/check`; it sends only keys `update_settings` already took |
| FR-002 | Settings answered as on the phone: no switch, the words On / Off, skill ticks disabled, no Quick set, Open, Remove, Try it, All on / off, QR code; no write was sent. The server refuses too (tests) |
| FR-003, FR-004, FR-005 | `tests/test_access_center.py` (14 tests); Open, Activity and the QR code used in the running app |
| FR-006 | Folders are added only by `pickFolder` (`/api/pick-folder`); `extra_skills` is read to mark "Your notes", never sent |
| FR-007 | `quickSet` sends `access` only, and only the switches that change; "Turn it off?" shown, Keep it on kept it on |
| FR-008 | The kept functions are as they were (the Gmail tab still opens inside the click, the 2 s poll); "Update now", a skill tick and the note on the phone used in the running app |
| FR-009 | No word about voice in the Access code; the new lines on Overview repeat lines the sections already had |
| FR-010 | Arrow keys, Home, End, Tab, Escape (find box, "Remove?", window) with real key presses; 375 wide; dark and light; reduced motion by reading the CSS |
| FR-011 | A switch in Files kept the scroll place; the skills filter and a Try it result were still there after other sections |
| FR-012 | Copy put the address on the Windows clipboard (read back with `Get-Clipboard`) |
| FR-013 | One click: "Remove?", nothing sent. Tab, Escape and six seconds: back to "Remove". The second click sent `remove_folder` (held back in the test, so no folder was removed) |
| FR-014, FR-015 | Each section opened: one name, one switch; the list said "Phone" with the cloud model off |
| FR-016 | Every control measured at 375 wide: none under 40px high; no sideways scrolling |
| SC-001, SC-002 | The test run above; the QR test reads every size back with ffmpeg `quirc` |
| SC-003 | T010 and T013 |
| SC-004 | Measured from the computed colours of about 40 kinds of text, both themes: the lowest is 4.86:1 (light), 5.47:1 (dark) |

Not checked, because they are the owner's settings or need a person: the main "Use from my phone" switch,
the cloud switch, a real Remove or Stop allowing, Ask first again, Change work folder and Add folder (the
Windows folder window), Gmail connect and disconnect, a real iPhone, reduced motion in a real browser setting.
