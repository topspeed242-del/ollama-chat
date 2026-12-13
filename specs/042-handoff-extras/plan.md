# Handoff and memory extras: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Seven extras around the handoff note of spec 041: what the note left out (with Add), a note written
ahead of time, pinned facts, a model chosen for notes, Copy as brief, a night tidy-up, and merging two chats.

**Architecture:** One server function writes every note (`write_note`): it reuses a ready note, tops it up, or
writes it new, always with the note model, and keeps the result on the chat as its `ready` note. The ready
note, the night record and the handoff are server-owned fields: a save from the page never changes them. Pins
are the page's (`chat.pins`), sent with each request like the summary. The background work (ready notes by
day, the tidy-up by night) lives in `tidy.py`, which only decides *when*; the work itself is server functions
passed in, as `helpers.CALL` is. chat_memory gets the fact lines and the left-out measure.

**Tech Stack:** Python 3 standard library, plain JavaScript, unittest, node test scripts.

**Spec:** specs/042-handoff-extras/spec.md (approved by the owner 14 Dec 2026: "Yes, build 042").

## Global Constraints

- No text from the owner's chats in the repo, tests, specs or commit messages. Test chats are made up.
- No note, brief, merged note or night summary is ever written by a cloud model (FR-4). No new cloud use.
- "No model is loaded in the daytime by any background work." Ready notes by day only when the note model is
  loaded already; they never unload another model either (FR-2).
- Summaries made during a chat stay with the chat's own model (FR-4, "Not changed").
- Limits copied from the spec: left out at most 40 lines; Add up to 6,000 characters of note; ready note when
  20 or more messages old, 60 s unused; pins at most 500 characters each, 30 a chat, 4,000 characters a chat;
  night 01:00 to 06:00, 30 minutes unused, card below 15% in three readings over 30 s, no other program above
  500 MB of the card; merged note at most 4,000 characters per chat; recall line at most 10; merged title cut
  to 180 characters.
- Copy fixed by the spec: "Left out of the note (N)", "Add", "Add all", "Added by you:", "Handoff ready",
  "Keep this", "Facts the user pinned in this chat; keep to them exactly", "Pinned facts", "Pinned",
  "Writes handoff notes", "The chat's own model", "Copy as brief", "Copied the brief", brief headings "Goal of
  the chat", "Handoff", "Plan", "Pinned facts", "Notes", "Last request", "Tidy up long chats at night",
  "Undo last night's summary", "Tidied up last night", "Continue with another chat…", "Continued: A + B".
- Look: the app's beige and teal, its current places, nothing colourful (owner's design preference).
- `APP_VERSION` and `PAGE_VERSION` become "42".
- Tests: `cd tests && python -m unittest discover -s .` (runs the node tests too). Server tests of this spec go
  in `tests/test_handoff_extras.py` (new), page tests in `tests/page_test.js` under "042:".

## Review Focus

1. A page open overnight saves its old summary after the night swapped it: the stored new summary stays, and
   the PUT answer gives the page the new one. (Task 7 test `test_a_stale_page_save_keeps_the_night_summary`.)
2. The owner starts a reply while a ready note is being written: the note stops before its next request and
   nothing half-written is kept. (Task 3 test `test_a_reply_stops_the_ready_note`.)
3. A page save never adds, changes or drops `ready`, `night` or the handoff's `left_out`, also for a new chat
   the page made up. (Task 2 test `test_the_page_cannot_write_server_fields`.)
4. Two Continue presses, or Continue while the ready note is being written: one note, used by both.
   (Task 2 test `test_continue_waits_for_a_note_being_written`.)
5. Pins of a chat that read the owner's files go to a cloud model only when the chat itself may (the
   existing refusal decides; pins add nothing new). (Task 4 test `test_pins_do_not_open_the_cloud`.)

---

### Task 1: The fact lines and the left-out measure

**Files:**
- Modify: `chat_memory.py` (after `handoff_facts`)
- Test: `tests/test_handoff_extras.py` (new, class `FactTests`)

