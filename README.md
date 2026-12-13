# Ollama Chat

A private chat app for local models in [Ollama](https://ollama.com), running on this PC (Windows) and opened in
the browser at `http://127.0.0.1:8770`. It can also be used from a phone over Tailscale.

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

Each feature has its spec in `specs/` (Spec Kit). Bugs are written up in `.specify/bugs/`.

## Run

    python server.py

Python 3.11. The libraries are installed into `vendor/`, which is not in this repository
(`pip install --target vendor <package>`): anyio, httpx2, huggingface_hub, numpy, onnxruntime, tokenizers,
faster_whisper, ctranslate2, av, piper, pyyaml and their dependencies.

## Tests

    python -m unittest discover -s tests

## Not in this repository

`settings.json` (switches, folders, phone address), `chats/`, `backups/`, `index/` and logs stay on the PC.
Your own Google sign-in file for the Gmail option (`google_client.json`) and its saved sign-in (`gmail_token.bin`)
are also never part of the code: you make your own Google client (spec 019) and they stay on your PC.

## Safety

The app can read files, use the web and run PowerShell commands on the PC it runs on, so treat it like any
program that has that power. Everything is off until you switch it on, commands and downloads ask first, and
dangerous commands are refused (`agent_tools.py`). It listens on `127.0.0.1` only. Read the specs before you
turn Access on, and use it at your own risk.

## License

MIT, see `LICENSE`.
