---
name: Ollama Chat
description: A calm, private chat window for the AI models on this PC, at the desk and on the iPhone.
colors:
  paper: "#f6f5f1"
  panel: "#eeece5"
  surface: "#ffffff"
  ink: "#1d1c1a"
  muted-ink: "#66635c"
  hairline: "#dedbd1"
  code-ground: "#efede6"
  teal: "#0d6b57"
  teal-hover: "#0a5747"
  teal-tint: "#dfeee8"
  ok: "#1f8a5b"
  amber: "#a56a00"
  red: "#b3261e"
  night: "#171614"
  night-panel: "#1c1b18"
  night-surface: "#23221f"
  night-ink: "#ece9e2"
  night-muted: "#a8a49b"
  night-line: "#37352f"
  night-code: "#272521"
  teal-night: "#58c4a8"
  teal-night-hover: "#74d2b9"
  teal-night-on: "#0b1e19"
  teal-night-tint: "#213a33"
  ok-night: "#5fca97"
  amber-night: "#e0a53a"
  red-night: "#f08a80"
  blue: "#2c5d8a"
  olive: "#56661c"
  graphite: "#44423c"
typography:
  display:
    fontFamily: "Arabic UI, Segoe UI Variable Display, Segoe UI, system-ui, -apple-system, sans-serif"
    fontSize: "28px"
    fontWeight: 650
    lineHeight: 1.15
    letterSpacing: "-0.02em"
  headline:
    fontFamily: "Arabic UI, Segoe UI Variable Display, Segoe UI, system-ui, -apple-system, sans-serif"
    fontSize: "20px"
    fontWeight: 650
    lineHeight: 1.3
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Arabic UI, Segoe UI Variable Text, Segoe UI, system-ui, -apple-system, Tahoma, sans-serif"
    fontSize: "16px"
    fontWeight: 600
    lineHeight: 1.35
  body:
    fontFamily: "Arabic UI, Segoe UI Variable Text, Segoe UI, system-ui, -apple-system, Tahoma, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.6
  body-sm:
    fontFamily: "Arabic UI, Segoe UI Variable Text, Segoe UI, system-ui, -apple-system, Tahoma, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Arabic UI, Segoe UI Variable Text, Segoe UI, system-ui, -apple-system, Tahoma, sans-serif"
    fontSize: "12px"
    fontWeight: 600
    lineHeight: 1.45
    letterSpacing: "0.02em"
  mono:
    fontFamily: "Cascadia Mono, Cascadia Code, Consolas, ui-monospace, monospace"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.55
rounded:
  xs: "6px"
  sm: "8px"
  md: "14px"
  lg: "22px"
  pill: "999px"
spacing:
  xxs: "2px"
  xs: "6px"
  sm: "8px"
  md: "14px"
  lg: "22px"
  xl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.teal}"
    textColor: "{colors.surface}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
    padding: "8px 16px"
  button-primary-hover:
    backgroundColor: "{colors.teal-hover}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
    padding: "8px 16px"
  button-new-chat:
    backgroundColor: "{colors.teal-tint}"
    textColor: "{colors.teal}"
    rounded: "{rounded.sm}"
    padding: "8px 16px"
  button-icon:
    textColor: "{colors.muted-ink}"
    rounded: "{rounded.sm}"
    size: "36px"
  button-send:
    backgroundColor: "{colors.teal}"
    textColor: "{colors.surface}"
    rounded: "{rounded.pill}"
    size: "38px"
  chat-row-active:
    backgroundColor: "{colors.teal-tint}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "8px 10px"
  user-bubble:
    backgroundColor: "{colors.teal-tint}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "10px 16px"
  composer:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.lg}"
    padding: "10px 10px 8px 14px"
  search-field:
    textColor: "{colors.muted-ink}"
    rounded: "{rounded.sm}"
    height: "36px"
  pill-on:
    backgroundColor: "{colors.teal-tint}"
    textColor: "{colors.teal}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "2px 9px"
  switch-on:
    backgroundColor: "{colors.teal}"
    rounded: "{rounded.md}"
    width: "42px"
    height: "24px"
  access-tile:
    backgroundColor: "{colors.paper}"
    rounded: "{rounded.md}"
    height: "56px"
