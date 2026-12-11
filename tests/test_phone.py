"""Tests for reaching the app from the owner's phone (the gate in server.py and the limits on what the phone may do).

Run from the app folder:  python -m unittest discover -s tests
No Tailscale and no network are needed: requests are made up here.
"""
import email.message
import os
import secrets
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402
import server  # noqa: E402

HOST = "mypc.tail1234.ts.net"
OWNER = "owner@example.com"


class FakeRequest(server.Handler):
    """A request without a network connection: headers in, the answer kept for the test."""

    def __init__(self, method="GET", path="/api/ping", headers=None, body=None):  # noqa: D107 - no socket
        self.command, self.path = method, path
        self.headers = email.message.Message()
        for key, value in (headers or {}).items():
            self.headers[key] = value
        self.body = body
        self.answer = None

    def send_json(self, code, obj):
        self.answer = (code, obj)

    def read_json(self):
        return self.body

    def go(self):
        self.handle_request(self.command != "GET")
        return self.answer


def from_phone(method="GET", path="/api/ping", login=OWNER, host=HOST, origin=None, body=None, **extra):
    headers = {"Host": host, "X-Forwarded-For": "100.64.0.9", "X-Forwarded-Proto": "https"}
    if login is not None:
        headers["Tailscale-User-Login"] = login
    if origin or method != "GET":
        headers["Origin"] = origin or "https://" + HOST
    headers.update(extra)
    return FakeRequest(method, path, headers, body)


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        os.makedirs(self.root)
        server.configure(8799, self.root)
        self.save(on=True, commands=False)

    def tearDown(self):
        t._approvals.clear()
        shutil.rmtree(self.root, ignore_errors=True)
        server.configure(8770, server.APP_DIR)

    def save(self, **phone):
        t.save_settings({"access": {k: True for k in t.ACCESS_KEYS}, "folders": [], "doc_folders": [],
                         "work_folder": os.path.join(self.root, "work"),
                         "phone": dict({"host": HOST, "login": OWNER}, **phone)})


class GateTests(Base):
    def test_the_owner_on_the_phone_gets_in(self):
        self.assertEqual(from_phone().go(), (200, {"app": "ollama-chat", "remote": True}))
        self.assertEqual(from_phone(login="OWNER@Example.com").go()[0], 200)

    def test_this_pc_is_treated_as_before(self):
        local = FakeRequest(headers={"Host": "127.0.0.1:8799"})
        self.assertEqual(local.go(), (200, {"app": "ollama-chat", "remote": False}))
        self.assertEqual(FakeRequest(headers={"Host": "evil.example:8799"}).go()[0], 403)
        self.assertEqual(FakeRequest("PUT", "/api/settings", {"Host": "127.0.0.1:8799", "Origin": "http://evil.example"}, {}).go()[0], 403)

    def test_everyone_else_is_refused(self):
        for request in (
            from_phone(login=None),                       # no sign-in name at all
            from_phone(login="stranger@example.com"),     # someone else on the network
            from_phone(host="other.tail1234.ts.net"),     # another name
            from_phone(origin="https://evil.example"),    # a page on another site
            from_phone(method="DELETE", path="/api/chats/abcdef12", origin="https://evil.example"),
            FakeRequest(headers={"Host": HOST}),          # the name without Tailscale's sign-in header
            # looks local, but carries forwarding headers: judged as coming from outside
            FakeRequest(headers={"Host": "127.0.0.1:8799", "X-Forwarded-For": "100.64.0.9"}),
            FakeRequest(headers={"Host": "127.0.0.1:8799", "X-Forwarded-Host": "evil.example", "Tailscale-User-Login": OWNER}),
        ):
            self.assertEqual(request.go()[0], 403)

    def test_switching_phone_access_off_closes_it_at_once(self):
        self.assertEqual(from_phone().go()[0], 200)
        self.save(on=False)
        self.assertEqual(from_phone().go()[0], 403)
        t.save_settings({"phone": {"on": True}})  # on, but never set up: no name, no sign-in
        self.assertEqual(from_phone().go()[0], 403)


class LimitTests(Base):
    def test_settings_and_folders_change_only_at_the_pc(self):
        for method, path in (("PUT", "/api/settings"), ("POST", "/api/pick-folder"), ("POST", "/api/documents/update")):
            code, answer = from_phone(method, path, body={"access": {"commands": True}, "phone": {"commands": True}}).go()
            self.assertEqual((code, answer["error"]), (403, "This can only be changed at the PC."), path)
        self.assertFalse(t.load_settings()["phone"]["commands"])
        code, shown = from_phone(path="/api/settings").go()
        self.assertEqual(code, 200)
        self.assertTrue(shown["remote"])
        self.assertNotIn("login", shown["phone"])

    def test_the_page_can_switch_but_not_rename(self):
        s = t.update_settings({"phone": {"on": False, "commands": True, "host": "evil.example", "login": "x@y"}})
        self.assertEqual(s["phone"], {"on": False, "commands": True, "host": HOST})
        self.assertEqual(t.load_settings()["phone"]["login"], OWNER)

    def test_commands_from_the_phone_need_the_second_switch(self):
        ask = {"name": "run_command", "arguments": {"command": "Get-Date"}, "messages": []}
        code, answer = from_phone("POST", "/api/tool", body=ask).go()
        self.assertEqual((code, answer["ok"]), (200, False))
        self.assertIn("commands from the phone are off", answer["label"])
        self.assertEqual(t._approvals, {})
        names = lambda remote: {d["function"]["name"] for d in t.tool_definitions(t.load_settings(), [], remote)}  # noqa: E731
        self.assertNotIn("run_command", names(True))
        self.assertIn("run_command", names(False))
        self.assertIn("read_file", names(True))

        # a command proposed at the PC cannot be approved from the phone either
        offered = t.run_tool("run_command", {"command": "Get-Date"}, [])
        code, answer = from_phone("POST", "/api/command/" + offered["approval"], body={"allow": True}).go()
        self.assertFalse(answer["ok"])
        self.assertIn("commands from the phone are off", answer["label"])

        self.save(on=True, commands=True)
        code, answer = from_phone("POST", "/api/tool", body=ask).go()
        self.assertIn("approval", answer)  # still waits for a tap; nothing ran
        self.assertIn("run_command", names(True))

    def test_other_tools_work_from_the_phone(self):
        os.makedirs(os.path.join(self.root, "work"))
        code, answer = from_phone("POST", "/api/tool", body={"name": "write_file", "arguments": {"path": "a.md", "content": "x"}, "messages": []}).go()
        self.assertEqual((code, answer["ok"]), (200, True))


if __name__ == "__main__":
    unittest.main()
