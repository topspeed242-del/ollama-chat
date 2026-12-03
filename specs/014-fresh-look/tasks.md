# Tasks: A calmer, more current look

- [x] T001 `index.html`: model menu markup (hidden `<select>` kept as the source of the choice), Think first as a
  switch with a spoken name, Send with words + arrow + stop square, one icon stroke weight.
- [x] T002 `app.js`: `renderModelMenu` / `setModelMenu` / `chooseModel` with keyboard (arrows, Home/End, Escape),
  sidebar footer shows the friendly name, code blocks without the word "code", `updateSend` keeps the
  icons, steps tagged with their tool and "Didn't work" in words, `foldSteps` folds a run (step groups and
  the remarks between them) with 3+ finished steps into one line, remarks between steps marked `inner`,
  Arabic paragraphs get `lang="ar"`.
- [x] T003 `app.css` (rewritten): type scale 12/14/16/20/28, corners 8/14/22, tone instead of borders, local
  Arabic face drawn 12% larger with line-height 1.85, themed selection/caret/scroll bar, quieter New chat and
  disabled Send, menus and toast with one soft entrance. Colours unchanged.
- [x] T004 `access.css`: steps as a compact borderless list, folded runs, the More menu at every width (a
  360px panel on a PC; the phone sheet as before), chip without a border. The Access window's own rules
  untouched.
- [x] T005 Checked in the browser: desktop dark and light, phone dark, model menu, Options menu, a 4,752px tool
  chat (now 3,496px with 2 folded runs), the Arabic chat. 142 tests pass; no console errors.