**Interfaces:**
- Produces:
  - `FACT_CHARS = 12000`, `LEFT_OUT_MOST = 40`
  - `fact_lines(chat: dict, chars: int = FACT_CHARS, upto: int | None = None) -> list[str]`: the lines that
    name something (`_NAME_LIKE`), one each, spaces folded, cut at `FACT_LINE`, from every message's content
    and attached files (owner, replies, steps; not `NOT_KEPT` steps, not `resume` notes), the whole text of
    each. Only messages before `upto` when given. A line said again counts once, at its newest place. Newest
    first, at most `chars` characters in all.
  - `names(line: str) -> list[str]`: `_NAME_LIKE.findall(line)`.
  - `left_out(text: str, lines: list[str], most: int = LEFT_OUT_MOST) -> list[str]`: the lines not all of whose
    names are in `text`, case ignored, in the order given, at most `most`.
  - `kept_facts(text: str, lines: list[str]) -> int`: `len(lines) - len(left_out(text, lines, len(lines)))`.
  - `handoff_facts(chat, seen, chars, start: int = 0)`: messages before `start` are skipped (for a top-up).

- [ ] **Step 1: Failing tests** (a made-up chat: summarised part with `listen_port = 7443` in a step result
  and `cache at D:/work/cache` in an owner's message; a visible part with `timeout=900`; a repeated line):
  - `test_fact_lines_come_from_the_whole_chat_newest_first`: all three lines, `timeout=900` first.
  - `test_fact_lines_stop_at_upto`: `upto` before the visible part leaves `timeout=900` out.
  - `test_fact_lines_keep_to_the_budget`: `chars=40` keeps only the newest line.
  - `test_left_out_lists_only_lines_whose_names_are_missing` (SC-1): note `"Port 7443 is set"` → only the
    cache line and the timeout line; no listed line has all its names in the note; `most=1` gives one.
  - `test_case_is_ignored`: note `"d:/WORK/cache"` keeps the cache line in.
  - `test_kept_facts_counts`: 3 lines, note with two of them → 2.
  - `test_handoff_facts_start_skips_the_older_messages`.
- [ ] **Step 2: Run** `cd tests && python -m unittest test_handoff_extras -v`. Expected: errors, names missing.
- [ ] **Step 3: Implement** the functions above in `chat_memory.py`.
- [ ] **Step 4: Run** the same, then `python -m unittest test_continue test_chat_memory`. Expected: pass.
- [ ] **Step 5: Commit** "Spec 042: fact lines and the left-out measure".

### Task 2: One note writer, the note model, the ready note and Left out on the server

**Files:**
- Modify: `server.py` (`write_note`, `note_model`, `continue_chat`, `clean_chat`, `clean_handoff`,
  `handoff_part`, `Store`, routes), `agent_tools.py` (`update_settings`, `load_settings`)
- Test: `tests/test_handoff_extras.py` (classes `NoteTests`, `SettingsTests`)

**Interfaces:**
- Consumes: Task 1.
- Produces:
  - `HANDOFF_CHARS` stays 4000 (what is asked of the writer); `HANDOFF_MOST = 8400` (a stored note: Added
    lines, or two merged notes); `ADD_MOST = 6000` (FR-1); `READY_AFTER = 20`.
  - `note_model(chat_model: str) -> str`: `model_roles.notes` when it is an installed model on this PC; else
    the chat's model when it is; else the everyday model. Never a cloud model.
  - `write_note(source: dict, gone=None, quiet: bool = False) -> dict`: `{"text", "upto", "at", "model",
    "asked": int}` or `{"error"}`. With a ready note whose `upto == len(messages)`: that note, `asked == 0`.
    With an older ready note: it is the "Summary so far", only `messages[ready.upto:]` are read, with
    `handoff_facts(..., start=ready.upto)`. Without one: as 41.2 (`before` = old handoff + summary). Writes
    with `note_model(source["model"])`. `quiet`: no `free_other_models`, no `stop_warm` (the ready note by
    day). Holds the chat's note lock while it writes: a second call for the same chat waits, then reads the
    ready note just kept. A note written here is kept as the chat's ready note (`STORE.set_owned`).
  - `_summarise(..., quiet=False)`: passes `quiet` through.
  - Chat fields: `ready = {"text", "upto", "at", "model"}`; `handoff.left_out: list[str]` (≤ 40, each ≤ 300).
  - `Store.owned: dict[str, dict]` (`ready`, `night` per chat, as saved); `Store.put` drops page-sent `ready`
    and `night` and puts back the stored ones; `Store.set_owned(chat_id, **fields) -> bool` (None removes a
    field) and `Store.set_handoff(chat_id, handoff) -> bool` write the file like `set_model`.
  - `continue_chat`: the note comes from `write_note`; `handoff["left_out"] = left_out(note, fact_lines(source))`.
  - `add_to_note(chat_id: str, lines: list[str]) -> dict | None`: lines that are in `left_out` go under
    `"Added by you:"` at the end of the note (one heading), while the note stays within `ADD_MOST`; they leave
    `left_out`. Returns the new handoff. `POST /api/handoff/add {"chat", "lines"}` → 200 `{"handoff"}`, 404.
  - Settings: `update_settings({"note_model": name | ""})` sets `model_roles.notes` only for an installed
    model on this PC (`""` removes it); `{"night_tidy": bool}`; `load_settings()["night_tidy"]` defaults True.
    `public_settings` carries both (`note_model` = `model_roles.notes` or `""`).

- [ ] **Step 1: Failing tests:**
  - `test_note_model_prefers_the_setting_and_never_the_cloud`: setting a local model → it; setting the cloud
    model or a missing one → the chat's model; a cloud chat model → everyday.
  - `test_continue_with_a_fresh_ready_note_asks_no_model` (SC-2): ready note `upto == len(messages)` → the
    fake Ollama gets no `api/chat`, the handoff text is the ready note, under a second.
  - `test_an_older_ready_note_is_topped_up`: one request; its text starts `"Summary so far:\n" + ready text`
    and holds only the newer messages.
  - `test_a_written_note_is_kept_as_the_ready_note`: after Continue the old chat's file has `ready` with
    `upto == len(messages)` and the note model.
  - `test_the_handoff_lists_what_the_note_left_out` (SC-1): Ollama answers a note with one of three facts →
    `left_out` holds the other two lines, newest first.
  - `test_add_puts_lines_under_added_by_you`: one `"Added by you:"`, lines gone from `left_out`, a line not in
    `left_out` ignored, the note never above 6,000 characters.
  - `test_the_page_cannot_write_server_fields`: PUT with a made-up `ready`, `night` or `left_out` → not kept;
    the stored ones stay through a PUT without them; a new chat PUT with `ready` → none.
  - `test_continue_waits_for_a_note_being_written`: two threads call `write_note` on one chat, Ollama slow →
    one `api/chat` request, both get the same text.
  - `test_settings_note_model_and_night_tidy`: as described in Produces; the phone cannot change them.
- [ ] **Step 2: Run** `cd tests && python -m unittest test_handoff_extras -v`. Expected: the new ones fail.
- [ ] **Step 3: Implement.** Keep `continue_chat`'s 41.2 behaviour when there is no ready note (the 041 tests
  stay green). Per-chat note locks: a dict of `threading.Lock` under one lock.
