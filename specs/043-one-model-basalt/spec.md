# Spec 043: One model on Basalt

The owner, 15 Dec 2026, after testing two new local engines (Strata, then Basalt): "go ahead with the one model
option", and "remove Ollama completely ... if there is a big difference, just give me the best possible option".

## What was there

- **Engine:** Ollama. Four models share one 12 GB graphics card, one loaded at a time: Everyday (Gemma 12B), Coder
  and note writer (Qwen4 cut to 160 experts), Big thinker (Bonsai 27B), and a small search model that runs on
  the processor. Changing model in a chat unloads one and loads the next; the big ones take up to 1.5 minutes to
  load and read a long chat again.
- **The Coder lost Arabic** when it was cut down: 1 of 10 Arabic questions right, the full Qwen4 9 of 10.
- **Measured on the owner's PC, 15 Dec 2026** (same questions for all three):

  | | Basalt, full Qwen4 | Strata, Qwen4 Compact | Coder on Ollama |
  |---|---|---|---|
  | Writes | 124 to 154 tokens/s (164 to 187 with less memory left free) | 88 to 94 | 62 to 69 |
  | Reads 100,000 tokens | 12 to 14 s | 30 s | 2 minutes |
  | Code, run and checked | 9, 10, 9 of 10 | 9 of 10 | 9 of 10 |
  | Arabic | 10, 10, 10 of 10 | 10 of 10 | 1 of 10 |
  | Three facts hidden in 100,000 tokens | 3 of 3 | 3 of 3 | 3 of 3 |

  On Basalt the same Qwen4 also: starts in 15 to 32 s, gives the first word of a short chat in 0.2 to 0.4 s,
  made 4 of 4 tool calls right, read a picture right, and solved with thinking on a puzzle it got wrong with
  thinking off.
- **Basalt's faults in that test:** the engine froze three times in about 205 requests, with either model
  file (60 s without progress, the answer lost, then it restarted itself; a known open fault on Windows with no
  fix yet). With its default settings it left
  2 to 3 GB of the PC's 31 GB free and its own memory guard tripped; told to leave 5 GB free it ran clean, about
  20% slower. It has no search-index (embeddings) call. The project is ten weeks old and changes every few days.
- **The app speaks only Ollama's language.** Seventeen functions call Ollama directly (one wrapper carries most of
  the simple calls; the streamed chat, the wake-up call, helper rounds, pictures and search each open their own
  connection). Messages, tool calls and pictures are in Ollama's shape, and the page reads Ollama's stream itself:
  thinking, text, tool calls, token counts, speed and the "chat too long" wording.
- Loading, unloading, "is the card busy", "is a model in use elsewhere", ready notes and the night tidy-up all read
  Ollama's list of loaded models. The app starts and restarts Ollama itself and reads Ollama's log for the card.

## Approaches

- **A. One engine layer in the server; the page keeps the stream it reads today (chosen).** Every model call goes
  through one place that speaks either Ollama's language or the OpenAI-style one that Basalt (and Strata) speak.
  The server turns Basalt's stream into the shape the page already reads, so the page, the fill gauge and most
  tests keep working, and switching back to Ollama stays one setting.
- **B. Move the page and the server to the OpenAI shape.** Cleaner in the end, but every stream reader, test and
  saved habit of the page changes at once, and Ollama as a switch-back would need a second translation.
- **C. Keep Ollama for chat and put only the Coder on Basalt.** Two engines would fight over one card and the
  reload wait on every model change would stay. The owner chose one model.
- **D. Strata instead of Basalt.** No freeze seen in its (shorter) test, but about half the speed. It speaks the
  same language, so approach A can run it by changing the engine's settings: kept as the fallback.

## Who uses it, and how

### Story 1: one model, the same picker (P1)
The picker still shows Everyday, Coder, Big thinker and Auto in the same places. All of them are now the full
Qwen4 on Basalt and differ only in how much it thinks and in their instructions. Changing between them in a chat
loads nothing: the next answer starts as fast as any other.

*Measured on the real engine, 15 Dec 2026 (results.md):* this holds while the thinking level stays the same
(0.2 s to the first word in a chat of 100,000 tokens). A change of the level makes the engine read the chat
again, because Qwen4's prompt begins with its level: about 1.2 s for every 10,000 tokens (11 to 14 s at
100,000). The modes have no instructions of their own, for the same reason.

