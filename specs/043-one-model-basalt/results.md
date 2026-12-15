# Spec 043: checks on the real engine

15 December 2026. A test copy of the app (its own port and data folder, `engine` "basalt"), Basalt 0.7.3, one
12 GB graphics card, 31 GB of RAM, the PC idle (checked before every part). The app's own settings: 131,072
tokens of room, int8 chat memory, 5 GB of RAM left free. Two model files:

- **A**: the author's file (4.5 bits per expert weight).
- **B**: the community "12 GB" file (2.75 bits on average).

## By hand, through the test copy (file A)

| Check | Result |
|---|---|
| Each mode answers | 3 of 3 right. Everyday without thinking, Coder and Big thinker with. First start 14.8 s, then the first word after 0.4 to 0.5 s |
| A mode change, same thinking level | first word after 0.27 s in a chat of 96,600 tokens: nothing is read again |
| A change of the thinking level | 11.8 to 14.2 s in chats of 96,000 to 107,000 tokens: the chat is read again (about 1.2 s for every 10,000 tokens). The same level again: 0.20 to 0.23 s |
| A picture | number, word and colour right, 2.2 s |
| An Arabic question | right, all of it Arabic, 0.8 to 1.4 s |
| Thinking low, high, max | accepted, the answer right at each level |
| Stop | the card at 0% in three readings after Stop; the next message's first word after 0.55 s and 0.17 s (after the fix below) |
| A chat too long | 1,098,889 characters refused in 0.03 s with 413: 659,249 tokens against 131,072 of room, 370 of them fixed. The next message was answered |
| Unload | the card from 11,147 MiB to 968 MiB; the next message started the engine in 15.3 s |

## Freeze drill (file A)

The engine's processes were killed 2 s into an answer of 1,784 tokens. The app started the engine again and
asked again by itself: the whole answer, from its first word, arrived after 22.0 s, the page was told of 1
restart, and the freeze log got 1 line.

## Agent tasks, chat memory, handoff: each mode, both files

"Coder today" is the Coder of version 42 on Ollama, on the same checks.

| Check | Coder today | A Everyday | A Coder | A Big thinker | B Everyday | B Coder | B Big thinker |
|---|---|---|---|---|---|---|---|
| Agent tasks right, of 21 | 21 | 20 | 21 | 21 | 20 | 21 | 20 |
| Seconds a task | 12.5 | 6.0 | 7.4 | 11.0 | 4.4 | 6.5 | 8.1 |
| Steps that failed, repeats | 3, 0 | 5, 0 | 2, 0 | 3, 0 | 2, 0 | 2, 0 | 3, 0 |
| Memory questions right, of 28 | 27 | 28 | 28 | 28 | 27 | 28 | 28 |
| Seconds a question | 7.9 | 3.7 | 4.6 | 8.3 | 2.2 | 3.7 | 8.4 |
| Chapter questions right, of 6 | (6 with three other models) | 5 | 6 | 6 | 5 | 6 | 6 |
| Handoff, small chat: facts in the note / found by lookup / either / answered right, of 24 | 19 / 17 / 23 / 23 | 19 / 17 / 23 / 23 | 17 / 17 / 23 / 23 | 17 / 17 / 23 / 23 | 19 / 17 / 23 / 22 | 17 / 17 / 23 / 20 | 19 / 17 / 23 / 21 |
| Handoff, large chat, of 24 | 20 / 16 / 22 / 20 | 18 / 16 / 22 / 21 | 18 / 16 / 22 / 22 | 18 / 16 / 22 / 22 | 19 / 16 / 22 / 22 | 19 / 16 / 22 / 20 | 17 / 16 / 22 / 22 |

Read against "at least the Coder's scores": the Coder and Big thinker modes on file A are at or above the Coder
of today in every number but one: 2 facts fewer inside the handoff note in either chat (the answers were still
23 and 22 of 24 right). The Everyday mode, which does not think, lost one agent task of 21 and one chapter
question of 6 on either file.

## Soak: 300 mixed requests in a row

Short questions, code, a growing chat, thinking, tool steps, Arabic, a picture every 20th and a fresh chat of
54,800 tokens every 25th request.

| | A | B |
|---|---|---|
| Asked, answered | 300, 300 | 300, 300 |
| Errors that reached the page | 0 | 0 |
| Freezes (each one: engine restarted, asked again, answered) | 1 | 0 |
| Minutes | 6.4 | 5.5 |
| Checked answers right | 168 of 174 | 163 of 174 |
| of them: Arabic sums answered in words, without thinking | 25 of 30 | 19 of 30 |
| of them: a number looked up in the 54,800-token chat | 11 of 12 | 12 of 12 |
| Writing speed, answers of 40 tokens or more (median; lowest to highest) | 150 tokens/s; 95 to 208 | 265 tokens/s; 144 to 450 |
| First word, short requests (median by kind) | 0.39 to 0.61 s | 0.41 to 0.52 s |
| First word after the 54,800-token chat | 5.3 s | 7.7 s |

