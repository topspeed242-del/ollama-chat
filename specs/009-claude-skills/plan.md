# Implementation Plan: Claude skills in Ollama Chat

**Feature Directory**: `specs/009-claude-skills` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

## Summary

`skills.py` reads Claude's skill folders (`~/.claude/skills/<name>/SKILL.md`). The model always sees one line
per ticked skill; the tool `use_skill` hands it the playbook with a note on what cannot be done here, and
`read_skill_file` one of the skill's other text files.

## What was found on this PC (2026-11-29)

- 24 skills in `~/.claude/skills`; 314 `SKILL.md` files in all with the plugins (many are copies of the same
  plugin skill in several versions). The plugin skills are developer, design and security tools for Claude.
- Playbooks are 1,600 to 19,000 characters (one, reverse-engineer-anything, is 48,000). Descriptions are 140
  to 710 characters; the list given to the model cuts each to 220.
- 12 of the 13 work skills mention tools this app lacks (signed-in browser, Google, Slack, Jira). They are
  still useful as knowledge and for their file, document and command steps.

## Design

- **Settings**: `access.skills` (switch) and `skills` (ticked names). The page sends the whole ticked list;
  the server keeps only names that exist. `GET /api/settings` adds `skill_list` for the tick list.
- **Tools** (need the switch): `use_skill(name, start)` returns up to 20,000 characters of the playbook from
  `start`, the list of the skill's readable files, and the tools available here; `read_skill_file(name, path,
  start)` resolves the path inside the skill's folder and refuses anything else.
- **Prompt**: one block, "Skills: ... call use_skill with its name", then `name: purpose` per ticked skill.
- **Privacy**: both tools are in `PRIVATE_TOOLS`, so a chat that opened a skill is closed to the web and the
  cloud model while that protection is on.
- **No copy**: skills are read in place and never written.

## Constitution Check

| Principle | How this plan meets it |
|---|---|
| I. Local and private | Skills are read on this PC; opening one closes the web for that chat |
| II. Owner approves | Off until switched on; the owner ticks each skill; no new power: tools keep their limits |
| III. Friendly | Tick list with what each skill is for; "Opened the skill ..." shown as a step |
| IV. Small | One module, standard library only |
| V. Verified | `tests/test_skills.py`; live questions with the real model |

## Source Code

```text
skills.py                 new
agent_tools.py            settings keys, two TOOLS entries, PRIVATE_TOOLS, prompt block
web/app.js, access.css    Access row with the tick list, step labels
tests/test_skills.py      new
```
