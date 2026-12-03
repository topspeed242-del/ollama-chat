# Bug Fix: Scrolling while the model thinks snaps back to the bottom

- **Slug**: thinking-autoscroll
- **Fixed**: 2026-12-02
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

The chat and the live thinking box now follow new text only while the owner is at the bottom. Scrolling up, by any
amount, stops following until the owner scrolls back to the end. The thinking box is no longer rebuilt for every
new word, so its scroll position, smooth wheel scrolling and text selections survive.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `web/app.js` | modified | `nearEnd()` is now a `following` flag set by the chat's scroll events (up = stop, at the end within 8 px = follow); `scrollToEnd()` turns it on |
| `web/app.js` | added `thinkingBox(m)`, `thinkSpots` | builds the thinking box once per reply; its scroll listener keeps `{ follow, top }` per message |
| `web/app.js` | modified `botView().render()` | keeps the thinking box and redraws only what follows it; adds only the new thinking words (`Text.appendData`); scrolls the live box to its end only while following |
| `web/app.js` | modified `generate()` | rounds after tool steps keep the owner's place (`renderThread({ keepScroll: true })`, `scrollToEnd()` only when following); the first round still jumps to the new message |

Backup of the file before the fix: `./app.js.before`.

## Diff Highlights (optional)

```js
let following = true, lastTop = 0;
els.thread.addEventListener("scroll", () => {
  const top = els.thread.scrollTop;
  if (atEnd(els.thread)) following = true;     // also when the page got shorter and the browser moved it up
  else if (top < lastTop - 1) following = false;
  lastTop = top;
}, { passive: true });
const nearEnd = () => following;
```

```js
// botView().render(): everything after the thinking box is drawn again; the box itself stays.
while (body.lastChild && !(think && body.lastChild === think.box)) body.lastChild.remove();
...
if (thinkingNow && spot.follow && text.isConnected) text.scrollTop = text.scrollHeight;
```

## Tests Added or Updated

- None in `tests/`: the project's tests are Python `unittest` and do not run the page. The fix is checked in the
  browser with a stubbed `/api/chat` stream (see `test.md`).

## Local Verification

- Commands run: `node --check web\app.js` → exit 0; `python -m unittest tests.test_server` → 6 tests OK.
- Manual checks: see `test.md`.

## Deviations from Assessment

- None.

## Follow-ups

- None.
