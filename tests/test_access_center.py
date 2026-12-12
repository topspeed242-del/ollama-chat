"""Tests for what the Access window asks the app besides the settings (spec 020, access_center.py):
opening one of the owner's own folders, the list of steps from the saved chats, the phone address as a QR code.

Run from the app folder:  python -m unittest discover -s tests
No Explorer window is opened (the opener is replaced) and no network is used. The QR code is read back with
ffmpeg's `quirc` filter when ffmpeg is installed; without it that one test is skipped.
"""
import email.message
import os
import re
import secrets
import shutil
import subprocess
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import access_center as ac  # noqa: E402
import agent_tools as t  # noqa: E402
import server  # noqa: E402

HOST = "mypc.tail1234.ts.net"
OWNER = "owner@example.com"
LOCAL = "127.0.0.1:8799"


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


def at_pc(method="GET", path="/api/ping", body=None):
    headers = {"Host": LOCAL}
    if method != "GET":
        headers["Origin"] = "http://" + LOCAL
    return FakeRequest(method, path, headers, body)


def from_phone(method="GET", path="/api/ping", body=None):
    headers = {"Host": HOST, "X-Forwarded-For": "100.64.0.9", "X-Forwarded-Proto": "https",
               "Tailscale-User-Login": OWNER}
    if method != "GET":
        headers["Origin"] = "https://" + HOST
    return FakeRequest(method, path, headers, body)


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        os.makedirs(os.path.join(self.root, "chats"))
        server.configure(8799, self.root)
        server.STORE.index = None
        self.work = self.folder("work")
        self.save()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        server.configure(8770, server.APP_DIR)
        server.STORE.index = None

    def folder(self, *parts):
        path = os.path.join(self.root, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def save(self, **more):
        settings = {"access": {k: True for k in t.ACCESS_KEYS}, "folders": [], "doc_folders": [],
                    "work_folder": self.work, "phone": {"on": True, "host": HOST, "login": OWNER}}
        settings.update(more)
        t.save_settings(settings)

    def chat(self, chat_id, updated, messages, title="A chat"):
        self.assertTrue(server.STORE.put(chat_id, {"title": title, "model": "m", "created": 1, "updated": updated,
                                                   "messages": messages}))


def step(tool, label, ok=True, content="what the model saw"):
    return {"role": "tool", "tool_name": tool, "content": content, "label": label, "ok": ok}


def said(text, role="assistant"):
    return {"role": role, "content": text}


class OpenFolderTests(Base):
    def setUp(self):
        super().setUp()
        self.read = self.folder("Read Me")
        self.docs = self.folder("docs")
        self.project = self.folder("project")
        self.chat_dir = self.folder("chat one")
        self.downloads = self.folder("work", "Downloads")
        self.chat_downloads = self.folder("chat one", "Downloads")
        self.save(folders=[self.read], doc_folders=[self.docs], chat_folders={"abcdef12": [self.chat_dir]},
                  project_allow={self.project: ["commands"]})

    def test_only_a_folder_from_access_is_opened(self):
        with mock.patch.object(ac, "_show") as show:
            for path in (self.read, self.docs, self.work, self.project, self.chat_dir, self.downloads,
                         self.chat_downloads):
                self.assertEqual(ac.open_folder(path), {"ok": True}, path)
                show.assert_called_with(path)
            show.reset_mock()
            # another spelling of a known folder: what is opened is the folder as settings has it
            self.assertEqual(ac.open_folder(self.read.upper() + os.sep), {"ok": True})
            show.assert_called_once_with(self.read)
            show.reset_mock()
            for path in (self.root, os.path.join(self.read, "inside"), os.path.join(self.docs, "Downloads"),
                         os.path.expanduser("~"), "C:\\Windows", "\\\\elsewhere\\share", "", "  ", None, 5,
                         [self.read], {"path": self.read}):
                with self.assertRaises(t.ToolError, msg=repr(path)):
                    ac.open_folder(path)
            show.assert_not_called()

    def test_a_missing_folder_or_a_file_is_not_opened(self):
        gone = os.path.join(self.root, "not made yet")
        a_file = os.path.join(self.root, "program.exe")
        with open(a_file, "w", encoding="utf-8") as f:
            f.write("x")
        self.save(folders=[gone, a_file])
        with mock.patch.object(ac, "_show") as show:
            for path in (gone, a_file):
                with self.assertRaises(t.ToolError) as caught:
                    ac.open_folder(path)
                self.assertIn("does not exist", str(caught.exception))
            show.assert_not_called()

    def test_the_text_from_the_page_is_never_looked_up_on_disk(self):
        # resolving a made-up network path would make this PC call that computer
        with mock.patch.object(ac, "_show") as show, \
                mock.patch.object(t, "real", side_effect=AssertionError("resolved a path")), \
                mock.patch.object(os.path, "realpath", side_effect=AssertionError("resolved a path")):
            with self.assertRaises(t.ToolError):
                ac.open_folder("\\\\elsewhere\\share\\x")
            self.assertEqual(ac.open_folder(self.docs), {"ok": True})
            show.assert_called_once_with(self.docs)

    def test_the_route_works_at_the_pc_only(self):
        with mock.patch.object(ac, "_show") as show:
            code, answer = from_phone("POST", "/api/access/open-folder", {"path": self.read}).go()
            self.assertEqual((code, answer["error"]), (403, "This can only be changed at the PC."))
            show.assert_not_called()
            self.assertEqual(at_pc("POST", "/api/access/open-folder", {"path": self.read}).go(), (200, {"ok": True}))
            show.assert_called_once_with(self.read)
            code, answer = at_pc("POST", "/api/access/open-folder", {"path": "C:\\Windows"}).go()
            self.assertEqual(code, 400)
            self.assertIn("not one of the folders", answer["error"])
            self.assertEqual(at_pc("POST", "/api/access/open-folder", None).go()[0], 400)
            show.assert_called_once()
        # a page on another site cannot use it
        other = FakeRequest("POST", "/api/access/open-folder", {"Host": LOCAL, "Origin": "http://evil.example"},
                            {"path": self.read})
        self.assertEqual(other.go()[0], 403)


class ActivityTests(Base):
    def test_steps_are_listed_newest_first_with_their_section(self):
        self.chat("aaaaaaaa", 1000, [said("hi", "user"), step("list_folder", "Looked in Work"),
                                     step("read_file", "Read a.txt"), said("done")], title="Older chat")
        self.chat("bbbbbbbb", 2000, [
            said("go", "user"), step("web_search", 'Searched the web: "x"'), step("ask_user", "Asked you a question"),
            step("run_command", "You allowed: Lists files"), step("open_page", "Refused: link is not from a search", ok=False),
            step("search_documents", "Searched your documents"), step("search_mail", "Searched your mail"),
            step("use_skill", "Opened the skill shift-plan"), step("write_file", "Saved notes.txt"),
            step("download_file", "Downloaded a.pdf"), step("pc_info", "Read this PC's details"),
            step("made_up_tool", "Something else"),
        ], title="Newer chat")
        self.chat("cccccccc", 3000, [said("hello", "user"), said("hi")], title="No steps here")
        out = ac.activity(server.STORE)
        self.assertEqual([c["id"] for c in out["chats"]], ["bbbbbbbb", "aaaaaaaa"])
        newer, older = out["chats"]
        self.assertEqual((newer["title"], newer["updated"]), ("Newer chat", 2000))
        self.assertEqual([(s["tool"], s["section"]) for s in newer["steps"]], [
            ("pc_info", "commands"), ("download_file", "web"), ("write_file", "files"), ("use_skill", "skills"),
            ("search_mail", "mail"), ("search_documents", "documents"), ("open_page", "web"),
            ("run_command", "commands"), ("web_search", "web")])
        self.assertEqual(newer["steps"][6], {"tool": "open_page", "label": "Refused: link is not from a search",
                                             "ok": False, "section": "web"})
        self.assertEqual([s["label"] for s in older["steps"]], ["Read a.txt", "Looked in Work"])
        self.assertEqual(out["counts"], {"files": 3, "web": 3, "commands": 2, "documents": 1, "mail": 1, "skills": 1})
        self.assertEqual((out["scanned"], out["total"], out["steps"]), (3, 3, 11))
        self.assertNotIn("what the model saw", repr(out))  # what a step returned stays in its chat
        # Code review, 12 Dec 2026: a helper's look at files, mail or the PC was missing from the list
        self.assertEqual(ac.SECTION_OF["ask_helper"], "files")

    def test_only_the_newest_chats_and_steps_are_read(self):
        for i in range(ac.MAX_CHATS + 5):
            self.chat(f"chat{i:04d}", 1000 + i, [step("read_file", f"Read {i}-{n}.txt") for n in range(3)])
        out = ac.activity(server.STORE)
        self.assertEqual((out["scanned"], out["total"]), (ac.MAX_CHATS, ac.MAX_CHATS + 5))
        self.assertEqual(out["counts"], {"files": ac.MAX_CHATS * 3})
        shown = [s["label"] for c in out["chats"] for s in c["steps"]]
        self.assertEqual(len(shown), ac.MAX_STEPS)
        self.assertEqual(out["steps"], ac.MAX_STEPS)
        newest = ac.MAX_CHATS + 4
        self.assertEqual(shown[:4], [f"Read {newest}-2.txt", f"Read {newest}-1.txt", f"Read {newest}-0.txt",
                                     f"Read {newest - 1}-2.txt"])
        self.assertTrue(all(c["steps"] for c in out["chats"]))

    def test_a_damaged_chat_is_left_out(self):
        self.chat("aaaaaaaa", 1000, [step("read_file", "Read a.txt")])
        with open(os.path.join(self.root, "chats", "bbbbbbbb.json"), "w", encoding="utf-8") as f:
            f.write("{ not json")
        server.STORE.index = None
        out = ac.activity(server.STORE)
        self.assertEqual([c["id"] for c in out["chats"]], ["aaaaaaaa"])
        os.remove(os.path.join(self.root, "chats", "aaaaaaaa.json"))  # listed, then gone before it is read
        self.assertEqual(ac.activity(server.STORE)["chats"], [])

    def test_the_route_only_reads_and_the_phone_may_look(self):
        self.chat("aaaaaaaa", 1000, [step("read_file", "Read a.txt")])
        before = sorted(os.listdir(os.path.join(self.root, "chats")))
        for ask in (at_pc(path="/api/access/activity"), from_phone(path="/api/access/activity")):
            code, out = ask.go()
            self.assertEqual((code, out["counts"]), (200, {"files": 1}))
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, "chats"))), before)
        self.assertEqual(at_pc(path="/api/access/nothing").go()[0], 404)
        self.assertEqual(at_pc("POST", "/api/access/activity", {}).go()[0], 404)


