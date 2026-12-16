# Ollama Chat

A private chat app for local models in [Ollama](https://ollama.com), running on this PC (Windows) and opened in
the browser at `http://127.0.0.1:8770`. It can also be used from a phone over Tailscale. Since version 43 one
model on the [Basalt](https://github.com/jesdga95/basalt) engine can answer the chats instead (see Engines).

- Model roles: Everyday, Coder, Big thinker, picked by hand or automatically (`models.py`).
- Access, off until switched on (`agent_tools.py`): read chosen folders, search the web, save and change text
  files, download files, run PowerShell commands. Every command, download and web step from a chat that read
  files needs a click, unless the owner allowed that kind for the chat's project folder (spec 016).
- Document search over a chosen library (`doc_search.py`), voice in and out (`voice.py`), Claude skills
  as playbooks (`skills.py`).
- Long chats are summarised so the model keeps them in mind (spec 012). What a model no longer sees stays
  findable (`chat_memory.py`, spec 039): the app looks in the chat's saved memory before each message goes to
  the model, and the model has `recall` and `keep_notes`. The same memory, as a package for other chat apps:
  https://github.com/topspeed242-del/chat-recall
- What fits this PC (`fits.py`, spec 044): if [llmfit](https://github.com/AlexsJones/llmfit) is installed,
  Settings lists the open models it ranks best for this PC's processor, memory and graphics card, for Everyday,
  Coder and Big thinker. A list to read: its speeds are llmfit's estimates, and the app installs nothing.

Each feature has its spec in `specs/` (Spec Kit). Bugs are written up in `.specify/bugs/`.

## Run

    python server.py

Python 3.11. The libraries are installed into `vendor/`, which is not in this repository
(`pip install --target vendor <package>`): anyio, httpx2, huggingface_hub, numpy, onnxruntime, tokenizers,
faster_whisper, ctranslate2, av, piper, pyyaml and their dependencies.

## Engines

The app answers chats with one of two engines; Settings has the switch (kept on the PC, changed at the PC only).

- **Ollama** (the default): the models you installed in Ollama, one loaded at a time, with the roles Everyday,
  Coder and Big thinker.
- **Basalt** (spec 043): one model, Qwen4, for everything. The app offers it as three modes that differ only in
  how long the model thinks: Everyday (answers at once), Coder (thinks), Big thinker (thinks longest). A mode
  change loads nothing: the model stays loaded. A change of the thinking level makes the engine read the chat
  again, because Qwen4's prompt begins with its level (measured: about 1.2 seconds for every 10,000 tokens of
  chat; with the same level the next answer starts in 0.2 seconds).

Basalt is not installed by the app. Download it and a `.basalt` model file yourself, then tell the app where
they are in `settings.json` (the app must be closed while you edit it):

    "engine": "basalt",
    "basalt": {
      "folder": "<the folder that holds bin/basalt.exe>",
      "model": "<the .basalt model file>",
      "dlls": "<a folder with the CUDA DLLs Basalt needs, if they are not on PATH>",
      "port": 8091
    }

`"options"` and `"engine_options"` in the same block are added to the model entry and the `engine` block of
the config file the app writes for Basalt (for example `{"kv": "nvfp4"}`).

Which model file: the app was checked with two files of Qwen4 35B (`specs/043-one-model-basalt/results.md`).
The author's file scored best and is the one to use on a 12 GB card with 32 GB of RAM; the community "12 GB"
file writes 1.8 times as fast and scores a little lower.

What the app does for it (`engine.py`): it starts Basalt when a message or a wake-up needs the model (about
15 seconds), sends one request at a time, and stops it when you press Unload, when a game needs the graphics
card, after 30 minutes without a request and when the app closes. Basalt 0.7.3 sometimes stops in the middle
of a request: a request without progress for 15 seconds is given up, the engine is started again and the
request is sent once more (the answer then says "The engine restarted. Asked again."; each case is one line
in `freezes.log`). What the model had thought in the try that stopped stays readable, in a closed box above
the new try ("How it reasoned before it stopped"). Short answers almost never meet this (4 times in 2,260 requests); an answer that takes
minutes to write often does, about once for every 3 minutes of writing, and no setting of Basalt's cured it
(`results.md`, "Long answers"). When the engine is started with less than 18 GB of the PC's memory free, the
first answer after it says so in a quiet line: more of the model is then read from the SSD while it writes,
and answers are slower (about half the speed with 15 GB free). The sidebar says the same before you ask: under
the model's name stands how much memory is free ("Memory: 21 GB free"; once the model is loaded, what was
free at its start). Document search, recall and the cloud model still use Ollama.

## Tests

    python -m unittest discover -s tests

## Not in this repository

`settings.json` (switches, folders, phone address), `chats/`, `backups/`, `index/` and logs stay on the PC.
So do the files the app writes for Basalt (`basalt.json` holds the path of your model file, `basalt.pid`,
`basalt.totals.json`, `basalt.log`, `freezes.log`).
Your own Google sign-in file for the Gmail option (`google_client.json`) and its saved sign-in (`gmail_token.bin`)
are also never part of the code: you make your own Google client (spec 019) and they stay on your PC.

## Safety

The app can read files, use the web and run PowerShell commands on the PC it runs on, so treat it like any
program that has that power. Everything is off until you switch it on, commands and downloads ask first, and
dangerous commands are refused (`agent_tools.py`). It listens on `127.0.0.1` only. Read the specs before you
turn Access on, and use it at your own risk.

## License

MIT, see `LICENSE`.
