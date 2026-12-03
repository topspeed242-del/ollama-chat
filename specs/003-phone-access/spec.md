# Feature Specification: Use Ollama Chat from my iPhone

**Feature Directory**: `specs/003-phone-access`

**Created**: 2026-11-29

**Status**: Implemented. Working on the iPhone (the owner confirmed it on 2026-11-29)

**Input**: User description (relayed by the owner's side session, their words: "Yes, pass it on" and
"tailscale now is connected on my iphone"): use Ollama Chat from the iPhone through Tailscale, opened in
Safari and added to the Home Screen; never exposed to the public internet; command approvals still need a
tap on the phone.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Chat from my phone (Priority: P1)

Away from the desk, the owner opens Ollama Chat from the iPhone's Home Screen. It shows the same chats as
on the PC, and they can ask questions, including questions about their documents. The PC does the work.

**Why this priority**: It is the feature.

**Independent Test**: With the PC on, open the private address on the iPhone, send a message, get a reply;
the chat appears on the PC too.

**Acceptance Scenarios**:

1. **Given** the PC is on and both devices are on the owner's Tailscale network, **When** the owner opens
   the app's private address on the iPhone, **Then** the chat loads over a secure (https) connection.
2. **Given** the page is added to the Home Screen, **When** it is opened from there, **Then** it runs full
   screen with its own icon and a layout that fits the phone.
3. **Given** the PC is off or asleep, **When** the owner opens the app, **Then** the phone shows that the
   PC cannot be reached, not a blank page.

---

### User Story 2 - Nobody else gets in (Priority: P1)

The app can read the owner's files and run commands, so it must be reachable only by the owner. It is not
on the public internet, and even inside the private network only the owner's own sign-in is accepted.

**Why this priority**: A mistake here would hand a stranger the owner's PC.

**Independent Test**: From a device that is not on the owner's Tailscale network the address does not
answer. A request that reaches the PC without the owner's identity is refused.

**Acceptance Scenarios**:

1. **Given** a device outside the owner's Tailscale network, **When** it tries the address, **Then** nothing
   answers.
2. **Given** a request arrives through the private network without the owner's sign-in name, **When** the
   app receives it, **Then** it is refused.
3. **Given** the owner switches phone access off at the PC, **When** the phone tries again, **Then** it is
   refused at once.

---

### User Story 3 - The risky things stay at the PC (Priority: P2)

From the phone the owner can chat, search documents, read files and use the web. What the assistant may do
is changed only at the PC. Running commands from the phone is off unless the owner turns it on at the PC,
and each command still needs a tap on its card.

**Why this priority**: A lost or borrowed phone must not become a remote control for the PC.

**Independent Test**: On the phone the Access window shows the settings but cannot change them; a request
that needs a command is refused with a plain explanation until "commands from my phone" is on at the PC.

**Acceptance Scenarios**:

1. **Given** the phone, **When** the owner opens Access, **Then** the switches are shown but cannot be
   changed, and folders cannot be added.
2. **Given** "commands from my phone" is off, **When** the assistant wants to run a command in a phone
   chat, **Then** it is refused and the owner is told it can be done at the PC.
3. **Given** it is on, **When** the assistant proposes a command, **Then** the approval card appears on the
   phone and nothing runs before the tap.

### Edge Cases

- The phone loses signal in the middle of a reply.
- The same chat is open on the PC and the phone at once.
- The Tailscale sign-in on the phone expires.
- Someone else is later invited to the owner's Tailscale network.
- The PC's Tailscale name or address changes.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The app MUST be reachable from the owner's phone only through the owner's Tailscale network,
  over https, and MUST NOT be reachable from the public internet or the local Wi-Fi.
- **FR-002**: The app itself MUST keep listening only on the PC (127.0.0.1); Tailscale passes the phone's
  requests to it.
- **FR-003**: Requests that come through Tailscale MUST carry the owner's Tailscale sign-in name; any other
  name, or none, MUST be refused. The accepted name is set at the PC.
- **FR-004**: Phone access MUST be a switch in Access at the PC, off until the owner turns it on.
- **FR-005**: From the phone, Access settings MUST be view-only, and folders cannot be added or removed.
- **FR-006**: Commands from the phone MUST be refused unless the owner turned on "commands from my phone"
  at the PC; with it on, every command still needs a tap on its exact text.
- **FR-007**: The page MUST work on an iPhone screen and be addable to the Home Screen with its own name
  and icon.
- **FR-008**: Chats MUST be the same on the PC and the phone.
- **FR-009**: When the PC cannot be reached, the phone MUST say so plainly.
- **FR-010**: Everything on the PC MUST keep working exactly as before when phone access is off.

### Key Entities

- **Phone access setting**: on or off, the accepted sign-in name, commands from the phone on or off.
- **Remote request**: a request that arrived through Tailscale, with the sign-in name Tailscale attached.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: From the Home Screen icon to a usable chat in under 5 seconds on mobile data.
- **SC-002**: In testing, 100% of requests without the owner's sign-in name are refused.
- **SC-003**: In testing, no command runs from the phone while "commands from my phone" is off.
- **SC-004**: With phone access off, the app answers nothing through Tailscale.

## Assumptions

- Tailscale is installed and signed in on the PC ("mon") and the iPhone, on one account (checked
  2026-11-29). The owner did this themselves.
- Two steps need the owner: switching on HTTPS certificates in the Tailscale admin console (it is off:
  no https name is available yet), and agreeing that `tailscale serve` is set up on the PC, which changes
  what the PC offers on the private network.
- The PC must be on and awake.
- Voice from the phone (feature 004) needs this feature first, because iPhone microphones only work on
  https pages.
