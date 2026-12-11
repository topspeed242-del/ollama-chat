# 018: Permission mode for each chat, next to the message box

**Asked by the owner, 3 Dec 2026:** the allowance was "hidden inside settings"; they want it visible for
each chat, like the Mode menu in Claude.

## What it does

A button with a shield sits in the row under the message box. It names the chat's mode and opens a menu:

- **Ask first** (default): each command, download and web step shows its card and waits for Allow.
- **Allow in this chat**: those steps run without a card, in this chat only. The button turns amber.

Rules that do not change:

- Dangerous commands are still refused without asking (`hard_refusal`).
- The Access switches still decide what exists at all; the button is hidden when neither commands nor web is on.
- The phone always asks, and the button is not shown there. The mode can only be set at the PC
  (`PUT /api/settings` is PC-only).
- "Allow for this project" (spec 016) keeps working beside it.

A step that ran this way is labelled "Allowed in this chat: ..." in the history.

## How

`settings.json` `chat_allow`: list of chat ids (at most 200, oldest drop off). `project_allows` returns true
for a chat in the list. The page sends `{"chat_allow": {"chat": id, "on": bool}}`. A brand-new chat gets its
id when its mode is picked.

## Files

`agent_tools.py` (`load_settings`, `project_allows`, `update_settings`), `web/index.html` (`#modeWrap`),
`web/app.js` (`renderMode`, `chooseMode`), `web/app.css` (`.mode-*`), `tests/test_agent_tools.py`.

## Checked

155 tests pass. In the app: picked "Allow in this chat" on a new chat, "Get-Date" ran with no card and was
labelled "Allowed in this chat"; another chat still asked (test).
