# Feature Specification: A cloud model in the model list

**Feature Directory**: `specs/006-cloud-model`

**Created**: 2026-11-29

**Status**: Built and tested with this PC signed out of Ollama. Waiting for the owner to sign in and add credits; then a real cloud answer is tested and the cloud model settled (T016)

**Input**: User description (the owner's words, relayed from a side chat and answered here): "is it possible
to make the model hybrid between cloud and local?", "Yes, add it", and, asked which route, "Ollama's cloud".

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ask the strongest model when I choose to (Priority: P1)

The owner picks "Cloud" in the model list, or in Auto writes "use the best model", and that chat is answered
by a large model on Ollama's servers. Everything else stays as it is: new chats start on the everyday model
on this PC.

**Why this priority**: It is the feature. The local models are limited by a 12 GB graphics card.

**Independent Test**: Signed in to Ollama, pick Cloud, ask a hard question; the reply arrives, is marked as
written by Cloud, and the chat shows that it goes to Ollama's servers.

**Acceptance Scenarios**:

1. **Given** the owner is signed in to Ollama, **When** they pick Cloud and send a message, **Then** the
   cloud model answers and the reply is labelled "Cloud".
2. **Given** Auto is selected, **When** the message says "use the best model" (or the Arabic for it),
   **Then** Cloud answers; any other message goes to a model on this PC as before.
3. **Given** a new chat, **When** nothing is chosen, **Then** the everyday model on this PC answers.
4. **Given** Cloud is answering, **When** the chat is on screen, **Then** the status says "Cloud" and a note
   says the chat goes to Ollama's servers.

---

### User Story 2 - My files never go to the cloud (Priority: P1)

A chat that has read the owner's files, documents, attachments, pictures or command results is never sent
to the cloud model, and the cloud model is never given the tools that read them. The app refuses on the
PC, before anything is sent, whatever the page asks for.

**Why this priority**: The document library holds named staff reviews that must stay on this PC.

**Independent Test**: In a chat that searched the document library, pick Cloud and send a message: the app
refuses with a plain sentence and nothing is sent. In a Cloud chat, ask for a file: the tool is refused.

**Acceptance Scenarios**:

1. **Given** a chat that read a file, searched the documents, ran a command or has an attachment or
   picture, **When** Cloud is picked, **Then** the message is refused on this PC with a sentence that says
   why and what to do (a model on this PC, or a new chat).
2. **Given** such a chat in Auto, **When** the message says "use the best model", **Then** a model on this
   PC answers.
3. **Given** Cloud is answering, **When** it wants to read a file, search the documents or run a command,
   **Then** those tools are not offered to it and are refused if asked for.
4. **Given** Cloud is answering, **When** it searches the web or saves a text file, **Then** that works as
   for a local model.
5. **Given** the owner has switched "Keep my files away from the web and the cloud" off, **Then** these
   limits are lifted, as they are for the web.

---

### User Story 3 - I sign in and pay myself, and can switch it off (Priority: P2)

The owner signs in to Ollama themself and buys any credits themself. The Access window shows whether this
PC is signed in, offers the sign-in link, says what Cloud costs, and has a switch that removes Cloud.

**Why this priority**: Accounts and money are the owner's. A visible off switch keeps them in control.

**Independent Test**: Signed out, the model list shows Cloud as "sign in first" and Access offers the link.
After signing in and "Check again", Cloud can be picked. With the switch off, Cloud is gone everywhere.

**Acceptance Scenarios**:

1. **Given** this PC is not signed in, **When** the model list is shown, **Then** Cloud cannot be picked
   and says to sign in; Auto never picks it.
2. **Given** the switch is off, **When** any page asks for a cloud model, **Then** it is refused.
3. **Given** the owner is on the phone, **Then** the switch and the sign-in link are view-only.

### Edge Cases

- No internet, or Ollama's cloud does not answer: local chats must not wait for it.
- The sign-in ends, or the credits run out, in the middle of use: a plain message, the chat stays usable
  with a local model.
- A page asks for a different cloud model than the one the owner set: refused.
- A model name the PC does not have installed: treated as a cloud model, so the same limits apply.
- A cloud model that cannot switch thinking off, or uses levels instead of on/off.
- A long cloud chat: the "this chat is getting long" note is for the local models only.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The model list MUST offer one "Cloud" entry, answered through this PC's Ollama by the cloud
  model named in `settings.json` (`model_roles.cloud`).
- **FR-002**: New chats MUST keep starting on the local default model. Auto MUST choose Cloud only for
  wording that asks for the best or the cloud model, in English or Arabic.
- **FR-003**: With "keep private" on, the server MUST refuse a cloud request for a chat that holds results
  of reading files, searching documents or running commands, or an attachment or picture, before anything
  is sent.
- **FR-004**: With "keep private" on, the tools that read files, search documents and run commands MUST NOT
  be offered to a cloud model and MUST be refused if it asks; the system text sent to the cloud MUST NOT
  list the owner's folders.
- **FR-005**: Any model that Ollama does not list as installed on this PC MUST be treated as a cloud model.
  Only the cloud model the owner set may be used.
- **FR-006**: The app MUST never sign in, create an account or buy credits. It shows the state, the sign-in
  link (at the PC only) and the cost.
- **FR-007**: A switch in Access (PC only) MUST turn Cloud off completely.
- **FR-008**: Checking the cloud's state MUST NOT delay local chats, with or without internet.
- **FR-009**: While Cloud answers, the page MUST say so: in the status, on the replies, and in a note the
  first time a chat goes to the cloud.
- **FR-010**: A local chat MUST keep its model in memory while another chat uses Cloud.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In every test of a chat with private material, a cloud request is refused and no request for
  it reaches Ollama.
- **SC-002**: Local reply speed is unchanged (within 10% of 75 tokens/s for the everyday model), and the
  status call takes under 0.5 s with the internet unplugged.
- **SC-003**: Signed in and with credits, a cloud answer to a short question starts within 10 seconds, and
  a web search by the cloud model works.
- **SC-004**: The owner can tell from the screen alone, at any time, whether the chat on screen goes to
  the cloud.

## Assumptions

- Ollama's cloud is paid per use, with no free allowance (pricing page, 2026-11-29). The owner creates the
  account, signs this PC in (`ollama signin`, or the link in Access) and buys credits.
- Ollama says cloud prompts and replies are not stored and not used for training, and that the models run
  mainly in the United States. The app relies on the limits above, not on that promise, for private material.
- The cloud model is chosen by trying a few on the owner's kind of questions once the PC is signed in;
  until then `kimi-k3.1-pro:cloud` is set (the most capable one listed; 2 USD per million tokens in, 10 out).
