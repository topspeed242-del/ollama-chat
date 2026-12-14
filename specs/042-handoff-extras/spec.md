# Spec 042: Handoff and memory extras

The owner, 13 Dec 2026, after 41.2 (the handoff note gets the facts of the summarised part) and a list of seven
ideas: "do all ideas".

## What was there

- **Continue in a new chat** (spec 041, 41.2): a model on this PC writes a handoff note of about 500 words. From
  41.2 the writer also gets the facts of the summarised part (FR-12). The Chat Memory Bench handoff test with
  Gemma, summarised chats: facts in the note 0/24 (41.1) to 13/24 (41.2, small) and 12/24 (41.2, large);
  answered right 15/24 to 21/24 and 19/24. The note is written when the button is pressed (6 to 11 s with Gemma).
- Nothing tells the owner which facts the note left out, and nothing lets the owner keep a fact for sure.
- The note is written by the chat's own model (or Everyday). Gemma left out facts it was given. Roles are set in
  settings.json only: the Settings dialog has theme, text size, accent and shortcuts.
- The server has no clock-based or idle work, and no record of when the app was last used. A reply in progress
  is known (`replying`). Indexing for recall runs in the background and waits while a reply runs.
- The chat list has inline icons (pin, rename, delete), no menu and no multi-select. Text selection in a message
  does nothing. `copyText` puts text on the clipboard.

## Approaches

- **A. Seven stories on the handoff note and memory, built in order, one version (chosen).** They share one
  core: a note that can be written ahead of time (Story 2), checked (Story 1), written by the best model
  (Story 4) and reused by Copy as brief (Story 5), the night tidy-up (Story 6) and merging (Story 7).
- **B. Seven separate small versions.** The same work, but Stories 5 to 7 would each write the note their own
  way before Story 2 exists, and then be changed again.
- **C. Only the stories that need no model work (1, 3, 5).** Quick, but leaves out what the owner asked for.

## Who uses it, and how

### Story 1: what the note left out (P1)
The owner presses Continue in a new chat. The new chat's handoff card shows "Left out of the note (7)". Opened,
it lists lines such as `listen_port = 7443`, each with Add. Add puts the line into the note.

### Story 2: a note that is ready (P1)
In a long chat the note is written in the background when that costs nothing (the writing model is already
loaded and no reply runs). Continue in a new chat then opens at once, or after a short top-up of the newest
messages.

