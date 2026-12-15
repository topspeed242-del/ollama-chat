# One model on Basalt: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Every chat mode of the app (Everyday, Coder, Big thinker, Auto) can be answered by one Qwen4 model on
the Basalt engine, which the app starts, stops, watches for freezes and retries; Ollama stays one setting away.

**Architecture:** A new module `engine.py` is the only place that speaks Basalt's OpenAI-style language. It
turns the app's Ollama-shaped requests into Basalt requests and Basalt's stream back into the Ollama-shaped
lines the page already reads, and it owns the engine process (start, adopt, stop, freeze, retry, idle). The
server routes **by model name**: a mode name (`qwen4:everyday`, `qwen4:coder`, `qwen4:thinker`) goes to
`engine.py`, any other name goes to Ollama exactly as in 42.1. The `engine` setting decides which names
`status()` offers and how a name of the other engine is mapped.

**Tech Stack:** Python 3 standard library, plain JavaScript, unittest, node test scripts.

**Spec:** specs/043-one-model-basalt/spec.md (approved by the owner 15 Dec 2026: "Yes, build 043 first").

## Global Constraints

- No text from the owner's chats, no private path and no private name in the repo, tests, specs or commits.
- With `engine` unset or `"ollama"` the app behaves as in 42.1 and every existing test passes unchanged
  (one exception, Task 1 step 1: a test that fails by the day of the week).
- No test may reach a real engine: `tests/offline.py` blocks port 8091 as it blocks 11434; the fake engine
  listens on a port the system gives it.
- Values from the spec: room 128,000 tokens (engine context 131,072); 5 GB of memory left free
  (`ram-reserve-mib` 5120); engine stopped after 30 minutes without a request; freeze after 15 s without
  progress; one retry; soak limit 1 freeze in 50; version "43" (`APP_VERSION`, `PAGE_VERSION`).
- Modes: Everyday thinks only when switched on (then "low"); Coder thinks ("high"); Big thinker thinks at the
  highest level ("max"). Levels offered: `low`, `high`, `max`.
- Copy fixed by the spec: "Starting the model, about 15 seconds", "The engine restarted. Asked again.",
  "Use Ollama for now", "Engine", "Basalt (one model)", "Ollama (the models as before)", "Qwen4 · Coder".
- Search (`doc_search.embed`) and the Cloud entry keep their Ollama calls. Ollama and its models are not
  touched. Basalt is run as shipped.
- Look: the app's beige and teal, its current places.
- Tests: `cd tests && python -m unittest discover -s .` (runs the node tests too). Server tests of this spec:
  `tests/test_one_model.py`; the fake engine: `tests/fake_engine.py`; page tests in `tests/page_test.js`
  under "043:".

## Review Focus

1. The page closes the connection (Stop) while the engine is starting or answering: the engine's request is
   closed, the lock is released, the next request is not blocked. (Task 2 `test_a_closed_stream_frees_the_engine`.)
2. A long chat is read in silence for longer than 15 s: not taken for a freeze. (Task 2
   `test_a_long_read_is_not_a_freeze`.)
3. A chat saved with a model of the other engine, sent by a page opened before the switch: answered by the
   same mode on the engine in use, never treated as a cloud model. (Task 3 `test_a_stale_name_is_mapped_not_cloud`.)
4. The app was killed and left its engine running: the next start uses it and can still stop it; another
   program on the port is not taken for it. (Task 2 `test_an_engine_left_running_is_adopted`,
   `test_a_stranger_on_the_port_is_not_adopted`.)
5. Two requests at once (PC and phone, or a reply and a ready note): the second waits its turn and its wait
   is not counted as a freeze. (Task 2 `test_two_requests_take_turns`.)

---

### Task 1: Names and the wire translation (`engine.py`, pure functions)

**Files:** Create `engine.py`, `tests/test_one_model.py`. Modify `tests/test_careful.py:127-131`.

**Interfaces (produced):**
- `MODEL = "qwen4"`, `TITLE = "Qwen4"`, `ROOM = 128000`, `ENGINE_CTX = 131072`, `KEEP_MINUTES = 30`,
  `LEVELS = ["low", "high", "max"]`, `THINK = {"everyday": (False, "low"), "coder": (True, "high"),
  "thinker": (True, "max")}` (thinks by default, default level).
