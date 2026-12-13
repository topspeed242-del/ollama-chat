# Spec 040: Recall that holds up in super long chats

The owner, 13 Dec 2026, after spec 039: "So if the chat is super long and was compressed many times still recall
will keep the chat intact?" Then: "optimize recall again make it more effective in super long chats make improve
the indexing or improve the logic to handle super long chats or you can check the chunks can be improved
further". Of the three ways shown (below), the owner asked for a recommendation and chose it: "yes go with B".

## What was there

Spec 039 cuts every saved chat into passages of 1,000 characters (120 shared with the next). A piece of a step's
result carries what the step was asked (`tool_name: purpose | command | path ...`) in front of it, in the text
that is searched (`find`); a reply, the owner's message and attached documents carry nothing of the kind. The
passages the model no longer sees get bge-m3 numbers (on the processor), and every message of the owner is
looked up (`auto`): meaning plus the question's rare words, and a passage is brought back only if it `fits`
(absolute bars on meaning, on the share of the question's word weight the passage holds, and names). The
`recall` tool finds exact lines and passages, or a step's whole result. When the chat is summarised again,
the page asks for one new summary of the old summary plus the newer messages, and the old one is thrown away
(`compactChat` in `web/app.js`): only the newest summary is kept. The model's list of earlier steps shows only
the newest 120 (`OUTLINE_STEPS`).

## Measured (13 Dec 2026)

A long chat was put together on this PC, read only and never saved: all of the owner's saved chats (593
messages) followed by the spec 039 test chat (45 messages), its summary line moved so that 1,246 passages are
hidden. The same questions as spec 039's rounds 1 and 2 were asked of the automatic lookup only (no chat model).

| | Test chat alone | Inside the long chat |
|---|---|---|
| Facts found by the automatic lookup (24 that can be answered) | 18 | 14 |
| Unrelated questions (sum, ssh, dune) bringing back the test chat | 0 | 0 |
| Time per message | 0.1 s | 0.2 s |
| First indexing (background, processor) | 9 s | 183 s |

Search time is no problem: on made-up chats it was 0.4 s per message at 3,200 messages (4 MB of text) and 1.7 s
at 12,700 messages. Accuracy is. Why the four were lost, and why right passages sank (rank 2 to 30 for the Arabic
question about the port, 5 to 97 for the one with typos):

1. **The word share falls as the chat grows.** Only the question's words that occur somewhere in the chat count
   (that left out "biggest", "someone", "send" in the test chat). In a long chat almost every word occurs
   somewhere, rarely, so it weighs a lot: the passage with `max_upload_mb = 250` held 100% of the question's word
   weight alone and 17% in the long chat, ranked first in both, and no longer fitted.
2. **A piece out of the middle of a result says nothing of what it is about.** The `server.ini` piece with
   `tls = on` never says "file server"; passages of other chats that are about something else but read alike
   came first.
3. **"Continue with what is left to do." looks for itself.** Its own words are searched as well as the open
   items, and in a long chat they find the owner's earlier "continue" and "go ahead" (0.77 and 0.70); those took
   the room and the handover facts were not brought back.
4. **Copies take the places.** The same file read twice, or the same reply saved twice, filled two to four of
   the top six.

What the test could not show: every summary replaces the one before it, so in a chat summarised ten times the
earlier parts have no overview left, only loose passages, and the step list shows the newest 120 steps.

## Approaches

- **A. Fix the lookup.** The four causes above, and one more indexing of every chat. Fixes what was measured;
  a chat summarised many times still has no map of its earlier parts.
- **B. A, and chapters.** (Recommended, chosen by the owner.) Every summary that is replaced is kept as a
  chapter: searchable, and listed for the model in one line each, so it can find its way in a chat summarised
  many times. The summaries are already written by the app; keeping them costs almost nothing.
- **C. B, and a context sentence written by a model for every passage** (as Anthropic's "contextual
  retrieval" does). Somewhat better context than A's, but one model reply per passage (about 1,200 for the long
  chat above) keeps the graphics card busy for a long time. Not done.

