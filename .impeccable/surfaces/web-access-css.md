---
version: 1
slug: "web-access-css"
primary_target: "web/access.css"
related_targets: ["web/index.html"]
---

# Surface brief: the Access window (Ollama Chat)

Scope: the `#accessDialog` window (web/app.js Access region, web/access.css, web/index.html). Mode: Operate.
Audience: the owner, at their PC in the evening (dark or light follows Windows), sometimes view-only on an iPhone.
Job: see what the assistant may do, change it, act on it. Constraints: the app's own look (spec 014), plain
JS with DOM calls only, no downloads, every limit on the server, phone view-only.

## Direction contract

THESIS: Access is a control room, not a consent form. Every kind of access shows its real state and lets the
owner act on it (open, try, undo, review). It refuses the default of a column of bordered cards, each a
title, a grey paragraph and a switch.

OWN-WORLD: The app's world, unchanged: warm paper neutrals, one teal accent, Segoe UI Variable, corners 8 and
14, tone instead of lines. A toned rail; tiles and grouped rows on the page tone set into the surface;
hairlines only between rows; state as small pills; one segmented control. The accent is kept for what is
selected and for the switches; icons are quiet.

STORY: The owner opens Access and knows in two seconds what is on. One click sets a whole posture and can
be taken back. In a section the limits are short lines; folders open; the feature can be tried; the steps
the assistant took can be read.

FIRST VIEWPORT: A window 980 wide and up to 800 high. Left rail, 240px: "Access", how many kinds are on, a
find box, the section list with each state. Right: "Overview"; Quick set (three segments, one caption line);
a two-column grid of seven tiles (icon, name, live fact, switch); three lines for privacy, phone and cloud
that open their sections; the latest steps (the first two show in a 900 high browser window, the heading
only in a 768 high one). Primary action: the tile switches and Quick set, at the top of the right pane.
At phone width the tiles are one list, not a column of boxes.

FORM: settings window with a section rail and an overview dashboard. seed: none (pinned). The pin is not in
the owner's own words, which were "redo the design make it more modern with useful buttons and features"
(10 Dec 2026). It comes from the task this session was started with by another session, which stood in for
the owner's request and fixed the form: "Overview as the landing section: one tile per kind of access ... with
its switch"; "Quick sets ... shown as one segmented control"; "settings in grouped rows with hairlines instead
of boxes inside boxes". No other concept was drawn, and the owner did not choose between forms. Signature
interaction: Quick set moves seven switches at once, the tiles change in place, a bar offers Undo. Motion:
tone changes in 120 to 160ms, a section fades in only when it changes, nothing moves under reduced motion.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

## Finish review

10 Dec 2026, Impeccable finish reviewer: "fix" (ship after fixes; structure, tokens, type and material hold).
Its eight fixes were applied on 10 and 11 Dec 2026 and checked in the running app (`specs/020-access-center/tasks.md`,
T011 and T013). Captures: `.impeccable/review/` (before the fixes), `.impeccable/review/after-fixes/`.

Open: no `PRODUCT.md` and no `DESIGN.md` in this project, and none was written for this build: it covers one
window of an app that already has its look (spec 014). No raster ships with this build (the QR code is drawn
as SVG from rows the app computes). The detector's "cramped-padding" on `<dialog id="accessDialog">` is a
false alarm: the window itself has no padding by design, the rail (12 to 16px) and the main pane (32px,
24 and 14 when narrow) carry the insets.
