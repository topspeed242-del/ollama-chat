# Tasks: Claude skills in Ollama Chat

**Input**: `specs/009-claude-skills/spec.md`, `plan.md`

## Phase 1: User Story 1 - The assistant follows my playbooks (P1)

- [X] T001 [US1] `skills.py`: find skills, read front matter (quoted and multi-line descriptions)
- [X] T002 [US1] `skills.py`: `use_skill` (playbook in parts, note on missing tools, list of readable files)
- [X] T003 [US1] `skills.py`: `read_skill_file`, inside the skill's folder only
- [X] T004 [US1] `agent_tools.py`: TOOLS entries, PRIVATE_TOOLS, prompt block
- [X] T005 [P] [US1] `tests/test_skills.py`: module tests and in-app tests

## Phase 2: User Story 2 - I choose which skills (P2)

- [X] T006 [US2] `agent_tools.py`: `access.skills`, `skills` list, `skill_list` for the page
- [X] T007 [US2] `web/app.js`, `web/access.css`: Access row with the tick list; step labels

## Phase 3: Polish

- [X] T008 Turn on the 20 chosen skills in the real settings
- [X] T009 Live test with the real model: the right skill is opened; a browser step is named, not faked
- [X] T010 Restart the real app; all tests pass
- [X] T011 Single-file skills (`extra_skills` in settings): project notes offered as a skill, that one file only
- [X] T012 Added `aerial-notes` (IPTV\CLAUDE.md) and `netsentinel-notes` (NetSentinel\HANDOFF.md); live test opened each
