# Implementation Plan: Access center

**Feature Directory**: `specs/020-access-center` | **Date**: 2026-12-10 | **Spec**: [spec.md](spec.md)

## Summary

The Access window is redrawn as a settings window with a section list on the left (find box, Overview,
the kinds of access, Privacy, Phone and cloud, Activity) and one section on the right. A new small module,
`access_center.py`, gives the window three things the settings did not have: opening one of the owner's own
folders in Explorer, the list of steps from the saved chats, and the phone address as a QR code.

## Design

- **Look**: the app's own colours, sizes and corners (spec 014). No boxes inside boxes: a section is a head
  (icon, title, one line, switch), a short list of what it does and where its limits are, then groups of rows
  divided by hairlines on a toned ground. Overview uses tiles on the same toned ground for the seven kinds
  (a tile has a switch) and lines for the protection, the phone and the cloud model (a line opens a section).
  The accent colour is kept for what is selected and for the switches; an icon is quiet, amber when its tile
  needs the owner's eye. The window is 980 wide and up to 800 high.
- **A head said once** (`view.top`, class `solo`): a section with one switch gives that part's name, state and
  switch to the top of the window (`#accessWhere` and what follows it in `.access-top`), and `block()` then
  starts with the one line. `renderAccess` clears and fills the top on every draw, before the focus goes back.
- **Asking first** (`sureBtn`): for what the page cannot take back. The first click turns the button into
  its own question; the second click does it. Blur, Escape or six seconds leave it undone. Escape is stopped
  at the button, so the window stays open.
- **On the phone** (`stateWord`): a switch that cannot be pressed is not drawn; the word On or Off stands in
  its place. At 640px and less the Overview tiles are one list with hairlines.
- **A folder with its chat** (`chatLink`, class `ac-linked`): a grid. Wide: one line, the path first, then
  the buttons; the chat's name takes what is left and is cut short before the path is. Narrow: the folder on
  the first line; the chat and the buttons on the second.
- **Class names**: `web/access.css` is loaded on the same page as `web/app.css`, where `.top` is the page's
  header. New classes here start with `ac-` or `access-`, or were looked up in `web/app.css` first.
- **Page** (`web/app.js`, Access region only): `ACCESS` keeps the seven kinds and gains `facts` (the old long
  text as short lines). `ACCESS_TABS` gains Overview and Activity. `renderAccess` draws the section list into
  `#accessNav` and the open section into `#accessList`; it keeps the scroll place, the focus, filter texts and
  Try it results across a redraw. The status parts (`refreshLibrary`, `refreshCloud`, `refreshGmail`) keep
  their element ids and their code.
- **Undo**: a bar inside the window (`#accessSnack`), because the page's toast is drawn under a modal window.
- **Copy** (`copyHere`): the page's own `copyText` falls back to a text box on the page, which a modal window
  keeps out of reach; this one puts the text box inside the window and says when nothing was copied.
- **Names**: the Access region shares one scope with the rest of `web/app.js`. Its helpers have their own
  names (`didRow`, not the chat's `stepRow`): of two functions with one name the later one wins.
- **Try it** uses the existing `POST /api/tool` with no chat messages, so every switch and limit is checked
  by `run_tool` exactly as in a chat. Shown at the PC only.
- **Server** (`access_center.py`, standard library only):
  - `open_folder(path)`: looks the text up among the folders in settings (plain text comparison, the page's
    text is never resolved on disk), checks that the stored folder exists, opens it with the Windows shell.
  - `activity(store)`: reads the newest 40 chat files, keeps `tool` messages (not `ask_user`), maps each tool
    to its section, returns at most 80 steps grouped by chat, newest first, and the count per section.
  - `phone_code(remote)`: `qr_rows("https://" + host)`; the QR code is made here (byte mode, error level M,
    versions 1 to 6, best of the eight masks) and returned as rows of 0 and 1 for the page to draw as SVG.
- **Routes** (`server.py`, two small blocks): `GET /api/access/activity`, `GET /api/access/phone-code`,
  `POST /api/access/open-folder` (refused on the phone by `pc_only`).

## Constitution Check

| Principle | How this plan meets it |
|---|---|
| I. Local and private | Nothing new leaves the PC; Privacy lists what does. The QR code is made on this PC |
| II. Owner approves | No new ability for the model. Open works only for folders the owner already picked |
| III. Friendly | Live facts, plain words, Undo, the limits stated in each section |
| IV. Small | One module, standard library; plain JS and CSS; no download |
| V. Verified | `tests/test_access_center.py`; the QR read back by ffmpeg; checked in the running app |

## Source Code

```text
access_center.py               new
server.py                      import + two route blocks
web/app.js                     Access region
web/access.css                 Access window rules
web/index.html                 inside #accessDialog
tests/test_access_center.py    new
```

## Risks

- Three sessions edit this folder. This feature touches only the files above, with exact-match edits.
- `os.startfile` on a folder: guarded by `os.path.isdir` on the stored path; tests replace the opener.
