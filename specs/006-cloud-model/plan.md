# Implementation Plan: A cloud model in the model list

**Feature Directory**: `specs/006-cloud-model` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

## Summary

One more entry, "Cloud", in the model list. It is answered through the same local Ollama address the app
already uses: a signed-in Ollama passes requests for a `...:cloud` model to Ollama's servers. No key is kept
by the app and there is no new connection in the app. The work is in the limits: which chats may go there
and which tools the cloud model gets, both decided on the server.

## Technical Context

**Language/Version**: Python 3.11 standard library; plain JavaScript page

**Primary Dependencies**: none new. Ollama 0.40.19 on this PC.

**Testing**: `unittest` (rules, payload, routing) with Ollama faked; a live run on a test copy

**Constraints**: private material never leaves; local chats never wait for the internet; the owner signs
in and pays themself

## What was checked first (2026-11-29, this PC, signed out)

| Question | Finding |
|---|---|
| Is this PC signed in? | No. `POST /api/me` answers 401 with a `signin_url` on ollama.com |
| How is a cloud model named locally? | `<name>:cloud`, for example `kimi-k3.1-pro:cloud`, `gemma4:cloud`; `gpt-oss:120b-cloud` for a sized one. Nothing to download |
| Does `/api/tags` list cloud models? | No: only the four installed ones |
| Does `/api/show` know a cloud model while signed out? | Yes: capabilities and, for most, `thinking.values` (the levels it accepts) |
| What does a cloud chat answer while signed out? | 401 `{"error":"Unauthorized"}` |
| Thinking | Not all take on/off: `glm-5.3` has `low, high, max` only; `kimi-k3.1-pro` has `false, low, medium, high, max` |
| Cost | Pay per token, no free allowance. `kimi-k3.1-pro` 2.00 / 10.00 USD per million tokens in / out; `glm-5.3` 1.40 / 4.40; `mistral-large-4` 0.70 / 2.10; `gemma4` 0.14 / 0.40 |

## Design

- **`models.py`**: label and hint for the role `cloud`; `is_cloud_name()` (a name ending in `cloud`);
  wording that asks for the best or the cloud model (English and Arabic); `pick(..., cloud_ok)` chooses
  Cloud only on that wording and only when the caller says Cloud is open; `think_value()` turns the page's
  on/off into a value the model accepts.
- **`agent_tools.py`**: `cloud_block(settings, messages)` says why a chat must stay on this PC ("files",
  "commands", "attachments") or `""`. `tool_definitions`, `system_prompt` and `run_tool` take `cloud`:
  the tools that read files, search documents and run commands are left out and refused, and the system
  text names no folders. New setting `cloud_on` (default on), changed at the PC only.
- **`server.py`**:
  - `is_cloud(name)`: true for a `cloud` name and for any model Ollama does not list as installed.
  - `cloud_state()`: sign-in state and the cloud model's abilities, kept in memory and refreshed by a
    background thread, so `status()` never waits for the internet. `POST /api/cloud/check` refreshes at once
    (used by the Access window).
  - `status()` adds the Cloud entry to the model list (`cloud: true`, `ready` when signed in).
  - `chat_payload()` for a cloud model: refuse when Cloud is off, when it is not the owner's cloud model, or
    when `cloud_block` gives a reason (answer 409 with a plain sentence); no `num_ctx`; thinking value
    mapped; cloud tool list and system text.
  - `chat()` does not unload local models for a cloud request; a 401 becomes "sign in to Ollama".
  - `/api/route` gets the chat's outline (roles, tool names, whether there are attachments) and passes
    `cloud_ok`; `/api/tool` gets the model name.
- **Page**: Cloud in the model list (not selectable until signed in), status "Cloud", side note "runs on
  Ollama's servers", a note the first time a chat goes to the cloud, and a row in Access: switch, state,
  cost, "Sign in to Ollama" link and "Check again". The "keep private" row names the cloud too.

## Constitution Check

| Principle | How this plan meets it |
|---|---|
| I. Local and private | Local stays the default. Private material is kept from the cloud by the server, not by the model's good behaviour |
| II. Owner approves | The owner chose the route, signs in and pays themself, picks Cloud per chat, and has an off switch |
| III. Friendly | One entry called Cloud; plain sentences when it is closed; the screen always says where the chat goes |
| IV. Small | No new dependency, no key stored, the same Ollama address |
| V. Verified | Unit tests for every limit; live run signed out now, signed in once the owner has signed in |

## Measured on this PC (2026-11-29, signed out of Ollama)

| What | Result |
|---|---|
| Unit tests | 104 pass (25 new in `tests/test_cloud.py`) |
| Status call, first after start | 0.13 s; later 0.04 to 0.08 s. The sign-in check runs in the background |
| Cloud request for a chat with an attachment, a picture, library passages or a command result | 409 each, with a plain sentence; 0 of 4 passed on to Ollama |
| Another cloud model, or a model this PC does not have | 409 |
| Clean chat to the cloud model, signed out | Ollama answers 401; the app says to sign in |
| Auto, signed out: "use the best model ..." | Big thinker on this PC |
| The cloud model asks for the library | refused; saving a file works and the reply names "the work folder", not its place |
| Cloud switched off | gone from the model list; a request for it is refused |
| Local chat speed | 75.1 tokens/s, 100% on the graphics card; the model stays loaded across a cloud request |
| Page, with a pretend sign-in | Cloud can be picked; status "Cloud"; side note "runs on Ollama's servers"; the note appears; a new chat is back on Everyday |

**Signed in, 29 Nov 2026**: `/api/me` says plan `free`; the first cloud message got 402 "Add usage credits or subscribe". The app showed it as a plain message (tested). No credits yet, so nothing was charged.

**Not measured yet**: a real cloud answer (time to first word, Arabic, a web search by the cloud model, cost of
a typical answer, what Ollama answers when credits run out). All need the owner's sign-in and credits (T016).
The status call was not timed with the internet unplugged; the unit test shows it does not wait for the check.