The limit of the plan (more than 6 freezes in 300 requests is told to the owner before version 43 goes live)
was not reached with either file.

## The same 30 sums at each thinking level

The soak's Arabic mistakes were sums written out in words by the mode that does not think. The same 30 sums,
with the result asked for in digits:

| | A | B |
|---|---|---|
| Arabic, no thinking | 30 of 30, 0.20 s an answer | 28 of 30, 0.19 s |
| Arabic, low | 30 of 30, 0.36 s | 30 of 30, 0.30 s |
| Arabic, high | 30 of 30, 0.50 s | 30 of 30, 0.41 s |
| English, no thinking | 30 of 30, 0.17 s | 30 of 30, 0.14 s |

## Every freeze of the day

Through the app, from the first check to the last: file A froze 3 times in about 1,150 requests, file B once
in about 1,110. All four happened while the engine read a part of a prompt it had not seen before (3,721,
6,197 and 9,449 tokens with A; 7,819 tokens with B), never while it wrote. Each time the app gave the request
up after 15 s without progress, started the engine again and asked again; the answer arrived, about 34 s after
the question, and no error reached the page or a test.

These checks ask for short answers. Answers of thousands of tokens freeze far more often, and while the engine
writes: see "Long answers" below.

## What the real engine showed that the fake one could not

1. **Stop did not end the engine's work.** The page stopped reading, but the engine wrote the given-up answer
   to its end (the card 94 to 96% busy); the next message waited 31.5 s and was taken for a freeze. Cause: the
   engine ends a reply by closing the connection, and the hang-up in `engine.py` did not reach the socket. Fixed
   with two tests; afterwards the card is at 0% after Stop and the next first word comes after 0.2 to 0.6 s.
2. **A change of the thinking level reads the chat again.** Qwen4's prompt begins with its thinking level, so
   the three modes, which differ in that level, do not share the chat already read: about 1.2 s for every
   10,000 tokens of chat when the mode changes (12 to 14 s at 100,000 tokens), 0.2 s when it does not. Auto in
   a very long chat pays this whenever it changes the mode.
3. **Which program holds the card:** `basalt.exe`, two processes below the one the app starts. The background
   panel shows it as the model (10.7 GB) and the guard for games does not count it as another program.

## By hand, in the page (file A, after the final review)

The page of the test copy, used with mouse and keyboard.

| Check | Result |
|---|---|
| Each mode answers | Everyday used the calculator and answered 391. Coder showed its reasoning folded away and the code. Under each answer the page names the mode ("Qwen4 · Coder · 92 tokens a second") |
| Stop while the Big thinker thinks | the page shows "No reply yet" with Try again; the engine's own log ends the request as cancelled after 1,317 tokens; the card at 0% |
| Unload now (the chat panel) | "Unloaded Qwen4"; the card from 11,149 MiB to 899 MiB; no engine process left |
| A new chat after that | the status goes "Waking up", "Starting the model", then "Ready" within 16 s, before a word is written |
| Engine switch to Ollama | the engine stopped (the card at 890 MiB), the model menu lists Ollama's models, the setting for handoff notes is back, a Gemma answer arrived. The Basalt settings were kept |
| Engine switch back to Basalt | the menu shows the three modes. The next message freed Gemma first, then started the engine ("Starting the model. This takes about 15 seconds.") and Qwen4 answered in Arabic. A click into the message box of that chat did not start the model early: the chat was saved with the other engine's model |
| A game starts | a stand-in for a game took 3 GB of the card and kept it 99 to 100% busy while the model was loaded and unused for 65 s. The app stopped the engine within 25 s (two readings); the card went from 11,692 MiB to 4,061 MiB |
| While the game runs | opening a page did not start the model ("card busy"). A written message did: the first word after 13.0 s, the engine fitting itself beside the game. After the game ended, opening a new chat started the model again |

## The final review's fixes on the real engine

- **An engine a closed app left running.** The app's process was ended while the engine ran (the card stayed at
  11,145 MiB). Started again, the app found that engine after 12 s without any request; the next message's
  first word came after 1.0 s, with no restart and no second engine.
