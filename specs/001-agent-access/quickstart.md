# Quickstart: checking the feature by hand

Start the app from the **Ollama Chat** Desktop icon. Click **Access** at the bottom left.

1. **Read my files**: switch it on, click **Add folder**, pick a folder with a few documents. Ask
   "what files are in my folder?" then "summarize <a file name>". Each step shows as a row in the chat.
   Ask for `C:\Windows\win.ini`: it is refused.
2. **Attach**: with everything off, drop a Word or text file on the window and ask about it.
3. **Search the web**: switch it on, ask about something recent. The reply lists links. Ask it to open
   `http://127.0.0.1:11434`: refused.
4. **Create and edit files**: switch it on, ask "save a shopping list as list.md". Look in
   `Documents\Ollama Chat`. Ask to change it: the old version is in `.backup`.
5. **Run commands**: switch it on, ask "how much free space do my disks have?". A card shows the command.
   **Don't allow** first (nothing runs), ask again and **Allow once**.

Automated checks:

```text
python -m unittest discover -s tests
```

A separate test copy that does not touch real chats or settings:

```text
python server.py --no-open --port 8771 --data-dir <an empty folder>
```
