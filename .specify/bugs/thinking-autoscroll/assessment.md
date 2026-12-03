# Bug Assessment: Scrolling while the model thinks snaps back to the bottom

- **Slug**: thinking-autoscroll
- **Created**: 2026-12-02
- **Source**: pasted text (owner, in chat)
- **Verdict**: valid
- **Severity**: medium

## Report (verbatim or summarized)

> there is a bug when the model is thinking and i see its thinking when i scroll up and down during it writting it
> is fixed to be auto scrolled down

## Symptom

While a reply is being written (mostly during the "Thinking" phase of a thinking model), the owner cannot scroll up
to read: the live thinking box, and with small scroll steps the chat itself, jump back to the bottom with every new
word. Expected: the view follows new text only while the owner is at the bottom; scrolling up stops following until
the owner scrolls back down to the end.

## Reproduction

1. Open Ollama Chat (http://127.0.0.1:8770) and pick a model that thinks (Thinker / qwen) with thinking on.
2. Send a question that makes it think for a while.
3. While "Thinking" is shown, scroll up inside the thinking box: it jumps back to its last line at the next word.
4. Scroll the chat up by one small step (trackpad, or one wheel notch): it jumps back to the bottom.

## Suspected Code Paths

- `web/app.js:1158` `botView().render()` — `body.replaceChildren()` throws away and rebuilds the whole reply,
  including the thinking box, for every streamed piece, so the box's own scroll position (and any text selected in
  it) is lost each time.
- `web/app.js:1174` — after each rebuild the live thinking box is always set to its bottom
  (`text.scrollTop = text.scrollHeight`), whatever the owner did.
- `web/app.css` / `web/access.css:157` — `.thinking.live .thinking-text { max-height: 230px; overflow-y: auto; }`
  makes the live box its own scroll area.
- `web/app.js:411` `nearEnd()` — the chat counts as "at the bottom" up to 120 px away. `streamReply()` `paint`
  (`app.js:1558`) re-sticks to the bottom on every frame when `nearEnd()` is true, so scroll steps under 120 px
  (trackpad, single wheel notch) are undone.
- `web/app.js:1640` and `1650` `generate()` — every new round (after tool steps) redraws the chat and jumps to the
  end, even if the owner had scrolled up to read.

## Root Cause Hypothesis

Following the reply is decided by position ("within 120 px of the end") rather than by what the owner did, and the
live thinking box is recreated and forced to its end on every update. Confidence: high (both are visible in the code
and match the report exactly).

## Proposed Remediation

**Preferred**:
1. Chat: replace the 120 px position test with a "follow" flag. A scroll event that moves up and leaves the end
   turns following off; reaching the end (within a few pixels) turns it on again; `scrollToEnd()` (sending a
   message, opening a chat) turns it on. `nearEnd()` returns the flag, so `paint` and `renderThread` keep working.
   New rounds after tool steps keep the owner's place unless they are following.
2. Thinking box: keep the thinking box element between renders instead of rebuilding it (render removes and redraws
   only what comes after it). Add only the new part of the thinking text, so scroll position and selections
   survive. Follow the newest thought only while the owner has not scrolled up inside the box (same rule, kept per
   message so a full redraw keeps it).

**Alternatives** (optional):
- Keep rebuilding the box but restore its scroll position each time: simpler, but smooth wheel scrolling and dragging
  its scroll bar break because the element under the mouse is replaced many times a second.

**Files likely to change**:
- `web/app.js`

**Tests to add or update**:
- The project's tests are Python (pytest) and do not drive the page. Verify in the browser with a stubbed
  `/api/chat` stream (no model or GPU needed): scrolling up inside the live thinking box and in the chat stays put
  while words keep arriving; scrolling back to the end follows again; sending a message still jumps to the end.

## Risks & Considerations

- The phone (iPhone over Tailscale) uses the same page: touch scrolling produces the same scroll events, so the rule
  applies there too; check that momentum scrolling does not wrongly switch following back on.
- When the answer starts, the thinking box folds and the page gets shorter; the browser clamps the scroll position,
  which must not be mistaken for the owner scrolling up.
- Permission and question cards call `scrollIntoView({ block: "nearest" })`; they must still be shown.

## Open Questions

- None.
