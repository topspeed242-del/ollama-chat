# 021: Chat memory, summaries and the engine, rechecked

**Asked by the owner, 10 Dec 2026:** "recheck again the context and compression and engine look how you can
make all better".

Everything here was measured on this PC that evening and the next morning, on Ollama 0.40.21 (it had updated
itself at 22:16; its engine is now llama.cpp's own server), with the three role models and the RTX 5070
(12,227 MiB of memory, the desktop using about 2,300 MiB of it).

## What was found

| # | Finding | Measured |
|---|---|---|
| 1 | After its self-update Ollama ran every model on the processor | its log: `library=cpu`; see `.specify/bugs/ollama-without-card` |
| 2 | The app's instructions began with the time to the minute, so the engine read the whole chat again on every message sent in a new minute | 26,000 tokens: 9.1 s on Everyday, 13,500 tokens: 8.8 s on Thinker. With the same beginning: 0.13 s |
| 3 | A request whose newest message alone is larger than the model's room is refused (HTTP 400). The app checked the size only after a reply, never before a request or between tool steps | `the prompt is longer than the context length currently available to the model` |
| 4 | A cloud chat was summarised after nearly every reply: the page took 4,096 tokens as the cloud model's room | read in `generate()` |
| 5 | The summary was one request: an older part larger than the summariser's room got no summary at all (finding 3). It ran at the model's chat temperature (1.0 for Everyday) | read in `compact()` |
| 6 | The page counted 1,500 tokens for the app's own instructions and tools; with every access on they are 4,085 to 4,406 | counted by the engine, per model |
| 7 | The Everyday model's memory hardly grows with its room (on the card: 7,849 MiB at 32K, 8,226 MiB at 64K) and it works at 64K | found a number at the start, middle and end of a 51,800 token text; 58 tokens a second |
| 8 | The rooms of Coder (64K) and Thinker (48K) hold, also with 850 MiB less of the card free | Thinker at 37,600 tokens: 47 tokens a second in both cases |
| 9 | A chat of several messages that is larger than the room was NOT refused: Ollama dropped the oldest messages without a word and read the rest again from the start | eight messages of 10,000 tokens, room 65,536: answered after 29.7 s, "I do not have report 1". With `"truncate": false` in the request: refused after 0.2 s, `request (83151 tokens) exceeds the available context size (65536 tokens)` |
| 10 | A reply stops exactly where the room ends, also in the middle of thinking, and then there is no answer at all. The page asked again as it was, which ended the same way | 7,693 tokens of chat in a room of 8,192: stopped after 499 tokens, `done_reason: length`; with thinking on: 1,584 characters of thinking, no answer |
| 11 | The page worked out the size of new text as length / 3.5. That was far off for anything but prose | 15 kinds of text on the three models: from 71% under (a table of numbers: one token a character) to 54% over (English prose: 5.4 characters a token) |
| 12 | A model that needs more memory than the card has showed "Ready, but slow" with the reason "other programs are using the card's memory" | a 30 GB model, 33% on the 12 GB card |
| 13 | The engine's count after a reply includes the model's thinking, which the next request does not carry. The page took that count as the chat's fill, so the bar read too high and room was made too early | 12 replies on the three models: 52 to 872 tokens too high after one reply (one reply counted 76 + 968; the next request held 171) |

## What changes

### R1. The engine keeps the graphics card
The app does not start Ollama while Ollama's own update is being installed, notices when Ollama runs without
the card, says so in the status and in a note, and offers **Restart Ollama** (at the PC). A model that is only
partly on the card because other programs hold the card's memory shows as "Ready, but slow" and says that
closing them helps. A model that needs more memory than the card has (the card's size is read from Ollama's
log) shows as "Ready": that is how it always runs, nothing the owner could close would change it, and how
fast it answers depends on the model (the 30 GB one wrote 10 to 52 tokens a second on 11 Dec). Its tip gives the reason.
Details in the bug report.

### R2. The time travels with the message
The instructions say the date only. Each message the owner sends is saved with its time (`at`), and the server
puts a line such as `[Thursday 10 December 2026, 22:41]` in front of it for the model. The same message always
gets the same line, so the engine keeps what it has read. The model knows the time now from the newest
message, and it can tell when earlier ones were sent.

### R3. Every request fits the room
Before each request (the first one and each one after tool steps) the page works out how full the room will
be: the engine's own count from the last reply, plus what was added since. Over 85%:

1. results of earlier steps leave the model's memory, oldest first, the newest two stay: the model keeps the
   first 300 characters and a note that it can take the step again; the chat on screen keeps everything, and
   so do the privacy rules;
2. if that is not enough, the older part of the chat is summarised (R5);
3. if that is not enough, every result but the newest leaves;
4. if it is still too large, this is the last round: no more steps, the model answers with what it has.

After a reply that left the room over 70% full, steps 1 and 2 run, so the next message has room.

**The engine may not cut a chat by itself.** Every request to a model on this PC (a chat and a summary) says
`"truncate": false`, so a request that is too large is refused at once with its size, where Ollama would
otherwise drop the oldest messages silently (finding 9). The refusal reaches the page as HTTP 413 with
`code: "too_long"`, the engine's own count (`tokens`), its room (`room`) and the app's own part (`fixed`).
The page takes that count as the chat's fill (a refusal without a number: just over the room), makes room as
above and asks again, at most twice; then it says the chat no longer fits, or that the last message alone is
larger than the model's memory. If the engine's room is smaller than the room the app asked for, the page
works with the engine's from then on. The cloud model is asked as before.

**A reply that reaches the end of the room** (`done_reason: length`): with a beginning of an answer it is kept
and said to have stopped early; room is made, so the owner can ask the model to continue. Without any answer
(the room ran out while the model was thinking, finding 10) room is made first and the model is asked once
more.

### R4. Each model's room
Everyday 65,536 (was 32,768), Coder 65,536, Thinker 49,152, other models as before (16,384). The cloud model's
room is what Ollama reports for it, else 128,000. The page takes each model's room from `/api/status`.

`qwen4-uncensored:35b` (30 GB, no role, added to Ollama on 11 Dec) gets 65,536 too. It is larger than the
card at any room, and neither its split (31% on the card) nor its speed depends on the room: 43 tokens a
second with 47,300 tokens in a 64K room, 48 to 52 at 16K (measured by the session that installed it). At
16K the app's own instructions took a quarter of its room.

### R5. The summary
- Read in pieces that fit the summariser's room, each piece added to the summary of the ones before. A piece
  the engine refuses is read in two halves.
- Temperature 0.2, stopped at 1,500 tokens, thinking off.
- The prompt asks for fixed headings (goal, facts and decisions, files and links, done so far, still open, how
  the owner wants answers), about 500 words, exact copies of names, paths, numbers and code, and to keep what
  still matters from the summary so far.
- It reads a result even after that result left the model's memory.
- The model rests after Ollama's own five minutes, as after a chat (the summary used to set ten).

### R6. The memory bar
Shows the engine's count plus what was added since ("about" unless it is the engine's count alone, and after
results left or a summary was made, until the engine counts again). The app's own part comes from the server
with each reply (`X-Fixed-Tokens`), is saved with the chat, and is 4,300 with access on and 200 without until
the first reply.

