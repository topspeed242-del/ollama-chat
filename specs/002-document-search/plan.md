# Implementation Plan: Search my documents

**Feature Directory**: `specs/002-document-search` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

## Summary

A new module `doc_search.py` builds a local index of the owner's library folders and answers searches. The
assistant gets one more tool, `search_documents`, behind a fifth Access switch. A privacy rule keeps private
reading and web use apart inside one chat.

## Technical Context

**Language/Version**: Python 3.11 standard library; plain JavaScript page

**Primary Dependencies**: Ollama with `bge-m3` (embeddings, 1024 numbers per passage). No Python packages.

**Storage**: `index/` in the data folder: one `.json` (passages) and one `.vec` (numbers, 32-bit floats) per
document, plus `status.json`

**Testing**: `unittest` with a fake embedder (no Ollama needed); live run on the real folders

**Performance Goals**: search under 2 s; about 2,600 passages for the three folders; build under 15 min

**Constraints**: the chat model must stay on the graphics card

## Research (measured on this PC, 2026-11-29)

- **Where the search model runs**: on the processor (`options.num_gpu = 0`). Next to Gemma on the graphics
  card it took 4.2 s for one question and 2.7 passages/s; on the processor 40 ms and 7.8 passages/s, and
  Gemma stayed loaded and answered in 0.1 s afterwards.
- **Size of the library**: Framework about 0.56 M characters of text (plus one 8.5 M character data export,
  skipped by the size limit), Audit about 1.8 M (it also holds a `node_modules` program folder, skipped),
  Agents Review 66,000. About 2,600 passages of 1,000 characters.
- **Search without extra packages**: 2,600 passages x 1,024 numbers is 10 MB; a plain Python comparison of
  one question with all of them takes about 0.2 s. No numpy needed (it is not installed).
- **Exact words**: meaning-based search alone is weak on codes like "S17". Each passage's words are also
  matched; rare words count more. Arabic letters are normalised (alef forms, final ya, ta marbuta, marks).
- **Other models in Ollama**: `qwen3.8:27b` and `laguna-xs-2.1` are now installed and are larger than the
  graphics card. The page used "first model in the list" as default, which would now be a slow one, so the
  default model becomes a setting (`default_model`, Gemma).

## Constitution Check

| Principle | How this plan meets it |
|---|---|
| I. Local and private | Index and search never leave the PC; the privacy rule (FR-010) is on by default |
| II. Owner approves | New switch; folders only through the folder window; rules enforced in the server |
| III. Friendly | Counts, progress and skipped files in plain words; search shown as a step |
| IV. Small | Standard library only, one new module |
| V. Verified | Unit tests with a fake embedder; live build and questions on the real folders |

## Design

- **Passages**: Word and text files are cut at line ends into pieces of about 1,000 characters with a
  120-character overlap; Excel by sheet, with the header row repeated on every piece; PowerPoint by slide;
  PDF by page. Each passage is embedded together with its file name and place.
- **Skipping**: folders whose name starts with "archive" or contains "superseded", `node_modules`,
  `__MACOSX`, hidden and private folders; files starting with `~$` or `.`; files over 40 MB or with more
  than 1,000,000 characters of text.
- **Update**: a file is read again only if its size or modified time changed. Runs in one background thread;
  the panel polls `GET /api/documents/status`.
- **Search**: score = closeness of meaning + 0.3 x share of the question's (rarity-weighted) words found in
  the passage. Best 6 passages, each at most 1,500 characters, go to the model.
- **Privacy rule**: the server looks at the chat's earlier steps. After a successful file, attachment or
  library read, web tools are neither offered to the model nor run; after a successful web step, the private
  tools are not. Setting `keep_private`, default on.

## Source Code

```text
doc_search.py                 new: library listing, passages, index files, search, status
agent_tools.py                settings (documents switch, doc_folders, keep_private, default_model),
                              search_documents tool, privacy rule, xlsx without the row limit
server.py                     /api/documents/status, /api/documents/update, default model in /api/status
web/app.js, web/access.css    Access rows, status line, chip, default model
tests/test_doc_search.py      new
```

## API additions (same origin only)

| Method and path | Answer |
|---|---|
| `GET /api/documents/status` | `{state, done, total, file, files, passages, updated, skipped, error}` |
| `POST /api/documents/update` | starts an update, answers with the status |
| `POST /api/pick-folder` with `{purpose: "documents"}` | new settings; an update starts by itself |
| `PUT /api/settings` | also accepts `remove_doc_folder`, `keep_private`, `default_model` |

## Checking by hand

Open Access: "Search my documents" shows the three folders and the counts. Ask "what does the framework say
about <a topic>"; the reply shows a "Searched your documents" step and names files. In the same chat ask for
a web search: refused, with the hint to start a new chat.
