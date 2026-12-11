# Spec 035: An offer when the answer looks stuck

Owner's decision (11 Dec 2026), "Go with your recommendations": automatic escalation, option (a). The app
offers a card when the model seems stuck; the owner still presses the button. The ladder: the Big thinker
first, then free cloud help (spec 032).

Written by hand, in the style of specs 030 to 034.

## When the card shows

Under the last answer, when that reply:

- had 2 or more failed steps (not counting steps the owner refused or stopped, refusals by the app's own
  rules, and approvals that ran out), or
- used all its steps (the "finish" round was reached), or
- ends unsure: "I'm not sure", "I don't know", "I couldn't find / work out ...", and the same in Arabic
  ("لست متأكد", "لا أعرف", "لم أتمكن").

Not when the owner stopped the reply, when the answer came from the cloud model, or when the model already
asked free cloud help in that reply. The card says why in plain words.

## What it offers

- Try with Big thinker: only when a Big thinker model is set and it is not the model that answered. The answer
  is made again from the owner's last message with the Big thinker. The chat then shows the Big thinker as its
  model; in Auto the next message is routed again as usual.
- Ask free cloud help: only when a free service has a key. It opens a box with the owner's last question as
  text, to change before sending. The warning says only this text leaves the PC, and only on Send; Don't send
  is next to it. The answer is added under the chat, marked as an answer from a free cloud model.
- Not now: hides the card.

## What leaves this PC

Only the text in the box, and only on Send. It goes through the same checks as free cloud help (spec 032):
at most 6,000 characters, no passage copied from what the chat read, no Google Gemini for a chat that read the
owner's files, documents or mail. The per-chat switch of free cloud help is not needed: the owner wrote and
sent this text. The answer is kept as an example (spec 034).

## Kept with the chat

The card is saved with the chat (`stuck`: why, and the message it belongs to) so it is still there after a
reload. The server keeps only the known reasons and a valid message number. A new reply removes it.

## Where it is in the code

- `web/app.js`: `generate` counts the signs (`failedSteps`, `ranOut`, `escalated`) and sets `chat.stuck`;
  `stuckCard`, `stuckOptions`, `stuckAsk`; `chat.once` picks the Big thinker for the next reply.
  `web/app.css`: `.stuck` and its parts.
- `free_pool.py`: `direct`. `server.py`: `POST /api/pool/direct`; `clean_chat` checks `stuck`.
- `tests/test_learned.py` (`StuckTests`).

## Verified

- Unit tests: a direct question sent and kept; no key; Gemini skipped for a private chat; copy check; length;
  the saved card checked by the server.
- On the test copy (port 8771, model replies and the free service stubbed): the card under an unsure answer,
  after a reload too; Ask free cloud help with the box and Send; Try with Big thinker sent the reply to
  `bonsai-2:27b`.

## Not verified

No real stuck answer from a local model, no real Big thinker reply, and no real free service answer (no key
is saved yet).
