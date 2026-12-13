# Spec 040: Recall in super long chats — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The chat's memory finds facts in a long chat as well as in a short one, and a chat summarised many times keeps every earlier summary as a chapter.

**Architecture:** Four changes in `chat_memory.py` (context in front of what is searched, one copy of a text, a word share that ignores far-off rare words, "continue" searching only open items); chapters kept by the page (`web/budget.js` helpers, used by `web/app.js`), kept by the server's save and fork (`server.py`), and used by the memory (`chat_memory.py`: chapter passages, a chapter list in the model's instructions).

**Tech Stack:** Python 3.11 standard library, vanilla JavaScript, bge-m3 through Ollama (unchanged). Tests: `unittest`, `node tests/page_test.js`, `node tests/budget_test.js`.

**Spec:** `specs/040-recall-long-chats/spec.md`

## Global Constraints

- No new model, download or library; bge-m3 stays on the processor (`"num_gpu": 0`); nothing leaves the PC.
- Work in a git worktree of `~\ollama-chat` at `~\ollama-chat-040`, branch `040-recall-long-chats` from `7f85d09`; copy `specs/040-recall-long-chats/` into it (it is untracked in the main checkout). The main checkout is not touched: the slim Coder session's tests import it. Before anything is merged into it, message session `local_6ac1f1ec-39e4-4ed5-ba9c-e1366458eeef` and wait until it says its check-3 runs are done.
- No commit, merge or push without the owner's yes (the owner's standing rule); a task ends with its tests green and a ledger line, not a commit.
- The owner's chats are read only, by scripts in a private folder outside the repository; no chat text goes into the repository, the spec or a commit message.
- Live model tests only when the owner is not using the app (`ollama ps` shows no owner model, the newest file in `~/ollama-chat/chats` is older than 5 minutes, no Established connection on port 8770, no game on the graphics card) and the slim session is not using the graphics card.
- What the model is shown of a passage (`text`) never changes; context goes only into what is searched (`find`) and given numbers.
- A chat that fits its model's room costs nothing new (no numbers are made for it).
- Measured bars (spec): long chat at least 18 of 24 found (14 now); test chat alone at least 18; sum 0, dune 0, ssh at most 3 passages; spec 039's seven unrelated real-chat messages bring back nothing; at most 0.5 s per message; chapters at least 5 of 6 found and at least 5 of 6 right live per model; rounds 1 and 2 live: round 1 12 of 12, round 2 Gemma ≥ 14, Qwen4 ≥ 15, bonsai ≥ 15 of 16, nothing made up.
- Version 40 when it ships (`APP_VERSION` in `server.py`, `PAGE_VERSION` in `web/app.js`, `APP_DATE`).

## Review Focus

1. A chat saved by version 39 (no `chapters`, old passage keys): it opens, its numbers are made again in the background, and nothing breaks while they are missing (words only).
2. Edit or Try again at a message before the first chapter's end: every chapter and the summary go, and nothing points past the chat's end.
3. Chapters arriving malformed or overlapping at the server (a hand-edited file, an old page): dropped, never a failed save.
4. A chat whose open items are empty and the owner says "continue": nothing brought back, not the old "continue" messages.
5. Two copies of the same text where the newer one is in the part the model still sees: the older hidden copy is not brought back as if it were news.

---

### Task 1: Worktree, private probes, baseline

**Files:**
- Create: `<probe folder>\long_probe.py`, `<probe folder>\real_probe.py` (private)

