# Spec 023: Plan checklist

Owner's request (11 Dec 2026): "add a checklist option to see what steps did it plan and the progress just like in
claude". Same day, same owner: "it is running a command but I cannot see what it is running" (fixed in the same
change: a command step shows its command while it runs).

Written by hand: the Spec Kit commands are not available from the session that built it. Small feature, one
tool and its display.

## What the owner sees

- For a task of several steps, the assistant first writes its plan: a short list of steps.
- The list is pinned just above the message box while the assistant works: each step has a mark
  (done: a tick; now: moving dots; still to do: an empty ring) and the header says "Plan · 2 of 5 done".
- As the assistant finishes a step it ticks it off, so the list moves on by itself.
- The header folds and opens the list. When the answer is finished the list folds to its header; it goes away
  when the owner writes a new message, and comes back if the new task gets a plan of its own.
- The This chat panel shows the same list under "Plan", above "Working now".
- Each change of the plan is also a step in the chat ("Plan: 2 of 5 done"), with the list inside it, so the
  history shows how the plan moved.
- Simple questions get no plan: the assistant answers straight away as before.

## Rules

- The plan is the assistant's own words; it changes nothing on the PC and needs no switch in Access.
  It is offered whenever other tools are offered (like the question tool), local and cloud models alike.
- At most 10 steps, each at most 120 characters; only one step is "now" at a time (the first one marked so
  wins; the others become "to do"). Empty steps are dropped. A plan with no steps is refused with a reason.
- The model sends the whole list every time (not changes), so a lost update cannot leave the list wrong.

## Done when

- `update_plan` exists, is offered after `ask_user`, and is checked by tests (limits, one "now", refusals).
- The system text tells the model when to make a plan (3 or more steps) and to keep it current.
- The pinned list, the step in the chat and the panel section show the newest plan of the newest task; the
  list survives a reload (it is kept in the chat's saved steps).
- Tried with a real model in the app: a task of several steps shows a plan that ticks off.

## Measured (11 Dec 2026, test copy on port 8771)

- Everyday (gemma4:12b-it-qat): made a 5-step plan and ticked it off; the pinned list, the steps and the panel
  showed it; it folded when the answer was done. It answered before ticking its last two steps, so the
  instruction now asks for one more update before the final answer (not yet re-measured).
- Coder (mimo-v2.6:9b): never called update_plan, also not after the app's one-time reminder at the second
  step of a task (a note added to that step's result). Its tasks show no plan; the steps still show as before.
- Not measured: Big thinker (bonsai-2), Qwen4, cloud models.

## Spec 024 (same change): writing while the assistant works

Owner, 11 Dec 2026: "i don't have an option to send another message during it thinking or writing to me".
- With words in the box while it works, Enter (or the button, which then says Send) puts the message under
  the steps, faded, with "Sends at the next step" and Cancel (the text goes back into the box).
- At the end of the next step it joins the chat, marked for the model as written while it worked, so it is
  taken into account without dropping the task. A task's plan and steps go on across it.
- Left over when the reply ends or is stopped: sent then as a new message. Opening another chat first puts
  it back into the message box instead.
- Measured 11 Dec 2026 (gemma4): the message joined after the first step and the model read it; before the
  marking it then answered only the new message and dropped the task. With the marking: not yet measured
  (the test was stopped because it kept unloading the owner's model).

## Also in this change

- A command step shows its command and purpose while it runs (before: only "Running the command").
- With "Run commands" on, the system text tells the model that commands reach other programs on the PC
  (for example adb for an emulator) and never to say it has no access before trying a command.
