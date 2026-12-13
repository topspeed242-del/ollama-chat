# Spec 041: Continue in a new chat, with a handoff

The owner, 13 Dec 2026, after the 40.1 summary fix: "add option to continue conversation in a new chat with
handsoff to the new chat to continue were it left off".

## What was there

- A long chat makes room by itself (spec 021): at 70% of the model's room the results of older steps leave the
  model's memory, then the older part is summarised. Measured today, the app's own part (instructions, skills
  list, tool list) took 8,322 of the Coder's 16,384 tokens, so a long task chat stays close to full and is
  summarised again and again. Each new summary is a summary of a summary, and details are lost along the way.
- There are three ways to leave a chat, and none of them hands the work over:
  - **Fork** and **Side chat** (spec 028) copy the messages up to a point. The copy is as long as the chat it
    came from, so it is just as full.
  - **Ask this in a new chat** (on a refused step) puts the owner's last message in the box of an empty chat.
    The new chat knows nothing of the old one.
- Recall (specs 039 and 040) finds exact lines, but only in the chat it is asked in.

## Approaches

- **A. A handoff note, and recall that reaches back (chosen).** A model on this PC writes a note for the next
  chat: the goal, what was decided, what is done, where it stopped and the next step. The new chat starts with
  that note. Recall in the new chat can also search the old chat, so an exact path or number is never lost.
  This costs one summary-sized request when the button is pressed.
- **B. Copy the summary and the newest messages as they are.** No request to the model, so it is quick. But the
  summary is written about "the older part", not about where the work stopped, and the copied messages make the
  new chat start almost as full as the old one.
- **C. A fork that keeps only the summary.** This is the cheapest. But the summary covers only the older part,
  so the newest work, which is exactly where the task stopped, would be missing.

## Who uses it, and how

### Story 1: a long task goes on in a fresh chat (P1)

The owner is in the middle of a long task (for example, building an app on the emulator), and the memory bar
is high. They press **Continue in a new chat**. The app writes the handoff and opens the new chat. The model
carries on with the next step by itself. It does not redo steps that are already done, and it does not ask
what the task was.

Checked by: a test chat stopped in the middle of a known task. In the new chat, the model's first reply takes
the next step of that task.

### Story 2: a finished chat, with a new question on the same topic (P2)

The last answer is complete. The owner presses the button, and the new chat opens with the handoff at the top
and the cursor in the box. The model waits. When the owner writes, it answers knowing what the earlier chat
decided.

Checked by: a question in the new chat that needs a fact from the old chat is answered right.

### Story 3: an exact detail from the old chat (P2)

In the new chat, the owner asks for something that the handoff does not hold word for word: a long command,
a port, or a line of a file. The model uses recall, which also looks in the chat it was continued from, and
says which chat the answer came from.

### Story 4: going back (P3)

The old chat stays as it was. A line at its end says **Continued in "<new title>"**, with **Open**. The new chat
shows **Continued from "<old title>"**, with **Open the original**, the same way forks do today. Both appear in
the panel's "Side chats and forks" section.

## What it must do

- **FR-1 Where the button is.** **Continue in a new chat** is in these places, and works the same on the phone:
  - the This chat panel's buttons (next to Rename, Pin and Save);
  - the panel's Memory section once the chat is at 70% or more, with one line that says why it helps;
  - the notice shown when the older part cannot be summarised or the chat is too full;
  - the command menu.
- **FR-2 Not during a reply.** While a reply is running, the button says to wait or to press Stop, as Fork does
  today. After a Stop, the handoff treats the task as interrupted (see FR-6).
