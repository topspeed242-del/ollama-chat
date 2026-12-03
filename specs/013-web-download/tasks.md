# Tasks: Download files from the web

- [x] T001 `agent_tools.py`: `download_file` tool (needs web and saving: `_on` accepts "web&write"),
  `request_download` card (nothing fetched), `answer_download` (once, 10 minutes, switches re-checked),
  `download` (every hop public, 2 GB, 30 minutes, `.part` then rename, deleted on failure or Stop),
  `_free_path` (never replaces), `_mark_from_internet` (Zone.Identifier ZoneId=3), prompt line.
- [x] T002 `server.py`: `POST /api/download/<id>` and `/stop`.
- [x] T003 `web/app.js`: download card (exact address, name, folder, warning for programs and archives; Don't
  allow focused), Stop wiring, step label and icon.
- [x] T004 Tests: `test_agent_tools.DownloadTests` (5); cloud tool lists updated. 142 tests pass.
- [x] T005 Running app, bonsai-2: "Download this PDF" (pdf.js tracemonkey.pdf) -> card -> Download -> 992.5 KB
  valid PDF in Documents\Ollama Chat\Downloads with the internet mark. w3.org answered 403 to the app
  (the site refuses programs); bonsai then proposed a Scribd page, refused on the card.