- [ ] **Step 1:** Create the worktree and branch as in Global Constraints; copy `specs/040-recall-long-chats/` into it. Run the app's tests there: `python -m unittest discover -s tests`, `node tests/page_test.js`, `node tests/budget_test.js`. Expected: all pass (462 / 32 / 16 at 7f85d09).
- [ ] **Step 2:** Copy the scratchpad probe `long_probe.py` (spec's measurement) to `<probe folder>\` with `APP` read from the environment (`RECALL_APP`, default the worktree) and its vectors in `<probe folder>\data\<mode>`. Write `real_probe.py`: the owner's 187-message chat (`0892d70bf8e90a95`), its 11 answerable questions and 7 others from spec 039 (`continue`, `ok go on`, `thanks, great work`, `yes do it`, the weather, the poem, the invoice mail), printing per question the passages brought back; result: answerable found, others with any passage.
- [ ] **Step 3:** Run both on the unchanged worktree. Expected: long 14/24, small 18/24, sum 0, dune 0, ssh 3; real chat 9/11 and 0 of 7. Record in the ledger.

### Task 2: Context in front of every piece

**Files:**
- Modify: `chat_memory.py` (`passages`, near lines 144-168)
- Test: `tests/test_chat_memory.py` (new class `ContextTests`)

**Interfaces:**
- Produces: `CONTEXT_CHARS = 150`; `passages(chat)` unchanged in shape; `find` = context + piece; `text` = piece.

- [ ] **Step 1: Tests first**
  - `test_a_reply_carries_the_message_it_answers`: in `long_chat()`, every passage of the reply "The server listens on port 8443..." has `find` starting with `"Reply to: Read the server settings and the log\n"`; its `text` does not.
  - `test_a_later_piece_of_a_result_carries_the_start_of_the_result`: a result `"File: C:/app/server.ini\n; file server of the shop\n" + 3,000 characters`: every piece after the first has `"File: C:/app/server.ini"` and `"; file server of the shop"` in `find`, after the `read_file: ...` lead; the first piece's `find` is the lead plus the piece, as now.
  - `test_a_later_piece_of_a_long_message_carries_its_first_line`.
  - `test_context_is_never_longer_than_its_limit`: a reply to a 2,000-character message: the context part is at most `CONTEXT_CHARS` characters plus `"Reply to: "` and the line end.
  - `test_the_note_to_carry_on_is_not_a_message_answered`: a reply after a `resume: True` user message carries the owner's message before it.
  - `test_numbers_made_by_version_39_are_made_again` (Review Focus 1): vectors saved under the old keys (lead + piece, no context); `index` drops them and makes the new ones; `auto` before that run still answers by words.
- [ ] **Step 2:** Run `python -m unittest discover -s tests -p "test_chat_memory.py"`. Expected: the five new tests fail.
- [ ] **Step 3:** In `passages`: the owner's last message that is not a `resume` note, whitespace collapsed, first `CONTEXT_CHARS`, before every piece of a reply (`"Reply to: ...\n"`); the first two non-empty lines of a result (together at most `CONTEXT_CHARS`) after its lead, on every piece but the first; a long message's first line on its later pieces. Attached documents as now.
- [ ] **Step 4:** Run the whole Python suite. Expected: all pass (older tests that compare a `find` or a key are brought in line only where the context is the reason).

### Task 3: One copy of a text

**Files:**
- Modify: `chat_memory.py` (`_looked_in`)
- Test: `tests/test_chat_memory.py`

- [ ] **Step 1: Tests first**
  - `test_the_same_text_counts_once_the_newest`: the same 1,500-character result in step 1 and step 5 (both hidden): `_looked_in` pool holds its pieces once, with the step 5 message's `n`; `counts` for a word of it is 1 per piece, not 2.
  - `test_a_copy_still_seen_hides_the_older_one`: the newer copy is not hidden (`hidden_only=True`): the older hidden copy is not in the pool either (Review Focus 5).
- [ ] **Step 2:** Run. Expected: both fail.
- [ ] **Step 3:** `_looked_in`: passages keyed by `" ".join(text.split())`; the one with the largest `n` stays; when that one is not hidden and `hidden_only`, the text is left out.
- [ ] **Step 4:** Run the whole Python suite. Expected: pass.

### Task 4: The word share does not fall because the chat is long

**Files:**
- Modify: `chat_memory.py` (`_ranked`)
- Test: `tests/test_chat_memory.py`

**Interfaces:**
- Produces: `NEIGHBOURS = 40`: the passages closest by meaning whose words decide which of the question's words count.

- [ ] **Step 1: Tests first**, calling `_ranked` with hand-made unit vectors (no fake search model):
  - `test_rare_words_far_away_do_not_count_against_a_passage`: question "What is the biggest file someone can send to the file server?"; passage A `"max_upload_mb = 250"` with lead `"read_file: server.ini\nFile: server.ini\n; file server of the shop"` at meaning 0.58; 60 passages each with one of "biggest", "someone", "send" at meaning 0.05. With `NEIGHBOURS` patched to 5: A's `words` is 1.0 and `fits(A)` is True. Without numbers (`q=None`): A's `words` is as before (the far words count).
  - `test_a_name_far_away_still_marks_its_passage`: a question naming `archive13`, held by one passage at meaning 0.1: that passage is `named`.
- [ ] **Step 2:** Run. Expected: the first fails (`words` about 0.2).
- [ ] **Step 3:** In `_ranked`, when `q` is given: the `NEIGHBOURS` passages with the highest meaning; `known` keeps only the question's words that are in at least one of them; `names` are worked out from all the question's words, as now.
- [ ] **Step 4:** Run the whole Python suite. Expected: pass.

### Task 5: "Continue" looks only for what is still open

**Files:**
- Modify: `chat_memory.py` (`auto`)
- Test: `tests/test_chat_memory.py`

- [ ] **Step 1: Tests first**
  - `test_continue_does_not_bring_back_earlier_continues`: a hidden part with user messages "continue" and "go ahead" and a summary whose "Still open:" names the handover note with port 8443; `auto(id, "Continue with what is left to do.")` holds no passage whose `text` is "continue" or "go ahead", and holds 8443.
  - `test_continue_with_nothing_open_brings_nothing` (Review Focus 4): same chat, summary without "Still open:": `count` 0.
- [ ] **Step 2:** Run. Expected: the first fails.
- [ ] **Step 3:** In `auto`: when `going_on(text)`, the queries are the open items only.
- [ ] **Step 4:** Run the whole Python suite. Expected: pass.

### Task 6: Chapters kept by the page, shown in the summary line

**Files:**
- Modify: `web/budget.js` (new `keepChapter`, `cutSummary`, exported), `web/app.js` (`compactChat` near 5340, Edit's resend near 3014, `regenerate` near 5544, `summaryDivider` near 5390 and its call near 4537)
- Test: `tests/budget_test.js`, `tests/page_test.js` (add `"summaryDivider"` to `FUNCTIONS`)

**Interfaces:**
- Produces: `chat.chapters`: `[{text: string, from: int, upto: int}]`, oldest first, `from` = the chapter before's `upto` (0 for the first). `Budget.keepChapter(chat)`: before a new summary replaces `chat.summary`, pushes it as a chapter. `Budget.cutSummary(chat, limit) -> boolean`: drops chapters with `upto > limit`; if `chat.summary.upto > limit`, drops it and makes the newest remaining chapter the summary (`{text, upto}`, taken out of `chapters`); true when the summary changed. `summaryDivider(summary, chapters)`.

- [ ] **Step 1: Tests first**
  - budget: `keepChapter` on a chat with summary `{text:"S1", upto:10}` and no chapters gives `chapters = [{text:"S1", from:0, upto:10}]`; again with summary `{text:"S2", upto:25}` gives a second `{text:"S2", from:10, upto:25}`; without a summary it changes nothing.
  - budget: `cutSummary(chat, 30)` with summary upto 40 and chapters upto 10 and 25: summary becomes `{text:"S2", upto:25}`, chapters `[{S1, 0, 10}]`, returns true; `cutSummary(chat, 5)`: no summary, no chapters (Review Focus 2); `cutSummary(chat, 50)`: nothing changes, false.
  - page: two summaries in a row (the existing `summaries()` stand-in) leave one chapter holding the first summary's text.
  - page: `regenerate` on `stoppedTask()` with a chapter `{text:"Summary of the older questions", from:0, upto:10}` and a summary up to 16: the summary becomes the chapter's text with `upto` 10, no chapters left, and every request still has the owner's task.
  - page: `summaryDivider({text:"S3"}, [{S1,0,10},{S2,10,25}])`: its summary line reads `"Earlier part summarised for the model · 2 earlier parts · show summary"`; opened, it holds "S3", then "Messages 1–10" with "S1" and "Messages 11–25" with "S2", newest first after the summary; with no chapters the line is as now.
- [ ] **Step 2:** Run `node tests/budget_test.js` and `node tests/page_test.js`. Expected: the new tests fail.
- [ ] **Step 3:** Write the two helpers; `compactChat` calls `Budget.keepChapter(chat)` right before `chat.summary = {...}`; Edit's resend and `regenerate` call `Budget.cutSummary(chat, at)` / `Budget.cutSummary(chat, last)` where they delete the summary now (their recount stays, on the returned true); `summaryDivider` as in the tests, same classes as now.
- [ ] **Step 4:** Run both node tests and the Python suite (`test_budget.py` runs budget_test). Expected: pass.

### Task 7: Chapters kept by the server

**Files:**
- Modify: `server.py` (`clean_chat` near 1293, `fork_chat` near 1338)
- Test: `tests/test_fork.py`, `tests/test_chat_memory.py` (class `ChapterSaveTests`)

**Interfaces:**
- Produces: `MAX_CHAPTERS = 200`; `clean_chapters(chapters, summary_upto: int, n: int) -> list`.

- [ ] **Step 1: Tests first**
  - `clean_chat` keeps `chapters` that are in order, each `0 <= from < upto <= summary upto`, `from` equal to the chapter before's `upto`, text non-empty (cut at `SUMMARY_CHARS`); drops the whole list when one overlaps or points past the chat (Review Focus 3), and when there is no summary; never fails the save.
  - `fork_chat` with `upto` before the summary's end and after a chapter's: the fork's summary is that newest chapter, its chapters the ones before it; a fork after the summary keeps all.
- [ ] **Step 2:** Run. Expected: fail.
- [ ] **Step 3:** Write `clean_chapters`; `clean_chat` sets `out["chapters"]` when it returns any; `fork_chat` uses the same rule as `Budget.cutSummary`.
- [ ] **Step 4:** Run the Python suite. Expected: pass.

### Task 8: Chapters in the chat's memory and the model's instructions

**Files:**
- Modify: `chat_memory.py` (`passages`, `_lines`, new `chapter_list`), `server.py` (`chat_payload` near 995)
- Test: `tests/test_chat_memory.py` (class `ChapterTests`)

**Interfaces:**
- Consumes: `chat["chapters"]` (Task 6/7 shape).
- Produces: chapter passages `{"step": 0, "hidden": True, "n": from, "near": [], "head": "Earlier part 1 (messages 1–10, steps 1–4), as summarised then"}`; `CHAPTER_LINES = 20`, `CHAPTER_CHARS = 1500`; `chapter_list(chat_id: str) -> str`.

- [ ] **Step 1: Tests first**
  - every piece of each chapter's text is a hidden passage with that head (steps from the tool messages in `[from, upto)`; "no steps" when none), its `find` starting with the head;
  - `auto` brings back a chapter's passage for a question about a decision written only in that chapter's text;
  - `recall({"query": ...})` finds a chapter's line as an exact line, under the same head;
  - `chapter_list`: one line per chapter, `"Part 1, messages 1–10, steps 1–4: <the owner's first message in it, first 70 characters>"`, under the heading `"Parts of this chat that were summarised before (each one's summary is saved: recall finds it by its words):"`; with 25 chapters only the newest 20 and `"(and 5 older parts)"`; never longer than `CHAPTER_CHARS`; `""` without chapters;
  - `chat_payload` for a chat with chapters and the recall tool: the system prompt holds the chapter list after the step list; the same text for two requests in a row; none for a model without the recall tool.
- [ ] **Step 2:** Run. Expected: fail.
- [ ] **Step 3:** Write them; `chat_payload` adds `chat_memory.chapter_list(data.get("chat"))` to `memory` where `step_list` is added.
- [ ] **Step 4:** Run the Python suite, page and budget tests. Expected: pass.

### Task 9: Measure against the bars

- [ ] **Step 1:** Run `long_probe.py small`, `long_probe.py long` and `real_probe.py` against the worktree (vectors are made again: new keys). Expected: long ≥ 18/24, small ≥ 18/24, sum 0, dune 0, ssh ≤ 3, real chat 0 of 7 and ≥ 9/11, ≤ 0.5 s per message.
- [ ] **Step 2:** If a bar is missed: find the cause per question (the `diag.py` way: top passages with meaning, words, mass), change one thing, test-first, run again; each change a ledger Ruling. Near copies (spec item 4) only if copies still fill the top places.
- [ ] **Step 3:** Write a chapters test chat `<probe folder>\chapters-chat.json`: three parts about different work (a printer set-up, a price list, a website move), each summarised by Qwen4 through `/api/compact` as the app does, with its own decision and outcome; six questions about the earlier parts with their checks in `<probe folder>\chap040.py` (built like the slim session's `mem039.py`, `APP` from `RECALL_APP`). Run its automatic-lookup part. Expected: ≥ 5 of 6 found.

### Task 10: Live

- [ ] **Step 1:** When idle (Global Constraints): `chap040.py` live with Gemma, Qwen4 (`qwen4-uncensored:35b`) and bonsai. Expected: ≥ 5 of 6 right each, nothing made up.
- [ ] **Step 2:** A copy of `mem039.py` pointed at the worktree (`RECALL_APP`), rounds 1 and 2 with the three models. Expected: the bars in Global Constraints.
- [ ] **Step 3:** If a model misses a bar: the misses' requests read back from the results file; a cause in the app is fixed test-first and the run repeated once; a model's own error is recorded, not fixed.

### Task 11: Version, spec, review, owner

- [ ] **Step 1:** `APP_VERSION = "40"`, `PAGE_VERSION = "40"`, `APP_DATE` today; `python -m unittest discover -s tests` (test_warm checks they match).
- [ ] **Step 2:** Spec 040 gets "Verified": the numbers of Tasks 9 and 10, no chat text.
- [ ] **Step 3:** Final review by a fresh reviewer (most capable model) over the worktree's diff against `7f85d09`, with this plan's Review Focus and the ledger's Rulings; one fix pass for Critical and Important findings, each test-first.
- [ ] **Step 4:** Tell the owner the results, and ask for the yes to commit on the branch, merge into main (after the slim session says it is done), push, restart the app (when idle). The public chat-recall copy is a separate question.