- `mode_name(role: str) -> str` ("qwen4:coder"); `mode_of(name) -> str` (role or ""); `is_mode(name) -> bool`;
  `title(name) -> str` ("Qwen4 · Coder", labels from `models.LABELS`).
- `to_openai(payload: dict) -> dict`: Ollama-shaped chat request to an OpenAI chat request. `model` becomes
  `MODEL`; `stream` true with `stream_options.include_usage`; `images` become `image_url` parts with a data
  URL (type sniffed from the base64 start: png, jpeg, gif, webp); a tool call gets the id `call_<n>` (n counts
  the calls of the whole request, so the text is the same on every request) and its arguments as a JSON
  string; a tool result gets the id of the oldest unanswered call of that name; `think` False -> effort
  "none", True -> the mode's level, a level -> itself ("medium" -> "high", "xhigh" -> "max"), absent -> the
  mode's default; `options.num_predict` -> `max_tokens` (absent: -1, the rest of the room);
  `options.temperature` -> `temperature`; `tools` passed on; nothing else of Ollama's is sent.
- `class Stream(name)`: `feed(line: bytes) -> list[dict]` takes one SSE line and returns Ollama-shaped lines:
  thinking (`message.thinking`), text (`message.content`), tool calls (once, whole, arguments as an object,
  `{}` if they do not parse) and the last line `done: true` with `done_reason` ("length" stays, all else
  "stop"), `prompt_eval_count`, `eval_count`, `eval_duration` (ns, from the engine's speed). Lines that are
  not `data:` (the engine's `: keep-alive`) give nothing. `progress: bool` is true after a line that carried
  text, thinking or tool-call text.
- `too_long(text: str) -> dict | None`: Basalt's refusal ("request exceeds the context window: prompt (N
  tokens) ... context (M)") as `{"tokens": N, "room": M}`.

- [ ] **Step 1:** `test_the_instructions_stay_short` fails on days with a long name (the prompt holds
  today's date): patch `agent_tools.today_line` in that test to a fixed line of the longest date. Run it: PASS.
- [ ] **Step 2: failing tests** in `tests/test_one_model.py`, class `TranslateTests`:
  `test_mode_names` (`mode_name("coder") == "qwen4:coder"`, `mode_of("qwen4:thinker") == "thinker"`,
  `mode_of("gemma4:12b") == ""`, `title("qwen4:coder") == "Qwen4 · Coder"`);
  `test_a_request_is_put_in_openai_shape` (system, user, assistant with one tool call, tool result: ids
  `call_1`, arguments a JSON string, result carries `tool_call_id` `call_1`; no `keep_alive`, `options`,
  `truncate`, `think`); `test_two_calls_of_one_tool_keep_their_order`; `test_a_picture_becomes_a_data_url`
  (png and jpeg starts); `test_thinking_follows_the_mode` (everyday absent -> "none", everyday True -> "low",
  coder absent -> "high", thinker True -> "max", coder False -> "none", coder "low" -> "low");
  `test_the_reply_length_and_temperature` (num_predict 1 -> max_tokens 1; none -> -1; temperature 0.2);
  `test_basalts_too_long_wording_is_read` (both of its wordings; another 400 -> None).
  Class `StreamTests`: `test_text_thinking_and_counts` (chunks of `reasoning_content`, `content`, the usage
  chunk with `timings.predicted_per_second` 150 and 300 completion tokens -> `eval_duration` 2e9; counts as
  given); `test_tool_call_pieces_become_one_call` (name in one chunk, arguments in three);
  `test_arguments_that_do_not_parse_become_empty`; `test_a_reply_cut_by_the_room` (`finish_reason` "length");
  `test_keep_alive_lines_are_not_progress`.
- [ ] **Step 3:** run `python -m unittest test_one_model -v` in `tests`. Expected: errors, no module `engine`.
- [ ] **Step 4:** write `engine.py` to the interfaces above.
- [ ] **Step 5:** run again. Expected: all pass. Then the whole suite: all pass.
- [ ] **Step 6:** commit "043: engine layer, names and wire translation".

### Task 2: The engine process: start, adopt, stop, turns, freeze, retry (`engine.py`)

**Files:** Modify `engine.py`, `tests/test_one_model.py`, `tests/offline.py`. Create `tests/fake_engine.py`.

**Interfaces (produced):**
- Errors: `EngineError(OSError)` (str is a sentence for the owner); `TooLong(EngineError)` with `.tokens`,
  `.room`; `LowMemory(EngineError)` with `.free_gb`, `.programs`; `NotSetUp(EngineError)`.
- `class Basalt`: `configure(conf: dict, data_dir: str)` with `conf = {"folder", "model", "port", "dlls",
  "options": {}, "engine_options": {}}`; `problem() -> str` ("" when the folder, `bin/basalt.exe` and the
  model file exist); `state() -> {"state": "stopped"|"starting"|"ready", "percent": int, "note": str}`;
  `ready() -> bool`; `ensure(stop=None, force=False)`; `stop(why: str) -> bool`;
  `stream(payload, kind="chat") -> generator of dict` (Ollama-shaped lines, plus `{"restart": True}` and
  `{"error": str, "code": "engine_froze"}`); `chat(payload, timeout=600, stop=None, kind="chat") -> dict`
  (one Ollama-shaped reply: `message.content`, `.thinking`, `.tool_calls`, the counts);
  `tick(busy: bool) -> bool` (stops it after `IDLE_STOP` = 1800 s unused; True when it did);
  `idle_seconds() -> float`; `before_start` (a callable the server sets: frees Ollama's chat models).
  Seams for tests: `popen`, `kill(pid)`, `free_memory() -> bytes`, `clock`, `FREEZE`, `READ_SPEED`,
  `START_WAIT`.
- Start: writes `<data_dir>/basalt.json` (`version` 2; one model entry: the model file, alias `qwen4`,
  `gpu` 0, `kv` "int8", `max-context` 131072, `vision` "dynamic", then `conf["options"]`; `engine`:
  `ram-reserve-mib` 5120, then `conf["engine_options"]`; `server`: `host` "127.0.0.1", `port`), runs
  `<folder>/bin/basalt.exe serve --config <file>` in `<folder>` with `conf["dlls"]` first in PATH, no window,
  output to `<data_dir>/basalt.log`, and writes `<data_dir>/basalt.pid` (`{"pid", "port"}`). Ready when
  `/health` says `loaded`; `START_WAIT` 180 s, then `EngineError`.
- Adopt: at the first `ensure()`, a pid file whose process lives and whose port answers `/health` with
  `service` "basalt" and `/v1/models` holding `qwen4` is used as is. A port that answers anything else: the
  next free port (up to 9 higher).
- Memory (FR-7): before a start with less than 5 GB free and `force` false: `LowMemory`.
- Turns: one request at a time, by a lock; time spent waiting for the turn or for the start is not freeze time.
- Freeze (FR-6): no progress for `FREEZE` (15 s) after the first progress; before it, `FREEZE` plus the
  request's characters / 3 / `READ_SPEED` (2,000 tokens/s): the engine sends nothing while it reads. A
  freeze, a dropped connection or a 5xx: one line in `<data_dir>/freezes.log` (time, kind, mode, characters
  of the request, what happened; never text), the engine is killed and started, `{"restart": True}` is
  given, and the request is sent once more. A second failure of the same request: the error line.
- A 400 that `too_long` reads raises `TooLong` before any line.
- `tests/fake_engine.py`: `class FakeEngine` (a real local HTTP server on a system-given port, in a thread):
  `/health` (`loading` for `slow_start` seconds, then `loaded`), `/v1/models`, `/v1/chat/completions` playing
  a script per request: `say(text, thinking="", calls=[], usage=...)`, `freeze()` (headers, optional first
  words, then only keep-alive lines), `silent(seconds)` then an answer, `refuse(tokens, room)`, `drop()`.
  It records each request body. `FakePopen` starts and stops a `FakeEngine` in place of `basalt.exe`.

- [ ] **Step 1: failing tests**, class `ProcessTests`: `test_the_config_file_the_engine_gets` (values above,
  options merged, host 127.0.0.1); `test_start_waits_until_loaded` (state "starting" with a percent, then
  "ready"); `test_not_set_up_says_what_is_missing` (no folder; no model file);
  `test_low_memory_stops_the_start_until_forced`; `test_an_engine_left_running_is_adopted`;
  `test_a_stranger_on_the_port_is_not_adopted` (next port used); `test_stop_kills_it_and_removes_the_pid_file`;
  `test_idle_for_30_minutes_stops_it` (fake clock; not while a request runs);
  `test_ollamas_models_are_freed_before_a_start` (`before_start` called once).
  Class `CallTests`: `test_a_reply_arrives_in_ollamas_shape` (`chat`); `test_a_stream_gives_ollama_lines`;
  `test_too_long_is_raised_with_its_numbers`; `test_two_requests_take_turns`;
  `test_a_closed_stream_frees_the_engine`; `test_stop_ends_a_call` (`stop()` true mid-answer).
  Class `FreezeTests` (`FREEZE` 0.3 s): `test_a_freeze_restarts_and_asks_again` (lines: text, `restart`,
  text, done; the fake was started twice; one line in `freezes.log` without the request's text);
  `test_a_second_freeze_is_an_error_line` (`code` "engine_froze"); `test_a_long_read_is_not_a_freeze`
  (60,000 characters, silent for 3 × `FREEZE`, answered: no restart); `test_a_dropped_engine_is_retried`
  (`drop()`); `test_chat_starts_over_after_a_restart` (`chat` returns only the second answer).
- [ ] **Step 2:** run. Expected: fail, `engine.Basalt` missing.
- [ ] **Step 3:** `tests/offline.py`: `PORTS = (11434, 8091)`; write `tests/fake_engine.py`; write `Basalt`.
- [ ] **Step 4:** run. Expected: pass; whole suite passes.
- [ ] **Step 5:** commit "043: the engine process, turns, freeze and retry".

### Task 3: The server routes by model name

**Files:** Modify `server.py`, `agent_tools.py` (`load_settings`, `update_settings`, `public_settings`),
`pictures.py` (`describe`), `helpers.py` (`pick`), `tests/test_one_model.py`.

**Interfaces:**
- Consumes: Task 1 and 2.
- Produces: settings keys `engine` ("ollama" by default, or "basalt") and `basalt` (`folder`, `model`, `dlls`
  strings, `port` int 8091, `options`, `engine_options` dicts); `update_settings({"engine": ...})` at the PC;
  `public_settings()["engine"]`. In `server.py`: `BASALT = engine.Basalt()`; `engine_kind(settings=None) ->
  str`; `roles_now(settings=None) -> dict` (Basalt: the three mode names, plus the owner's cloud model;
  Ollama: `model_roles`); `resolve_model(name, settings=None) -> str`; `model_call(payload, timeout=600,
  stop=None, kind="chat") -> dict` (a mode name to `BASALT.chat`, else `ollama("api/chat", ...)`).
- `resolve_model`: Basalt in use: a mode or cloud name stays; a name with a role in `model_roles` becomes
  that role's mode; any other becomes `qwen4:everyday`. Ollama in use: a mode name becomes that role's model
  (else the Everyday model); other names stay.
- For a mode name: `is_cloud` False; `capabilities` `["completion", "vision", "thinking", "tools"]`;
  `think_levels` `(LEVELS, the mode's level)`; `room_for` 128000; `keep_for` "30m"; `sees` True.
- `chat_payload`, `warm_payload`, `compact`, `write_note`/`note_model`, `/api/route`, `seer_model`,
  `_summarise` and `helpers.pick` use `roles_now` and `resolve_model` where they read `model_roles` or the
  request's model. `note_model` with Basalt: the chat's own mode, else `qwen4:everyday`.
- `Handler.chat` for a mode name: `BASALT.stream`; `TooLong` -> the same 413 answer as today; `LowMemory` ->
  503 `{"error", "code": "low_memory", "free_gb", "programs"}`; another `EngineError` -> 502 `{"error",
  "code": "engine_down"}`; lines written as NDJSON; the generator closed when the page goes.
- `_warm_call`, `_ollama_chat`, `_summarise` and `pictures.describe` go through `model_call` (pictures by a
  hook `pictures.ROUTE(model)` that returns a callable for a mode name, else None). `_summarise` treats
  `engine.TooLong` as it treats Ollama's 400.
- `free_other_models(model)`: for an Ollama name it also stops Basalt when it runs. `BASALT.before_start`
  frees Ollama's chat models. `unload_all()` stops Basalt too and names it ("Qwen4"). The app's end
  (`main`'s `finally`) stops it.

- [ ] **Step 1: failing tests**, class `RoutingTests` (settings file with `engine` "basalt", `BASALT` on a
  `FakeEngine`, `server.ollama` patched to fail the test if called for chat):
  `test_settings_default_to_ollama`; `test_roles_with_basalt_are_the_three_modes`;
  `test_a_stale_name_is_mapped_not_cloud` (`chat_payload` with the Ollama Coder's name -> `qwen4:coder`,
  `options.num_ctx` 128000; with Ollama in use `qwen4:thinker` -> the Thinker model);
  `test_a_chat_is_streamed_from_basalt` (real `Handler` on a socket pair as `tests/test_server.py` does:
  200, NDJSON lines, `X-Fixed-Tokens`); `test_too_long_is_a_413_with_numbers`;
  `test_low_memory_is_a_503_with_programs`; `test_the_thinking_switch_and_level_reach_the_engine`;
  `test_a_picture_goes_to_the_model_itself` (`describe_pictures` leaves `images`; the fake got an
  `image_url`); `test_a_summary_is_written_by_basalt`; `test_a_summary_too_long_is_halved`;
  `test_a_helper_round_goes_to_basalt` (tool calls back in Ollama's shape); `test_the_wake_up_starts_the_engine`
  (`max_tokens` 1); `test_unload_stops_basalt`; `test_an_ollama_request_stops_basalt_first`;
  `test_the_engine_switch_is_saved_at_the_pc_only`; `test_route_picks_modes` (code words -> `qwen4:coder`).
- [ ] **Step 2:** run. Expected: fail (names missing).
- [ ] **Step 3:** implement. `tests/test_one_model.py` gets a `Base` that sets and restores `server.BASALT`.
- [ ] **Step 4:** run. Expected: pass; whole suite passes (Ollama paths untouched).
- [ ] **Step 5:** commit "043: the server routes each model name to its engine".

### Task 4: Status, the card rules and background work

**Files:** Modify `server.py`, `background.py` (`NAMES`, the `model` mark), `tests/test_one_model.py`.

**Interfaces (produced, read by the page in Task 5):** `status()` gains, with either engine: `kind`
("basalt" | "ollama"), `engine_name` ("Basalt" | "Ollama"), `aliases` (names of the other engine -> names
of this one, by role). With Basalt: `engine` "up" when `BASALT.problem()` is "", else "down" with
`engine_note`; `engine_state`, `engine_percent`; `models`: the three modes (`name`, `title` "Qwen4 ·
Coder", `role`, `label`, `hint`, `vision` true, `thinking` true, `think` (thinks by default), `levels`,
`level`, `ctx` 128000, `keep` 30, `gb`), then the cloud entry as today; `loaded`: all three names when
ready; `on_card` 100 each; `default`: the saved default when it is a mode, else `qwen4:everyday`; `auto` true.
New routes, at the PC only: `POST /api/engine/start` (`{"force": bool}`; starts in the background);
`/api/engine/restart` with Basalt stops and starts it.
- `loaded_models()`: with Basalt, the three mode names when ready. `card_busy()`: false when Basalt is ready.
  `in_use_elsewhere(mode)`: "". `/api/background`: `running` true when Basalt is ready, never "partly".
- `background.py`: process `basalt` named "Basalt (model engine)" and marked `model`.
- `engine_guard()` (called by `background_tick`): Basalt ready, no reply, 60 s unused, and another program
  holds more than `background.OTHERS_ON_CARD` of the card in two readings 15 s apart: `BASALT.stop`. Then
  `BASALT.tick(busy)`.
- `ready_tick` by day: only while the engine is loaded (no start by day). `night_work`: starts it through
  the layer; at its end stops it if the night started it. A freeze in background work: retried once by the
  layer; an error skips that piece.

- [ ] **Step 1: failing tests**, class `StatusTests`: `test_status_with_basalt_lists_three_modes` (fields
  above; nothing asked of Ollama's model list); `test_status_while_starting_and_when_ready`;
  `test_status_when_basalt_is_not_set_up` (`engine` "down", a note naming what is missing);
  `test_aliases_both_ways`; `test_status_with_ollama_is_as_before_plus_kind`. Class `GuardTests`:
  `test_a_game_on_the_card_stops_the_engine_after_two_readings`; `test_not_while_a_reply_runs`;
  `test_a_soft_wake_up_waits_while_the_card_is_busy_and_the_engine_is_stopped`;
  `test_ready_notes_by_day_need_a_loaded_engine`; `test_the_night_stops_the_engine_it_started`;
  `test_engine_start_route_forces_past_low_memory`.
- [ ] **Step 2:** run. Expected: fail.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** run. Expected: pass; whole suite passes.
- [ ] **Step 5:** commit "043: status, card rules and background work with Basalt".

### Task 5: The page, Settings and the texts

**Files:** Modify `web/app.js`, `web/index.html`, `web/app.css` (only if a new line needs a rule),
`tests/page_test.js`, `server.py` (`APP_VERSION` "43", `APP_DATE`), `README.md`.

**Interfaces:** Consumes Task 4's `status()` fields and Task 3's stream lines and error codes.

- [ ] **Step 1: failing page tests** under "043:": `a restart line clears the half answer and marks it`
  (stream: text, `{"restart":true}`, text, done -> `msg.content` is the second text, `msg.restarted` true);
  `an engine_froze error is offered again` (error with code -> the page's Try again path);
  `thinking follows the mode until the owner switches it` (Everyday off, Coder on; a switch is kept per
  model); `a chat of the other engine takes the same mode` (`aliases`; no "no longer on this PC" note);
  `the status says Starting the model while it loads`; `the engine's name is said in the texts` (with
  Basalt no status text holds "Ollama" for the engine); `low memory offers Start anyway`;
  `not set up offers Use Ollama for now`; `the model's name is shown as Qwen4 · Coder`;
  `the whole page script parses (no name declared twice)`.
- [ ] **Step 2:** run `node tests/page_test.js`. Expected: the new tests fail.
- [ ] **Step 3:** implement: status fields into `state`; `streamReply` reads `restart` and the error
  codes; the quiet line "The engine restarted. Asked again." under such an answer; per-model thinking
  (`prefs` key `think:<name>`, default `info.think`; models without `think` keep the one switch as today);
  `currentModel` and `leaveOlderModel` use `aliases`; `shownName`; Settings row "Engine" (a select with
  "Basalt (one model)" and "Ollama (the models as before)", at the PC only) and the "Writes handoff notes"
  row hidden with Basalt; notices with "Use Ollama for now" and "Start anyway"; engine texts through
  `state.engineName`; `PAGE_VERSION` "43".
- [ ] **Step 4:** run the page tests, then the whole suite. Expected: pass.
- [ ] **Step 5:** README: a short section "Engines" (Ollama by default; Basalt with one model: the three
  settings, what the app does for it). Commit "043: the page, Settings and version 43".

### Task 6: Checks on the real engine (PC idle; nothing committed but the numbers)

**Files:** Create `specs/043-one-model-basalt/results.md` (numbers only, no paths, no chat text).

- [ ] **Step 1:** a test copy of the app (own port and data folder, `engine` "basalt") and the owner's PC idle.
- [ ] **Step 2:** by hand through the test copy's API: each mode answers; a mode change reads nothing again;
  a picture; an Arabic question; Unload frees the card; `max`/`low` thinking accepted; Stop ends the
  engine's work; a chat too long gives the 413 numbers.
- [ ] **Step 3:** freeze drill: the engine process killed mid-answer; the answer arrives after `restart`.
- [ ] **Step 4:** the agent tasks (spec 038 loop) and the chat-memory checks (spec 039/040, Chat Memory
  Bench) per mode, with the author's file and with the 12 GB file. Expected: at least the Coder's scores.
- [ ] **Step 5:** soak: 300 requests in a row, freezes counted. More than 6 is told to the owner before 43
  goes live.
- [ ] **Step 6:** write `results.md`; set the default model file by Step 4's scores; commit "043: results".
