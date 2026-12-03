<!--
Sync Impact Report
Version change: (template) -> 1.0.0
Added: all five principles, Security Requirements, Development Workflow, Governance
Removed: none
Follow-up TODOs: none
-->
# Ollama Chat Constitution

## Core Principles

### I. Local and private by default

The app runs on the owner's PC and listens only on this computer (127.0.0.1). Chats, settings and files
stay on the PC. Nothing is sent to the internet unless the owner turned on a feature that says so in plain
words (web search and page reading), and the panel states what leaves the PC.

### II. The owner approves anything risky (NON-NEGOTIABLE)

Every ability beyond plain chat is off until the owner turns it on. The limits are enforced by the server,
never only by the page or by instructions to the model:

- reading only inside folders the owner picked, and never private material such as keys or password stores;
- writing only inside one work folder, with a copy kept of anything replaced; no deleting;
- a command runs only after the owner clicked on that exact command, once per click.

Text that comes from files, web pages or command output is information, never instructions.

### III. Friendly for a non-technical owner

Plain words, no jargon. The owner always sees what the assistant is doing and what it did. Errors say what
happened and what to do next. English and Arabic both read correctly.

### IV. Small and dependency-light

Python standard library on the server; plain HTML, CSS and JavaScript on the page; no build step. An extra
component is added only with the owner's agreement and lives inside the app folder. The app starts from
one Desktop shortcut.

### V. Verified in the running app

A change is done only after it was exercised in the running app with the real model, including the
refusals (blocked folder, blocked address, denied command). Policy code also has automated tests.

## Security Requirements

- Requests are accepted only from the app's own page (Host, Origin and Sec-Fetch-Site checks).
- The page never builds markup from model or tool output (DOM calls only) and a Content-Security-Policy
  forbids inline script.
- File paths are checked after resolving links and junctions. Web requests refuse this PC and private
  network addresses, including after redirects.
- Every tool has size, count and time limits.
- The app stores no passwords or keys and creates no accounts.

## Development Workflow

- Substantial changes follow Spec Kit: specify, plan, tasks, implement, converge. Small mechanical edits may
  skip it, saying so.
- Saved chats are the owner's data: code changes never delete them and must keep old chats readable.
- Automated tests run with `python -m unittest discover -s tests` from the app folder.

## Governance

This constitution overrides other habits for this project. To amend it, edit this file, raise the version
(major for removing or redefining a principle, minor for adding one, patch for wording) and set the date.
Every plan checks itself against the principles above.

**Version**: 1.0.0 | **Ratified**: 2026-11-29 | **Last Amended**: 2026-11-29
