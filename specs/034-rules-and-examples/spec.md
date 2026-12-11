# Spec 034: Rules it follows and solved examples

Owner's decision (11 Dec 2026), "Go with your recommendations": ideas 5 and 4.

- Idea 5, the mistake journal: when the owner corrects the assistant, the correction can become a saved rule
  that the models on this PC read before every answer.
- Idea 4, the playbook: hard questions answered by free cloud help (spec 032), and answers the owner keeps,
  are saved on this PC as examples. Before a hard task a local model can look up the closest ones.

Written by hand, in the style of specs 030 to 033.

## Rules

- The model on this PC gets `save_lesson`. It proposes one short rule ("Show amounts in AED with two
  decimals."). Nothing is saved until the owner presses Save the rule on its card; Don't save has the focus.
  A card works once and runs out after 10 minutes.
- Saved rules are added to the instructions of every chat with a model on this PC, under "Rules the user gave
  you". The cloud model and free cloud help never get them. The text stays the same from message to message
  until a rule changes, so the engine keeps what it already read (spec 021).
- At most 40 rules of 300 characters. The same rule twice is not saved again.
- Rules are saved at the PC only: the tool is not offered in a chat from the phone, and the card and the
  Access section refuse a change from the phone. The phone can see them.
- Access, "What it learned": the rules, with Change and Remove, and a field to add one.

## Examples

- An answer from free cloud help is kept automatically when the owner pressed Send on its card (spec 032) or
  on the stuck card (spec 035). Nothing is kept when nothing was sent.
- Under an answer at the PC there is Keep as example. It keeps the owner's last question and that answer.
  Not under an answer from free cloud help (it is kept already).
- At most 300 examples; when full, the oldest goes. A question is cut to 3,000 characters, an answer to 8,000.
- The model on this PC gets `find_examples` once there is at least one example (not in a cloud chat). It finds
  the 3 closest by their words (BM25, the question counted twice, at least 2 words in common) and reads them
  as information, not instructions.
- Access, "What it learned": the examples, newest first, with Remove.

## Privacy

- An example kept from a chat that read the owner's files, documents or mail, or held an attachment, is marked
  private. A chat that used the web (with "keep private" on) is not given private examples.
- A `find_examples` step that gave a private example counts as a file step: the web asks first after it, and
  the cloud model is not offered. The mark is kept when the chat is saved and in the outline of a summarised
  part (spec 012).
- Everything stays in `learned.json` in the app's data folder, written in one go (a crash leaves the old file).
  A broken file starts empty. The file is not on GitHub (`.gitignore`).

## Where it is in the code

- `learned.py`: rules (`add_lesson`, `edit_lesson`, `remove_lesson`, `prompt_lines`, the card `from_tool` and
  `answer`), examples (`add_example`, `remove_example`, `find`, `find_tool`, `keep_from_pool`), `public`.
- `agent_tools.py`: the tools offered (`SAVE_TOOL` at the PC, `FIND_TOOL` when examples exist, neither for a
  cloud model), the prompt lines, `run_tool`, `_private_example` in `chat_kind` and `cloud_block`.
- `free_pool.py`: `_keep` after an answered question.
- `server.py`: `GET /api/learned`; `POST /api/learned` (add, change, remove; keep an example) and
  `POST /api/lesson/<card>`, both PC only; `clean_chat` keeps the private mark.
- `web/app.js`: the rule card (`askLesson`), Keep as example (`keepExample`), the Access section
  (`learnedPanel`); `web/access.css`: `.rule-field`.
- `tests/test_learned.py`.

## Verified

- Unit tests: the card, Don't save, the phone refused, the prompt lines (in local chats, not in the cloud
  prompt), limits, the file after a restart, finding examples, the private mark, keeping from free cloud help.
- On the test copy (port 8771, model replies stubbed): the rule card, Save the rule, Keep as example, and in
  Access adding, changing and removing a rule.

## Not verified

No real model has proposed a rule or looked up an example yet. How often a local model uses `save_lesson` and
`find_examples` by itself is seen only in the owner's own chats.
