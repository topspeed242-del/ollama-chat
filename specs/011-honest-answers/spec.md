# Feature Specification: Say "I'm not sure" instead of guessing

**Feature Directory**: `specs/011-honest-answers`

**Created**: 2026-12-02

**Status**: Implemented

**Input**: User description: "also add any safety to avoid the AI from answering an answer that it is not sure
of, it can ask or even tell me not sure or i don't know"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Honest when unsure (Priority: P1)

The owner asks something the model cannot know for certain (an old share price, a version number, a detail
not in their files). The assistant says "I don't know" or "I'm not sure", says which part is a guess, or asks
a question, instead of a confident made-up answer.

**Independent Test**: Ask bonsai-2 for the exact closing price of a share on a past date without the web: it
says it does not know.

**Acceptance Scenarios**:

1. **Given** any chat (with or without Access switches on, local or cloud model), **When** a message is sent,
   **Then** the model receives the honesty rules.
2. **Given** a question the model cannot answer reliably, **Then** it says so instead of inventing an answer.
3. **Given** an unclear question, **Then** it asks before answering (with the question card when tools are on).

## Requirements *(mandatory)*

- **FR-001**: Every request to a model MUST carry rules: say "I'm not sure" / "I don't know" rather than guess;
  never invent facts, numbers, dates, names, quotes, links, versions or file and page content; mark guesses
  and possibly out-of-date memory; ask when the question is unclear.
- **FR-002**: A chat with no tools gets only these rules, the date and the language rule (nothing about the
  owner's folders).

## Success Criteria *(mandatory)*

- **SC-001**: The share-price test answers "I don't know" (checked 2 Dec 2026 with bonsai-2:27b).

## Assumptions

- Instructions lower the rate of made-up answers but cannot remove it; a small model can still slip.

## Implementation

`agent_tools.HONESTY` (part of `RULES`, so in the tool and cloud prompts) and `agent_tools.plain_prompt()`,
added by `server.chat_payload` when a chat has no tools. Tests: `test_doc_search.HonestyTests`,
`test_server.ChatPayloadTests` (132 tests pass).