## What changes

1. **Every piece says what it is about.** What is searched (`find`) and given numbers gets a short context in
   front, never what is shown: a piece of a step's result that is not its first carries the start of that result
   (its first line or two, such as `File: ...server.ini` and `; file server of the shop`) besides what the step
   was asked; a piece of a reply carries the owner's message it answers; a later piece of a long message of the
   owner carries its first line. The passage keys change with it, so every chat with hidden passages is given
   its numbers once more, in the background, as now (a chat that fits its model's room costs nothing).
2. **The word share does not fall because the chat is long.** Words of the question that occur only in passages
   that have nothing to do with it (by meaning) do not count against a passage; without the search model, as
   now. The bars of `fits` stay as they were measured in spec 039 unless the measurement below asks otherwise.
3. **"Continue" looks only for what is still open.** A message that asks to go on (`going_on`) is not searched
   itself; its open items are.
4. **One copy of the same text.** Passages with the same text (as a file read twice, or a reply saved twice)
   count once in the ranking, the newest; what to do with near copies (a file read again after a small change)
   is measured, not guessed.
5. **Chapters.** When the page makes a new summary, the one it replaces is kept in the chat as a chapter: its
   text, and the messages it covered (from the chapter before it to its `upto`). A chapter's summary is a passage
   of the chat's memory like any other (found by the automatic lookup and by `recall(query)`), with a head that
   says which messages and steps it covers. The model's instructions list the chapters, one line each: the
   messages and steps it covers and what it was about. With the chapters, the steps before the newest 120 are no
   longer only "(and N older ones)". The `recall` tool gets no new field: a chapter comes back by its words, and
   its step numbers point `recall(step=N)` at the rest.
   Chapters follow the chat as the summary does: Edit, Try again and Start over drop the chapters that cover
   messages that are gone; a fork or side chat keeps those that cover only messages it keeps; the server keeps
   them when it saves a chat, as it keeps the summary (`server.py`, the save check and `fork_chat`).
   When Edit, Try again or Start over drops the summary, the newest chapter that ends at or before the cut becomes the summary
   again (it was the summary then, made by the app), so the chapters stay one chain without overlaps and the
   model keeps its overview instead of being summarised again from the first message. (Builder check, 13 Dec
   2026; my call: the other way leaves chapters that cover the same messages twice.)
   **The owner sees them in the summary line** (the owner, 13 Dec 2026, of four ways shown: "1"). The line
   "Earlier part summarised for the model · show summary" (`summaryDivider`) stays where it is; in a chat with
   chapters it also says how many earlier parts there are, and opened it shows the newest summary and below it
   each earlier part: the messages it covers and its summary. Nothing new elsewhere on the screen; same look as
   the line has now.

## How it is checked

- **The long chat** (the measurement above, run again on this PC; the script and the owner's chats stay out of
  the repository): at least 18 of the 24 facts found automatically (14 now), the test chat alone not worse than
  18, and the unrelated questions bringing back nothing of the test chat. No question the chat cannot answer
  brings back more passages than it does now (sum 0, dune 0, ssh 3: passages of the owner's own chats about
  SSH), and spec 039's seven unrelated questions on the owner's real chat still bring back nothing. No more
  than 0.5 s per message. (Builder check, 13 Dec 2026; my call: the word-share change must not be bought with
  more wrong hits.)
- **Chapters:** a test chat summarised at least three times, each part about something else, with questions
  about the earlier parts (what was decided in the first part, what the outcome of the second was, which steps
  were about a given thing): at least 5 of 6 found automatically, and at least 5 of 6 answered right live by each
  of the three models (Gemma, Qwen4, bonsai).
- **Spec 039's rounds 1 and 2, live:** no model answers fewer right than it did with version 39 (round 1: 12 of
  12; round 2 before the `seen_before` note: Gemma 14, Qwen4 15, bonsai 15 of 16), and no answer made up.
