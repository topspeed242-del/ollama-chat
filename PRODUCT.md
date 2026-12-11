# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

One person: the owner of this PC. They use Ollama Chat at the PC (a browser window on Windows 11, often in the
evening) and from their iPhone over their own private network. They write in English and in Arabic. They ask
everyday questions, get help with their own projects (folders on this PC), and let the assistant read, search
and change files for them.

## Product Purpose

"A friendly interface to use ollama" (the owner's first request): chat with AI models that run on this PC, and
let the assistant work on the PC within limits the owner sets. It succeeds when the owner sees what the
assistant is doing while it works, stays in control of what it may touch, and finds a chat, an answer or a
setting without searching for it.

## Positioning

Everything runs on this PC unless the owner turns something else on, and stays private. The assistant can act
(read files, search the web, save files, run commands, search the owner's documents, read Gmail), and every
kind of access is switched, limited and reviewed by the owner inside the app. The limits are enforced by the
app's own server, not by the page.

## Operating Context

- At the PC the app follows Windows light or dark. On the iPhone the owner chats, reads and watches steps;
  the Access window is view-only there.
- A chat can be given folders to work in, and each chat has its own permission mode, shown next to the
  message box.
- Models are picked by role (Everyday, Coder, Thinker) or by "Auto"; a cloud model is optional and waits for
  the owner's own sign-in.
- Voice: speak a message, hear replies read aloud, all on this PC.
- The assistant shows its steps while they happen, asks before a risky step, and asks its questions with
  options and one recommended (all three are the owner's wishes).

## Capabilities and Constraints

- Built so far (specs 001 to 021): access to files, web, saving and commands; document search; phone access;
  voice; model picker; cloud model; chat folders; skills; honest answers; automatic summaries of long chats;
  the memory bar; a permission mode for each chat; Gmail, read only; the Access window; engine checks.
- Plain HTML, CSS and JavaScript served by a small Python server on this PC. No build step, no framework, and
  nothing is downloaded while it runs: no web fonts, no outside scripts, no pictures from the web.
- The page may not use inline styles or inline scripts; it builds its screen with DOM calls.
- Fonts are the device's own (Segoe UI Variable on Windows, the iPhone's system font, the device's Arabic font).
- It must work at phone width, in light and dark, with reduced motion, and by keyboard.
- Words in the app: plain English, short sentences.

## Brand Commitments

- The name "Ollama Chat" and its icon.
- The colours: beige and teal, in light and dark (the owner, 3 Dec 2026 and again 11 Dec 2026).
- Where things are: chat list on the left, model at the top, message box at the bottom (the owner, 11 Dec 2026).
  On the same day the owner also ticked "Nothing must stay", read as: details may change where that makes the
  app better.
- The feel: "calm and modern" (3 Dec 2026); not "too colourful or playful" (11 Dec 2026).

## Evidence on Hand

- The working app and its specs (`specs/001` to `specs/021`).
- The owner's real chats exist but are private: sketches, captures and examples use made-up chats.
- There are no customers, reviews or numbers to quote, and none may be invented.

## Product Principles

1. The owner stays in control: nothing the assistant does is hidden, and nothing risky happens without a yes.
2. Show the work: steps, sources and limits are visible while they happen.
3. Plain words: short sentences; a question comes with options and one recommendation.
4. Private first: this PC by default; anything that leaves it says so.
5. One app at the PC and on the phone.

## Accessibility & Inclusion

English and Arabic, with right-to-left text in messages and titles. Keyboard use throughout. Text contrast of
at least 4.5:1. Touch targets of 40px or more on the phone. Reduced motion is respected.