- [ ] **Step 4: Run** the same, then `python -m unittest test_continue test_server`. Expected: pass.
- [ ] **Step 5: Commit** "Spec 042: one note writer, the note model, ready notes and what the note left out".

### Task 3: Ready notes in the background (FR-2)

**Files:**
- Create: `tidy.py` (when background work may run; no model calls of its own)
- Modify: `server.py` (last asked, `ready_tick`, start-up thread)
- Test: `tests/test_handoff_extras.py` (class `ReadyTests`)

**Interfaces:**
- Consumes: `write_note(..., quiet=True)`, `note_model`, `STORE`.
- Produces:
  - `server.mark_asked()` called from `handle_request` for every request except GET requests other than
    `/api/chats/<id>`, and except `/api/warm` and `/api/ping`; `server.idle_seconds() -> float`.
  - `server.loaded_models() -> list[str]` (chat models in `api/ps`).
  - `server.ready_due(chat: dict) -> bool`: a summary, and no ready note or one `READY_AFTER` or more
    messages old.
  - `server.ready_tick() -> str`: the id of the chat it wrote a ready note for, or `""`. Only when no reply
    runs (`_replying == 0`), `idle_seconds() >= 60`, and the note model of the chosen chat is in
    `loaded_models()`. Takes the newest-updated due chat whose note model is loaded. `gone` = a reply started
    or anything was asked since it began. A note stopped by `gone` is not kept.
  - `tidy.Loop(tick, every: float)`: a daemon thread calling `tick()` every `every` seconds, errors logged.
    `main()` starts one with `every=15` that calls `ready_tick` by day and the night work (Task 7) by night.