- **A start nobody waits for** reached "ready" after 15 s with nothing but status readings.
- The file that names the engine's process now also says when that process began; a process with the same
  number and another beginning is not taken for the engine and is never ended.

## The Everyday mode with low thinking (file A)

The final review asked for it: the Everyday mode answers without thinking, and that cost it one agent task.

| Check | Everyday as built (no thinking) | Everyday with low thinking |
|---|---|---|
| Agent tasks | 20 of 21, 6.0 s a task, 5 failed steps | 21 of 21, 5.3 s a task, 1 failed step |
| Memory questions | 28 of 28, 3.7 s | 28 of 28, 6.8 s |
| Chapter questions | 5 of 6 | 5 of 6 (the same question wrong) |
| 30 Arabic sums, result in digits | 30 of 30, 0.20 s | 30 of 30, 0.36 s |

## Long answers: the freeze, and the settings tried against it

The question "Write 25 numbered facts about the number N, one line each" in the Coder mode makes the model
think for 8,000 to 35,000 tokens (40 to 140 s) before it answers. Asked again and again, with one setting
changed a run. "Freezes" counts every time the app had to start the engine again.

| Run | Asked | Tokens written | Freezes | Answered after a restart | Failed twice | Tokens a second |
|---|---|---|---|---|---|---|
| File A, the app's settings | 12 | 136,088 | 4 | 0 | 2 | 203 |
| The other drafter (`drafter: mtp`) | 12 | 203,385 | 1 | 1 | 0 | 199 |
| Drafting off (`spec: 0`), stopped early | 3 | 19,540 | 4 | 1 | 1 | 124 |
| 1 GB of RAM kept free in place of 5: nothing of the model on the SSD | 12 | 155,949 | 3 | 1 | 1 | 248 |
| The n-gram table read one row at a time (`ple-inflight: 1`) | 8 | 119,529 | 2 | 0 | 1 | 213 |
| The n-gram table in RAM (`ple-io: ram`) | 8 | 0 | no answer: 10.3 GiB of the model went to the SSD and no first word came in time | | | |
| Thinking capped at 4,096 tokens (`reasoning-budget-tokens`) | 8 | 39,202 | 2 | 2 | 0 | 244 |
| File B, the app's settings | 8 | 129,299 | 2 | 2 | 0 | 333 |
| File A, nothing else asking the card anything, stopped early | 7 | 110,782 | 1 | 1 | 0 | 221 |
| File A, the app waiting 120 s in place of 15, stopped early | 4 | 38,109 | 3 | 1 | 1 | 194 |
| Long essays without thinking, stopped early | 2 | 55,961 | 3 | 1 | 1 | 204 |

For comparison, with the app's settings: 300 fresh reads of 3,000 to 8,000 tokens with short answers and no
thinking froze 0 times, and five answers of 12,500 tokens of plain counting (620 tokens a second) froze 0
times.

What this shows:

- **It is the engine, in long writing.** Over all these runs about one freeze for every 3 minutes the engine
  writes (25 freezes against 76 minutes of finished answers; single runs between one in 40 seconds and one in
  17 minutes), with either model file, with or without thinking, with either drafter or none, with the model
  on the SSD or not. No setting cured it.
- **It is a real hang, not a pause.** With the app's limit at 120 s no silence ended by itself: after 60 s the
  engine's own watchdog ended it. Its report: "no progress for 60 s during a request (batch window -1)",
  "0 layers served since the last finished step", "verify: a device wait timed out". The card stays 100% busy
  meanwhile. What the model was writing at that moment was ordinary reasoning, not a loop.
- **The app's safeguard worked every time**: each freeze was noticed and the engine started again. An answer
  that froze once arrived 40 to 60 s late, because its thinking starts over. 8 of about 90 long answers froze a
  second time and ended as the error with Try again.
- **In a healthy answer the longest silence between two pieces was 0.17 s**, in every run that measured it
  (eight of them). The limit of 15 s is far on the safe side.
- **Two things that are not about the freeze.** A cap on the thinking gives the same 25 facts in 21 s in
  place of 68 s. With 1 GB of RAM kept free in place of 5 the engine writes 248 tokens a second in place of
  203, and the PC is left with 2.3 GB of free RAM.

## The model file

File A stays the one to use. File B writes 1.8 times as fast and froze less, but it does not score as well:
in the Coder mode it answered 20 and 20 of 24 handoff questions against 23 and 22, it lost one agent task in
the Big thinker mode and one memory question in the Everyday mode, and it got 19 of 30 Arabic sums in words
against 25 (28 of 30 against 30 with digits). The spec's rule was: the faster file becomes the default only
if it scores as well.
