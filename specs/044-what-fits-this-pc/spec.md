# Spec 044: What fits this PC

The owner, 16 Dec 2026, sent the llmfit project ("also add this") and, asked whether a "What fits this PC" list
in the app's Settings, filled from `llmfit recommend --json`, was meant: "yes this is what i want".

## What was there

- The app runs one model on this PC (spec 043). Nothing in the app says which other open models this PC could
  run, or how fast.
- llmfit (github.com/AlexsJones/llmfit, MIT) is a command-line program the owner installs. It reads the
  processor, the memory and the graphics card and ranks the open models in its own list for fit and speed.
  `llmfit recommend` only reads: its own help says "SIDE EFFECTS: None".

## What it must do

- **FR-1 A section in Settings.** Settings has a part "What fits this PC" between the settings kept on the PC and
  the keyboard shortcuts. It is filled when Settings opens, not when the page loads.
- **FR-2 The PC in one line.** The processor, the memory and the graphics card with its memory, as llmfit read
  them, e.g. "AMD Ryzen 7 9800X3D · 31 GB memory · NVIDIA GeForce RTX 5070, 12 GB".
- **FR-3 Three short lists, one shown at a time.** Everyday, Coder and Big thinker, the app's three kinds of
  work, chosen with the same kind of switch as "Light or dark". They are llmfit's use cases general, coding and
  reasoning, its five best each, only models it calls a good or perfect fit. A row says the model's name, who
  uploaded it, its size, the file kind, the memory it needs, the chat length the estimate is for, and the
  estimated speed. A model that Ollama already has on this PC is marked "on this PC".
- **FR-4 Honest about what it is.** Under the lists: these are llmfit's picks from its own list, which holds
  many little-known uploads; the speeds are its estimates, not measured here; the model this app runs on Basalt
  is not in that list.
- **FR-5 Kept for an hour.** The server asks llmfit once (three calls side by side, about five seconds) and
  keeps the answer for an hour. "Check again" asks anew, at the earliest 20 seconds after the last look.
- **FR-6 Without llmfit.** When the program is not on this PC the part says so in one line and names the
  project. Nothing else changes, and the app never installs it. The program is looked for in the folders of
  the PATH and in the user's own tools folder; only the program itself counts, never a script of the same name
  and never a file in the folder the app was started in.
- **FR-7 When llmfit fails.** No answer in 30 seconds, an error or an answer that is not what was expected: the
  part says "llmfit did not answer" and "Check again" stays. One list failing leaves the other two: the failed
  list says "llmfit did not answer" in its place (not "nothing fits"), and a look with a failed list is asked
  again at the next look after 20 seconds, not kept for the hour. A call that runs out of time is ended with
  every program it started, and is never waited for without a limit.
- **FR-8 What comes back is data.** Names and numbers from llmfit are cut to a sensible length, shown as plain
  text and never run or opened. A number no PC has (above ten million, or not a number) is left out. The app
  passes llmfit nothing from a chat and nothing the page sends.
- **FR-9 From the phone.** The list can be read from another device. "Check again" works only at the PC.

## Edge cases

- Two Settings windows at once ask llmfit once: the second waits for the first.
- The graphics card is busy (the app's own model is loaded): the list stays the same, because llmfit counts
  the card's whole memory, not what is free at that moment (checked 16 Dec 2026).
- llmfit returns fewer than five models, or none: the list shows what there is, or "Nothing in llmfit's list
  fits."
- A later llmfit changes its words for fit and mode to codes: the app reads the label fields first and falls
  back to the codes.

## How it is checked

- `tests/test_fits.py`: the calls made to llmfit, the tidy answer, the hour it is kept, "Check again", a
  missing program, a failed or slow call, odd data, two askers at once, and the two routes of the server. No
  test starts the real llmfit.
- `tests/page_test.js`: the PC line, the rows' words, the switch between the three lists, the states without
  llmfit and after an error, and that Settings asks when it opens.
- A look at the real section in a test copy of the app, light and dark.

## Not changed, and not wanted

- The app does not download, install or start any model from this list. It is a list to read.
- The model picker, the engine and the chats are untouched.
- No telemetry: `llmfit bench --share`, `download`, `update` and `serve` are never called.

## Calls I made (the owner may change any of them)

- Three lists that follow the app's modes, five rows each, instead of one long list.
- "Good" as the lowest fit shown: a model that only just runs is not a recommendation.
- The list is read only when Settings opens: llmfit takes about five seconds and measures the memory's speed
  while it runs.
- Version 44, a spec of its own: this is not part of the one-model work of spec 043.
