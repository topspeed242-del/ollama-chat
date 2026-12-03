# Implementation Plan: Access for the local assistant

**Feature Directory**: `specs/001-agent-access` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-agent-access/spec.md`

## Summary

Give the local model four tool groups (read files, web, write files, commands), each behind its own switch.
The server owns the settings, builds the tool list and system prompt from them, executes every tool and
enforces every limit. The page runs the loop (model reply, tool calls, results, next reply), shows each step
and asks the owner before a command runs.

## Technical Context

**Language/Version**: Python 3.11 (server), plain JavaScript in Chrome/Edge (page)

**Primary Dependencies**: Python standard library only. Optional: `pypdf` in `vendor/` for PDF text, only
with the owner's agreement. Ollama 0.40.19 with `gemma4:12b-it-qat` (supports tools, vision, thinking).

**Storage**: JSON files in the app folder: `settings.json`, `chats/*.json`

**Testing**: `unittest` for policy and extraction code; live run in the browser with the real model

**Target Platform**: Windows 11, one user, Desktop shortcut starts `pythonw server.py`

**Project Type**: local web app (one small server + one page)

**Performance Goals**: plain chat speed unchanged (about 76 tokens/s); a tool step returns in under 20 s
except page loads and commands, which have their own limits

**Constraints**: listens on 127.0.0.1 only; no build step; context 16,384 tokens (measured: fully on the GPU,
same speed as 4,096)

**Scale/Scope**: one user, tens of chats, files up to a few MB

## Constitution Check

| Principle | How this plan meets it |
|---|---|
| I. Local and private | Only web search and page reading leave the PC, off by default, described in the panel |
| II. Owner approves | Switches off by default; all limits in `agent_tools.py` on the server; one-time command approvals |
| III. Friendly | Access panel in plain words; each step shown as a row in the chat; approval card with a plain risk note |
| IV. Small | Standard library only; two server modules; no new page dependencies |
| V. Verified | `tests/test_agent_tools.py` + live run of every story and refusal |

No violations.

## Project Structure

### Documentation (this feature)

```text
specs/001-agent-access/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/api.md
├── checklists/requirements.md
└── tasks.md
```

### Source Code (repository root)

```text
server.py            HTTP server, routes, chat proxy (adds tools, system prompt, context size)
agent_tools.py       settings, policy checks, the eight tools, document text extraction
web/index.html       page: adds the Access dialog and access chips
web/app.js           page logic: tool loop, step rows, approval card, attachments
web/app.css          styles for the above
tests/test_agent_tools.py
settings.json        created on first change (not present = everything off)
chats/               unchanged location; messages gain tool steps
vendor/              optional, only for pypdf
```

**Structure Decision**: keep the single small server and add one module for everything tool-related, so the
safety code is in one file with its own tests.

## Design

### Who decides what

- The page sends the conversation and `tools: true`. The **server** reads `settings.json`, and only then adds
  the tool definitions and the system prompt. The page cannot turn on a tool that the settings have off.
- The page asks the server to run a tool (`POST /api/tool`). The server checks the switch and every limit
  again at that moment.
- Commands take two calls: `POST /api/tool` with `run_command` stores the command and returns an approval id
  plus the risk note, without running anything; `POST /api/command/<id>` with `{"allow": true}` runs the
  stored text once. The text the owner saw is the text that runs.

### Tools given to the model

| Tool | Needs switch | Limits |
|---|---|---|
| `list_folder(path)` | read | inside allowed folders or the work folder; 200 entries |
| `find_files(name, folder)` | read | name match under allowed folders; 60 results; 8 s; 20,000 entries scanned |
| `read_file(path, start)` | read | 24,000 characters per call from `start`; private files refused |
| `web_search(query)` | web | 6 results |
| `open_page(url)` | web | only links from search results or the owner's messages; public addresses only; 2 MB; 15 s; 12,000 characters |
| `write_file(path, content)` | write | inside the work folder; 400,000 characters; text formats; old version copied to `.backup/` |
| `run_command(command)` | commands | owner approval each time; hard-refused patterns; 180 s; 12,000 characters of output |

At most 8 tool rounds per reply; then the model is asked to answer without tools.

### Page

- Access dialog (`<dialog>`): four switches with one-line explanations, folder list with Add and Remove,
  work folder with Change. Chips near the message box show what is on.
- The attach button takes pictures and documents; documents are sent to `POST /api/extract` and their text
  rides on the message.
- Tool steps render as rows ("Read notes.txt", "Searched the web: ...") that open to show the result.

## Complexity Tracking

No constitution violations to justify.