After a reply the page takes the reply's thinking off the engine's count again, worked out from its text
(`Budget.kept`): the next request carries the answer only (finding 13). On the 12 measured replies that is
within 59 tokens of what the next request really held. A reply that ran into the end of the room keeps the
full count, so that room is made.

What was added since is worked out from the text by kind of character, in tokens per 1,000 characters:
letters 170, digits 1,150, spaces 300, line ends 1,350, other signs 800, Arabic and similar scripts 360,
Chinese, Japanese, Korean and emoji 620. Fitted on 15 kinds of text counted by the three models (finding 11):
from 3% under to 29% over, where length / 3.5 was 71% under to 54% over. A step whose result left the model's
memory says so in the chat.

### R7. The model wakes up while the owner writes
Asked by the owner on 11 Dec 2026 ("Yes, build it"). As soon as the owner types in the message box (or starts
to speak), the page asks the server (`POST /api/warm`) to load the model the message will go to and let it
read the chat so far: the chat's next request up to where the owner's message will start, one token, not
streamed (a new chat whose model refuses that gets an empty message of the owner).
The real request starts with exactly that, so the engine keeps what it read and goes on from there.

- Once per state of a chat: typing on does not ask again; a reply, another chat or four minutes do.
- Picking a model in the model menu wakes it too, before a word is written (asked by the owner on 11 Dec
  2026, after a message to the 30 GB model took 51 s: 23 s to load it and 27 s to read the app's own
  instructions at 165 tokens a second). Picking Auto does not: Auto knows its model only from the words.
- In Auto, the model Auto picks for what is written so far. If the finished message goes to another model,
  its request gives the wake-up up at once; a request to the same model waits for it in Ollama's queue and
  finds the chat read.
- Never the cloud model, never while a reply or a summary is being written, never two at once.
- The status reads "Waking up" meanwhile; "Resting" says the model wakes up when the owner starts to write.
- Like a message, it unloads any other chat model to have the card (also one another program loaded).

Measured on 11 Dec 2026, a chat of 18,800 tokens after a rest, seconds to the first word without / with
(the wake-up finished first): Everyday 9.2 to 20.1 / 0.2, Coder 7.1 to 11.4 / 0.1, Thinker 16.4 to 39.4 /
0.2 to 0.6. A new chat: 3.0 to 4.0 / 0.1 to 0.5. A message sent while the wake-up still reads comes sooner
too (Everyday: 4.2 s instead of 9). It holds the card memory a message would (6,600 to 9,300 MiB for the role
models) from the moment the owner starts to write, also in the middle of a game.

## Not changed, and why

