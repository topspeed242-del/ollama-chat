# 017: Memory bar under the message box

**Asked by the owner, 3 Dec 2026:** "show a filling bar for the context such like the one in claude now".

## What it does

A small bar with a percentage sits next to Send. It shows how full the model's room (context) is for the chat
on screen. Hovering it gives the numbers: tokens used, the room, and what happens at 70%.

- Measured: after each reply the page keeps the number Ollama reports (prompt + reply tokens) in `chat.used`,
  and it is saved with the chat (`clean_chat` keeps a whole number above 0).
- Worked out: a chat with no measured number (older chats, or right after the older part was summarised)
  shows an estimate from the text, and the tooltip says "about".
- The room is the loaded model's real context (`/api/ps`), else the size the app will ask for
  (`ctx` on each model in `/api/status`, from `models.context_for`).
- Amber from 70% (where the app summarises the older part), amber text too from 90%.
- Hidden for an empty chat and for the cloud model (its room is not ours to measure).
- Stays visible on the phone, where the "Shift+Enter" hint is hidden.

## Files

`web/index.html` (`#ctxMeter`), `web/app.js` (`renderMeter`, `roughUse`), `web/app.css` (`.ctx-*`),
`server.py` (`status`, `clean_chat`), `tests/test_models.py`.

## Checked

154 tests pass. In the app: 31% on a long mimo chat (estimate), 13% measured after a live gemma reply;
light and dark colours; phone width 375 with no sideways scroll.
