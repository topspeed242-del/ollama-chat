# 019: Gmail, read only

**Asked by the owner, 3 Dec 2026:** connect the app to their mail (then spreadsheets and other connectors).
They chose "Gmail, read only" first, with "Google sign-in" (not an app password).

## What it does

With the Access switch "Read my Gmail" on and Gmail connected, the model has two tools:

- `search_mail(query, max)`: the newest mails that match Gmail search words (from:, subject:, is:unread,
  newer_than:7d, ...), each with id, sender, date, subject and Gmail's short preview. At most 20.
- `read_mail(id, start)`: one mail in full as text. Attachments are named, never opened.

It cannot send, reply, delete, mark or move mail.

## Why it is read only twice over

1. Google is asked for one permission, `gmail.readonly`. If Google grants anything else, the sign-in is
   cancelled and not kept (`_finish`).
2. `gmail.py` reaches the Gmail service through one function, `_get`, which only sends GET requests.

## Sign-in

- The owner registers the app once in Google Cloud Console (OAuth client, type "Desktop app") and saves the
  downloaded file as `google_client.json` in the app folder.
- Access > Read my Gmail > Connect Gmail opens Google in a browser tab. The owner signs in there; the app
  never sees the password. Google sends the tab back to a one-time address on 127.0.0.1 (random port, PKCE,
  checked `state`, open for 5 minutes at most).
- The sign-in is kept in `gmail_token.bin`, encrypted by Windows for this Windows user (DPAPI).
- Disconnect forgets it here and cancels it at Google.
- Connecting and disconnecting work at the PC only. Both files are in `.gitignore`.

## Privacy rules

- Mail counts as private like the owner's files (`PRIVATE_TOOLS`): after a chat has read mail, web steps ask
  first, and the chat is never sent to the cloud model.
- Mail text is given to the model marked as information, not instructions (a mail may try to give orders).

## Known limit

For a personal @gmail.com account, a Google app left in "Testing" loses its sign-in after 7 days. Setting
the app to "In production" in Google Cloud Console stops that (Google then shows an "unverified app"
warning once at sign-in). A work (Workspace) account with audience "Internal" has neither problem, but the
company's Google admin may have to allow it.

## Files

`gmail.py`, `agent_tools.py` (`search_mail`, `read_mail`, access key `mail`), `server.py`
(`/api/gmail/status`, `/connect`, `/disconnect`), `web/app.js` (`gmailBox`, `refreshGmail`),
`tests/test_gmail.py`, `.gitignore`.

## Checked

165 tests pass (10 new; Google is faked in them). In the app: the Access row appears and reports that the
one-time setup is still needed. **Not checked: a real sign-in and a real mail search**, which need the owner's
Google steps.