- [ ] **Step 1: Failing tests** (fake Ollama with `api/ps` naming the loaded model, fake clock via
  `mock.patch("server.idle_seconds")`):
  - `test_a_ready_note_is_written_when_the_model_is_loaded_and_the_app_idle`.
  - `test_no_ready_note_while_a_reply_runs_or_within_a_minute_of_a_request`.
  - `test_no_ready_note_when_the_note_model_is_not_loaded` (no `api/chat`, no `api/generate`: nothing is
    loaded or unloaded).
  - `test_a_short_chat_or_a_fresh_ready_note_is_not_due` (no summary; ready 19 messages old).
  - `test_a_reply_stops_the_ready_note`: `_replying` goes to 1 after the first piece → no second request, no
    `ready` kept.
  - `test_polls_do_not_count_as_asked`: GET `/api/status` leaves `idle_seconds` growing; a PUT of a chat
    resets it.
- [ ] **Step 2: Run.** Expected: fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python -m unittest test_handoff_extras test_warm`. Expected: pass.
- [ ] **Step 5: Commit** "Spec 042: ready notes while the app is idle and the note model is loaded".

### Task 4: Pins (FR-3)

**Files:**
- Modify: `server.py` (`clean_pins`, `pins_note`, `chat_payload`, `fork_chat`, `continue_chat`),
  `web/app.js` (selection button, `chat.pins`, request bodies, panel section), `web/budget.js`
  (`PART_NAMES`), `web/app.css`
- Test: `tests/test_handoff_extras.py` (class `PinTests`), `tests/page_test.js`

**Interfaces:**
- Produces:
  - `PIN_CHARS = 500`, `PIN_MOST = 30`, `PINS_CHARS = 4000`
  - `clean_pins(raw) -> list[str]`: strings, spaces folded per line, each cut at `PIN_CHARS`, the same text
    once, at most `PIN_MOST`, stopping before `PINS_CHARS` in all. `clean_chat` keeps `pins`.
  - `pins_note(pins: list[str]) -> str`: `"\n\nFacts the user pinned in this chat; keep to them exactly:\n"`
    + `"- " + pin` lines; `""` for none. In `chat_payload` it goes right after the instructions (`prompt`),
    in both branches; `parts["pins"]`.
  - The page sends `body.pins` (replyBody and the wake-up body alike, or the wake-up is wasted).
  - `fork_chat`, `continue_chat` and merging (Task 8) copy `pins`.
  - Page: `pinText(chat, text) -> boolean` (false when the limits or a repeat stop it, with a toast saying
    which); `unpin(chat, i)`; a "Keep this" button shown next to a selection inside one message's text
    (`mouseup`, `touchend`, `selectionchange` hide); the This chat panel's "Pinned" section (each pin, a
    remove button), only when there are pins; `PART_NAMES` gets `["pins", "Pinned facts"]` after
    instructions.

- [ ] **Step 1: Failing tests:**
  - `test_pins_are_cleaned_to_the_limits`: 31 pins → 30; a 600-character pin → 500; a repeat once; 4,000 in all.
  - `test_every_request_carries_the_pins` (SC-3 in part): tools and plain requests; the line comes right after
    the instructions; `parts["pins"] > 0`.
  - `test_pins_go_to_forks_side_chats_and_continued_chats`.
  - `test_pins_do_not_open_the_cloud`: a private chat with pins and a cloud model → `Refused` as without.
  - page "042: Keep this pins the selected text once": `pinText` twice with the same text → one pin, saved.
  - page "042: a reply and a wake-up carry the pins".
  - page "042: the panel lists the pins with remove".
- [ ] **Step 2: Run** `python -m unittest test_handoff_extras` and `node tests/page_test.js`. Expected: fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** both. Expected: pass.
- [ ] **Step 5: Commit** "Spec 042: pin a fact; every request of the chat carries it".

### Task 5: Page: Left out, Handoff ready, Copy as brief (FR-1, FR-2, FR-5)

**Files:**
- Modify: `server.py` (`brief_text`, `POST /api/brief`), `web/app.js` (`handoffCard`, panel, `cmdActions`,
  `copyBrief`), `web/app.css`
- Test: `tests/test_handoff_extras.py` (class `BriefTests`), `tests/page_test.js`

**Interfaces:**
- Consumes: `write_note`, `add_to_note`, `/api/handoff/add`, `chat.ready`.
- Produces:
  - `brief_text(chat: dict, note: str) -> str`: Markdown, `# <title>` then `## Goal of the chat` (the title),
    `## Handoff` (note), `## Plan` (`- [status] step`), `## Pinned facts`, `## Notes` (the newest keep_notes
    or the handoff's), `## Last request` (the owner's newest message that is not a `resume` note, word for
    word). Empty sections left out.
  - `POST /api/brief {"chat"}` → 200 `{"text"}` (writes the note with `write_note` when needed, Cancel as for
    Continue), 404, 400 `{"error"}`.
  - Page: `copyBrief()` (notice "Writing the handoff…" with Cancel when the chat has no fresh ready note,
    `copyText`, toast "Copied the brief"); `leftOutList(chat)` inside `handoffCard` ("Left out of the note
    (N)", closed `<details>`, each line with Add, "Add all"); `readyLine(chat)` "Handoff ready" in the Memory
    section when `chat.ready.upto === chat.messages.length`. Copy as brief in the panel's buttons, on the
    handoff card and in `cmdActions`.

- [ ] **Step 1: Failing tests:**
  - `test_the_brief_has_its_headings_and_leaves_out_empty_ones`; `test_the_brief_uses_a_fresh_ready_note`
    (no model request); `test_the_last_request_is_the_owners_words`.
  - page "042: Left out lists the lines with Add and Add all": Add posts the one line, the card redraws from
    the answer.
  - page "042: Copy as brief copies and says so": the text reaches `copyText`, toast "Copied the brief".
  - page "042: Handoff ready shows only for a note that covers the newest message".
- [ ] **Step 2: Run.** Expected: fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** both suites. Expected: pass.
- [ ] **Step 5: Commit** "Spec 042: what the note left out, Handoff ready and Copy as brief".

### Task 6: Settings: Writes handoff notes, Tidy up at night (FR-4, FR-6)

**Files:**
- Modify: `web/index.html` (two rows in the Settings sheet, above Keyboard shortcuts), `web/app.js`
  (`openSettings`, change handlers), `web/app.css`
- Test: `tests/page_test.js`

**Interfaces:**
- Consumes: settings `note_model`, `night_tidy` (Task 2); the model list the page already has (`state.models`,
  only models on this PC).
- Produces: a `<select id="noteModel">` with "The chat's own model" (`""`) and each local chat model; a
  checkbox `id="nightTidy"` "Tidy up long chats at night" with one line under it ("Between 1 and 6 at night,
  when the app and the graphics card are not in use: finishes the memory of long chats and writes their
  handoffs."). Both disabled on the phone ("Changed at the PC."). A change PUTs `/api/settings`.

- [ ] **Step 1: Failing page tests:** "042: the note model list holds only models on this PC";
  "042: changing a setting saves it".
- [ ] **Step 2: Run** `node tests/page_test.js`. Expected: fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: pass.
- [ ] **Step 5: Commit** "Spec 042: Settings choose the note model and the night tidy-up".

### Task 7: Night tidy-up (FR-6)

**Files:**
- Modify: `tidy.py` (`night_open`, `card_quiet`, `Night`), `server.py` (`night_summary`, `night_work`,
  `undo_night`, `Store.put` rule, `/api/night/undo`, `--tidy-now`), `web/app.js` (panel lines, Undo, PUT
  answer)
- Test: `tests/test_handoff_extras.py` (class `NightTests`), `tests/page_test.js`

**Interfaces:**
- Produces:
  - `tidy.NIGHT = (1, 6)`, `IDLE_NIGHT = 1800`, `CARD_BUSY = 15`, `CARD_OTHERS = 500 * 1024 ** 2`,
    `READINGS = 3`, `READING_GAP = 15`.
  - `tidy.night_open(now: datetime, forced: bool) -> bool`: `1 <= now.hour < 6` or `forced`.
  - `tidy.card_quiet(read_use, read_others, sleep) -> bool`: three readings of `read_use()` (GPU use in %,
    `None` without nvidia-smi → False) `READING_GAP` apart, all below `CARD_BUSY`, and `read_others()` (bytes
    of the card's memory held by the biggest program other than Ollama and the Windows desktop) at most
    `CARD_OTHERS`. Readings: `nvidia-smi --query-gpu=utilization.gpu`; others from `background.pc()`'s
    `card_users` without "Windows desktop".
  - `server.night_work(stop) -> list[str]`: the log lines of what it did. In order: `chat_memory.index` of
    every chat that has a summary, a handoff or trimmed steps; `write_note` for chats with a summary that are
    `ready_due`; `night_summary` for chats with a summary, the most messages first. `stop()` (anything asked,
    a reply) is checked before each step. At the end the note model is unloaded.
  - `server.night_summary(chat_id: str, stop) -> bool`: a fresh summary of `messages[:summary.upto]` with
    `SUMMARY_PROMPT` and the note model (not quiet: it may load it at night). It replaces the summary only when
    `kept_facts(new, fact_lines(chat, upto=upto)) > kept_facts(old, same lines)` and the chat file did not
    change meanwhile (same `updated` and message count). Then `night = {"old", "new", "at"}` is kept and
    logged.
  - `Store.put` rule: when stored `night` has not been undone and the page sends the old summary (same text
    and `upto`), the new one is saved instead and `put` returns the summary it kept, which the PUT answer
    carries as `{"ok": true, "summary": ...}`; the page then takes it. After undo (`night.undone`), a page
    sending the night's summary gets the old one back the same way.
  - `undo_night(chat_id) -> dict | None` and `POST /api/night/undo {"chat"}` → 200 `{"summary"}`, 404.
  - `main()`: the loop of Task 3 runs `night_work` once a night (by date), when `night_tidy` is on,
    `night_open`, `idle_seconds() >= IDLE_NIGHT`, no reply, `card_quiet`. `--tidy-now` opens the window
    whatever the hour (for the live check, SC-5).
  - Page: the This chat panel shows "Tidied up last night" (Memory section) with "Undo last night's summary"
    for a chat whose `night.at` is within the last 24 hours and not undone.

- [ ] **Step 1: Failing tests** (fake clock, fake card, fake Ollama):
  - `test_the_window_is_one_to_six_or_forced`.
  - `test_the_card_must_be_quiet_three_times_and_have_no_big_other_program`; `test_no_nvidia_smi_no_tidy_up`.
  - `test_the_tidy_up_runs_once_a_night_when_unused_for_30_minutes`; and not when `night_tidy` is off.
  - `test_the_work_comes_in_order_and_stops_when_asked`: index, ready notes, summaries; `stop` after the first
    step → nothing more.
  - `test_a_fresh_summary_is_kept_only_when_it_keeps_more_facts`; `test_a_chat_that_changed_is_left`.
  - `test_a_stale_page_save_keeps_the_night_summary`; `test_undo_brings_back_the_old_summary`.
  - `test_the_note_model_is_unloaded_at_the_end`.
  - page "042: a PUT answer with a summary replaces the page's"; "042: Tidied up last night with Undo".
- [ ] **Step 2: Run.** Expected: fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** both suites. Expected: pass.
- [ ] **Step 5: Commit** "Spec 042: the night tidy-up, with undo".

### Task 8: Merge two chats (FR-7)

**Files:**
- Modify: `server.py` (`merge_chats`, `POST /api/merge`), `web/app.js` (`mergePicker`, panel button,
  `cmdActions`, `handoffCard` links), `web/index.html` (a picker dialog like the command box), `web/app.css`
- Test: `tests/test_handoff_extras.py` (class `MergeTests`), `tests/page_test.js`

**Interfaces:**
- Consumes: `write_note`, `handoff_outline`, `clean_pins`, `chat_memory._line`.
- Produces:
  - `MERGE_PART = 4000`
  - `merge_chats(a: dict, b: dict, new_id: str, gone=None) -> dict`: `{"chat"}` or `{"error"}`. Both notes by
    `write_note` (kept as each chat's ready note), each cut at `MERGE_PART` at a line end; the note is
    `"From \u201c<A>\u201d:\n<note A>\n\nFrom \u201c<B>\u201d:\n<note B>"`. Handoff: `from` a, `title` A,
    `with = {"id", "title"}` of b, `outline` = both outlines (deduped, capped as `handoff_outline`), `line` =
    a, a's line, b, b's line (each once, at most `LINE_MOST`), notes of both (deduped), no plan, `left_out` from
    both chats' fact lines against the note. Pins of both through `clean_pins`. Title
    `"Continued: <A> + <B>"` (without their own "Continued: "), cut to 180. `kind "continued"`, `parent` a.
  - `POST /api/merge {"chat", "with"}` → 200 `{"chat"}`; 404 either missing; 400 the same chat or an error.
    Copies the chat folders of both.
  - `clean_handoff` keeps `with`. The handoff card shows both chats ("Open" for each).
  - Page: "Continue with another chat…" in the panel's buttons and `cmdActions`; a picker (search box, other
    chats newest first, not this one); progress and Cancel as Continue.

- [ ] **Step 1: Failing tests:**
  - `test_a_merged_chat_has_both_notes_pins_and_notes_and_no_plan`; title and its cut.
  - `test_recall_in_a_merged_chat_finds_a_line_of_each` (SC-6): `recall` finds an exact line of each chat.
  - `test_a_merged_chat_is_private_when_either_is` (outlines of both); `test_both_from_one_chat_keep_it_once`.
  - `test_merging_a_chat_with_itself_is_refused`.
  - page "042: the picker lists the other chats newest first and searches"; "042: merging opens the new chat".
- [ ] **Step 2: Run.** Expected: fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** both suites. Expected: pass.
- [ ] **Step 5: Commit** "Spec 042: continue with another chat (merge two)".

### Task 9: Version, checks, the note model from the bench

- [ ] `APP_VERSION` and `PAGE_VERSION` "42", `APP_DATE` the build day; full suite; private-word scan of the
  branch's diff (0 findings). Commit "Spec 042: version 42".
- [ ] Final review of the whole branch by a fresh reviewer (most capable model), with this Review Focus.
- [ ] Browser check on a test copy (`server.py --no-open --port 8771 --data-dir <scratch>`, Ollama blocked):
  Stories 1, 3, 5 and 7 with made-up chats.
- [ ] Bench (only when the owner is not using the app; each run unloads their model): `cmbench handoff` gets
  the left-out check (lines listed as left out whose names are all in the note: must be 0, SC-1) and is run
  with each local chat model on the small and large chats. The best by answered right, then facts in the note,
  then time, is set as `model_roles.notes` in the owner's settings (SC-4); the table goes in the bench README.
- [ ] Live SC-3 and SC-5 on a test copy (own data folder, `--tidy-now`), when the owner is not using the app.
