# Spec 036: Models wake up sooner

The owner, 12 Dec 2026: "please improve the time it takes for the models to wake up it takes sometimes more
than 1 minute". Part of the round asked for the same day: "check again if there is a possibility for improving,
making models faster, check bugs, check what the models can do and make it better, check the speed, context,
compression".

Written by hand, in the style of specs 030 to 035.

## What the long waits were

Ollama's log (`%LOCALAPPDATA%\Ollama\server.log`, 847 requests, 84 waits of 15 s or more): nearly every wait
over a minute was Qwen4 (`qwen4-uncensored:35b`, 30 GB, about 30% of it on the card): about 22 s to load, then
reading a chat of 24,000 to 40,000 tokens at 450 to 700 tokens/s (42 to 59 s). On the idle PC the same reading
ran at about 1,150 tokens/s, so other programs (a game, a process holding 6.7 GB of memory) slowed it further.
The other models: Big thinker 38.5 s once (25 s load, 19,000 tokens), Everyday up to 30 s for a full 63,000
tokens.

Measured on the idle PC, 12 Dec 2026, each model loaded fresh:

| Model | Load | Reads (tokens/s) | Writes (tokens/s) |
|---|---|---|---|
| Everyday (gemma4) | 9.2 s (2.6 s when Windows still holds the file) | 2,559 | 61 |
| Coder (mimo) | 7.2 s (2.4 s) | 4,112 | 86 |
| Big thinker (bonsai) | 8.9 s (3.4 s) | 1,306 | 47 |
| Qwen4 | 22.4 s | 1,142 (1,292 with 4096 batches) | 41 |

The models are on drive C: (Kingston NV3), which read the Qwen4 file at 1.73 GB/s without the Windows file
cache; drive E: (Lexar NM790) read a large file at 5.05 GB/s. Qwen4 reads about 18 GB when it loads.

## What changed

1. The model wakes before the first word. Opening a chat, clicking into the message box, coming back to the
   app with the box focused, or opening the app wakes the chat's model (after 0.7 s, so passing through does
   not). Before, only writing, speaking or picking a model did. Such a wake-up is "soft":
   - it waits for the first words while a game or a video holds the graphics card (`server.card_busy`: no chat
     model on the card and the card more than 2.5 GB full, the line of spec 029);
   - it gives way to a wake-up for another chat or model (the owner opened another chat, or Auto sends the
     first words to another model); the same chat is never read twice at once (`"same": true`);
   - a wake-up made from the owner's words is never given up for a soft one.
2. After room is made in a long chat (older results shortened or the older part summarised), the model reads
   the chat's new start at once, instead of after the owner's next message (`generate`, after `settle`).
3. Qwen4 reads in batches of 4,096 tokens (`models.BATCH_BY_MODEL`): 13% faster in two measurements (1,142 and
   1,148 vs 1,292 and 1,307 tokens/s), the same writing speed, 192 MiB more of the card. The other models stay
   at Ollama's 512: 2,048 was no faster for them, and Big thinker no longer fit on the card (92%).
   `server.model_options` gives every request to a model the same options (chat, wake-up, summary, helper,
   picture reader): different ones make Ollama load the model again.
4. The phone's wake-up has the phone's tools. It had the PC's (three more), so every message from the phone
   read the whole chat again (code review, 12 Dec 2026).
5. The picture reader is asked with the model's own options and keep time, and a model that sees looks at a
   picture file itself (`look_at_file`). Before, a room of 8,192 and an unload right after made the chat's own
   model load twice and read the whole chat again.
6. A rule saved on its card counts from the next message (`learned.prompt_lines(before)`, the newest message's
   time). Added at once, it changed the instructions in the middle of the reply, which then read the whole
   chat again.
7. The status: "Waking up" no longer says "You started to write"; "Resting" says the model wakes when a chat is
   opened or the owner starts to write.

## Bugs fixed in the same round (code review, 12 Dec 2026)

