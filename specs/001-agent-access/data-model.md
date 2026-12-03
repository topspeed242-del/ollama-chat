# Data Model: Access for the local assistant

## settings.json

| Field | Type | Rules |
|---|---|---|
| `access.read` | bool | default false |
| `access.web` | bool | default false |
| `access.write` | bool | default false |
| `access.commands` | bool | default false |
| `folders` | list of absolute paths | added only through the folder window; no drive root, Windows folder, Program Files or profile root; at most 20 |
| `work_folder` | absolute path | default `<Documents>\Ollama Chat`; same folder rules; created when first needed |

A missing or unreadable file means everything off and no folders.

## Chat message (in `chats/<id>.json`)

| Role | Fields |
|---|---|
| `user` | `content`, optional `images` (base64 JPEG), optional `files`: list of `{name, text, cut}` |
| `assistant` | `content`, optional `thinking`, optional `stopped`, optional `tool_calls`: list of `{name, arguments}` |
| `tool` | `tool_name`, `content` (what the model sees), `label` (plain words for the chat row), `ok` (bool) |

Old chats (only `user` and `assistant` with `content`) stay valid.

## Command approval (in memory only)

| Field | Rules |
|---|---|
| `id` | random, 32 hex characters |
| `command` | the exact text to run |
| `created` | approvals older than 10 minutes are dropped |

Used once: allowing or refusing removes it.