- **FR-3 The handoff note.**
  - It is written by a model on this PC, the same way as a summary (spec 012). It is never written by a cloud
    model.
  - It is written from the chat's summary (if there is one) and every message after it.
  - It uses these headings: Goal; Facts and decisions; Files and links; Done so far; Where it stopped (what was
    being done, the step that was running or failed, and the result that matters); Next step (what the
    assistant was about to do, and the owner's last request word for word); How the user wants answers.
  - It is at most about 600 words. Names, paths, numbers and code are copied exactly, and nothing is guessed.
- **FR-4 Progress and cancel.**
  - While the note is written, the owner sees "Writing the handoff…" and a **Cancel** button. The old chat
    stays readable.
  - If the owner cancels, or the note cannot be written, no new chat is made and the old chat is not changed.
    The owner is told why, in words.
  - If the owner opens another chat while the note is written, the work goes on. When it is done, a message
    says "The continued chat is ready", with **Open**. The app does not switch chats by itself.
- **FR-5 The new chat.**
  - **Title:** "Continued: <old title>". A title that already starts with "Continued: " gets the prefix only
    once.
  - **Same model, same folders.** It uses the old chat's model and the folders the old chat worked in.
  - **The handoff card.** The handoff is a card at the top of the new chat: "Carried over from <old title>". The
    card can be folded and has **Open the original**. The model receives the note as part of its instructions,
    not as a message from the owner.
  - **What else carries over:**
    - the model's own notes (spec 039);
    - the newest plan (spec 023), if it has steps that are not done. Done steps stay marked as done;
    - any text in the message box, which is moved but not sent.
  - **What does not carry over:** the messages, the step list and the chapters. Recall reaches them instead
    (FR-7).
- **FR-6 Carrying on by itself.**
  - The new chat starts the model's reply at once when the old chat stopped in the middle of a task:
    - the last reply was stopped, interrupted or cut off, or a step has no result (the cases where the app
      already offers to continue, spec 025); or
    - the newest plan has steps that are not done.
  - The model then gets the hidden note to continue (spec 025).
  - Otherwise, the new chat waits for the owner.
  - The handoff card always has a **Carry on** button.
- **FR-7 Recall reaches back.**
  - In a continued chat, recall and the automatic lookup (spec 039) also search the chat it was continued from.
    They also search that chat's own earlier chat, back to the first chat of the line.
  - Each result says which chat it comes from.
  - When an earlier chat was deleted, the chats that are left are searched, and there is no error.
- **FR-8 The same standing as the old chat.**
  - The rules that depend on what a chat has done treat the new chat as the old chat continued.
  - If the old chat read the owner's files, used the web or counts as private, the new chat does too. The
    rules on what may go to a cloud model (spec 032) stay the same.
  - Page links that the old chat's web searches found may still be opened.
  - A handoff can never be used to move private content to a cloud model.
- **FR-9 The old chat.**
  - The old chat is not deleted, trimmed or summarised by this.
  - It only gets the link line from Story 4.
  - A chat can be continued more than once. Each new chat is linked to it.
- **FR-10 Size.**
  - A new chat starts with the app's own part plus the handoff (at most about 1,000 tokens), and the plan and
    notes if any.
  - The memory panel's breakdown (40.2) shows the handoff as its own line.
- **FR-11 Version.** The app's version is raised (spec 038).
- **FR-12 Facts of the summarised part** (41.2, added 13 Dec 2026 after the handoff test of Chat Memory Bench:
  a note written from the summary and the messages after it held 0 of the 24 facts of the bench's small chat).
  - The writer of the note also gets, from the part the summary stands for, the user's own messages and every
    line that names something (a path, a host, a number of three digits or more, a setting).
  - It also gets those lines from the part of a long step result or attached document past what it reads of it.
  - At most 12,000 characters, the newest kept when there is more. A line said again comes once.
  - No extra request to the model: a very long chat takes about as long as a short one.

## Edge cases

- **Empty chat.** The button is off and says "Nothing to hand over yet".
- **No summary yet.** A chat in a model with a large room may be long without a summary. The note then reads the
  messages in pieces, as a summary does, within the same limits. It takes longer, and the progress line says so.
- **Chains.** A continued chat that is continued again: the earlier handoff is part of what the new note is
  written from, so nothing from the start of the line is dropped.
- **Ollama not ready, or no model on this PC.** The app says so (FR-4) and does not continue.
- **Attached files and pictures.** These are not copied. The handoff names them, and recall can reach their
  text (FR-7).

## How it is checked

- **SC-1 Speed.** The progress line shows within 1 second of the press. For a chat that already has a summary,
  the new chat is open within 60 seconds with the Coder model on this PC.
- **SC-2 Carrying on.** A chat stopped in the middle of a known task is continued 3 times. Each time, the model's
  first reply takes the next step and does not redo a finished one.
- **SC-3 Remembering.** Ten facts are asked in the new chat (names, paths, numbers, decisions). At least 9 are
  answered right, from the handoff or from recall.
- **SC-4 Room.** A new chat starts at no more than the app's own part plus 1,200 tokens (plan and notes not
  counted).
- **SC-5 The old chat is kept.** The old chat's file is unchanged apart from the link to the new chat.
- **SC-6 No leak.** A chat that read the owner's files is continued. The new chat is refused by a cloud model in
  the same way as the old one. Automated test.
- **SC-7 Tests.** The full test suite passes. Page tests cover the button during a reply, on an empty chat, on
  failure and on Cancel, and both cases of FR-6.

Live checks (SC-1 to SC-3) run only when the owner is not using the app, and only after asking, because they
unload the owner's model.

## Not changed, and not wanted

- The app never moves the owner to a new chat without a press.
- No cloud model writes a handoff.
- Fork, Side chat and "Ask this in a new chat" stay as they are.
- Making room in a long chat (spec 021) stays as it is. This is a way out of a chat, not a new way to trim one.

## Calls I made (the owner may change any of them)

1. The model carries on by itself only when the old chat stopped in the middle of a task (FR-6). Otherwise the
   new chat waits.
2. During a reply, the owner presses Stop first. The button does not stop the reply itself (FR-2).
3. Recall reaches the whole line of earlier chats, not just the one before (FR-7).
4. New titles start with "Continued: " (FR-5).
5. The note is written by the same model on this PC that writes summaries (FR-3).

## Left to the builder

- How the note is stored with the new chat, and how the link to the old chat is stored.
- The note's request, its headings in the request, and the size limit for each piece.
- How the panel, the card and the end-of-chat line look, within the app's beige and teal style. Nothing
  colourful.