### Story 2: the app runs the engine (P1)
The owner opens the app and types. If the engine is not running the app starts it and says so ("Starting the
model, about 15 seconds"); the message is sent when it is ready. When the card is needed elsewhere (a game, the
owner's Unload button) or nothing has been asked for a while, the app stops the engine and the card is free.

### Story 3: a freeze does not lose the answer (P1)
The engine freezes in the middle of an answer. The app notices within seconds, restarts the engine and asks
again by itself. The owner sees one quiet line under the answer ("The engine restarted. Asked again.") and gets
the answer after a wait, not an error.

### Story 4: pictures, Arabic, long chats (P1)
A picture goes to the same model, with no separate picture reader. Arabic questions get the full model. A chat
has room for 128,000 tokens instead of 65,536, and reading a long chat again takes seconds.

### Story 5: notes, helpers and the night tidy-up (P2)
Handoff notes, ready notes, summaries, helpers and the night tidy-up use the same model. A ready note no longer
waits for "the note model is loaded": the one model is the note model.

### Story 6: back to Ollama with one switch (P2)
Settings has "Engine": Basalt (one model) or Ollama (the models as before). Switching back takes effect on the
next message; nothing of Ollama is removed by this spec.

### Story 7: search and cloud as before (P2)
Searching the owner's documents and chat recall keep using the small search model in Ollama, on the processor.
The Cloud entry is unchanged.

## What it must do

- **FR-1 One place for model calls.** Chat, wake-up, helper rounds, summaries and notes, and pictures go through
  one engine layer. With the engine set to Ollama the app behaves as in 42.1.
- **FR-2 The stream the page reads is unchanged in shape:** thinking, text, tool calls, the two token counts,
  speed, "stopped because the room is full" and "chat too long" arrive as today, whichever engine answers.
- **FR-3 Modes.** Everyday: thinking off unless the owner switches it on. Coder: thinking on. Big thinker:
  thinking at the model's highest level. Auto picks a mode by the same wording rules as today. The thinking switch
  on the page keeps working in every mode.
- **FR-4 Starting.** The app starts the engine when a message, a wake-up or background work needs it and it is
  not running, shows progress while it loads, and sends the request when it is ready. It listens on this PC only.
- **FR-5 Stopping.** The app stops the engine: on the owner's Unload; when the card guard says another program
  needs the card; after 30 minutes without a request; when the app closes. Stopping frees the card and the memory.
- **FR-6 Freeze.** A request without progress for 15 s is treated as a freeze: the engine is stopped and started,
  and the request is sent once more. A second freeze of the same request is shown as an error with a Try again
  button. Every freeze is written to a log with the time and what was asked for (not the chat's text).
- **FR-7 Memory.** The engine is told to leave 5 GB of the PC's memory free. If less than that is free before
  the engine starts, the app says which programs hold the most and still lets the owner start it.
- **FR-8 Room.** A chat on Basalt has 128,000 tokens of room. The page's fill gauge, the summary rules and recall
  use that number the same way they use a model's room today.
- **FR-9 Pictures** attached to a message are sent to the model itself. The separate picture reader is used only
  with the engine set to Ollama.
- **FR-10 Background work** (ready notes, night tidy-up, recall indexing's model steps) uses the engine through
  the same layer, starts it only when the card is quiet, and never while the owner's reply is running.
- **FR-11 "In use elsewhere" and "card busy"** are answered from the app's own knowledge of the engine it started
  and from the card itself, not from Ollama's list, when the engine is Basalt.
- **FR-12 Settings: Engine.** Basalt or Ollama; the folder of the engine, the model file and the port are
  settings with working defaults. With Basalt missing or unable to start, the app says why and offers "Use Ollama
  for now".
- **FR-13 Names.** Answers, notes ("Note by ... · time") and the This chat panel name the model and the mode,
  for example "Qwen4 · Coder".
- **FR-14 Search and Cloud** keep their Ollama calls. If Ollama is not running, search says so as today.
- **FR-15 Version 43.** Settings shows it; the page's texts that say "Ollama" for the engine say the engine in use.
- **FR-16 Little free memory is said, quietly** (43.2, added 15 Dec 2026 at the owner's request). When the app
  starts the engine with less than 18 GB of the PC's memory free, the first answer in the chat after that start
  has one quiet line under it: "Memory is low (15.4 GB free): answers are slower. Close programs you do not
  need." Nothing is held back and nothing is asked: the stop under 5 GB with "Start anyway" (FR-7) stays as it
  is. The line is said once for a start; only under an answer in the chat (not by a wake-up, a helper round, a
  note or a picture); not for an engine the app found running; and it is not kept with the saved chat, because
  it is about the PC at that moment. After a restart (FR-6) the answer carries the line only if the new start
  found little memory itself. The error after two freezes keeps its words: memory is not blamed for a freeze
  (see "How it is checked").
- **FR-17 A restart waits for the stopped engine's memory** (43.2, an (ootb) idea the owner asked for). After
  a freeze the app waits until Windows has given the stopped engine's memory back, 5 seconds at the most, and
  then starts the engine again. The engine itself gains nothing from the wait (see "How it is checked"). It is
  kept for the app: its own count for FR-16 is then taken after the memory is back, and the engine gets its
  port again.
- **FR-18 The free memory stands under the model's name** (43.3, an (ootb) idea the owner asked for on
  16 Dec 2026). Under the sidebar's line that names the model ("Qwen4 · Everyday · runs on this PC") a second
  quiet line says how much of the PC's memory is free, so that a slow start is seen before a message is
  sent. While the model rests it is what is free now: "Memory: 21 GB free". While it starts or is loaded it
  is what was free just before its start, because from then on the model holds memory itself: "Memory at
  start: 21 GB free". Under FR-16's line of 18 GB it adds ", slower answers". Only with Basalt and a mode of
  its model: nothing for the cloud model, for Ollama, for an engine the app found running (how it started
  is not known), or when Basalt is not set up.
- **FR-19 What the model thought in a try that stopped is kept** (43.4; the owner on 16 Dec 2026, in an
  evening of freezes: "i want to keep track of how the model thought i see the thinking but it disappear").
  Until 43.3 a restart (FR-6) threw away the thinking written so far, and a reply that ended without an answer
  left none of it. Now: at a restart the thinking so far moves into a closed box above the new try, "How it
  reasoned before it stopped", one box for each such try, oldest first, the newest six. The boxes are saved
  with the answer. When the reply ends without an answer (the engine stopped twice, or it was stopped while it
  thought), the boxes stand above the line that says so and are saved with the chat; the next try of the same
  request (Try again, Start over, Continue) takes them along into its answer, and a new message drops them.
  None of it is ever sent to the model, so the chat's memory and the engine's place in it do not change. The
  thinking of a finished answer is as before: folded under "How it reasoned", opened with a click.

## Edge cases

- A game starts while the engine is loaded: the card guard stops the engine; the next message waits with "The card
  is busy" as today.
- The engine is already running when the app starts (left from before): the app uses it if it answers as its own,
  otherwise it picks another port and says nothing.
- The model file or the engine folder is missing, or the port is taken: one clear message, and "Use Ollama for now".
- The owner sends a message while the engine is still loading, or two devices (PC and phone) send at once: the
  requests wait their turn; nobody gets an error for waiting.
- A freeze during background work: retried once quietly; a second freeze skips that piece of work until next time.
- A chat longer than the room: the same "too long" handling as today, with the new number.
- Switching the engine in the middle of a chat: the next answer comes from the other engine's model for that
  mode; the chat, its pins, notes and recall stay.
- The engine updates itself: it does not. A newer Basalt is installed only when the owner says so, after the same
  test.

## How it is checked

- **Tests without any engine:** a fake engine that speaks the OpenAI-style language (stream, thinking, tool calls,
  counts, a freeze, a refusal, a slow start). Every existing test still passes with the engine set to Ollama.
- **On the real engine, PC idle:** the agent tasks of the model test loop (spec 038) and the chat-memory checks
  (spec 039/040 and the Chat Memory Bench) with each mode. They must do at least as well as the Coder does today;
  the numbers go into this folder.
- **Freeze drill:** the engine is killed in the middle of an answer; the answer arrives after the retry.
- **Soak:** 300 real requests in a row, freezes counted. More than 1 in 50 is reported to the owner before
  version 43 goes live.
  *Outcome, 15 Dec 2026 (results.md):* 1 freeze in 300 with the author's file and 0 with the 12 GB file, so under
  1 in 50. Answers that take minutes to write are another matter: about one freeze for every 3 minutes
  of writing, with every setting tried.
- **Version 43.2, on the real engine (15 Dec 2026, test port, PC idle).** Two beliefs were tested before the
  two rules were kept, and both turned out wrong.
  *Does little free memory make answers stop?* No. A test program held memory until 15 GB were free (11 GB by
  the engine's own count, 10 GB of the model left on the SSD: the state of the evening of 15 Dec, when six
  answers stopped in six minutes). 40 short requests and 14 long ones in the Coder mode (10,000 to 38,000
  tokens read anew, with thinking): no freeze, and none in 28 more long ones with 16.7 and 18 GB free. What
  it does is make answers slower. Tokens written a second, the middle of 14 long requests, by the memory free
  before the start: 269 with 22 GB, 220 with 20 GB, 164 with 18 GB, 139 with 16.7 GB, 120 with 15 GB. Hence
  the words of the note ("slower", not "may stop") and its line at 18 GB.
  *Does a restart find more memory if it waits?* No. Windows gives the memory back in 1.6 s (7 GB free for
  the first half second after the engine is stopped, 20.5 GB after 1.6 s), and the engine counts its memory
  later than that: 16.5 GB by its count when started at once, 16.6 GB after a wait.
  *The six freezes of that evening* are therefore not explained by memory. The engine's own log has each of
  them at the start of writing, and two times the same request stopped twice in a row.
- **By hand, in the page:** each mode answers; changing mode loads nothing; a picture; an Arabic question; Unload
  frees the card; a game start stops the engine; the Engine switch goes to Ollama and back.

## Not changed, and not wanted

- Ollama is not uninstalled and none of its models is deleted. That is a later decision of the owner's, after
  Basalt has run without trouble for a while.
- The places of things in the page, its colours and its texts other than the engine's name.
- How recall, pins, notes, summaries and the night tidy-up decide what to do: only which model they ask.
- The search model and the Cloud entry.
- Basalt itself: it is used as its author ships it. No change to the engine's code.

## Calls I made (the owner may change any of them)

- **Basalt, not Strata:** about 1.5 times Strata's writing speed at the safe memory setting and 2.4 times its
  reading speed here, with the same scores. Strata stays possible through the same layer.
- **The model file is a setting, and the checks choose the default.** Two files were tested. The author's file
  (4.5 bits per expert weight) wrote 124 to 154 tokens/s with 5 GB left free and scored code 28 of 30, Arabic 30
  of 30. The community "12 GB" file (2.75 bits on average, every expert kept, listed in Basalt's documentation)
  wrote 199 to 225 tokens/s and scored 27 of 30 and 29 of 30; by Basalt's own measure it is a rougher copy of the
  model (the same next word 90% of the time). The build starts on the author's file. The agent and memory checks
  of "How it is checked" are run with both; the faster file becomes the default only if it scores as well there.
  *Outcome, 15 Dec 2026 (results.md):* it does not. The author's file stays the one to use: the 12 GB file
  writes 1.8 times as fast but answered fewer handoff questions (20 and 20 of 24 against 23 and 22 in the Coder
  mode) and fewer Arabic sums.
- **5 GB of memory left free** (20% slower than the engine's default, but its guard never tripped).
- **128,000 tokens of room:** the same writing speed as at 65,536 in the test, and reading is fast.
- **The low-memory line at 18 GB** as the app counts it (the engine counts about 4 GB less): under it, more than
  a third of the writing speed is gone (164 tokens a second against 269). The owner's PC has 20 to 22 GB free with little else open.
- **Stops after 30 minutes idle:** the same as the big models today; starting again takes about 15 seconds.
- **Freeze after 15 s without progress** (the engine's own limit is 60 s).
- **The page's stream shape stays Ollama's**, translated in the server.
- **Built on 42.1**, which is finished but not yet pushed: pushing 43 carries 42.1 with it.
- **Big thinker becomes Qwen4 at its highest thinking level**; Bonsai stays installed in Ollama for the switch-back.

## Left to the builder

- Module and function names, the fake engine's shape, where the freeze log lives.
- Whether helper rounds may run two requests at once on the engine (it can hold several) or stay one at a time.
- The wording of the new lines in the page, in the app's plain style.
