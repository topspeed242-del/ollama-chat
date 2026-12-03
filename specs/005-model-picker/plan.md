# Implementation Plan: Pick the model for the task

**Feature Directory**: `specs/005-model-picker` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

## Summary

The model list already exists in the page (it appears when two chat models are installed). This feature
gives the models role names, adds Auto routing on the server (testable), unloads other chat models before
a reply, and shows which model answered.

## Technical Context

Python 3.11 standard library; plain JavaScript page; Ollama 0.40.19. No new components.

## Design

- **Roles**: `settings.json` gets `model_roles` = `{everyday, coder, thinker}` (model names). `default_model`
  stays the Everyday model. `/api/status` adds `role` and `label` per model and `auto: true` when at least
  two roles are installed.
- **Auto**: `POST /api/route {text, current}` answers `{model, role}`. `models.pick(text, current, ...)`
  uses word patterns only: think-hard wording first, then code wording (fenced code, programming words,
  file endings, Arabic equivalents), then "short follow-up stays with a non-everyday model", else Everyday.
  The page calls it once per reply when the list is on Auto.
- **One chat model in memory**: before forwarding a chat, the server reads `/api/ps` and unloads other
  models that can chat (`keep_alive: 0`); the search model is left alone.
- **Context size**: Everyday keeps 16,384. For models larger than the graphics card the value is chosen by
  measurement (see below), because a larger context pushes more of them onto the processor.
- **Page**: list entries "Role - model (size)"; "Auto" first when offered; the wait line names the model;
  each reply stores and shows its model's label.

## Measured on this PC (2026-11-29)

Filled in after the document library finished building (it was using the processor):
see the "Measurements" section at the end of this file.

## Constitution Check

| Principle | How this plan meets it |
|---|---|
| I. Local and private | All models run in Ollama on this PC |
| II. Owner approves | The owner picks the model or Auto; tools keep their limits with every model |
| III. Friendly | Role names instead of file names; loading is announced; the reply says who wrote it |
| IV. Small | One small module `models.py`; no new components |
| V. Verified | Unit tests for routing and unloading; live test of each model with a tool step |

## Source Code

```text
models.py            new: roles, labels, Auto routing, context size per model
server.py            /api/route, roles in /api/status, unload other chat models before a chat
agent_tools.py       settings: model_roles
web/app.js           list labels, Auto, wait line, model shown under replies
tests/test_models.py new
```

## Measurements

Run after the document library finished, other chat models unloaded first, `think: false`, 160-token reply:

| Model | Context | Speed | Load | On the graphics card |
|---|---|---|---|---|
| `laguna-xs-2.1:q4_K_M` (Coder) | 8,192 | 76.0 tokens/s | 25 s | 48% of 19.3 GiB |
| `laguna-xs-2.1:q4_K_M` (Coder) | 16,384 | 75.3 tokens/s | 24 s | 47% |
| `qwen3.8:27b` (Big thinker) | 8,192 | 12.2 tokens/s | 21 s | 52% of 16.6 GiB |
| `qwen3.8:27b` (Big thinker) | 16,384 | 12.0 tokens/s | 21 s | 50% |

The larger context costs nothing measurable, so every model gets 16,384. Both models returned a correct
`search_documents` tool call for a work question.
