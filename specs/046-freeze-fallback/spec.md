# Spec 046: Ollama answers when Basalt froze twice

The owner, 16 Dec 2026, after two freezes in a row on one Coder message: asked whether the app should let Ollama's
Coder answer such a message by itself and then go back to Basalt: "Yes, build it".

## What was there

Basalt sometimes stops in the middle of an answer, mostly in long Coder chats; no setting cures it (tested on
16 Dec 2026). The app restarts it and asks again (spec 043 FR-6). After a second freeze the reply ended with "The
engine stopped twice on this request", and the owner had to try again or change the engine in Settings.

## What it must do

- **FR-1 The same message goes to Ollama.** After the second freeze the app asks the model that has the same part in
  Ollama (the Coder's chat goes to Ollama's Coder), with the same chat, tools and rules. The engine setting and the
  chat's model do not change.
- **FR-2 For this reply only.** The later steps of the same reply stay with Ollama: going back in between would
  load a model twice at every step. The next message goes to Basalt again.
- **FR-3 It says so.** While it waits: that Basalt stopped twice and Ollama's model is being loaded. Under the
  answer: "Basalt stopped twice. Ollama answered this one." and the name of the model that wrote it; both are kept
  with the chat. What Basalt had thought stays readable (43.4).
- **FR-4 Only a model on this PC.** Never a cloud model, and only one Ollama lists as installed. Ollama is started if
  it is not running.
- **FR-5 The chat is not cut for it.** Ollama's models have a smaller room (about 65,000 tokens against 128,000). A chat
  that does not fit is not summarised for this: the reply ends as before and says why. If that happens in the middle
  of the reply, after steps Ollama took, Basalt gets the next step.
- **FR-6 When Ollama cannot answer** the reply ends as before, with the reason added.
- **FR-7 Back to Basalt.** Ollama's model still holds memory when the next message comes. It is unloaded before the app
  judges whether there is enough memory to start Basalt (until now that was looked at first).

Not in scope: remembering that a chat freezes and starting with Ollama; a switch for this in Settings.