### Story 3: pin a fact (P1)
The owner selects text in any message (theirs, a reply or a step's result) and presses Keep this. The fact is
pinned: every request of the chat carries it word for word, a continued or merged chat gets it too, and it is
never summarised away. The This chat panel lists the pins, each with a remove button.

### Story 4: the model that writes notes (P2)
Settings has "Writes handoff notes": the chat's own model (as now) or one local model. The bench's handoff test
is run with each local chat model and the best one is chosen.

### Story 5: copy as brief (P2)
"Copy as brief" puts one Markdown text on the clipboard: the title, the note, the plan, the pinned facts, the
notes and the owner's last request. The owner pastes it into Claude, the Coder or a phone and carries on there.

### Story 6: night tidy-up (P3)
Between 01:00 and 06:00, when the app has not been used for 30 minutes and the graphics card is not busy, the
app finishes the recall index of every chat, writes the ready notes of long chats, and writes a fresh summary of
long chats with the note model. A fresh summary is kept only if it keeps more facts than the old one, and the
old one is one click away.

### Story 7: merge two chats (P3)
"Continue with another chat…" in the This chat panel (and Ctrl+K) lists the other chats. The owner picks one,
and a new chat starts from both notes. Recall searches both chats.

## What it must do

- **FR-1 Left out.**
  - When a note is written, the app compares it with the fact lines of the chat (the lines that name
    something, FR-12 of spec 041, from the whole chat, newest first, at most 12,000 characters).
  - A line is left out when not all the names in it (paths, hosts, numbers of three digits or more, settings)
    are in the note, case ignored. At most 40 such lines are kept with the handoff, newest first.
  - The handoff card shows "Left out of the note (N)", closed by default, each line with Add, and "Add all".
  - Add puts the line under "Added by you:" at the end of the note, saved on the server; the note may then grow
    to 6,000 characters. An added line leaves the list.
- **FR-2 Ready note.**
  - A chat with a summary gets a ready note in the background when its last ready note is missing or 20 or more
    messages old, no reply runs, nothing has been asked of the app for 60 seconds, and the model that writes
    notes is already loaded. It never loads or unloads a model by itself (except at night, FR-6).
  - A reply that starts stops the ready note before its next request to the model.
  - The ready note is kept with the chat on the server (with the message count it covers, the time and the
    model). A save from the page never changes it.
  - Continue in a new chat, Copy as brief and merging use the ready note: as it is when no message came after
    it, otherwise as the "Summary so far" with only the newer messages read (and their facts).
  - The This chat panel says "Handoff ready" when there is a ready note that covers the newest message.
- **FR-3 Pins.**
  - Selecting text in a message shows a small "Keep this" button next to the selection (mouse and touch).
  - A pin holds at most 500 characters, a chat at most 30 pins and 4,000 characters of pins. Pinning the same
    text again does nothing.
  - Every request of the chat to a model carries the pins word for word in the app's own part, after the
    instructions: "Facts the user pinned in this chat; keep to them exactly".
  - The memory panel's breakdown shows "Pinned facts" as its own line.
  - Continue in a new chat, merging, Fork and Side chat give the new chat the pins.
  - The This chat panel has a "Pinned" section with each pin and a remove button, shown only when there are pins.
- **FR-4 Note model.**
  - `model_roles.notes` in settings, set in Settings ("Writes handoff notes": "The chat's own model" or a local
    chat model). A cloud model is never offered and never used.
  - It writes handoff notes, ready notes, briefs, merged notes and night summaries. Summaries made during a chat
    stay with the chat's own model: another model there would swap models in the middle of the work.
  - The bench's handoff test is run with each local chat model (small and large chat); the best by answered
    right, then by facts in the note, then by time, is set as the note model. The table goes in the bench README.
- **FR-5 Copy as brief.**
  - In the This chat panel, the handoff card and Ctrl+K.
  - Uses the ready note; writes one first when there is none (with the same notice and Cancel as Continue), and
    keeps it as the ready note.
  - The brief has the headings Goal of the chat (its title), Handoff, Plan, Pinned facts, Notes and Last request,
    leaving out empty ones. A toast says "Copied the brief".
- **FR-6 Night tidy-up.**
  - Setting "Tidy up long chats at night", on by default, in Settings.
  - Runs between 01:00 and 06:00 local time, when nothing was asked of the app for 30 minutes, no reply runs and
    the graphics card is not busy (below 15% use in three readings over 30 seconds, and no program other than
    Ollama uses more than 500 MB of its memory). Without `nvidia-smi` it does not run.
  - In order: the recall index of every chat; ready notes of chats with a summary; fresh summaries of chats with
    a summary, the largest first.
  - A fresh summary is written from the chat's own messages up to where the summary ends, with the note model.
    It replaces the old one only if it keeps more fact lines (FR-1's measure). The old one is kept, and the
    memory panel offers "Undo last night's summary". A save from the page that still has the old summary does
    not bring it back.
  - A chat that changes while it is worked on is left as it is. Anything asked of the app stops the tidy-up
    before its next step; it goes on the next night. At the end the note model is unloaded.
  - The log says what was done; the This chat panel says "Tidied up last night" on a chat that got a new
    summary.
- **FR-7 Merge.**
  - "Continue with another chat…" lists the other chats (newest first, with a search box), not the chat itself.
  - The new chat's note is both notes, each under the other chat's title, at most 4,000 characters each.
  - Recall searches both chats and the chats before them (`line`), at most 10.
  - The new chat counts as private, used the web or allowed links if either chat does (the outlines of both).
  - Pins and notes of both; no plan. Title "Continued: A + B", cut to 180 characters. The handoff card links to
    both chats.
- **FR-8 Version.** The app's version is 42 (spec 038).
- **FR-9 Who wrote the note** (42.1, added 14 Dec 2026 at the owner's request, an (ootb) idea):
  - A ready note keeps the model that wrote it (as now) and how long that took, in whole seconds (`secs`: from
    the first request to the last piece, loading the model included). A topped-up note counts the top-up only.
  - A continued chat's handoff keeps both (`model`, `secs`). A merged chat: both models joined with " + " when
    they differ, and the two times added.
  - The This chat panel shows "Note by <model> · <time>" under "Handoff ready"; the handoff card of a
    continued chat shows it under the note. ":latest" is left out of the name. Under a minute: "25 s";
    else whole minutes, "2 min". No model: no line. No time: the model only.
  - Version 42.1.

## Edge cases

- A chat without a summary: no ready note in the background (it is short), Continue writes the note as now.
- The ready note is older than the summary: it is still used as the "Summary so far"; the messages after it are
  read, and the facts of what it does not cover.
- Two Continue presses while a ready note is being written: the press waits for it, then uses it.
- A pinned text that is later edited away from the message: the pin stays (it is the owner's).
- Pins of a chat with private content go nowhere new: they stay in that chat and the chats made from it, which
  count as private already.
- A night summary of a chat open in the page overnight: the page's next save keeps the new summary.
- Merging two chats that are both continued from the same chat: `line` keeps each chat once.

## How it is checked

- **SC-1** Left out: on the bench's small chat, every line listed as left out is truly not in the note (no
  false entries), checked by the test.
- **SC-2** Ready note: Continue on a chat with a fresh ready note makes no request to the model and opens in
  under a second.
- **SC-3** Pins: a pinned fact from the summarised part is answered right in the chat and in a continued chat.
- **SC-4** Note model: the bench's handoff test for each local chat model, the chosen one named with its score.
- **SC-5** Night tidy-up: a test with a fake clock and a fake graphics card covers each condition; a live run on
  a test copy of the app (its own data folder) with the window forced open.
- **SC-6** Merge: recall in a merged chat finds an exact line of each chat.
- All suites pass; a browser check on a test copy of the app (port 8771) for Stories 1, 3, 5 and 7.

## Not changed, and not wanted

- Summaries made during a chat: same model, same moment, same prompt.
- No new cloud use: notes, briefs and night work run on this PC only.
- No model is loaded in the daytime by any background work.
- The chat list keeps its inline icons: merging starts from the This chat panel and Ctrl+K.

## Calls I made (the owner may change any of them)

- The note model writes notes and night summaries, not the summaries made during a chat (they would swap
  models mid-task).
- Ready notes in the daytime only when the model is already loaded; everything else waits for the night.
- Night tidy-up on by default, 01:00 to 06:00, 30 minutes unused, graphics card below 15%; a new summary only
  when it keeps more facts, the old one kept for undo.
- The bench picks the note model and sets it; Settings can change it back.
- Pins: 30 per chat, 500 characters each, inherited by every chat made from it.
- Left out: at most 40 lines; Add puts a line in the note, up to 6,000 characters.
- Merging: two chats at a time; no plan carried over.

## Left to the builder

- Where exactly the Keep this button sits, and its look, within the app's beige and teal and its current places.
- How the server records "last asked" (any request but ping and warm-up).
- The order of the work at night within the rules above.
