---
version: 1
slug: "web-app-css"
primary_target: "web/app.css"
related_targets: ["web/index.html","web/app.js"]
---

# Surface brief: the whole app (Ollama Chat), spec 022

Scope: the main window (web/index.html, web/app.css, web/app.js), the Settings window and the command box.
The Access window keeps its own brief (web-access-css). Mode: Operate.
Audience: the owner alone, at their PC (often in the evening; light or dark follows Windows unless chosen)
and on an iPhone. English and Arabic. Job: ask, watch the assistant work, find and organise chats.
Constraints: plain HTML, CSS and JS with DOM calls only, no build step, nothing downloaded, no inline
styles or scripts (CSP), device fonts, every limit on the server, the phone keeps a drawer layout.

## Direction contract

THESIS: This chat, in view. The conversation stays the calm centre; what the assistant is doing and has
used is always one glance away in a quiet panel beside it, instead of hidden in a loading line. It refuses
the default of a bare chat column with a spinner and a flat list of titles.

OWN-WORLD: The app's world, unchanged in kind: warm paper neutrals, one accent (teal unless the owner picks
blue, olive or graphite), Segoe UI Variable, corners 8, 14 and 22, tone instead of lines, hairlines only
between rows of figures. The chat list's rail carries a 4% wash of the accent. Nothing colourful or playful.

STORY: The owner opens the app and sees their pinned chats, today's chats and a search field. They ask; the
panel lists each step as it runs, marks the one waiting for them, and counts what was read, searched and
saved. Under each answer: Copy, Read aloud, New answer, and which model wrote it how fast. A sent message can
be edited and sent again. Ctrl+K finds any chat or action.

FIRST VIEWPORT: 1440 x 900. Left rail 272px: name and hide button, New chat, Search chats, Pinned, Today,
Yesterday, This week, Earlier, then Settings and Access with the engine line. Centre: the top bar (chat name
with Rename and Pin, the model, the status, Save, This chat, All actions), the conversation at 780px, the
message box. Right: This chat, 320px (Working now, Folder, Used so far, Memory, Rename/Pin/Save). Below
1181px the panel lays over the chat and starts closed; below 821px the rail is a drawer.

FORM: chat app with an inspector column. seed: seed:4f55c0997dcc6cb8 (surface roll, operate; dealt lead,
chosen by the owner on 11 Dec 2026 from three drawn sketches: "1: This chat, in view (Recommended)").
Signature interaction: the panel's step list fills in as the assistant works; the waiting step is amber
with "Waiting for you". Motion: tone changes in 120 to 160ms, menus pop in once, nothing moves under
reduced motion.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
