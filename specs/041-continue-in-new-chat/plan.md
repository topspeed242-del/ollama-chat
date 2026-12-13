# Continue in a new chat, with a handoff: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** A "Continue in a new chat" action that writes a handoff note with a model on this PC, opens a new
chat that starts from it (and carries on by itself when the old chat stopped mid-task), and lets recall reach
the old chat.

**Architecture:** The server writes the note from the saved chat (the same piece-by-piece loop as the summary,
with its own request), and makes the new chat with a `handoff` field: the note, where it came from, the old
chat's outline (privacy standing and links), the model's notes and an open plan. The `handoff` field is fixed
when the chat is made: a later save keeps the stored one. Each reply request carries the handoff (like the
summary), so the note goes into the instructions and its outline into every privacy decision. chat_memory
treats the chats a chat was continued from as hidden passages of it.

**Tech Stack:** Python 3 standard library (server.py, chat_memory.py, agent_tools.py), plain JavaScript
(web/app.js, web/budget.js), unittest, node test scripts.

**Spec:** specs/041-continue-in-new-chat/spec.md (approved by the owner 13 Dec 2026: "Yes, build 041").

## Global Constraints

- No text from the owner's chats in the repo, tests, specs or commit messages. Test chats are made up.
- The handoff is never written by a cloud model (FR-3). A chat whose standing is private stays private (FR-8).
- The old chat's saved file does not change (SC-5): links to the new chat are worked out from the chat list.
- Look: the app's beige and teal, nothing colourful (owner's design preference).
- `APP_VERSION` in server.py and `PAGE_VERSION` in web/app.js become "41" (spec 038).
- Tests: `python -m unittest discover -s tests` (runs the node tests too). In this worktree,
  `test_the_instructions_stay_short` fails by 8 characters only because the folder path is longer; that one
  failure is expected here and nowhere else.

## Review Focus

