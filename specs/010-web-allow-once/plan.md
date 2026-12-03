# Implementation Plan: Allow the web once, in a chat that read my files

**Spec**: `specs/010-web-allow-once/spec.md` | **Created**: 2026-12-02

## Approach

Reuse the command-approval pattern (one stored item per card, one click, 10 minutes):

- `agent_tools.py`
  - `run_tool`: where `privacy_block` returns `"web"`, store `{name, args, messages, created}` under a random
    id in `_web_asks` and return `{"web_ask": id, "kind": "search"|"page", "sends": <exact text>}`. The text
    is normalised the same way the tool will send it (search words: spaces collapsed, 200 characters; page:
    the address as given).
  - `answer_web(id, allow, remote)`: pops the item (once only, 10-minute limit); Don't allow → refusal telling
    the model the owner said no; Allow → re-check the web switch, run the tool with the stored messages
    (so the open_page link rule still applies) and mark the result `allowed: true`.
  - `chat_kind`: a web step with `allowed: true` does not count as web use.
  - `tool_definitions`: web tools are offered in a file chat (only the "files" block hides tools).
  - `system_prompt`: in a file chat with web on, say each web step needs the owner's click and must not carry
    private details.
- `server.py`: `POST /api/web/<id>` → `answer_web`; `clean_chat` keeps `allowed` on tool steps.
- `web/app.js`: `runTool` shows a web card for `res.web_ask` (Allow once / Don't allow, Don't allow focused,
  Stop counts as no), posts the answer, labels the step; the step and the server context carry `allowed`.

## Constitution Check

- I Local and private: nothing leaves the PC in a file chat without a click on the exact text shown. Pass.
- II Owner approves risky steps: one click, one step, server-enforced, switches re-checked. Pass.
- III Friendly: plain card text, the exact words shown. Pass.
- IV Small: standard library and plain JS only. Pass.
- V Verified: unit tests for the policy; checked in the running app with the real model. Pass.
