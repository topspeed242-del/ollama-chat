# Spec 022: the whole app, redesigned

Status: in progress (11 Dec 2026). Written by hand (Spec Kit's scripts are not run in this shared folder: they
rewrite `.specify/feature.json`, which belongs to another session).

## Why

The owner, 10 Dec 2026: "redo the design make it more modern with useful buttons and features". Only the Access
window was redone then (spec 020). On 11 Dec 2026 the owner said "i reopened the app still i don't see much
changed in the design ?" and, asked which part they expected to change: "The whole app".

## What the owner chose (11 Dec 2026, in this session)

- Keep: "Where things are", "The colours" (beige and teal), and also ticked "Nothing must stay". Read as: the
  places and the colours stay, details may change where that helps.
- Features, all four groups:
  - Find and organise chats: search chats, rename, pin, save a chat as a file.
  - Do more with an answer: copy an answer, ask for a new answer, edit a sent message, hear one answer read
    aloud, see which model answered and how fast.
  - Settings to make it yours: light or dark, text size, accent colour, keyboard shortcuts list.
  - Quick actions: a command box (Ctrl+K), a button to hide the chat list, a start screen with recent folders.
- Avoid: "Too colourful or playful".
- Layout, from three drawn options: "1: This chat, in view". The chat list stays on the left, the chat in the
  middle, and a panel on the right shows this chat: what the assistant is doing now, the chat's folder, what it
  has used so far, its memory, and Rename, Pin and Save. One button closes the panel.

Earlier wishes that still hold (main session, spec 014): Arabic stays right to left; the app is used from an
iPhone too (the phone layout stays a drawer layout); the owner wants to see what the model is doing, not a
loading icon; the memory bar and the per-chat mode button stay visible in the message box.

## Requirements

- R1 The chat list has a search field that filters chats by title as you type, groups Pinned, Today,
  Yesterday, This week, Earlier, and per chat: pin or unpin, rename, delete (delete keeps its Undo).
- R2 Pins are kept by the server with the chat (`"pinned": true`), so the PC and the iPhone show the same.
- R3 The top bar shows the chat's name (rename in place), Pin, the model menu, the status, Save as a file,
  the This chat panel button and an All actions button that opens the command box.
- R4 Save as a file writes the chat as a Markdown file (`.md`) built in the page: the questions, the answers,
  and each step as one line. Nothing leaves the PC.
- R5 Under every finished answer: Copy, Read aloud (when voice is on), New answer (last answer only), and
  which model wrote it with its speed in tokens a second when the engine said it. Under a sent message:
  Edit, which puts the message in an edit box; Send again drops everything after it and answers again.
- R6 The This chat panel (wide windows: a third column; narrower: over the chat, closed by default):
  Working now (the steps of the newest reply, each done, running or waiting for you), Folders (open in
  Explorer at the PC, add one through the Windows folder window), Used so far (counts by kind of step),
  Memory (the same numbers as the memory bar), and Rename, Pin, Save. Its open or closed state is kept.
- R7 Settings window: Theme (System, Light, Dark), Text size (Small, Normal, Large), Accent (Teal, the
  default, and three calm others), and the keyboard shortcuts. Kept in the browser (`localStorage`), per device.
- R8 Command box (Ctrl+K, and the All actions button): one field that finds chats by title and actions by
  name (New chat, Change the model, Access, Settings, Save this chat, Hide or show the chat list, This chat
  panel, Pin, Rename), keyboard first: arrows, Enter, Esc.
- R9 The chat list can be hidden on a wide window (button and Ctrl+Shift+S); kept.
- R10 Start screen: the greeting and the four starters, plus Recent chats (newest three) and Recent folders
  (the owner's chat folders; each opens the newest chat that uses it). Folders are still only added through
  the Windows folder window.
- R11 Nothing else changes: every limit stays on the server; on the phone Access stays view-only and the
  folder buttons stay hidden; the approval cards, questions, steps, memory bar, mode button, voice and Gmail
  work as before.
- R12 Works at phone width, light and dark, Arabic right to left, keyboard only, and with reduced motion.

## Out of scope

Search inside chat text (needs a server index; the search is by title), syncing Settings between devices,
new colours beyond the four calm accents.

## R13 App icon (added 11 Dec 2026)

The owner said the icon "doesn't look good and sometimes looks blurry". The new icon is flat (the app's
teal, a white speech bubble with three dots), drawn on a grid so its edges land on whole pixels at 16, 24, 32
and 48 px, and every size in the Windows .ico is drawn on its own instead of shrunk from a big one.