- Free cloud help (spec 032): a chat that ran a command, read the PC's details, changed a file or was given a
  picture counted as a chat without private material, so Google Gemini could be asked from it. Those steps (and a
  stopped command's output so far) now count (`agent_tools.chat_kind`).
- Free cloud answers were always kept as examples for every chat (spec 034); they now keep the privacy of the
  chat they came from (`learned.keep_from_pool(private)`).
- The limit of 2 free cloud questions a message started again at a message written while the model worked (spec
  024) or at the note to carry on (spec 025) (`free_pool._asked_already`).
- A sum too large to work out (`2 ** 10 ** 400`) ended the reply with an error of the server; the model now hears
  that it could not be worked out (`run_tool`, calculate).
- A rules file (`learned.json`) with parts of the wrong shape made every chat on the PC fail; such parts now
  count as empty (`learned._load`).
- A helper's talk had no size limit and could outgrow the model's room, which lost all its work; past 75% of
  the room older results are shortened, then it writes its report. At its time limit a helper that took steps
  now reports what it found, instead of nothing (`helpers.run`, `helpers.ROOM`).
- The activity list (spec 028) left out a helper's steps; they are under Files now (`access_center.SECTION_OF`).
- Spec 032 said the two best models of a service are tried; the code tries three. The spec now says three.
- A rule the owner chose not to save: the model is told plainly that it is not saved and that, if it follows
  it, it is for this chat only. Before, Gemma answered that it would follow the rule "in this and all future
  chats" after a declined card; with the new note it said, twice, that the rule applies to this chat only
  because it was not saved.

In the calculator and `query_table` (spec 033 says what changed; tests in `tests/test_exact_tools.py`): long
numbers kept exact and rounded results marked "(rounded)", huge `floor`/`ceil`/`lcm` refused at once, every
failure as the tool's own message, one function call kept short (values up to 64 KB), a slow query on one file
holding up no other call, headers in double quotes read as their columns, tables cut at 200,000 rows or 200
columns saying so, 18-digit whole numbers kept exact, Excel cells without a reference in their own column, and
`data` always the first sheet.

In the page (`web/app.js`, tests in `tests/page_test.js`, run by `tests/test_budget.py`):

- A message written while the next reply waited for the summary of the reply before was lost; it is now sent.
- Try again (and New answer, Start over, Try with Big thinker) kept a summary that covered the answer being
  replaced; it came back in the middle of the new reply and hid the owner's question. A summary made while
  messages were taken out is no longer used either.
- A result taken out to make room could not be fetched again in the same reply ("Skipped: the same step
  again"); now it can. Such skipped steps also no longer count as failed steps (two showed the stuck card).
- The stuck card's Send (spec 035): a redraw could offer a second Send, and an answer that came while a new reply
  was written was pushed into it, or an older copy of the chat saved over a newer one. The card now goes before
  asking, and the answer joins the chat only if nothing changed; otherwise it is kept in Access, What it learned.
- In Auto, Continue was routed on the app's note to carry on instead of the owner's message: at 31 words it is
  not a short follow-up (`models.FOLLOW_UP_WORDS`), so a Coder or Big thinker task went on with Everyday. Ask in a
  new chat also took the note instead of the owner's message. The Auto wake-up now asks the router with the message being written,
  pictures and documents included, so it wakes the model that will answer.
- A message larger than the model's whole room by itself made the page summarise the whole older chat for
  nothing. Now it is refused at once with the reason, when it is too large even if the count came out 30% high
  (the page's count can be up to 29% high); a message that might fit is still tried.
- Opening another chat, starting a new one or deleting the open one waited (minutes) for the summary after a
  reply; the summary for the chat that was left is now given up. Stop ends a reply that waits for a summary at
  once.
- A refused free cloud switch showed "no key is saved" instead of the server's reason.
- Waiting messages put back into the box lost their pictures and documents (and their words, when the box was
  not empty).
- The page now tells the server which messages were written while the model worked or are notes to carry on, so
  the 2 free cloud questions of a message are counted across them.

Not fixed, and why:
- When the page gives up a summary (the owner left the chat), the server still finishes it, because the summary
  request does not notice the page has gone; the page drops the result, and the chat is summarised again after
  its next reply.
- Turning free cloud help on or off in a chat changes the model's tool list, so the next message reads the
  chat again once. It is rare and the list must say what the model may use.
- A helper on the same model as the chat can push the chat out of the engine's memory (the engine works on one
  chat at a time), so the chat may be read again after the helper. Helpers on another model avoid it.

## Not changed (the owner decides)

- Moving Ollama's models from C: to E: (about three times faster to read; worked out from the read speeds, not
  measured: Qwen4 would load in roughly 15 s instead of 22 s, the others in about 5 to 6.5 s instead of 7 to
  9 s). It needs Ollama stopped, 52 GB moved and `OLLAMA_MODELS` set.
- A process outside the app (`chatterbox-tts-api`, a text-to-speech server started 10 Dec) holds 6.7 GB of
  memory; Qwen4 runs partly from memory and slows when memory is short.
- Keeping models loaded longer: it would cost the card's memory while the owner plays games.

## Where it is in the code

- `web/app.js`: `wakeModel(picked, ready)`, `readySoon`, the `focus` and `visibilitychange` listeners, the end of
  `refreshStatus`, the wake-up after `settle` in `generate`, the status texts in `renderStatus`.
- `server.py`: `card_busy`, `warm` (soft, `sig`, `same`, `remote`), `warm_payload(remote)`, `model_options`,
  `helpers.ROOM`; `pictures.configure` gets the options and "sees itself".
- `models.py`: `BATCH_BY_MODEL`, `batch_for`. `pictures.py`: `request_for`, `sees_itself`.
  `agent_tools.py`: `look_at_file`, `asked_at`. `learned.py`: `prompt_lines(before)`.
- Tests: `tests/test_warm.py` (soft wake-ups, the card check, the phone's tools, Qwen4's batch),
  `tests/test_memory.py`, `tests/test_helpers.py`, `tests/test_pictures.py`, `tests/test_learned.py`,
  `tests/test_free_pool.py`, `tests/test_agent_tools.py`, `tests/test_access_center.py`.

## Verified

- Unit tests (`python -m unittest discover -s tests`).
- On the test copy (port 8771, its wake-up replaced by a recorder, nothing sent to Ollama): opening the app, the
  Qwen chat and the Gemma chat each sent one soft wake-up for that chat and model; clicking back into the box
  and typing sent no second one. With the final page: opening the app, the Qwen chat, the Gemma chat and a new
  chat each sent one soft wake-up, with no error on the page or the server.
- The page's fixes: `node tests/page_test.js` (21 tests; 18 of the first 20 fail on the page before the fixes).
- The batch sizes and load times above, measured with the app's own requests on the idle PC.
- With the app's own requests and tools on a copy of the settings (test files in a throw-away folder), each role
  model found the right total in a CSV file and in an Excel file with `query_table`, and said a declined rule
  was for this chat only: Everyday (Gemma; its CSV answer 22,757.9 for 22,757.90), Coder (mimo) and Big
  thinker (bonsai). Coder and Big thinker also got a percentage and a count of days right with `calculate`.

## Not verified

- A soft wake-up on the owner's PC while a game runs (the card check is unit-tested only).
- The time saved in daily use: it depends on how long the owner reads or types before sending.
