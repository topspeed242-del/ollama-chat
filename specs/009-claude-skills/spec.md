# Feature Specification: Claude skills in Ollama Chat

**Feature Directory**: `specs/009-claude-skills`

**Created**: 2026-11-29

**Status**: Implemented

**Input**: User description: "can you learn all skills here in claude to the ollama chat app". Asked which
ones, the owner chose "Work skills + media tools": the 13 Beanz work skills plus the command-line media
skills (ffmpeg, HyperFrames and their helpers). 20 skills.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The assistant follows my playbooks (Priority: P1)

The owner asks for something they already have a Claude skill for ("how do I run a QA re-audit batch?",
"build next month's shift plan"). The assistant recognises the skill, opens its playbook and follows it:
it explains, and does the steps that need only files, documents and commands. For a step that needs the
browser, Google, Slack or Jira it says so and names the step, instead of pretending.

**Why this priority**: It is the request.

**Independent Test**: Ask a question that one skill covers; the chat shows "Opened the skill ..." and the
answer follows that playbook. Ask it to do a step that needs the browser; it says it cannot do that step here.

**Acceptance Scenarios**:

1. **Given** skills are on, **When** the request matches a skill, **Then** the chat shows the skill being
   opened and the answer follows it.
2. **Given** a playbook step needs a tool the app does not have, **When** the assistant reaches it, **Then**
   it names the step and tells the owner to do it in Claude.
3. **Given** a skill has reference files, **When** the playbook points to one, **Then** the assistant can
   read it, and nothing outside that skill's folder.

---

### User Story 2 - I choose which skills (Priority: P2)

In Access the owner sees "Skills" with a tick list of the skills on this PC, each with what it is for.
Skills can be switched on and off one by one, or all at once with the switch.

**Independent Test**: Untick a skill; the assistant no longer lists or opens it.

### Edge Cases

- A skill is renamed or removed in Claude: it disappears from the list; nothing breaks.
- A playbook is longer than one read: it is read in parts.
- A skill folder with hundreds of pictures and sounds: only its readable files are listed.
- A playbook tells Claude to use a tool this app does not have.
- A chat that opened a skill and then wants the web (the skills hold internal details).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Access MUST have a "Skills" switch and a tick list of the skills found on this PC; only ticked
  skills are known to the assistant.
- **FR-002**: Skills MUST be read where Claude keeps them, so a skill improved in Claude is improved here.
- **FR-003**: The assistant MUST always know the name and purpose of each ticked skill, and MUST be able to
  open a skill's playbook and read that skill's other text files, and nothing outside the skill's folder.
- **FR-004**: When a playbook is handed over, the assistant MUST be told which tools it has here and that
  browser, Google, Slack, Jira and Claude-only steps cannot be done here and must be named to the owner.
- **FR-005**: Opening a skill MUST count as reading the owner's files for the "keep my files away from the
  web" protection.
- **FR-006**: All existing limits stay: commands need approval, files are saved only where allowed.
- **FR-007**: From the phone, skills can be used but the list cannot be changed.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For a request that names a skill's subject, the assistant opens the right skill in at least 4
  of 5 live tries.
- **SC-002**: In testing, 100% of attempts to read outside a skill's folder through the skill tools are refused.
- **SC-003**: With skills off, replies are as fast as before; with 20 skills on, the list adds under 1,500
  tokens to each request.

## Assumptions

- The local model is much weaker than Claude: it can explain and follow a playbook step by step, but long
  multi-step jobs (video editing, releases) will often go wrong. The owner was told before choosing.
- Design, reverse-engineering and developer skills (astryx, hallmark, impeccable, reverse-engineer-anything
  and the 290 plugin skills) are left off; the owner can tick any skill in `~/.claude/skills` later.
- Skills are Claude's files: this app never changes them.

## Amendment (2026-11-29)

The owner pointed at two project folders (IPTV, the Aerial app, and NetSentinel) and chose "notes only".

- **FR-008**: A single file can be offered as a skill (the notes kept for Claude in a project folder). It is
  set at the PC, never from the page. The assistant gets that one file and no other file of the project.
- Added: `aerial-notes` (IPTV\CLAUDE.md) and `netsentinel-notes` (NetSentinel\HANDOFF.md, 72,000 characters,
  read in parts). The 17 Spec Kit skills in the IPTV folder were left out at the owner's choice. Nothing in
  either project folder was moved or changed.