---

# Design System: Ollama Chat

## Overview

**Creative North Star: "The Quiet Desk"**

Ollama Chat is a private room for talking to the models on one PC. The page is warm paper (beige), the ink is near-black with a warm cast, and a single deep teal marks only what is chosen, live, or the next step. Everything else is carried by tone: a hover is a 5% veil of ink, a pressed control 9%, the chat list a rail washed with a little of the accent. Lines are rare and thin; they appear between rows of figures, never around boxes.

The layout is fixed in the owner's mind and stays put: the chat list on the left, the model at the top, the message box at the bottom, and, on a wide window, a quiet "This chat" panel on the right that shows what the assistant is doing and has used. The conversation sits in a 780px column in the middle. The same app runs on an iPhone, where the list becomes a drawer and the panel lays over the chat.

It is calm and modern, never colourful or playful. It reads the same in English and in Arabic (right to left), in light and in dark (which follow Windows unless the owner picks one), and at three text sizes. Fonts are the device's own; nothing is downloaded.

**Key Characteristics:**
- Warm paper neutrals with one accent (teal by default; blue, olive or graphite by the owner's choice in Settings).
- Tone instead of lines: veils of ink for hover and press, tinted grounds for the chosen item.
- Three corner sizes (8, 14, 22px) plus 6px for small inline pieces and full rounds for pills.
- Shadows only on things that float over the page (menus, dialogs, the toast, the message box, the phone drawer).
- Logical (start/end) layout throughout, so right-to-left mirrors without extra rules.
- Motion is a 120-160ms tone change or one soft pop-in; nothing moves under reduced motion.

## Colors

Beige paper and warm ink, with one deep teal that the owner may swap for one of three equally quiet accents.

### Primary
- **Desk Teal** (#0d6b57): the one accent. Primary buttons and Send, the focus ring, links, the caret, the selected model's name, check marks in step lists, the switch when on, the memory bar fill. In dark it becomes **Night Teal** (#58c4a8) with dark ink on it (#0b1e19).
- **Desk Teal, Pressed** (#0a5747; dark #74d2b9): hover on teal-filled buttons only.
- **Sea Glass** (#dfeee8; dark #213a33): the accent's tint. The open chat's row, the sent message bubble, New chat, the selected command, a pressed toggle, "on" pills, the chosen accent swatch.

### Secondary
None. The owner's alternate accents replace teal; they never sit beside it.
- **Harbour Blue** (#2c5d8a), **Olive Leaf** (#56661c), **Graphite** (#44423c): each comes with its own hover, tint and dark shades (in `web/app.css`, `:root[data-accent=...]`) and takes over every teal role above.

### Neutral
- **Paper** (#f6f5f1; dark #171614): the page, the ground of tiles and grouped rows in Access.
- **Shelf** (#eeece5; dark #1c1b18): the "This chat" panel and the Access rail. The chat list rail is Shelf with 4% of the accent laid in (11% in dark).
- **Sheet White** (#ffffff; dark #23221f): things you write in or that float: the message box, menus, dialogs, starters, a focused search field.
- **Warm Ink** (#1d1c1a; dark #ece9e2): text, and the ground of the toast and the Stop button.
- **Pencil** (#66635c; dark #a8a49b): secondary text, group labels, quiet icons, placeholders.
- **Hairline** (#dedbd1; dark #37352f): the message box's border and the thin rules between rows of figures, usually mixed to 60-80% strength.
- **Code Ground** (#efede6; dark #272521): inline code and code blocks.

### Status
- **Done Green** (#1f8a5b; dark #5fca97): the "engine ready" dot only.
- **Amber** (#a56a00; dark #e0a53a): something waits for the owner or needs care: the waiting step, the permission mode when it allows more, the memory bar near full, notices. Amber words on a tinted ground are mixed 78% amber into ink to stay readable.
- **Stop Red** (#b3261e; dark #f08a80): failure, a risky action, recording. Used as text or a 9-13% tint, never as a large fill (except the recording microphone).

### Named Rules
**The One Accent Rule.** Exactly one accent is live at a time, and it marks only what is chosen, live, or the next step. If teal appears on something that is none of those, it is wrong.

**The Owner's Colours Rule.** Beige and teal are the owner's colours, in light and dark. Ask the owner before changing any colour value or adding a colour.

**The Tint Not Fill Rule.** Status colours appear as text or as a 9-15% tint behind text. Large solid fields of amber, red or green do not occur.

## Typography

**Display Font:** Segoe UI Variable Display (with Segoe UI, system-ui, -apple-system)
**Body Font:** Segoe UI Variable Text (with Segoe UI, system-ui, -apple-system, Tahoma)
**Label/Mono Font:** Cascadia Mono (with Cascadia Code, Consolas, ui-monospace)
**Arabic:** "Arabic UI", a local alias over the device's own Arabic face (Segoe UI on Windows, Geeza Pro on the iPhone, Noto Sans Arabic), drawn at 112% so it reads as easily as the Latin beside it.

**Character:** The system's own face, used with a firm 600-650 weight for names and headings and a gentle 1.6 line height for reading. The face is the device's by product rule (nothing is downloaded), so hierarchy comes from weight, size and tone, not from a contrasting display family.

### Hierarchy
- **Display** (650, 28px, 1.15, -0.02em): the start screen's greeting only.
- **Headline** (650, 20px, 1.3, -0.01em): headings inside answers, the Settings and Access window titles, a section's title in Access.
- **Title** (600-650, 16px): the chat's name in the top bar, the app name, the panel's title, a kind of access.
- **Body** (400, 16px, 1.6): messages and answers, held to 70ch. Right-to-left text gets 1.85.
- **Body small** (400-600, 14px): every control: buttons, list rows, menus, the panel's contents.
- **Label** (600, 12px, 0.02em on list group labels): group labels in lists (Pinned, Today), section labels in the panel, the model and speed under an answer, keyboard keys. Sentence case, never uppercase.
- **Mono** (400, 13px, 1.55): code blocks and step output.

The scale moves as one with the owner's text size: small 11/13/15/18/25px, normal 12/14/16/20/28px, large 13/15.5/18/22/31px.

### Named Rules
**The One Scale Rule.** Every size comes from the five steps (`--fs-xs` to `--fs-xl`) so the owner's text size moves everything. A fixed pixel size is only allowed for code (13px) and for 16px fields on the phone (smaller makes the iPhone zoom).

**The Sentence Case Rule.** Labels are short, sentence-case words in Pencil. No uppercase tracking, no labels stacked above headlines.

## Layout

Three columns on a wide window: the chat list rail (272px, can be hidden), the conversation, and the "This chat" panel (320px). The conversation and the message box share one centred column of 780px with 22px side gutters; messages are 24px apart; the user's bubble keeps to the end side at up to 84% (620px max).

- **Below 1181px** the panel stops taking a column and lays over the chat from the end edge (up to 340px), starting closed.
- **Below 821px** the rail becomes a drawer from the start edge (up to 300px, 86vw) over a dim scrim; gutters drop to 12-14px; row buttons stay visible because there is no hover.
- **Below 641px** (a phone) Send becomes a word button, the message box's More menu spans the box, and every touch target is at least 40px.
- **Below 561px** the status keeps its dot only (its words stay for screen readers) and the model button shortens to 92px so the chat's name keeps the room.

Spacing follows a small set of steps: 2px between grouped buttons, 6-8px inside controls, 14px for panel and row insets, 22-24px between messages and panel sections, 32px for the Access window's main pane. The Access window is its own grid: a 240px rail (204px when narrow) beside the open section; on a phone the rail becomes a row of tabs.

Safe areas are honoured on the iPhone: the top bar, the message box, the drawer and the panel pad by `env(safe-area-inset-*)`.

### Named Rules
**The Places Rule.** The chat list is on the left (start), the model at the top, the message box at the bottom. These places do not move. Ask the owner before changing the phone layout.

**The Logical Sides Rule.** Use start and end (inline and block), never left and right, so Arabic mirrors the whole window.

## Elevation & Depth

Flat by default. Depth comes from tone (paper, shelf, sheet) and from three shadows, all warm-tinted in light and deeper black in dark. Only things that float get one.

### Shadow Vocabulary
- **Rest** (`0 1px 2px rgba(20,18,12,.06), 0 8px 24px rgba(20,18,12,.07)`; dark `0 1px 2px rgba(0,0,0,.3), 0 8px 24px rgba(0,0,0,.32)`): the message box, the waiting step.
- **Pop** (`0 2px 6px rgba(20,18,12,.08), 0 16px 40px rgba(20,18,12,.12)`; dark `.35 / .45`): menus, the toast and snack bar, dialogs, the drawer and overlaid panel.
- **Lift** (`0 1px 2px rgba(20,18,12,.1)` to `.16`): the selected segment of a segmented control, a starter card.

### Named Rules
**The Float-Only Rule.** A shadow means the thing sits above the page. Cards, rows and tiles on the page use a tone, not a shadow.

## Shapes

Gently rounded, never sharp and never bubbly. Controls and rows use 8px; cards, menus, tiles, code blocks and grouped lists 14px; the message box, the user bubble and dialogs 22px. The user bubble tucks its end-bottom corner to 6px. Small inline pieces (keyboard keys, inline code, segment insides) use 6px. Pills, chips, the Send button and status dots are fully round.

Borders are almost absent: the message box (1px Hairline, which turns teal-mixed while you type), secondary buttons, the switch, and hairline rules between rows of figures. Focus is a 2px teal outline offset 2px; fields show focus as an inset 1.5-2px teal ring instead.

The app icon is the same language: a flat Desk Teal square with 14/64 corners, a white speech bubble with three teal dots, drawn on a 4-unit grid so it stays sharp from 16 to 48px.

## Components

### Buttons
Quiet and firm: weight 600, small text, no decoration.
- **Shape:** gently rounded (8px).
- **Primary:** Desk Teal fill, white text, 8px 16px. Hover moves to Desk Teal, Pressed. Disabled is the pressed veil with Pencil text, not a faded teal.
- **Secondary:** Sheet White with a Hairline border; hover adds a 5% ink veil.
- **New chat:** Sea Glass fill with teal text: present, not the loudest thing on the page.
- **Icon button:** 36px (40px on the phone), no fill at rest, Pencil icon; hover is the 9% veil with ink. Pressed toggles take Sea Glass with a teal icon.
- **Ghost:** text-only actions under answers and messages (Copy, Read aloud, New answer, Edit), 12px text, veil on hover.
- **Send:** on a PC a 38px round teal button with an arrow (a square while it can stop); on the phone the word "Send". Stop is Warm Ink with Paper text.
- **Risky:** red text with a red-mixed border; its confirm step is a red 9% tint.

### Chips and pills
- **Pills** (fully round, 12px, 600): state in Access and on steps. Off is the pressed veil, on is Sea Glass with teal text, care is amber tint, failure red tint.
- **Filter chips** (Activity): round, veil ground, Sea Glass when pressed.
- **Folder and file chips:** Sheet White with a Hairline border, 9px corners, in the message box and on sent messages.

### Cards / Containers
- **Corner Style:** 14px.
- **Background:** Paper inside Sheet-white windows (Access tiles and grouped rows), the veil for panel cards (the folder), Sheet White for starters on the page.
- **Shadow Strategy:** none, see Float-Only.
- **Border:** none. Grouped rows are divided inside by a 75% Hairline rule.
- **Internal Padding:** 8-14px.

### Inputs / Fields
- **Message box:** Sheet White, 22px, Hairline border, Rest shadow; while you type the border mixes 50% teal. The caret is teal.
- **Search chats:** 36px, the veil ground, Pencil icon, with a Ctrl K key shown until you type (hidden on touch). On focus it turns Sheet White with an inset 1.5px teal ring.
- **Rename fields:** Sheet White with an inset 1.5px teal ring, in place of the name.
- **Segmented control** (Settings, Access Quick set): a veil or Paper track with 3px inset; the chosen segment is Sheet White with the Lift shadow and ink text.
- **Switch:** 42 x 24px, ink-veil track at rest, teal when on, white knob.

### Navigation
- **Chat list:** group labels (Pinned, Today, Yesterday, This week, Earlier) in 12px Pencil; rows are 14px, 8px corners, veil on hover, Sea Glass and weight 600 for the open chat. A row's Pin, Rename and Delete fade in over the end of its name on hover or keyboard focus; on the phone only the open chat's row offers Delete.
- **Rail foot:** Settings and Access as two equal veil buttons, then the engine line in Pencil.
- **Top bar:** no line under it; the chat's name with Rename and Pin, the model menu (a veil button with a chevron), the status dot and word, then Save, This chat and All actions.
- **Command box (Ctrl K):** a 600px dialog with one field and grouped results; the selected result is Sea Glass with a teal icon.

### This chat panel (signature)
The inspector beside the conversation. Shelf ground, 320px, sections 22px apart under 12px Pencil labels. "Working now" lists each step as it runs: a teal check when done, three small teal dots while running (three short teal lines that light up in turn while it reads, so reading does not look like thinking), a red mark when it failed, and the one step waiting for the owner in an amber tint with "Waiting for you" in amber-ink. Below: the chat's folders, "Used so far" as figure rows divided by hairlines, the memory bar (teal, amber near full), and Rename / Pin / Save as three equal veil buttons.

### Steps in the conversation
Finished steps fold into one muted line with a chevron right after the words; it opens to the list. A step waiting for a click lifts out as a Sheet White card with a 1.5px amber ring and the Rest shadow: the only step that stands out.

### Toast and snack bar
Warm Ink ground with Paper text, 14px corners, Pop shadow, centred near the top (toast) or bottom of the Access window (snack bar). Its action (Undo) is an underlined ghost.

## Do's and Don'ts

### Do:
- **Do** keep the places: chat list on the left (start), model at the top, message box at the bottom.
- **Do** keep beige and teal in light and dark, and ask the owner before changing any colour or the phone layout.
- **Do** use the accent only for what is chosen, live or the next step (The One Accent Rule).
- **Do** show hover and press as ink veils (5% and 9% in light, 6% and 11% in dark) and the chosen item as Sea Glass.
- **Do** take every size from the five-step scale so Small, Normal and Large text move together.
- **Do** write layout with start/end so Arabic mirrors, and give Arabic text 1.85 line height.
- **Do** give every touch target 40px or more on the phone, and 16px text in phone fields.
- **Do** keep motion to 120-160ms tone changes and one soft pop-in for menus, and remove it under reduced motion.

### Don't:
- **Don't** make it colourful or playful: no second accent beside the chosen one, no gradients for decoration, no bright fills.
- **Don't** put borders or shadows around cards and rows on the page; use tone (The Float-Only Rule).
- **Don't** use large solid fields of amber, red or green; status is text or a light tint.
- **Don't** download fonts, pictures or scripts; the type is the device's own.
- **Don't** use uppercase labels, eyebrow labels above headings, or emoji.
- **Don't** move the chat list, the model or the message box to new places, or redesign the phone layout, without asking the owner.