1. The page saves the old chat while the note is being written: the server reads the chat from disk once, at
   the start, and the old file is never written by this. (Task 1 test: the old file's bytes are unchanged.)
2. A continued chat that grows long and is summarised: the summary request does not carry the handoff, and
   the handoff note stays in the instructions. (Task 4 test.)
3. The old chat is deleted later: recall in the new chat gives no error, and the new chat keeps its private
   standing because the outline is stored in it. (Tasks 2 and 3 tests.)
4. A very long old chat: the outline is capped at `HANDOFF_OUTLINE` entries, and every entry that carries
   standing (a private step, a web step, an attachment, a link) is kept first. (Task 1 test.)
5. A continued chat continued again: the earlier handoff's outline and note go into the new one, and recall
   follows the line, stopping at a loop or at 10 chats. (Tasks 1 and 3 tests.)

---

### Task 1: Server: writing the handoff and making the new chat

**Files:**
- Modify: `server.py` (compact → shared loop; new prompt, helpers, `/api/continue`; clean_chat; Store.put)
- Test: `tests/test_continue.py` (new)

**Interfaces:**
- Produces:
  - `HANDOFF_PROMPT: str`, `HANDOFF_OUTLINE = 3000`, `HANDOFF_CHARS = 6000`
  - `_summarise(lines: list[str], model: str, before: str, prompt: str, gone=None) -> dict`:
    `{"summary", "model"}` or `{"error"}`. `compact()` becomes a thin caller (same results as today).
  - `handoff_outline(chat: dict) -> list[dict]`: entries `{"role": "tool", "tool_name", "ok", "allowed",
    "private"?, "label", "content"}` and `{"role": "user", "attached", "images", "content"}`. A web_search's
    content is only its result links as `"   https://…"` lines. A user message's content is only its links.
    A stopped CLOUD_CLOSED step keeps `"Output so far:"`. Assistant messages are left out. The old chat's own
    `handoff.outline` comes first.
  - `carries_on(chat: dict) -> bool`: the last message is not a finished answer (role is not assistant, or
    it has tool_calls, or it is `stopped`), or the newest plan has a step that is not "done".
  - `continue_chat(source: dict, new_id: str, gone=None) -> dict`: `{"chat": dict, "carry_on": bool}` or
    `{"error": str}`.
  - `clean_handoff(h) -> dict | None`, used by clean_chat for `kind: "continued"` chats.
  - `POST /api/continue {"chat": id}` → 200 `{"chat", "carry_on"}`, 404 chat not found, 400 `{"error"}`.

- [ ] **Step 1: Write the failing tests** in `tests/test_continue.py` (class `HandoffTests(Base)`, made-up
  chat `OLD` with: a user message with a link, a read_file step, a web_search step whose result has two
  `   https://` lines, an attached file, a plan step with one "todo", keep_notes notes, and a summary up to 2):
  - `test_the_outline_keeps_the_standing`: `chat_kind(handoff_outline(OLD)) == (True, True)`;
    `allowed_links(...)` holds the owner's link and both result links; no entry holds the read file's text.
  - `test_the_outline_is_capped_keeping_the_standing`: 5,000 plain messages plus one read_file step at the
    start → `len == HANDOFF_OUTLINE` and the read_file entry is in it.
  - `test_a_continued_chat_is_made` (Ollama mocked to answer "NOTE"): title `"Continued: Plan a trip"`,
    `kind == "continued"`, `parent == OLD["id"]`, same model, `messages == []`, `handoff["text"] == "NOTE"`,
    `handoff["from"]`, `handoff["title"]`, `handoff["notes"]`, `handoff["plan"]` (the open plan).
    `"Continued: Continued: x"` is not made from `"Continued: x"`.
  - `test_the_note_reads_the_summary_and_what_came_after`: the request to the model carries the summary as
    "Summary so far" and only the messages after `upto`; for a chat with a handoff, its note comes first.
  - `test_written_on_this_pc`: a chat whose model is the cloud model is handed over by the everyday model.
  - `test_carry_on`: True for a last step result, for `tool_calls`, for `stopped`, for an unanswered owner
    message, and for an open plan; False for a finished answer with no open plan.
  - `test_failure_and_cancel_make_nothing`: Ollama raising → `{"error"}`; `gone` returning True → `{"error"}`;
    the endpoint then makes no file.
  - `test_the_endpoint_saves_links_folders_and_leaves_the_old_file`: POST `/api/continue` saves the chat,
    lists it with `kind`/`parent`, copies the chat folders, returns `carry_on`, and the old file's bytes are
    the same as before.
  - `test_a_save_keeps_the_handoff`: `STORE.put` of the new chat without `handoff`, or with another outline,
    keeps the stored handoff.
- [ ] **Step 2: Run** `python -m unittest tests.test_continue -v`. Expected: errors, the new names do not exist.
- [ ] **Step 3: Implement.** `HANDOFF_PROMPT` asks for the headings of FR-3 (Goal; Facts and decisions; Files
  and links; Done so far; Where it stopped; Next step, with the owner's last request word for word; How the
  user wants answers), at most about 600 words, exact names, nothing guessed. The lines are made from the
  saved messages as `compact()` makes them; the `before` text is the old handoff note plus the summary (if
  `summary.upto` > 0), and only messages from `upto` on are read. A cloud or missing model falls back to the
  everyday model, as in `compact()`. `gone` is checked before each piece. `Store.put` keeps a stored
  `handoff` when the chat on disk has one, and starts indexing a chat that has a handoff.
- [ ] **Step 4: Run** the same command. Expected: all pass.
- [ ] **Step 5: Commit** "Spec 041: the server writes a handoff and makes the continued chat".

### Task 2: Server: the handoff in every reply

**Files:**
- Modify: `server.py` (`handoff_part`, `handoff_note`, `chat_payload`)
- Test: `tests/test_continue.py`

**Interfaces:**
- Consumes: the `handoff` field from Task 1, sent by the page as `body.handoff` (`{text, title, outline,
  notes, plan}`).
- Produces: `handoff_part(h) -> {"text", "title", "outline", "notes", "plan"}` (anything malformed ignored;
  outline cleaned like `earlier_part`, plus `content` up to 200 characters);
  `handoff_note(part) -> str` starting `"\n\nThis chat continues an earlier chat"` with the note, and the open
  plan as `- [done]` / `- [todo]` lines.

- [ ] **Step 1: Failing tests:**
  - `test_a_reply_gets_the_handoff`: the system message holds the note and the plan lines;
    `fixed_tokens(payload)` counts them (they are the app's own part).
  - `test_the_handoff_keeps_private_chats_off_the_cloud` (SC-6): a cloud model, `keep_private` on, a handoff
    whose outline has a read_file step → `Refused`. The same chat with no handoff is not refused.
  - `test_the_notes_come_from_the_handoff_until_there_are_newer`: no summary notes → the handoff's notes are in
    the instructions.
- [ ] **Step 2: Run** `python -m unittest tests.test_continue -v`. Expected: the three fail.
- [ ] **Step 3: Implement.** `history = part["outline"] + earlier["outline"] + data["messages"]`; the note
  goes before `summary_note(...)` in both the tools branch and the plain branch (cloud chats too: the refusal
  above has already seen the outline); `notes_note(earlier["notes"] or part["notes"])`.
- [ ] **Step 4: Run.** Expected: pass.
- [ ] **Step 5: Commit** "Spec 041: each reply in a continued chat reads the handoff".

### Task 3: Recall reaches the chats it was continued from

**Files:**
- Modify: `chat_memory.py`
- Test: `tests/test_continue.py` (class `RecallLineTests`)

**Interfaces:**
- Produces: `LINE_MOST = 10`; `_line(chat) -> list[dict]` (the earlier chats, newest first, loaded with
  `_chat`, stopping at a missing chat, a loop or `LINE_MOST`). Their passages join `_looked_in` with
  `hidden: True`, `"chat": <their id>`, the head starting `Earlier chat “<title>”, `, `n` lowered by
  `1_000_000 * depth` and `chapter` lowered by `10_000 * depth` (older sorts first, no clash with this
  chat's numbers). `_lines` (exact lines) also looks in them, with the same head.
- Steps of an earlier chat never count as this chat's steps: `_shown` lists only this chat's steps and limits
  pieces per `(chat, step)`; `auto` follows `near` only within the same chat.

- [ ] **Step 1: Failing tests** (two saved made-up chats: an old one whose read_file result holds
  `listen_port = 8443`, and a new one continued from it):
  - `test_recall_finds_it_in_the_earlier_chat`: `recall({"query": "8443"}, new_id)["content"]` holds
    `listen_port = 8443` and `Earlier chat “`.
  - `test_the_automatic_lookup_reaches_back`: `auto(new_id, "Which port did the server listen on?")` (vectors
    mocked off) brings back the line.
  - `test_index_covers_the_earlier_chat`: `index(new_id)` embeds the old chat's passages (embed mocked; the
    count is above 0), and keys already in the old chat's file are not embedded again.
  - `test_a_deleted_earlier_chat_is_no_error`: old chat removed → recall says nothing was found, no exception.
  - `test_the_line_stops_at_a_loop`: two chats that name each other → `_line` returns one chat.
  - `test_steps_stay_apart`: `recall({"step": 1}, new_id)` does not give the old chat's step.
- [ ] **Step 2: Run** `python -m unittest tests.test_continue -v`. Expected: the new tests fail.
- [ ] **Step 3: Implement.** `index()` wants this chat's hidden passages plus every passage of the line,
  and takes a vector from an earlier chat's saved file before working one out.
- [ ] **Step 4: Run**, then `python -m unittest tests.test_chat_memory`. Expected: all pass.
- [ ] **Step 5: Commit** "Spec 041: recall reaches the chat a chat was continued from".

### Task 4: Page: the handoff in requests, links, plan and room

**Files:**
- Modify: `web/app.js` (`handoffPart`, both request builders, `linkContext`, `newestPlan`)
- Test: `tests/page_test.js`

**Interfaces:**
- Produces: `handoffPart(chat) -> {text, title, outline, notes, plan} | null`. `linkContext(chat, all)`
  starts with the handoff outline, and when `all` also gives `{role: "tool", tool_name: "handoff", ok: true,
  allowed: false, content: <note>}` so a free cloud question cannot copy from it. `newestPlan(chat)` returns
  `chat.handoff.plan` when it reaches the start of the messages without an owner's message.

- [ ] **Step 1: Failing page tests:**
  - "041: a continued chat's reply carries the handoff": the request body has `handoff.text` and
    `handoff.outline`.
  - "041: the summary of a continued chat does not carry the handoff": the `/api/compact` body has no
    `handoff`, and the note is not among its messages.
  - "041: links and plan reach back": `linkContext` starts with the outline entries, and `newestPlan` gives the
    handoff's plan before any owner's message, `null` after one.
- [ ] **Step 2: Run** `node tests/page_test.js`. Expected: the three fail.
- [ ] **Step 3: Implement** (add the new functions to the harness lists in page_test.js as needed).
- [ ] **Step 4: Run.** Expected: all pass.
- [ ] **Step 5: Commit** "Spec 041: the page sends the handoff with each reply".

### Task 5: Page: the button, the progress, the card and carrying on

**Files:**
- Modify: `web/app.js`, `web/app.css`, `server.py` (version), `web/app.js` (version)
- Test: `tests/page_test.js`

**Interfaces:**
- Consumes: `POST /api/continue` (Task 1), `startReply`, `openChat`, `loadChats`, `saveChat`, `showNotice`.
- Produces: `continueChat()`; `handoffCard(chat)`; `continuedLine(chat)`; the hidden note
  `CARRY_ON_NOTE = "[This chat continues an earlier one. Carry on with the task from the handoff: do not repeat
  steps that are already done.]"` pushed as `{role: "user", mid: true, resume: true}`.

- [ ] **Step 1: Failing page tests:**
  - "041: not during a reply": `state.busy` → a toast that says to wait or press Stop; no `/api/continue` call.
  - "041: an empty chat has nothing to hand over": toast "Nothing to hand over yet"; no call.
  - "041: continued and carrying on": the chat is saved first, `/api/continue` gets its id, the new chat opens,
    the draft moves to the new box unsent, and with `carry_on` a reply starts whose last message is the
    hidden note.
  - "041: waits when the old chat was finished": with `carry_on: false`, no reply starts.
  - "041: cancel and failure change nothing": Cancel aborts the request and nothing opens; an error shows its
    reason in a toast and the old chat stays open.
  - "041: ready while the owner is elsewhere": the owner opened another chat while it ran → no switch, a toast
    "The continued chat is ready" with Open.
- [ ] **Step 2: Run** `node tests/page_test.js`. Expected: the new tests fail.
- [ ] **Step 3: Implement.**
  - The button: in the panel's buttons ("Continue in new chat", icon `branch`), in the Memory section from
    70% with one line ("A fresh chat that starts from a handoff of this one."), on the "long, could not be
    summarised" and "memory is full" notices (`showNotice` action), and in `cmdActions`.
  - The progress: a notice "Writing the handoff…" with Cancel.
  - The card: at the top of a continued chat, folded by default, "Carried over from “<title>”", with Open the
    original and Carry on. It replaces the fork line for this kind.
  - The old chat's line: after its last message, "Continued in “<title>”" with Open, for each continued
    chat in the list whose parent is this chat. The branches section names them "Continued in".
  - The version becomes "41".
- [ ] **Step 4: Run** `node tests/page_test.js`, then the full suite. Expected: all pass, apart from the
  path-length test in this worktree.
- [ ] **Step 5: Commit** "Spec 041: Continue in a new chat; version 41".

### Task 6: Checks

- [ ] Full suite; private-word scan of the branch's diff and the spec folder (0 findings).
- [ ] Look at it in the browser on a test copy (`server.py --no-open --port 8771 --data-dir <scratch>`)
  with a made-up chat, only when the owner is not using the app, because opening a chat can load a model.
- [ ] Final review of the whole branch by a fresh reviewer.
- [ ] Live checks SC-1 to SC-3 only with the owner's yes (they unload the owner's model).
- [ ] FR-10 (the handoff as its own line in the memory breakdown) lands when the 40.2 breakdown is merged:
  `memoryParts` gets a "Handoff from the earlier chat" row from a `handoff` part.
