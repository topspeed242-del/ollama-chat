# Spec 045: Send now

The owner, 16 Dec 2026: "add option for send now message currently there is option for queue message only".

## What was there

Spec 024: a message written while the assistant works waits under the steps ("Sends at the next step") and joins
the chat when the step is over, or is sent when the reply is over. While the model writes a long answer or thinks
for minutes, that is a long wait. The only way round it was Stop, then Send.

## What it must do

- **FR-1 On a waiting message.** Its line has "Send now" beside "Cancel".
- **FR-2 In the message box.** While the assistant works and the box holds something, a "Send now" button stands
  beside the Send button, and Ctrl+Enter (Cmd+Enter on a Mac) does the same. Enter and the Send button still
  queue the message, as before.
- **FR-3 What it does.** The reply is stopped as Stop does it: what was written stays in the chat, a step under
  way is stopped. The message is then sent at once. Other messages waiting in the chat go with it, in order.
  Words still in the box are not taken along when "Send now" on a waiting message is clicked.
- **FR-4 The task goes on.** A reply that was cut off leaves its task unfinished, so the message reaches the model
  as one written while it worked (the same words as at the next step): it takes it into account and still finishes
  the task. To drop the task, the owner uses Stop. If the reply was already complete, the message is an
  ordinary new one.
- **FR-5 Nothing is lost.** What the model had thought before it was cut off stays readable above the next reply
  (43.4). The message is never lost: if the chat changes first, it goes back into the box (spec 024).
- **FR-6 No wait for a summary.** The room that is made after a reply is left to the next reply, which makes it
  itself if it needs to.

- **FR-7 The answer stays in view.** Queueing, cancelling and Send now draw only the waiting messages. Until now
  the whole chat was drawn again, which took the answer being written off the screen until it was finished (seen
  in the test copy, 16 Dec 2026), and replaced the row of a running step.

Not in scope: sending into a running reply without stopping it. The engine cannot take new words in the middle of an answer.
