# Tasks 022: the whole app, redesigned

- [x] T001 index.html: side head, side foot, top bar buttons, `#chatPanel`, `#settingsDialog`, `#cmdDialog`
- [x] T002 theme.js: saved theme, text size and accent on `<html>` before the first paint
- [x] T003 app.css: theme tokens, text sizes, accents, three columns, panel, list rows, answer tools, Settings,
      command box, start screen, phone and reduced motion
- [x] T004 server.py + tests: `pinned`, `speed`, `/theme.js` (after telling the spec 021 session)
- [x] T005 app.js: chat list with search, groups (Pinned first), pin, rename, delete
- [x] T006 app.js: top bar (rename in place, pin, save as a file, panel button, All actions)
- [x] T007 app.js: answer tools (Copy, Read aloud, New answer, model and speed) and Edit on sent messages
- [x] T008 app.js: This chat panel (Working now, Folders, Used so far, Memory, actions)
- [x] T009 app.js: Settings window and the keyboard shortcuts
- [x] T010 app.js: command box (Ctrl+K) and hiding the chat list (Ctrl+Shift+S)
- [x] T011 app.js: start screen with recent chats and recent folders
- [x] T012 Check: tests, `node --check`, captures at 1440, 1024 and 390 wide, light and dark, Arabic, keyboard
- [x] T013 Finish review (Impeccable), fixes, DESIGN.md, converge
- [x] T014 App icon (owner's request, 11 Dec 2026; option B picked from three): flat teal square, white speech
      bubble, three dots, on a 4-unit grid; icon.svg, icon-192/512.png, apple-touch-icon.png and ollama-chat.ico
      (16 to 256 px, each size drawn on its own), cache key `?v=3`
- [x] T015 Status in Auto (owner's request, 11 Dec 2026): when the Everyday model is not loaded but another of
      the app's models is, the status speaks about that one ("Ready", tip "Auto: the Coder model is loaded")
