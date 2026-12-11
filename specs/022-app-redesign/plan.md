# Plan 022: the whole app, redesigned

## Files

- `web/index.html`: new side head (brand row, hide button, search field), side foot (Settings, Access),
  top bar buttons (rename, pin, save, This chat, All actions), the This chat panel (`#chatPanel`), the
  Settings window (`#settingsDialog`) and the command box (`#cmdDialog`).
- `web/theme.js` (new, loaded before the style sheets are used, not deferred): puts the saved theme, text
  size and accent on `<html>` before the first paint, so a chosen light or dark does not flash.
- `web/app.css`: theme tokens move under `:root[data-theme]` (System keeps following Windows); text sizes
  and accents as token sets; the three-column layout; the panel; side list rows with pins and actions;
  answer tools; Settings and command box; start screen.
- `web/app.js`: chat list (search, groups, pin, rename), top bar actions, export, answer tools (read aloud,
  edit and send again, model and speed), the panel, Settings, the command box, shortcuts, start screen.
- `server.py`: `clean_chat` keeps `pinned` (chat) and `speed` (assistant message); `Store._meta` adds
  `pinned`; `/theme.js` in `STATIC`. `tests/test_server.py`: both fields survive a save, junk is dropped.

## How

- Theme: `data-theme="light|dark|system"` on `<html>`; dark tokens apply for `dark`, and for `system` inside
  the `prefers-color-scheme: dark` query. The `color-scheme` meta follows.
- Speed: Ollama's last stream line carries `eval_count` and `eval_duration` (nanoseconds); the page keeps
  `speed = round(eval_count / eval_duration * 1e9)` on the message. Shown with the model under the answer.
- Read aloud for one answer: the existing `speaker` reads a given text (`begin`, `feed(text, true)`).
- Edit and send again: the edited text replaces that user message, everything after it is dropped (as Try
  again does), and `startReply` runs. Not while a reply is being written.
- Export: Markdown built from `state.chat.messages`, saved through a `blob:` link with `download`.
- The panel reads only `state.chat` and `state.settings`; it is redrawn with the thread, on each step and on
  phase changes.
- Command box: a `<dialog>`; items are rebuilt on each keystroke; the list is a `listbox` with
  `aria-activedescendant`.

## Coordination

Another session (spec 021) edits `web/app.js` and `server.py` today: this work touches `web/app.js` only
after its "done" line, and `server.py` only after telling it. No commit without the owner's word.
