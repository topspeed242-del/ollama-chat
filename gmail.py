"""Gmail, read only (spec 019).

The owner signs in with their own Google account in their browser. Google is asked for one permission only,
"read your mail" (gmail.readonly), so this app cannot send, delete or change mail even if it tried: Google
refuses. On top of that, this file only ever sends GET requests to the Gmail service.

What is kept on this PC:
- google_client.json: the app registration the owner made in Google Cloud Console (not a password, but it
  stays out of GitHub).
- gmail_token.bin: the sign-in, encrypted by Windows for this Windows user (DPAPI). Only this user on this
  PC can open it.

Only the standard library is used.
"""
from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import logging
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from email.utils import parsedate_to_datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import agent_tools

log = logging.getLogger("ollama-chat.gmail")

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://gmail.googleapis.com/gmail/v1/users/me/"
CLIENT_FILE = "google_client.json"
TOKEN_FILE = "gmail_token.bin"
SIGN_IN_SECONDS = 300      # how long the sign-in tab may take
MESSAGE_ID = re.compile(r"^[0-9a-f]{8,32}$")
MAX_RESULTS = 20
BODY_CHARS = 12000         # one read_mail answer

_lock = threading.Lock()
_access = {"token": "", "until": 0.0}
_pending: dict = {"server": None, "error": ""}


class MailError(Exception):
    """A plain sentence for the owner or the model."""


def _path(name: str) -> str:
    return os.path.join(agent_tools.data_dir(), name)


# ---------------------------------------------------------------- the app registration

def client() -> dict | None:
    """The OAuth client the owner downloaded from Google Cloud Console ("Desktop app"), or None."""
    try:
        with open(_path(CLIENT_FILE), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    block = data.get("installed") if isinstance(data, dict) else None
    if not isinstance(block, dict) or not isinstance(block.get("client_id"), str) or not block["client_id"]:
        return None
    secret = block.get("client_secret")
    return {"id": block["client_id"], "secret": secret if isinstance(secret, str) else ""}


# ---------------------------------------------------------------- keeping the sign-in (Windows DPAPI)

class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data: bytes, protect: bool) -> bytes:
    if os.name != "nt":
        raise MailError("The Gmail sign-in can only be kept on Windows.")
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    source = _Blob(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char)))
    out = _Blob()
    call = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not call(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(out)):
        raise MailError("Windows could not open the saved Gmail sign-in.")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel32.LocalFree(ctypes.cast(out.data, ctypes.c_void_p))


def _load() -> dict:
    try:
        with open(_path(TOKEN_FILE), "rb") as f:
            saved = json.loads(_dpapi(f.read(), False).decode("utf-8"))
    except (OSError, ValueError, MailError):
        return {}
    return saved if isinstance(saved, dict) and isinstance(saved.get("refresh"), str) else {}


def _save(refresh: str, email: str) -> None:
    blob = _dpapi(json.dumps({"refresh": refresh, "email": email}).encode("utf-8"), True)
    tmp = _path(TOKEN_FILE) + ".tmp"
    with open(tmp, "wb") as f:
        f.write(blob)
    os.replace(tmp, _path(TOKEN_FILE))


def _forget() -> None:
    _access.update(token="", until=0.0)
    try:
        os.remove(_path(TOKEN_FILE))
    except OSError:
        pass


# ---------------------------------------------------------------- talking to Google

def _post(url: str, fields: dict) -> dict:
    body = urllib.parse.urlencode(fields).encode("ascii")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            raw = res.read(200_000)
    except urllib.error.HTTPError as exc:
        raw = exc.read(200_000)
    except OSError as exc:
        raise MailError(f"Google could not be reached ({exc}).")
    try:
        data = json.loads(raw.decode("utf-8") or "{}")
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


