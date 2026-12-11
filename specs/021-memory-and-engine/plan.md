# Implementation Plan: Chat memory, summaries and the engine

**Feature Directory**: `specs/021-memory-and-engine` | **Date**: 2026-12-10 | **Spec**: [spec.md](spec.md)

## Summary

Three things that had drifted since Ollama changed its engine: the engine could come up without the graphics
card, the app made the engine read whole chats again for no reason, and nothing kept a request inside the
model's room. The fix is mostly counting and ordering; no new dependency, no new setting.

## Design

- **Who counts.** The engine's count (`prompt_eval_count + eval_count`) is the only exact number, and it
  arrives after each reply. The page keeps it (`chat.used`) together with how many messages it covers
  (`chat.counted`); anything added later is worked out from the text and added. All of that is in
  `web/budget.js`: no page, no network, tested by node.
- **Who decides.** The page decides what leaves the model's memory, because it holds the chat. The server
  only obeys a mark (`trimmed`) by sending the model the first 300 characters of that result and a note.
  The saved chat and the request keep the whole result, so `allowed_links`, `chat_kind` and `cloud_block`
  read exactly what they read before.
- **Order of what leaves**: results of earlier steps (cheap, and the model can take a step again), then a
  summary of the older part (one or more requests to a model), then the last round. Results go oldest first;
  the newest two stay, because the model is working with them.
- **Two lines**: 85% before a request (the rest is for the reply), 70% after a reply (so the next message
  fits without a wait). Taking results out goes down to 50%, so it does not happen at every message: each
  time it changes the middle of the chat, and the engine reads again from there.
- **The engine's refusal** is the safety net under the estimate. It only exists when the request says
  `"truncate": false` (`server.WHOLE`, sent to models on this PC by `chat_payload` and `compact`): without it
  Ollama drops the oldest messages and answers. `server.too_long()` reads both refusal texts and the two
  numbers in one of them; `/api/chat` answers 413 with `code: "too_long"`, `tokens`, `room` and `fixed`.
  `Budget.refused()` makes that count the chat's fill; the page then makes room and asks again, at most
  twice. A room the engine reports smaller than the app's is kept per model until the page is loaded again
  (`realRoom`).
- **A reply cut by the end of the room** before any answer (still thinking) is not asked again as it is: the
  engine's count says the room is full, so `makeRoom` runs first, and the model is asked once more.
- **Counting new text** (`Budget.textTokens`): a weight per kind of character, fitted to what the three
  models counted for 15 kinds of text. One pass over the text, no table of words.
- **The count after a reply** (`Budget.kept`): the engine's count of request and reply, less the reply's
  thinking as worked out from its text, never more than the reply itself. `streamReply` passes the reply's
  own count (`eval_count`) for that. A reply that was cut by the end of the room keeps the full count.
- **The time.** `agent_tools.today_line()` is the one place that writes the date into the instructions, and
  says where the time is. `server._stamp(at)` formats a message's saved time; `_wire_message` puts it in
  front of the owner's messages. Only a time the page saved is used, so the line never changes afterwards.
- **The summary** (`server.compact`): `_pieces` cuts the text between messages into pieces of at most
  `room * 1.25` characters (half the room at 2.5 characters a token); each piece is summarised together with
  the summary so far. A refused piece is halved; at most 40 requests.
- **The engine guard**: see the bug report. `status()` adds `card`, `on_card` and `too_big` (loaded models
  that need more than the card's memory, which `card_bytes()` reads from Ollama's log); the page shows them.

## Constitution Check

| Principle | How this plan meets it |
|---|---|
| I. Local and private | Nothing new leaves the PC. A result taken out of the model's memory stays whole for the privacy rules. The summary is still made by a model on this PC only |
| II. Owner approves | No new ability for the model. Restarting Ollama is a button, at the PC only |
| III. Friendly | Plain words for every new state: "Slow: no graphics card", "Ready, but slow", what left the model's memory and why, an answer that stopped early |
| IV. Small | One small file for the page (`budget.js`), standard library on the server, no download |
| V. Verified | Tests written with the code (`test_engine.py`, `test_memory.py`, `budget_test.js`); every number in the spec was measured on this PC; checked in a test copy of the app and in the app itself |

## Source Code

| File | What |
|---|---|
| `server.py` | `installing`, `start_ollama`, `engine_found`, `card_bytes`, `card_state`, `restart_ollama`, `status` (`card`, `on_card`, `too_big`, the cloud model's `ctx`), `_stamp`, `_wire_message`, `room_for`, `fixed_tokens`, `WHOLE`, `too_long`, `_pieces`, `compact`, `clean_chat` (`at`, `trimmed`, `counted`, `fixed`), `/api/chat` (`X-Fixed-Tokens`, the 413 answer), `/api/engine/restart`, `/budget.js` |
| `agent_tools.py` | `today_line`, used by the three instruction texts |
| `models.py` | Everyday 65,536; `qwen4-uncensored:35b` 65,536; `CLOUD_CTX`; the measurements |
| `web/budget.js` | new: counting, what to keep, what to take out, what a reply leaves in the chat, what a refusal means for the fill |
| `web/app.js` | `generate` (room before each request, `too_long`, a reply cut short, a reply cut before any answer), `makeRoom`, `settle`, `takeOut`, `roomFor` and `realRoom`, `fixedCost`, `compactChat`, `renderMeter`, `wire`, `send` (`at`), `streamReply`, `friendlyError`, `showNotice` (a button), `renderStatus`, `cardNote`, `restartOllama`, the note on a step result |
| `web/app.css` | `.notice`: in a narrow window the button of a note goes under its text |
| `web/index.html` | the `budget.js` script tag |
| `tests/` | `test_engine.py`, `test_memory.py`, `test_budget.py` + `budget_test.js`; two older tests follow the new numbers |

## Risks

- A model may repeat the time line in an answer. Checked live on the three models (tasks T010).
- A model may take a step again whose result left its memory. That is the intended way back, and the same
  step twice in one reply is already skipped by the page.
- The estimate between replies can be off for unusual text. The engine's refusal catches that (T020, T021).
- `"truncate": false` turns a silent loss into a refusal. A page that does not handle the refusal would show
  an error where it used to get an answer: the page and the server change together, and an open window has
  to be loaded again after the app restarts.
