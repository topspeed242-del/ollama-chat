# Tasks: A cloud model in the model list

**Input**: `specs/006-cloud-model/spec.md`, `plan.md`

## Phase 1: Setup

- [X] T001 Check this PC's Ollama: sign-in state, cloud model names, abilities, answers while signed out; cost from Ollama's pricing page; record in plan.md

## Phase 2: Foundational

- [X] T002 `models.py`: role `cloud`, `is_cloud_name()`, best-model wording, `pick(..., cloud_ok)`, `think_value()`
- [X] T003 `agent_tools.py`: setting `cloud_on`; `cloud_block()`; `cloud` in `tool_definitions`, `system_prompt`, `run_tool`
- [X] T004 `server.py`: `is_cloud()`, `cloud_state()` in the background, `POST /api/cloud/check`
- [X] T005 [P] Tests for T002 to T004 with Ollama faked

## Phase 3: User Story 2 - My files never go to the cloud (P1)

- [X] T006 [US2] `server.py` `chat_payload()`: refuse private chats, other cloud models and Cloud switched off; cloud tool list and system text
- [X] T007 [US2] `server.py`: `/api/tool` and `/api/route` use the cloud rule
- [X] T008 [P] [US2] Tests: every kind of private material refused; nothing reaches Ollama; "keep private" off lifts it

## Phase 4: User Story 1 - Ask the strongest model (P1)

- [X] T009 [US1] `server.py`: Cloud entry in `status()`; no unloading and no `num_ctx` for cloud; thinking value; 401 message
- [X] T010 [US1] `web/app.js`: Cloud in the model list, status, side note, first-time note, outline sent to `/api/route`, model sent to `/api/tool`

## Phase 5: User Story 3 - Sign in, cost, off switch (P2)

- [X] T011 [US3] `web/app.js`, `web/access.css`: Access row with switch, state, cost, sign-in link, "Check again"; "keep private" row names the cloud
- [X] T012 [US3] Real `settings.json`: `model_roles.cloud`

## Phase 6: Verify

- [X] T013 All unit tests pass
- [X] T014 Live on a test copy, signed out: Cloud shown as "sign in first"; private chat refused with no request to Ollama; local speed unchanged; status fast
- [X] T015 Restart the real app; check the page on the PC
- [ ] T016 Owner signs in (and buys credits); then live: a cloud answer, Arabic, a web search by the cloud model, cost of a typical answer; settle the cloud model
