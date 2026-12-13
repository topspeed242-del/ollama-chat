# Bug Assessment: "its older part could not be summarised" when the app's own part is large

- **Slug**: summary-keeps-too-much
- **Created**: 2026-12-13
- **Source**: seen live by the owner on 13 Dec 2026 (summarised, no chat text)
- **Verdict**: valid
- **Severity**: medium

## Report (summarised)

A long chat with a Coder of 16,384 tokens of room showed "This chat is long, and its older part could not be
summarised. For a new topic, start a new chat." The chat had a summary already (four chapters before it), and
four messages after it: two short questions with long answers.

## Symptom

After a reply the chat was over 70% of the room (12,474 of 16,384 tokens), but the page did not summarise the
older exchange. Expected: the older exchange is summarised and the chat drops under 70%.

## Reproduction

1. A model with 16,384 tokens of room, and the app's instructions and tools at 8,322 tokens (`chat.fixed`).
2. A summary, then messages that all fit in 35% of the room (here about 4,150 tokens).
3. After the next reply, `settle` finds the chat over `AFTER_REPLY` (70%); nothing can be taken out.
4. `compactChat` asks `Budget.pickKeep`, which keeps everything after the summary and returns -1.
5. Nothing is summarised and the notice shows.

## Suspected Code Paths

- `web/budget.js:pickKeep()` — keeps the newest messages that fit in `room * KEEP` (35%), whatever the app's own
  part takes. With 51% taken by instructions and tools, 35% more is already over 70%.
- `web/app.js:compactChat()` — calls `pickKeep(chat, room)` without the app's part.

## Root Cause Hypothesis

`pickKeep` sizes the kept part against the whole room instead of the room the app's own part leaves. The design
held while instructions and tools were about 4,300 tokens; with project notes, skills and a long chapter list
they reached 8,322 here. Confidence: high (the numbers above reproduce it in the budget test).

## Proposed Remediation

**Preferred**: `pickKeep(chat, room, base)`: the kept messages get at most `min(room * KEEP, room * TRIM_TO - base)`
tokens (never below 0, so at least the newest exchange stays). `compactChat` passes `fixedCost(chat)`. Without a
`base` the result is the same as before.

**Alternatives**:
- More room for the model: costs graphics memory and speed, and only moves the limit.
- A smaller app part: right in itself, but a separate change.

**Files likely to change**:
- `web/budget.js`, `web/app.js`
- `tests/budget_test.js`, `tests/page_test.js`

**Tests to add or update**:
- `pickKeep` with a base of 0, 200, 4,300 and 8,322 in a room of 16,384, and the seen case (-1 before, 4 after).
- `compactChat` with `chat.fixed = 8322`: the older exchange is sent to be summarised and the summary moves on.

## Risks & Considerations

- With every access on (base about 4,300) a summary now keeps up to 3,892 tokens instead of 5,734 in a room of
  16,384. The chat ends lower after a summary (more room for the next reply); the model keeps fewer messages
  word for word, and the summary and recall cover the rest.
- When even the newest exchange does not fit, the notice still shows, as before: that case needs a new chat.

## Open Questions

- None.
