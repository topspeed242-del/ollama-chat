# Spec 037: Watching the Big thinker at work

The owner, 12 Dec 2026, while the Big thinker (`bonsai-2:27b`) worked on a long task: "watch bonsai while working
now fix its issues if you found also find a way to increase its memory".

Written by hand, in the style of specs 030 to 036.

## What was watched

One chat, 20:22 to 20:41: a task of more than 60 steps (find an app in an Android emulator, pull it, decompile it
with jadx into 10,021 files, read its code). Ollama's log and the chat file, read while it ran.

- Speed was fine: 46 to 55 tokens/s written, 1,000 to 1,450 read, 100% on the card, 49,152 tokens of room.
- It stopped twice at the 25-step limit of a task with a plan and asked "Want me to continue?". That is the limit
  working as made (spec 029); the owner said yes each time.
- The room filled up about every 3.5 minutes. Each time the app took old results out (spec 021), and the model
  read the chat again from the place of the first one taken out: 20,868 tokens in 15.5 s at 20:29, 18,592 in
  14.0 s at 20:33. The Big thinker is a hybrid model (48 of its 64 layers keep a running state instead of a
  cache per token), so the engine can only go back to a saved point, not to any place in the chat. About 7% of
  its working time went into these re-reads. A larger room makes them rarer.

## Problems found, and what changed

1. **Searching inside files cost steps.** In all saved chats, 18 of the Big thinker's 43 commands (and 13 of
   Qwen4's 44) searched inside files with PowerShell, and a third of them failed or came back empty:
   `Select-String ... -Recurse` (no such parameter), a `Where-Object { Select-String ... | Out-Null }` that never
   keeps a file, wildcard paths that miss folders. In this chat it took 5 of 25 steps, then 2 more after the
   first "yes".
   New tool `search_text` (agent_tools.py): the lines that contain a text, in the text files of a folder and its
   subfolders or in one file, with line numbers, grouped by file. Several texts separated with `|` (as models
   write them), `files` such as `*.java`, `regex`, `match_case`. Case is ignored unless asked. Limits: 80 lines,
   10 from one file, files up to 4 MB, 50,000 files, 20 s; a long line shows 200 characters around the match.
   Programs, pictures and Office files are skipped (read_file reads Office files). A regular expression that
   repeats a group that repeats itself, such as `(a+)+`, is refused: it can take minutes on one line, and a line
   cannot be stopped. Same rules as reading: allowed folders only, private files never, closed to the web side
   and the cloud like the other file tools (PRIVATE_TOOLS), offered to helpers (helpers.py). Measured on the
   decompiled app: 10,021 files in 1.3 to 1.7 s. run_command's description and the "Reading files" line of the
   instructions point to it.
2. **A missing file looked like a broken tool.** The Big thinker asked read_file for `ytvclib\Channel.java`,
   `Team.java`, `Event.java` and `ytvlib\LiveTvViewModel.java`; each is one or two folders further down
   (`ytvclib\data\model\Channel.java`). After four "not found" it told the owner "The read_file tool is having
   path issues" and switched to PowerShell. Now a missing file makes the app look below the nearest folder that
   exists (2 s at most, allowed folders only, hidden and private files left out) and name up to 5 files with
   that name: "There is no file at that path, but files with that name are in subfolders: ...".
3. **Bash's `2>/dev/null`.** In PowerShell 5.1 it writes to the file `C:\dev\null`, which fails, so the whole
   command counted as failed (4 of the Big thinker's commands, 5 of Qwen4's). repair_command turns it into
   `2>$null` (and `>/dev/null`, `&>/dev/null`, `>>`) before the card is shown, outside quotes only: inside
   `adb shell "..."` it belongs to Android's shell and stays.

## More room for the Big thinker

From its load log (Ollama 0.40.21, 48K room):

| Part | On the card |
|---|---|
| Weights | 6,921 MiB |
| Cache (16 of 64 layers keep one; q8_0) | 1,632 MiB, 34 KiB a token |
| Running state | 150 MiB |
| Work space | 340 MiB |
| Picture reader (projector) and its work space | 600 + 248 MiB (llama.cpp estimates 873) |

The card held 11,687 of 12,227 MiB while it worked. Each 8K tokens more room takes 272 MiB.

Ways found:

