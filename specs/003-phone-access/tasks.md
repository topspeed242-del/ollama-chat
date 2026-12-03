# Tasks: Use Ollama Chat from my iPhone

**Input**: `specs/003-phone-access/spec.md`, `plan.md`. Nothing here is started.

## Phase 1: Foundational

- [X] T001 Settings in `agent_tools.py`: `phone` = `{on, host, login, commands}`, all off or empty by default
- [X] T002 `server.py`: tell remote from local requests; accept remote only with `phone.on`, the right `Host`, the owner's `Tailscale-User-Login` and, for changes, the https `Origin`
- [X] T003 [P] `tests/test_phone.py`: the gate (wrong name, no name, phone access off, wrong host, local unchanged)

## Phase 2: User Story 2 - Nobody else gets in (P1)

- [X] T004 [US2] `server.py`: refuse remote `PUT /api/settings`, `/api/pick-folder`, `/api/documents/update`
- [X] T005 [US2] `agent_tools.py`: refuse `run_command` and command approvals for remote requests unless `phone.commands`
- [X] T006 [P] [US2] Tests for T004 and T005

## Phase 3: User Story 1 - Chat from my phone (P1)

- [X] T007 [US1] Web manifest, 180/192/512 px icons, Home Screen meta tags; `manifest-src` in the Content-Security-Policy
- [X] T008 [US1] Phone layout pass in `web/app.css`: safe areas, keyboard, tap sizes
- [X] T009 [US1] Plain "the PC cannot be reached" state in `web/app.js`

## Phase 4: User Story 3 - Risky things stay at the PC (P2)

- [X] T010 [US3] Access window view-only when `remote: true`; "Use from my phone" row at the PC with the address and the "commands from my phone" switch

## Phase 5: Set-up with the owner

- [X] T011 Owner turns on HTTPS Certificates in the Tailscale admin console
- [X] T012 With the owner's yes: read the PC's Tailscale name and sign-in name into settings, run `tailscale serve --bg 8770`
- [X] T013 Owner opens the address on the iPhone and adds it to the Home Screen; test chat, refusal of commands, switch off at the PC
