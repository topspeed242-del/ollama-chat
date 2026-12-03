# Feature Specification: A calmer, more current look

**Feature Directory**: `specs/014-fresh-look`

**Created**: 2026-12-03

**Status**: Implemented

**Input**: Owner: "can you review the UI i feel it is kinda old". Review (`.impeccable/critique/2026-12-03T02-33-12Z__web-index-html.md`)
scored 25/40. Owner's answers: start with controls and borders; feel "calm and modern"; all priority issues;
keep the colours, the Access window and the phone layout as they are. Then "yes run all at once".

## Scope

1. **Controls and borders**: a custom model menu instead of the browser drop-down (short name on the button;
   each model with its one-line description; models without a role under "Other models"); "Think first" as a
   switch; no default black triangles on fold-outs; borders replaced by tone on the top bar, starter cards,
   steps, code blocks and chips; three corner sizes (8 controls, 14 cards, 22 message box and bubbles); a calmer
   "New chat" button; a disabled Send that does not look broken; themed selection, caret and scroll bar.
2. **Type**: five sizes (12 / 14 / 16 / 20 / 28); reading text 16px with line-height 1.6 and at most 70
   characters wide; Arabic drawn about 12% larger with line-height 1.8, using the PC's or iPhone's own Arabic
   font (no download).
3. **Steps**: three or more finished steps in a row fold into one line ("Read 6 files, looked in 3 folders · 1
   didn't work") that opens to the list; steps are a compact borderless list; a failed step says "Didn't work"
   in words; the assistant's in-between remarks are quieter than its answer.
4. **Message box on a PC**: folder, read-aloud, Think first and the access line move into the Options menu that
   the phone already uses; Send is a round arrow button (Stop shows a square).

## Kept as they are

- The colours (beige and teal, light and dark).
- The Access window: its layout and wording (shared button and switch styles may change slightly).
- The phone layout: same arrangement; shared sizes, corners and fonts apply.

## Requirements

- **FR-001**: Choosing a model in the new menu does exactly what the old drop-down did (it still drives the same
  hidden `<select>`); keyboard: Enter/Space opens, arrows move, Escape closes.
- **FR-002**: Folded steps open with one click and show every step as before; a step still running or waiting
  for the owner is never folded.
- **FR-003**: No change to what is sent to the model, saved in chats, or allowed by Access.

## Success Criteria

- **SC-001**: A second review scores higher than 25/40.
- **SC-002**: Desktop and phone, light and dark, English and Arabic chats checked in the browser.