- The app's tests (`python -m unittest discover -s tests`, `node tests/page_test.js`, `node tests/budget_test.js`),
  with new ones for each change above.
- Live tests run only when the owner is not using the app and the graphics card is free (the slim Coder work
  uses it on 13 Dec 2026).

## Not changed, and not wanted

- No new model, download or library; bge-m3 stays on the processor; nothing leaves the PC.
- The summary itself is made as now (spec 012); what the model sees of the newest part of the chat is the same.
- No recency bonus on its own: a newer copy wins only between copies (4.), so a question about the start of a
  long chat is not pushed down.
- Search speed is not worked on: it was measured fine up to 3,200 messages.
- The public copy (topspeed242-del/chat-recall) is not changed by this spec; bringing it in step waits for the
  owner.
- Not wanted: anything that brings back more passages for questions the chat cannot answer, or that makes a
  short chat (one that fits its model's room) cost anything.

## Left to the builder

How long a piece's context is and exactly which lines; the rule that keeps rare, unrelated words from counting
(item 2); near copies (item 4), from measurement; a chapter's one-line description (for example from its first
message of the owner or from its summary's headings) and how many chapter lines the instructions carry before
older ones are folded into one; where chapters are kept in the chat file. The version shown in Settings goes up
to 40 when this ships. Commit and push wait for the owner, as always.

## Verified (13 Dec 2026, on this PC)

Numbers only; the probes and the owner's chats stay out of the repository.

| Check | Version 39 | Version 40 | Bar |
|---|---|---|---|
| Long chat (test chat after the owner's chats), facts found automatically | 14 of 24 | 18 of 24 | at least 18 |
| Test chat alone | 18 of 24 | 19 of 24 | not worse than 18 |
| Questions the chat cannot answer (sum, dune, ssh), passages | 0, 0, 3 | 0, 0, 3 | not more |
| Time per message, long chat (slowest question) | 0.7 s | 0.5 s | at most 0.5 s |
| Real chat: answerable questions that bring passages | 10 of 11 | 10 of 11 | |
| Real chat: weather, poem, invoice, thanks | nothing | nothing | nothing |
| Real chat: "continue", "ok go on", "yes do it" | 5 passages each (old messages and replies) | 5 passages each, for the summary's open items only | open items only |
| Chapter chat (three summaries one after another), found automatically | | 5 of 6 | at least 5 |
| Chapter chat, live answers (Qwen4, Gemma, bonsai) | | 6, 6, 6 of 6 | at least 5 each |
| Memory test round 1, live answers (Qwen4, Gemma, bonsai) | | 12, 12, 12 of 12 | 12 of 12 |
| Memory test round 2, live answers (Qwen4, Gemma, bonsai), nothing made up | | 16, 16, 16 of 16 | 15, 14, 15 |

Indexing the long chat once after the change (the passages' keys changed): 153 s for 890 passages, in the
background, words only meanwhile.

What the measuring changed (each with its test): no "reply to" line in front of replies (it made the replies of
one turn read alike and pushed the owner's own message down); the owner's own short message comes back when it
holds the question's rare words; near copies were not needed (exact copies counted once were enough). The chapter
chat is measured after the owner's chats, as the long chat is: alone, its 32 messages are too few for one rare
word to count as a strong find.

After the final review (13 Dec 2026): Chat Memory Bench 1.0, a benchmark of synthetic chats with planted
facts, found that version 40 missed "Is encryption switched on for the vault server?" in every chat where version
39 found it. The later pieces of a file carried its first lines in front and held the question's words as fully as
the piece with the answer, then came first by meaning. Passages are now ranked by the words they say themselves
(those of the context still count for whether a passage fits), with a test. Bench, facts found of 24: version 39
18 / 17 / 18 (small, large, extra large), version 40 before the fix 18 / 18 / 18, after it 19 / 19 / 19. The
probes above gave the same finds and misses before and after the fix; the long chat's slowest question took
0.5 s with the processor otherwise idle.
