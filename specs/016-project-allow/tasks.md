# Tasks: Allow for this project

- [x] T001 `agent_tools.py`: `project_allow` in settings (read-only for the page except `remove_project_allow`),
  `project_of`, `project_allows`, `card_project`, `grant_project`; cards (`propose_command`, `request_download`,
  `ask_web`) carry `project` and `auto`; `answer_*` take `project=True` and grant only at the PC after an Allow.
  `run_tool` passes `remote` to the tools.
- [x] T002 `server.py`: `/api/command/<id>`, `/api/download/<id>`, `/api/web/<id>` pass `project`.
- [x] T003 `web/app.js`: third button "Allow for this project" (`projectButton`), `auto` skips the card and labels
  the step "Allowed for <folder>", Access group "Allowed for projects" with Stop allowing, folder chip tooltip.
- [x] T004 Tests: `test_agent_tools.ProjectAllowTests` (6). 148 tests pass.
- [x] T005 Running app, mimo-v2.6 in a throw-away chat with its own folder: first command card showed the button;
  after one click, the next 8 commands ran with no card, each labelled "Allowed for SpecTestProject"; Stop
  allowing in Access removed it. Test chat and folder entry removed afterwards.