- **The last round of a long reply** (after 8 rounds of steps, or when the room is full) still sends other
  instructions and no tool list, so the engine reads the chat again once. On 3 Dec the Coder model kept
  calling tools without that; a reply that ends beats a faster one that does not.
- **Rooms that follow free card memory.** Tested: with 850 MiB less free, the Thinker at 48K and the Everyday
  model at 64K ran at full speed, so there was nothing to gain from choosing a smaller room.
- **Keeping the model in memory longer than five minutes.** It would hold 8,000 to 9,500 MiB of the card while
  the owner plays; loading it again takes about 3 seconds (up to 16 right after the PC was switched on).
- **Ollama's settings** (`OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`): still right, the rooms above
  depend on them.
- **The read batch** (`num_batch`, Ollama's default 512). Measured on 11 Dec at 25,000 tokens, each twice:
  Everyday 2,860 tokens a second at 512, 2,875 at 1024, 2,740 at 2048 (and 750 MiB more of the card); Thinker
  1,430 at 512, 1,400 at 1024; Coder 4,460 at 512, 4,500 at 1024. Nothing to gain.
- **`"shift": false`** next to `"truncate": false`: a reply stops at the end of the room with and without
  it (7,693 + 499 = 8,192 of 8,192 both times), so it is not sent.

## Limits

- One message larger than the whole room (a very long paste or attachment) still cannot be answered; the page
  now says so, and that sending it in smaller parts helps, instead of showing an engine error.
- The cloud model's room is a careful guess until Ollama reports one, and what Ollama's servers do with a chat
  that is too large is not known. The owner has not signed in to Ollama's cloud, so a cloud chat was not run.
- The counts between two replies are worked out from the text (R6); the engine's count replaces them at each
  reply. The thinking taken off after a reply is worked out too, so the number can be some tens of tokens off
  until the next reply.
- A message larger than the room is still sent three times before the page gives up (each refusal takes
  0.1 to 0.2 seconds).
- The summary keeps no times: after it, the model can no longer say when an early message was sent.
- The Coder model reads the time right but gets sums on the clock wrong ("how long until midnight"), with the
  time in the instructions as much as with the line on the message.
- "about" on the memory bar is kept by the page only: after a reload the bar shows the saved number without it.

## Checked live

In a test copy of the app with the real models (10 and 11 Dec 2026, Everyday model, room 65,536):

- A new minute no longer costs a re-read: 0.28 s for a 20,500 token chat (6.8 s for its first message).
- Six file reads and three pasted reports in one chat: results left the model's memory at 79% (twice), the bar
  fell to 49%, the steps say so, and the model read a file again by itself when asked for its last line. Then
  the older part was summarised (1,099 characters) and all six code words asked for were recalled from it.
  The page's figure stayed within 3% of the engine's count throughout; for one result, 9,694 tokens freed
  against 9,595 real.
- The time: read right by all three models in English and Arabic (line on the message: 23 of 24 answers,
  time in the instructions: 21 of 24).
- **A chat larger than the room** (84,248 tokens, of which the page knew 5,000): refused with its count, the
  twelve oldest messages summarised in 29 seconds (792 characters), the second request answered with the right
  code word from the newest report, bar at 34%. 65 seconds in all. Before `"truncate": false` the same chat
  was answered after 40 seconds from 63,565 tokens, without its two oldest reports and without a word about it.
- **A reply that reaches the end of the room** (chat at 63,500 tokens, 3,000 numbers asked for): it stopped at
  65,536 of 65,536 after 368 numbers, the note said so, the eight oldest messages were summarised (bar 36%),
  and "continue, but stop at 400" went on from 368 to 400.
- **The room runs out while the model thinks** (about 570 tokens left, thinking on): the first reply held
  thinking only; room was made, the model was asked again and answered right. One reply on screen, no note.
- **One message larger than the room** (150,000 characters, 68,266 tokens, new chat): the chat says "Your last
  message is larger than this model's whole memory. Send it in smaller parts, or pick a model with more room."
  with **Try again**, and no other note.
- **Without the graphics card** (status given to the page by hand, Ollama not touched): "Slow: no graphics
  card", the note with **Restart Ollama** and its "Starting Ollama" answer, gone when the card is back; dark
  and light; at 375 px wide the button sits under the text. A model partly on the card reads "Ready, but
  slow" when other programs hold the card's memory, and "Ready" with the reason in its tip when it is larger
  than the card (a longer status left 33 px for the chat's title on the phone's top row).

The app itself (port 8770) after its restart on 11 Dec 2026, 09:44: `/api/status` carries `too_big`, the
Access routes answer, a chat is answered with the right weekday, and a chat of 83,655 tokens is refused after
0.1 seconds with that count. After a second restart at 09:52 for the 30 GB model's room: it loads with
65,536 in 23 seconds, writes 49 tokens a second, sits 31% on the card (11.5 of 12.2 GB of the card in use,
5.9 GB of the PC's memory left free), and the status names it in `too_big` without the "no graphics card"
alarm.
