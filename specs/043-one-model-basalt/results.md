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

## The model file

File A stays the one to use. File B writes 1.8 times as fast and froze less, but it does not score as well:
in the Coder mode it answered 20 and 20 of 24 handoff questions against 23 and 22, it lost one agent task in
the Big thinker mode and one memory question in the Everyday mode, and it got 19 of 30 Arabic sums in words
against 25 (28 of 30 against 30 with digits). The spec's rule was: the faster file becomes the default only
if it scores as well.