def _token() -> str:
    """A short-lived key for the Gmail service, renewed from the saved sign-in when it runs out."""
    with _lock:
        if _access["token"] and time.time() < _access["until"]:
            return _access["token"]
        app, saved = client(), _load()
        if not app or not saved:
            raise MailError("Gmail is not connected. The user connects it in Access, at the PC.")
        data = _post(TOKEN_URL, {"client_id": app["id"], "client_secret": app["secret"],
                                 "refresh_token": saved["refresh"], "grant_type": "refresh_token"})
        if data.get("error") == "invalid_grant":
            _forget()  # the owner removed the app's access at Google, or the sign-in ran out
            raise MailError("The Gmail sign-in is no longer valid. The user connects Gmail again in Access.")
        if not isinstance(data.get("access_token"), str):
            raise MailError("Google did not accept the Gmail sign-in just now. Try again in a minute.")
        _access.update(token=data["access_token"], until=time.time() + max(60, int(data.get("expires_in", 3600)) - 120))
        return _access["token"]


def _get(path: str, params: list | None = None) -> dict:
    """One GET to the Gmail service. This file has no other way to reach it: nothing is ever sent or changed."""
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + _token()})
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            return json.loads(res.read(8_000_000).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise MailError("There is no mail with that id. Use an id from search_mail.")
        if exc.code in (401, 403):
            _access.update(token="", until=0.0)
            raise MailError("Gmail refused the request. The user may need to connect Gmail again in Access.")
        raise MailError(f"Gmail answered with an error ({exc.code}).")
    except (OSError, ValueError) as exc:
        raise MailError(f"Gmail could not be reached ({exc}).")


# ---------------------------------------------------------------- signing in and out (PC only, by the owner)

def status() -> dict:
    saved = _load()
    with _lock:
        waiting, error = _pending["server"] is not None, _pending["error"]
    return {"client": client() is not None, "connected": bool(saved), "email": saved.get("email", ""),
            "waiting": waiting, "error": error, "client_file": _path(CLIENT_FILE)}


_DONE_PAGE = ("<!doctype html><meta charset=utf-8><title>Ollama Chat</title>"
              "<body style='font:17px system-ui;margin:15vh auto;max-width:32em;padding:0 1em'><h1>{title}</h1><p>{text}</p>")


def start_connect() -> str:
    """Start a sign-in and return the Google address the owner's browser opens. Google sends the browser back
    to a one-time address on this PC (127.0.0.1), where the answer is checked and the sign-in is saved."""
    app = client()
    if not app:
        raise MailError("The app registration file is missing: " + _path(CLIENT_FILE))
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    state = secrets.token_urlsafe(24)

    class Back(BaseHTTPRequestHandler):
        def log_message(self, *args):  # nothing about the sign-in goes to the console
            pass

        def do_GET(self):
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            if query.get("state", [""])[0] != state:
                self.send_error(404)
                return
            title, text = "Gmail is connected", "Ollama Chat can now read your mail. You can close this tab."
            try:
                if "code" not in query:
                    raise MailError("The sign-in was cancelled at Google.")
                _finish(app, query["code"][0], verifier, redirect)
            except MailError as exc:
                title, text = "Gmail was not connected", str(exc)
                with _lock:
                    _pending["error"] = str(exc)
            body = _DONE_PAGE.format(title=title, text=text).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            threading.Thread(target=_stop_waiting, args=(server,), daemon=True).start()

    server = HTTPServer(("127.0.0.1", 0), Back)
    redirect = f"http://127.0.0.1:{server.server_address[1]}/"
    with _lock:
        old, _pending["server"], _pending["error"] = _pending["server"], server, ""
    if old is not None:
        threading.Thread(target=old.shutdown, daemon=True).start()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    timer = threading.Timer(SIGN_IN_SECONDS, _stop_waiting, args=(server,))
    timer.daemon = True  # never keeps the app (or the tests) alive
    timer.start()
    return AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": app["id"], "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
        "access_type": "offline", "prompt": "consent"})


def _stop_waiting(server) -> None:
    with _lock:
        if _pending["server"] is server:
            _pending["server"] = None
    server.shutdown()
    server.server_close()