- **The picture part off the card.** Ollama's engine reads `LLAMA_ARG_MMPROJ_OFFLOAD` (found in
  `libllama-common.dll`); `0` keeps every model's picture reader in the PC's memory. That frees about 850 MiB,
  enough for 72K (73,728) at today's margin or 64K with 270 MiB more margin. The model keeps seeing pictures;
  turning a picture into tokens then runs on the processor (slower, to be measured). It applies to every model
  Ollama runs, so the Everyday model's pictures go through the processor too.
- **A Big thinker without eyes.** A copy of the model made from its weights file alone (a Modelfile without the
  second `FROM`), as the thinker role. Same 850 MiB, only for this model; pictures in its chats go to the
  Everyday model as for any model that cannot see (spec 026), which swaps models on the card.
- Not taken: a q4_0 cache for all models (half the cache, but answers over long text get worse); a smaller read
  batch (about 170 MiB).

### What was done (owner's yes, 12 Dec 2026, 22:44 to 22:58, the PC idle)

The first way, with a second setting it turned out to need. `~/.claude/tool-setup/ollama-mmproj-cpu.cmd` sets two
user environment variables and restarts Ollama; `ollama-mmproj-cpu-undo.cmd` removes both (then set the Big
thinker back to 49152). That restart also installed an Ollama update that was waiting (0.40.21 to 0.40.22).

- `LLAMA_ARG_MMPROJ_OFFLOAD=0`: the load log says `mtmd_backends: using CPU backend`. The card held 10,543 MiB at
  48K instead of 11,687.
- `LLAMA_ARG_FIT_TARGET=256`: the engine checks at each load that the card keeps a margin free, and moves layers
  to the processor if not. Its margin is 1,024 MiB plus the picture reader's 848 MiB, counted even when the reader
  is on the processor. With that, 64K put 5 of 65 layers on the processor (87% on the card, 23 tokens/s instead
  of 40). At 256 the margin is 504 MiB for the Big thinker (256 plus the reader's work space). Ollama lists the
  name in its server config.
- `CTX_BY_MODEL["bonsai-2:27b"]` = 73,728 (models.py, test_models.py).

Measured straight against Ollama, each model loaded fresh, a filler text with a code hidden at its start:

| | Card used (of 12,227 MiB) | On the card | Written | Read | Code found |
|---|---|---|---|---|---|
| Big thinker 48K, before (10 Dec) | 11,670 | 100% | 47/s | 1,350/s | yes |
| Big thinker 64K, 60,800 tokens in | 11,223 | 100% | 39 to 40/s | 1,172/s | yes |
| Big thinker 72K, 68,500 tokens in | 11,268 (960 free) | 100% | 38 to 40/s | 1,157/s | yes |
| Everyday 64K, 60,800 tokens in | 8,960 | 100% | 56/s | 1,408/s | yes |
| Qwen4 64K, 60,800 tokens in | 11,654 | 33% (31% before) | 50 to 55/s | 787/s* | yes |

The engine's check at 72K: "will leave 1051 >= 504 MiB". Writing is slower than at 48K because the room is
fuller, not because of the change. *Qwen4 read with the default batch of 512 here; the app asks 4096 (spec 036).
Qwen4 has no picture reader, so it is the one model whose margin shrank (256 MiB instead of 1,024); the card
still had 570 MiB free with it, about as before.

Pictures (a made-up 1600x1000 invoice; both models read number and total right, before and after):

| | Reader on the card | Reader on the processor |
|---|---|---|
| Big thinker, each picture | 7.9 s first, then 1.8 s | 12.7 s |
| Everyday, first picture | 1.0 s | 4.2 s |

No saved chat has a picture in it, so the slower reading costs little in practice. If pictures become common,
the second way (a Big thinker without eyes) gives the same room without it.

The app server was restarted (22:58) and reports the Big thinker's room as 73,728. An open page needs a reload
for the new tool's icon and words.

## Verified

- `python -m unittest discover -s tests`: all 399 pass, including the new SearchTextTests (search, limits, regex,
  refusals, missing-file names), the `/dev/null` repair and the Big thinker's new room.
- `node --check web/app.js`, `node tests/budget_test.js`, `node tests/page_test.js`: pass.
- search_text on the real decompiled folder, outside the app (read only): the class the Big thinker looked for
  in 6 steps was found in 1.3 s.
