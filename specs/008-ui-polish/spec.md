# Feature Specification: UI review and polish

**Feature Directory**: `specs/008-ui-polish`

**Created**: 2026-11-29

**Status**: Implemented 2026-11-29 (115 tests pass; checked at 1280, 1024 and 375 wide, light and dark, on a test copy)

**Input**: The owner's words: "review the UI make it better use the saved skills". Review with Impeccable
(critique, score 27/40), then the owner chose: fix all 5 priority issues, a simpler phone row, and a plain
sentence first on command cards.

## What changed

1. **Phone message box**: paperclip, microphone, More and Send. More opens the folder button, read-aloud,
   Think first (with "slower, better for hard questions") and the access label, each with words. No sideways
   scroll at 375 px. A small mark on More when Think first or read-aloud is on. The status word stays visible.
2. **This chat's state**: the label by the message box says "This chat: your files · web off" (or "web · your
   files off") once a chat is on one side of the files/web rule. A refusal by that rule is shown calm, with a
   shield and the whole reason, plus "Ask this in a new chat", which carries the question to a fresh chat.
   Web search has the globe icon.
3. **Command cards**: the model gives a plain sentence (`purpose`, required in the tool) and the card leads
   with it; the risk line follows; the exact command is under "Show the exact command"; Allow and Don't allow
   look equal (Allow has a red edge when the command can change things); the history keeps "You allowed: ..."
   or "You did not allow: ...".
4. **Access window**: titled "Access: what the assistant may do"; a lead line that counts what is on; three
   groups (What it may do, Protection, Phone and cloud); one line per switch with More for the rest; turning
   "Keep my files away" off asks once more ("Keep it on" has the focus).
5. **Smaller things**: the first chat folder says "saves here"; the model name under a reply only when the
   chat used more than one model; Copy and Try again sit on the right under Arabic replies; the Translate
   starter works both ways; step rows have a chevron; a question card takes the keyboard unless the owner is
   typing; bigger touch targets on phones; the keyboard hint only where it fits.

## Not done (from the review, not chosen now)

Chat search, rename, pin, edit-and-resend; a help page; one "take more time" control instead of Big thinker
plus Think first.
