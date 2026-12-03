# Local API contract (page to server, same origin only)

All bodies are JSON. Every request is refused unless it comes from the app's own page.

| Method and path | Body | Answer |
|---|---|---|
| `GET /api/settings` | | `{access, folders, work_folder, pdf}` (`pdf`: is the PDF reader present) |
| `PUT /api/settings` | `{access?: {read?, web?, write?, commands?}, remove_folder?: path}` | new settings |
| `POST /api/pick-folder` | `{purpose: "read" or "work"}` | new settings, or `{cancelled: true}`, or `400 {error}` when the folder is not acceptable |
| `POST /api/extract` | `{name, data}` (`data`: base64 of the file) | `{name, text, cut}` or `400 {error}` |
| `POST /api/chat` | `{model, messages, think?, tools?: bool}` | NDJSON stream from Ollama; with `tools: true` the server adds the tool definitions and system prompt allowed by the settings |
| `POST /api/tool` | `{name, arguments, messages}` | `{ok, content, label}`; for `run_command`: `{approval: id, command, risk, note}` or a refusal |
| `POST /api/command/<id>` | `{allow: bool}` | `{ok, content, label}` |
| `POST /api/command/<id>/stop` | `{}` | `{ok}`: ends that command if it is running (Stop was pressed) |

`messages` in `POST /api/tool` is the conversation so far; the server derives from it which page links are
allowed (links in the owner's messages and in earlier search results).

Tool answers always have `content` (text for the model) and `label` (short plain words for the chat). `ok` is
false for refusals and failures; the text then says why.
