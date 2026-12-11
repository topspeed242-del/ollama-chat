# Every model ran on the processor after Ollama updated itself

**Found 10 Dec 2026** while rechecking the engine at the owner's request ("recheck again the context and
compression and engine"). Not reported by the owner: answers would simply have been many times slower.

## What happened

Right after the PC was switched on at 22:15, Ollama updated itself from 0.40.19 to 0.40.21. Its installer
stops Ollama, copies the new files and starts it again. The chat app saw "Ollama is not answering" in the
middle of that and started Ollama itself, as it is meant to do after a crash.

| Time | Where | What |
|---|---|---|
| 22:16:05 | Ollama's log (0.40.19, `server-2.log`) | `inference compute ... library=CUDA ... "NVIDIA GeForce RTX 5070"` |
| 22:16:28 | the app's `server.log` | `started ...\Programs\Ollama\ollama app.exe` |
| 22:16:30 | Ollama's log (0.40.21, `server-1.log`) | `inference compute id=cpu library=cpu ... total="31.1 GiB"` |
| 22:16:32 to 22:16:47 | `lib\ollama\cuda_v13` | the graphics-card files are written by the installer |
| 22:17:06 | `upgrade.log` | the installer starts `ollama app.exe` (it was running already) and closes |
| 22:38:30 | Ollama's log (`server.log`) | after the restart: `library=CUDA ... "NVIDIA GeForce RTX 5070"` |

Ollama looks for the graphics card once, when it starts. It started two seconds before its card files
existed, found only the processor, and kept that until its next start. `ollama app.exe` was a child of the
app's `pythonw.exe`, which confirms who started it.

## Fix

Applied at once: Ollama restarted at 22:38:23; its log shows `library=CUDA ... RTX 5070 ... available="10.8 GiB"`
again. Speeds after it: Everyday 74 tokens a second, Coder 105, Thinker 64, all 100% on the card.

In the app (`server.py`, `web/app.js`):

1. **The app does not start Ollama while its update is being installed.** `installing()` is true while
   something in Ollama's `lib\ollama` folder changed in the last 90 seconds, or `OllamaSetup*` is running.
   `start_ollama()` then waits and says so once in the log; the page keeps showing "Starting Ollama", and the
   installer starts Ollama itself. A crash is still restarted as before (nothing in that folder is new then).
2. **The app notices when Ollama runs without the card.** `engine_found()` reads the `inference compute`
   lines at the top of Ollama's own log; `card_state()` says `lost` when this PC has an NVIDIA card
   (`nvidia-smi` exists) and Ollama found only the processor. `/api/status` carries it as `card`.
3. **The page says so, with the fix.** Status "Slow: no graphics card", and a note "Ollama is running without
   the graphics card, so answers are many times slower" with a **Restart Ollama** button
   (`POST /api/engine/restart`, at the PC only, refused while an update installs; it stops Ollama and
   everything it started, then starts it again). On the phone the note says to do it at the PC. The note goes
   away by itself when the card is back.
4. **A model that is only partly on the card is shown too.** `/api/status` has `on_card` (percent of each
   loaded chat model on the card). Under 100 the status reads "Ready, but slow" and the tip says why: other
   programs are using the card's memory. A model that needs more memory than the card has is not part of
   this fault (added 11 Dec 2026): the server reads the card's size from the same line of Ollama's log
   (`card_bytes()`, `total="11.9 GiB"`) and names such models in `too_big`, and the page shows "Ready" for
   them with the reason in the tip. Before, a 30 GB model that sat 33% on the 12 GB card was called slow
   and explained with "other programs"; closing them would not have helped, and it wrote 49 tokens a
   second at 09:55 that day.

`~/.claude/tool-setup/ollama-restart.cmd` is the script that did the first restart (it leaves other
llama.cpp servers alone: only programs under `Programs\Ollama` are stopped).

## Verdict: verified

- `tests/test_engine.py`, 11 tests: not started while installing; started once otherwise; `installing()` by
  file age and by the installer's name; card found, lost or not known from real log lines; the card's memory
  from those lines (one card named twice counts once, two cards add up, the processor's memory is not a
  card's); the status fields, with a model that needs more than the card has; restart stops both Ollama
  programs with everything they started and is refused during an update.
- Live: after the restart all three models load 100% on the card (table above).
- Live in the page (11 Dec 2026, test copy, the status given to the page by hand, Ollama itself not touched):
  with `card: "lost"` the status reads "Slow: no graphics card" and the note appears with **Restart Ollama**;
  a click answers "Starting Ollama" and "Ollama is restarting. It is ready again in about 15 seconds."; the
  note goes away when the status is normal and comes back when the card is lost again; dark and light; at
  375 px wide the text has its own line and the button sits under it (`web/app.css`, `.notice`). A model
  at 31% on the card reads "Ready, but slow" when other programs hold the card, and "Ready" with its own
  tip when it is named in `too_big`.
- Live on the app itself (port 8770): while a 30 GB model was loaded 31% on the card, `card` stayed empty and
  `too_big` named it, so a model that is too large does not raise the "no graphics card" alarm; the card's
  size is read from the real log as 11.9 GiB.

Not covered by a test: a second self-update of Ollama with the guard in place (it happens when Ollama
releases its next version).
