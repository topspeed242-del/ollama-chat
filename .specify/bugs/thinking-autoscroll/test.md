# Bug Verification: Scrolling while the model thinks snaps back to the bottom

- **Slug**: thinking-autoscroll
- **Tested**: 2026-12-02
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: verified

## Summary

With a stubbed thinking stream (30 s of thinking, a new line every 50 ms) in the running app, scrolling up inside
the live thinking box and in the chat now stays put while words keep arriving, and scrolling back to the end follows
again. Both were checked with scripted scrolls and with a real mouse wheel. No test chat was saved.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix): thinking box | Built-in browser, http://127.0.0.1:8770, `fetch` stubbed for `/api/chat` (thinking stream), `/api/chats/*` writes, `/api/route`, `/api/pick`; box scrolled to 40 px, read 1.5 s later | pass | Same element kept; `scrollTop` 40, 3983 px from its end while thinking grew |
| Thinking box follows again | Box scrolled to its end, read 1.5 s later | pass | 0 px from the end |
| Real wheel in the thinking box | 5 wheel steps up over the live box, read at once and 2.5 s later | pass | `scrollTop` 2568 both times; gap grew 630 → 1585 px as thoughts arrived; screenshot shows lines 119-129 while about 200 existed |
| Chat, small step up | Chat scrolled up 30 px during thinking, read 1.5 s later | pass | Stayed 30 px from the end (before the fix, anything under 120 px snapped back) |
| Chat, real wheel while the answer is written | 5 wheel steps up after the answer started | pass | Chat stayed scrolled up (screenshot shows the message's lines 26-49) |
| Chat follows again | Chat scrolled to the end | pass | 0 px from the end |
| Sending still shows the new message | Second message sent while scrolled up | pass | Jumped to the new message and its live box |
| Nothing saved by the test | Writes stubbed; page reloaded; `chats\` searched for the test chat id | pass | No "Scroll test" chat in the list, no file |
| Syntax | `node --check web\app.js` | pass | exit 0 |
| Regression suite | `python -m unittest tests.test_server` | pass | 6 tests OK (server side; does not run the page) |

## Output Excerpts

```
box_after_scroll_up: { same_element: true, scrollTop: 40, gap: 3983 }
thread_after_small_step_up: { scrollTop: 1255, gap: 30 }
real wheel: right_after_wheel { top: 2568, gap: 630 } -> later { same_element: true, top: 2568, gap: 1585 }
```

## Residual Risks

- Not tried with a real thinking model (the stub sends the same stream format, and no GPU was used).
- Not tried on the iPhone (touch and momentum scrolling); the same scroll events drive it.
- The state before the fix was not re-run in the browser; the old behaviour is read from the code
  (`./app.js.before`, lines 411 and 1174).

## Owner's recording (2026-12-02 06:48)

The owner's screen recording (6.7 s, during a real thinking reply) still showed the live box flashing to its first
line for a frame or two, about 9 of 30 frames in the first second. That is the old code's behaviour: the box rebuilt
per word, shown at the top for one frame before the next frame scrolled it down. `app.js` changed at 06:42:44 and is
served `Cache-Control: no-store`, so the window had not been reloaded since the fix. Re-checked the fixed page:
749 samples every 4 ms over 3 s while 1,538 thinking characters arrived: box never replaced, never at the top.

## Recommendation

Close the bug — verified in the running app with scripted and real-wheel scrolling. The owner should confirm on the
next real thinking reply, on the PC and the phone.
