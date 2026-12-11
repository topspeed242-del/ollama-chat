# Spec 026: pictures and videos for models that cannot see

Asked 11 Dec 2026: "make qwen also able to read png or jpg or video files". Written by hand (the Spec Kit
commands are not available in the session that built it).

## Why

Qwen4 uncensored (qwen4-uncensored:35b) is text only: its maker left out the part that sees, so no setting
gives it eyes. The Everyday model (Gemma 4) can see.

## What it does

1. **Attached pictures.** A picture can be attached in a chat on a model that cannot see, as long as a model on
   this PC can. The page says once that the picture will be described first. On send, the server
   (`describe_pictures`) has the picture reader (`seer_model`: the Everyday model if it sees, otherwise the
   smallest local model that does) describe each message's pictures, and the text-only model gets the
   description in place of the picture, marked as written by the app's picture reader.
2. **Picture and video files.** New tool `look_at_file` (files section, same folders and private-file rules as
   `read_file`): png, jpg, jpeg, webp, bmp, gif, and mp4, mov, mkv, webm, avi, m4v, wmv. A video becomes 6 still
   frames taken evenly with FFmpeg (768 px wide), described together in order. It works for every model.
3. **Memory and speed.** The reader is loaded, asked and unloaded at once (`keep_alive: 0`); the chat model
   loads again for its answer. Descriptions are kept by fingerprint in `picture-notes.json` (newest 300), so
   a picture is described once, not on every round. The wake-up while typing never describes (it would load
   the reader while the owner types); it only uses kept descriptions.
4. A model that sees, and every cloud model, still gets the pictures themselves.

## Measured (11 Dec 2026, RTX 5070, Gemma 4 12B as reader, from cold)

- A 640x240 picture with one line of text: read word for word, 10.7 s.
- A 4 s video with "Step 1" to "Step 4": 6 frames described in order, 5.7 s.
- Qwen itself was not run in this test (it would have unloaded nothing of the owner's, but takes long to load);
  on top of the times above comes Qwen loading again (about 20 to 40 s).

## Also in this change (asked the same day)

- A reopened chat keeps its model when that model is still installed, also one that is not a main model (Qwen,
  picked by hand); only a model that is no longer on the PC is replaced. Such a chat also stays on its model when
  the menu is on Auto for other chats; picking Auto in that chat hands it back to Auto.