def read_back(rows, folder):
    """The text a QR reader finds in the code, or None. Uses ffmpeg's quirc filter."""
    scale, quiet = 8, 4
    side = (len(rows) + 2 * quiet) * scale
    white = bytes([255]) * side
    lines = [white] * (quiet * scale)
    for row in rows:
        line = bytes([255]) * (quiet * scale) + b"".join(bytes([0 if c == "1" else 255]) * scale for c in row) \
            + bytes([255]) * (quiet * scale)
        lines += [line] * scale
    lines += [white] * (quiet * scale)
    picture = os.path.join(folder, "code.pgm")
    with open(picture, "wb") as f:
        f.write(b"P5\n%d %d\n255\n" % (side, side) + b"".join(lines))
    done = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-i", picture, "-vf", "quirc", "-f", "null", "-"],
                          capture_output=True, timeout=60)
    found = re.search(r"with payload: (.*)", done.stderr.decode("utf-8", "replace"))
    return found.group(1).strip() if found else None


def has_reader():
    if not shutil.which("ffmpeg"):
        return False
    try:
        listed = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return b" quirc " in listed.stdout


class QrTests(Base):
    def test_error_correction_gives_the_known_answer(self):
        # the worked example every QR guide uses: "HELLO WORLD", version 1, level M
        data = [32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17]
        self.assertEqual(ac._rs_remainder(data, ac._rs_divisor(10)), [196, 35, 39, 119, 235, 215, 231, 226, 93, 23])

    def test_format_bits_for_level_m(self):
        self.assertEqual(ac._format_bits(0), 0b101010000010010)
        self.assertEqual(ac._format_bits(1), 0b101000100100101)
        self.assertEqual(ac._format_bits(7), 0b100101010100000)

    def test_the_code_grows_with_the_text_and_stops_at_its_limit(self):
        for length, side in ((1, 21), (14, 21), (15, 25), (26, 25), (27, 29), (42, 29), (43, 33), (62, 33),
                             (63, 37), (84, 37), (85, 41), (106, 41)):
            rows = ac.qr_rows("a" * length)
            self.assertEqual(len(rows), side, length)
            self.assertTrue(all(len(row) == side and set(row) <= {"0", "1"} for row in rows), length)
            # the three corner squares, and none in the fourth corner
            for top, left in ((0, 0), (0, side - 7), (side - 7, 0)):
                self.assertEqual(rows[top][left:left + 7], "1111111", length)
                self.assertEqual(rows[top + 1][left:left + 7], "1000001", length)
                self.assertEqual(rows[top + 3][left:left + 7], "1011101", length)
                self.assertEqual(rows[top + 6][left:left + 7], "1111111", length)
            self.assertNotEqual([row[-7:] for row in rows[-7:]], ["1111111", "1000001", "1011101", "1011101",
                                                                 "1011101", "1000001", "1111111"])
        self.assertIsNone(ac.qr_rows("a" * 107))
        self.assertIsNone(ac.qr_rows(""))
        self.assertIsNone(ac.qr_rows(None))

    @unittest.skipUnless(has_reader(), "ffmpeg with the quirc filter is not installed")
    def test_a_qr_reader_gets_the_same_text_back(self):
        texts = ["https://" + HOST, "a", "https://desktop-4f2k9qa.tail1a2b3c.ts.net",
                 "https://a-much-longer-name-for-this-pc.some-tailnet-name.ts.net/?x=1&y=%20z"]
        # one text at each edge of the six sizes
        texts += [("Ab9-._~:/?" * 11)[:n] for n in (14, 15, 26, 27, 42, 43, 62, 63, 84, 85, 106)]
        for text in texts:
            rows = ac.qr_rows(text)
            self.assertIsNotNone(rows, text)
            self.assertEqual(read_back(rows, self.root), text, f"{len(text)} characters, {len(rows)} wide")


class PhoneCodeTests(Base):
    def test_the_code_is_this_pcs_address_and_only_at_the_pc(self):
        want = {"text": "https://" + HOST, "rows": ac.qr_rows("https://" + HOST)}
        self.assertEqual(ac.phone_code(False), want)
        self.assertTrue(want["rows"])
        self.assertEqual(ac.phone_code(True), {"text": "", "rows": []})
        self.assertEqual(at_pc(path="/api/access/phone-code").go(), (200, want))
        self.assertEqual(from_phone(path="/api/access/phone-code").go(), (200, {"text": "", "rows": []}))

    def test_no_code_while_phone_access_is_off_or_not_set_up(self):
        for phone in ({"on": False, "host": HOST, "login": OWNER}, {"on": True, "host": "", "login": OWNER},
                      {"on": True, "host": "x" * 200, "login": OWNER}):
            self.save(phone=phone)
            self.assertEqual(ac.phone_code(False), {"text": "", "rows": []}, phone)


if __name__ == "__main__":
    unittest.main()