def _finish(app: dict, code: str, verifier: str, redirect: str) -> None:
    data = _post(TOKEN_URL, {"client_id": app["id"], "client_secret": app["secret"], "code": code,
                             "code_verifier": verifier, "grant_type": "authorization_code", "redirect_uri": redirect})
    if not isinstance(data.get("refresh_token"), str) or not isinstance(data.get("access_token"), str):
        raise MailError("Google did not complete the sign-in. Try Connect Gmail again.")
    granted = str(data.get("scope") or "").split()
    if granted != [SCOPE]:
        # more than reading was granted, or something else: this app keeps none of it
        _post(REVOKE_URL, {"token": data["refresh_token"]})
        raise MailError("Google granted a different permission than read-only mail, so the sign-in was not kept.")
    with _lock:
        _access.update(token=data["access_token"], until=time.time() + 3000)
    try:
        email = str(_get("profile").get("emailAddress") or "")
    except MailError:
        email = ""
    _save(data["refresh_token"], email)
    log.info("Gmail connected (read only)")


def disconnect() -> None:
    """Forget the sign-in here and tell Google to cancel it."""
    saved = _load()
    _forget()
    if saved:
        try:
            _post(REVOKE_URL, {"token": saved["refresh"]})
        except MailError:
            pass  # forgotten on this PC either way; the owner can also remove it in their Google account
        log.info("Gmail disconnected")


# ---------------------------------------------------------------- reading

def _header(payload: dict, name: str) -> str:
    for h in payload.get("headers") or []:
        if isinstance(h, dict) and str(h.get("name", "")).lower() == name:
            return " ".join(str(h.get("value") or "").split())[:300]
    return ""


def _when(payload: dict) -> str:
    raw = _header(payload, "date")
    try:
        return parsedate_to_datetime(raw).astimezone().strftime("%a %d %b %Y, %H:%M")
    except (TypeError, ValueError):
        return raw


def search(query: str, limit: int = 10) -> list[dict]:
    """Newest first: id, from, subject, date and Gmail's short preview of each mail that matches."""
    limit = max(1, min(MAX_RESULTS, limit))
    found = _get("messages", [("q", query), ("maxResults", limit)]).get("messages") or []
    out = []
    for item in found[:limit]:
        if not isinstance(item, dict) or not MESSAGE_ID.match(str(item.get("id") or "")):
            continue
        mail = _get("messages/" + item["id"], [("format", "metadata"), ("metadataHeaders", "From"),
                                               ("metadataHeaders", "Subject"), ("metadataHeaders", "Date")])
        payload = mail.get("payload") or {}
        out.append({"id": item["id"], "from": _header(payload, "from"), "subject": _header(payload, "subject"),
                    "date": _when(payload), "preview": " ".join(str(mail.get("snippet") or "").split())[:200],
                    "unread": "UNREAD" in (mail.get("labelIds") or [])})
    return out


def _decode(part: dict) -> str:
    data = (part.get("body") or {}).get("data")
    if not isinstance(data, str):
        return ""
    try:
        return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace")
    except (ValueError, TypeError):
        return ""


def _walk(part: dict, found: dict) -> None:
    kind = str(part.get("mimeType") or "")
    name = part.get("filename")
    if isinstance(name, str) and name:
        found["files"].append(name[:120])
    elif kind == "text/plain":
        found["plain"].append(_decode(part))
    elif kind == "text/html":
        found["html"].append(_decode(part))
    for child in part.get("parts") or []:
        if isinstance(child, dict):
            _walk(child, found)


def read(message_id: str) -> dict:
    """One mail: who, when, subject, its text, and the names of its attachments (their contents are not fetched)."""
    if not MESSAGE_ID.match(message_id):
        raise MailError("That is not a mail id. Use an id from search_mail.")
    mail = _get("messages/" + message_id, [("format", "full")])
    payload = mail.get("payload") or {}
    found: dict = {"plain": [], "html": [], "files": []}
    _walk(payload, found)
    text = "\n".join(t for t in found["plain"] if t.strip())
    if not text.strip() and found["html"]:
        text = agent_tools.html_to_text("\n".join(found["html"]))[1]
    text = re.sub(r"\n{3,}", "\n\n", text.replace("\r\n", "\n")).strip()
    return {"id": message_id, "from": _header(payload, "from"), "to": _header(payload, "to"),
            "cc": _header(payload, "cc"), "subject": _header(payload, "subject"), "date": _when(payload),
            "text": text, "files": found["files"]}
