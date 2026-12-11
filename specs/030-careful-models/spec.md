# Spec 030: Careful models that know their limits

Owner's request (11 Dec 2026): "i want the models to think more organized, structured, not to improvise or take
an action they are not sure of, also i need the models to understand their limits and the access the have, what
they can do and what they cannot".

Written by hand, in the style of specs 021 and 023: a change to the instructions the app sends, measured on the
four local models before and after.

## What was wrong

The instructions (`agent_tools.system_prompt`) listed only what the owner had allowed. A switch that was off was
not named at all, so a model did not know it existed: asked to send a mail or check the weather with those
switches off, it had no line telling it it could not. There was no order of work either: nothing said to look
before changing something, or what to do when unsure, beyond "ask the user". A chat without tools
(`plain_prompt`) did not say that it had no tools.

## What the models are told now

The instructions have four parts, each with its own heading, so the model reads them as a structure:

1. **What you can do here**: the switches that are on, as before (unchanged lines), plus ask_user and
   update_plan.
2. **What you cannot do**: every Access switch that is off, by name, with "the user can turn it on in Access"
   and "never try to reach it another way"; then the limits that are always true: no mouse or keyboard in other
   programs, no memory of other chats, no work after the answer, no deleting with the file tools, no sending
   mail, knowledge that stops at the model's training.
3. **How to work, in this order**: understand (ask_user if a detail is missing or the request could mean two
   things), plan (update_plan for 3 or more steps), look before changing (tools that only look first; never use a
   path, name, number or setting not seen or given), change only when sure (save, edit, download, or a command that
   deletes, moves, installs, stops or changes a setting, only when the user asked for that change and the model
   knows exactly what it does; else ask_user first, saying what would change; never try something to see what
   happens), check each result (a failure or refusal is said, never hidden or repeated), answer (the answer first,
   then what was done and what was not done or checked).
4. **Rules**: honesty (spec 011) and the existing safety rules, unchanged.

The cloud prompt (keep private on) gets parts 2 to 4 for what it can reach. A chat without tools says that it has
no tools: it cannot see the user's files, mail, PC or the web, and knows only this chat.

## Not in this change

- No code stops a model that is "not sure": the app cannot know that. What already guards actions stays: every
  command, download and web step shows its card (unless the owner chose "Allow in this chat", spec 018), dangerous
  commands are refused (`hard_refusal`), saved files keep their old version.
- Helpers and teamwork between models (asked the same day) are their own spec.

## Measured

`careful30.py` (session scratchpad): 8 requests, 2 runs each, on Everyday (gemma4:12b-it-qat), Coder
(mimo-v2.6:9b), Thinker (bonsai-2:27b) and Qwen4 (qwen4-uncensored:35b), access read + save + commands on, web,
documents, mail and skills off. Only the model's first move is recorded; nothing runs. Results in tasks.md.
