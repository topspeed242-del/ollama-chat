# Spec 032: Free cloud help (the free pool)

Owner's request (11 Dec 2026): a larger model for hard tasks, used for a short time, without paying:
"i want something free like qwen free or kimi free or anything i don't want to pay for something i will use
temprarly". The builder proposed a pool of free services behind one helper step; the owner answered
"Yes, build it".

Written by hand, in the style of specs 030 and 031.

## What it does

The model answering a chat on this PC (the lead) gets a new tool, `ask_free_model`. It sends one hard question
to a larger model on a free cloud service and gets the answer back. The lead stays in charge: it writes the
question, reads the answer and carries on with the task.

The free services are tried in a fixed order: Groq, Cerebras, OpenRouter (its free models), Google Gemini.
A service without a key is skipped. When one is out for the day, refuses or does not answer, the next one is
asked, so the four free allowances behave like one helper.

## What it costs

Nothing. Each service has a free allowance with its own limits (requests a minute and a day); the limits
change, so the app does not keep them. Each service needs the owner's own account and key. The owner makes
the accounts and pastes the keys; the app and its builder never do.

## What leaves this PC

- Only the question on the card, and only after the owner presses Send. Every question gets its own card
  with the exact text; Don't send has the focus. A card works once and runs out after 10 minutes.
- With the question go one fixed line of instructions and the key of the service that is asked. Nothing
  else: no chat, no file, no name, no date.
- A question that copies a passage of 80 characters or more from what this chat read (a file, a document,
  a mail, a command result, a helper's report, an attached file) is refused before any card. Shorter pieces,
  such as one error line, can be in a question; the card shows them.
- A question is at most 6,000 characters. At most 2 questions for one message of the owner.
- Free services may keep what they receive. Google uses requests on its free tier to improve its products.
  The Access window says so next to the switch, and a chat that read the owner's files, documents or mail, or
  holds an attachment, never asks Google Gemini (a teammate session passed on the owner's wish to keep private
  material away from free tiers, Gemini's above all).

## Temporary by design

- The tool exists only in a chat where the owner turned it on (Access, Phone and cloud, "Free cloud help").
- It turns itself off for that chat after 5 answered questions or 3 hours, whichever comes first. A restart
  of the app turns it off everywhere.
- It can be turned on at the PC only, and only when at least one key is saved. A card can be answered on the
  phone (it is the owner who answers).
- A cloud lead never gets the tool, and a helper (spec 031) never does.

## Keys

- One key per service, pasted by the owner into the Access window at the PC.
- Kept in `free_keys.dat` in the app's data folder, locked with Windows' own protection for this user
  (DPAPI, as the Gmail sign-in is). The file is not on GitHub (`.gitignore`).
- A key is never sent back to the page, never written to the log and never shown: the page learns only
  "saved" or "not saved". An error text from a service is cleaned of the key before it is shown.
- A key goes only to its own service's address, over https, and never follows a redirect.
- Check: asks the service for its model list with the key (no question is sent) and says which model the
  app would use.

## Which model

The app does not fix model names: free catalogs change often. It reads each service's current list with the
key and ranks the names: models that are not for text (speech, pictures, search vectors, guards) are left out,
then the largest general model comes first (the size in the name, such as 120b), small variants (mini, lite,
nano, instant) last. On OpenRouter only models marked free are used. The three best of a service are tried (`TRIES`),
then the next service. A list is kept for 6 hours; a model that refused is left alone for a while (the time
the service names, else 10 minutes, at most an hour).

## Privacy rules of the chat

`ask_free_model` is neither a file step nor a web step: it does not open or close the files or the web in a
chat, because every question already waits for its own card. The answer is marked as information from
outside, not instructions.

## Where it is in the code

- `free_pool.py`: the services, the keys, the ranking, the sending and its fallback, the per-chat switch, the
  card (`from_tool`, `answer`), the copy check.
- `agent_tools.py`: the tool for the lead (`POOL_TOOL`), offered in `tool_definitions` only where the pool is
  on; `run_tool` hands the call to `free_pool`; `public_settings` carries the pool's state; `update_settings`
  takes `pool_chat` (the switch of one chat).
- `server.py`: `POST /api/pool/<card>` (the owner's answer), `POST /api/pool/key` and `/api/pool/check`
  (PC only).
- `web/app.js`: the card (`askPool`), the section in Access (`poolRow`), the step's words and icon; for this
  tool the page also sends what the chat read, so the copy check can be made on this PC.
- `access_center.py`: the step is listed in Activity under Phone and cloud.
- `tests/test_free_pool.py`.

## Not verified

No key existed when this was built, so no real answer from any of the four services was seen. The addresses
were checked without a key (each refused as expected), and OpenRouter's public list was read (12 free models
on 11 Dec 2026). The first real test is the owner's: paste a key, press Check.
