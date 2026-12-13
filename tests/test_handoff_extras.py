"""Spec 042: handoff and memory extras. Run: cd tests && python -m unittest test_handoff_extras"""
import copy
import json
import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402
import chat_memory as cm  # noqa: E402
import server  # noqa: E402
from test_cloud import CLOUD, Base, FakeRequest, said  # noqa: E402
from test_continue import OLD, model_answers  # noqa: E402

# A made-up chat: the summarised part names a port (in a step's result) and a folder (in the owner's message),
# the part after it a timeout. One line is said twice.
FACTS = {"id": "ffff0001", "title": "Set up the vault", "model": "gemma", "messages": [
    {"role": "user", "content": "Put the cache at D:/work/cache please"},
    {"role": "assistant", "content": "Reading the settings."},
    {"role": "tool", "tool_name": "read_file", "label": "Read vault.conf", "ok": True,
     "content": "plain words\nlisten_port = 7443\nmore plain words"},
    {"role": "tool", "tool_name": "recall", "label": "Recall", "ok": True, "content": "recalled_port = 9999"},
    {"role": "assistant", "content": "The vault listens on listen_port = 7443."},
    {"role": "user", "content": "Now set the timeout"},
    {"role": "tool", "tool_name": "read_file", "label": "Read app.ini", "ok": True,
     "content": "intro\ntimeout=900\nend"},
    {"role": "user", "content": "[carry on]", "resume": True, "mid": True},
    {"role": "assistant", "content": "Done."}],
    "summary": {"text": "Goal: set up the vault.", "upto": 5}}


class FactTests(unittest.TestCase):
    def test_fact_lines_come_from_the_whole_chat_newest_first(self):
        lines = cm.fact_lines(copy.deepcopy(FACTS))
        self.assertEqual(lines, ["timeout=900", "The vault listens on listen_port = 7443.",
                                 "listen_port = 7443", "Put the cache at D:/work/cache please"])
        self.assertFalse(any("9999" in x for x in lines))  # a recall step is the app's own

    def test_fact_lines_stop_at_upto(self):
        lines = cm.fact_lines(copy.deepcopy(FACTS), upto=5)
        self.assertNotIn("timeout=900", lines)
        self.assertIn("listen_port = 7443", lines)

    def test_fact_lines_keep_to_the_budget(self):
        self.assertEqual(cm.fact_lines(copy.deepcopy(FACTS), chars=40), ["timeout=900"])

    def test_a_line_said_again_counts_once_at_its_newest_place(self):
        chat = copy.deepcopy(FACTS)
        chat["messages"][4]["content"] = "listen_port = 7443"
        lines = cm.fact_lines(chat)
        self.assertEqual(lines.count("listen_port = 7443"), 1)
        self.assertEqual(lines[1], "listen_port = 7443")

    def test_left_out_lists_only_lines_whose_names_are_missing(self):
        lines = cm.fact_lines(copy.deepcopy(FACTS))
        note = "listen_port 7443 is set."
        out = cm.left_out(note, lines)
        self.assertEqual(out, ["timeout=900", "Put the cache at D:/work/cache please"])
        for line in out:  # SC-1: no line is listed whose names are all in the note
            self.assertFalse(all(n.lower() in note.lower() for n in cm.names(line)), line)
        self.assertEqual(cm.left_out(note, lines, most=1), ["timeout=900"])

    def test_case_is_ignored(self):
        self.assertEqual(cm.left_out("use d:/WORK/cache", ["Put the cache at D:/work/cache please"]), [])

    def test_kept_facts_counts(self):
        lines = ["listen_port = 7443", "timeout=900", "D:/work/cache"]
        self.assertEqual(cm.kept_facts("listen_port 7443, timeout=900", lines), 2)

    def test_handoff_facts_start_skips_the_older_messages(self):
        text = "\n".join(cm.handoff_facts(copy.deepcopy(FACTS), server.TALK_PART, 12000, start=3))
        self.assertNotIn("D:/work/cache", text)
        self.assertIn("listen_port = 7443", text)  # the reply at 4 is still in the summarised part


def put(path, body):
    r = FakeRequest(path, body)
    r.command = "PUT"
    r.handle_request(True)
    return r.answer


def mark(chat, upto):
    return server.ready_mark(chat["messages"], upto)


class NoteBase(Base):
    def setUp(self):
        super().setUp()
        os.makedirs(server.CHATS_DIR, exist_ok=True)
        server.STORE.index = None
        self.ollama = mock.patch.object(server, "capabilities", lambda *a: [])
        self.ollama.start()
        self.addCleanup(self.ollama.stop)

    def keep(self, chat):
        with mock.patch.object(cm, "start_index"):
            self.assertTrue(server.STORE.put(chat["id"], copy.deepcopy(chat)))
        return server.STORE.get(chat["id"])

    def ready(self, chat, upto, text="READY NOTE"):
        r = {"text": text, "upto": upto, "at": 1, "model": "gemma", "mark": mark(chat, upto)}
        self.assertTrue(server.STORE.set_owned(chat["id"], ready=r))
        return server.STORE.get(chat["id"])


class NoteTests(NoteBase):
    def test_note_model_prefers_the_setting_and_never_the_cloud(self):
        self.assertEqual(server.note_model("qwen"), "qwen")  # no setting: the chat's own model
        self.save(model_roles=dict(server.agent_tools.load_settings()["model_roles"], notes="laguna"))
        self.assertEqual(server.note_model("qwen"), "laguna")
        for bad in (CLOUD, "missing:1b"):
            self.save(model_roles={"everyday": "gemma", "notes": bad})
            self.assertEqual(server.note_model("qwen"), "qwen")
            self.assertEqual(server.note_model(CLOUD), "gemma")

    def test_continue_with_a_fresh_ready_note_asks_no_model(self):
        chat = self.ready(self.keep(OLD), len(OLD["messages"]))
        asked = []
        start = time.monotonic()
        with mock.patch.object(server, "ollama", model_answers("NEW", asked)):
            out = server.continue_chat(chat, "bbbb2222")
        self.assertLess(time.monotonic() - start, 1.0)  # SC-2
        self.assertEqual([a for a in asked if a], [])
        self.assertEqual(out["chat"]["handoff"]["text"], "READY NOTE")

    def test_an_older_ready_note_is_topped_up(self):
        chat = self.ready(self.keep(OLD), 6)
        asked = []
        with mock.patch.object(server, "ollama", model_answers("TOPPED", asked)):
            out = server.continue_chat(chat, "bbbb2222")
        self.assertEqual(len(asked), 1)
        text = asked[0]["messages"][1]["content"]
        self.assertTrue(text.startswith("Summary so far:\nREADY NOTE"), text[:60])
        self.assertNotIn("Look at https://example.org/guide", text)  # read already, before the ready note
        self.assertIn("The hotel is booked; the train is next.", text)
        self.assertEqual(out["chat"]["handoff"]["text"], "TOPPED")

    def test_a_ready_note_of_messages_that_changed_is_not_used(self):
        chat = self.ready(self.keep(OLD), len(OLD["messages"]))
        chat["messages"][-1]["content"] = "Something else entirely."
        asked = []
        with mock.patch.object(server, "ollama", model_answers("FRESH", asked)):
            out = server.continue_chat(chat, "bbbb2222")
        self.assertEqual(out["chat"]["handoff"]["text"], "FRESH")
        self.assertFalse(asked[0]["messages"][1]["content"].startswith("Summary so far:\nREADY"))

    def test_a_written_note_is_kept_as_the_ready_note(self):
        chat = self.keep(OLD)
        with mock.patch.object(server, "ollama", model_answers("NOTE")):
            server.continue_chat(chat, "bbbb2222")
        ready = server.STORE.get(OLD["id"])["ready"]
        self.assertEqual((ready["text"], ready["upto"], ready["model"]), ("NOTE", len(OLD["messages"]), "qwen"))

    def test_the_handoff_lists_what_the_note_left_out(self):
        chat = dict(copy.deepcopy(OLD), messages=OLD["messages"] + [
            {"role": "tool", "tool_name": "read_file", "label": "Read", "ok": True,
             "content": "listen_port = 7443\nhost = vault.example.net\ncache_dir = D:/cache"}])
        with mock.patch.object(server, "ollama", model_answers("The port is 7443.")):
            out = server.continue_chat(chat, "bbbb2222")
        left = out["chat"]["handoff"]["left_out"]
        self.assertEqual(left[:2], ["cache_dir = D:/cache", "host = vault.example.net"])
        for line in left:  # SC-1
            self.assertFalse(all(n.lower() in "the port is 7443." for n in cm.names(line)), line)

    def test_add_puts_lines_under_added_by_you(self):
        old = self.keep(OLD)
        with mock.patch.object(server, "ollama", model_answers("NOTE")):
            new = server.continue_chat(old, "bbbb2222")["chat"]
        new["handoff"]["left_out"] = ["host = a.example.net", "port = 8443", "path = C:/x/y"]
        self.keep(new)
        server.STORE.set_handoff(new["id"], new["handoff"])
        h = server.add_to_note(new["id"], ["port = 8443", "not listed = 999"])
        self.assertEqual(h["text"], "NOTE\n\nAdded by you:\n- port = 8443")
        self.assertEqual(h["left_out"], ["host = a.example.net", "path = C:/x/y"])
        h = server.add_to_note(new["id"], ["host = a.example.net", "path = C:/x/y"])
        self.assertEqual(h["text"].count("Added by you:"), 1)
        self.assertEqual(server.STORE.get(new["id"])["handoff"]["text"], h["text"])
        code, out = FakeRequest("/api/handoff/add", {"chat": new["id"], "lines": []}).go()
        self.assertEqual(code, 200)
        self.assertEqual(FakeRequest("/api/handoff/add", {"chat": "ffff0000", "lines": []}).go()[0], 404)
        big = dict(server.STORE.get(new["id"])["handoff"], text="x" * 5990, left_out=["port = 9999"])
        server.STORE.set_handoff(new["id"], big)
        self.assertEqual(server.add_to_note(new["id"], ["port = 9999"])["text"], "x" * 5990)  # 6,000 at most

    def test_the_page_cannot_write_server_fields(self):
        chat = self.ready(self.keep(OLD), 3)
        kept = server.STORE.get(OLD["id"])["ready"]
        page = dict(copy.deepcopy(OLD), ready=dict(kept, text="MADE UP"), night={"old": {}, "new": {}})
        self.assertTrue(server.STORE.put(OLD["id"], page))
        self.assertEqual(server.STORE.get(OLD["id"])["ready"], kept)
        self.assertNotIn("night", server.STORE.get(OLD["id"]))
        page.pop("ready")
        self.assertTrue(server.STORE.put(OLD["id"], page))
        self.assertEqual(server.STORE.get(OLD["id"])["ready"], kept)
        self.assertTrue(server.STORE.put("cccc3333", dict(copy.deepcopy(OLD), id="cccc3333", ready=kept)))
        self.assertNotIn("ready", server.STORE.get("cccc3333"))
        with mock.patch.object(server, "ollama", model_answers("NOTE")):
            new = server.continue_chat(chat, "bbbb2222")["chat"]
        self.keep(new)
        stored = server.STORE.get(new["id"])["handoff"]
        page = copy.deepcopy(new)
        page["handoff"]["left_out"] = ["made up = 123"]
        server.STORE.put(new["id"], page)
        self.assertEqual(server.STORE.get(new["id"])["handoff"], stored)
        self.assertIsNotNone(chat)

    def test_continue_waits_for_a_note_being_written(self):
        chat = self.keep(OLD)
        asked, results = [], []
        slow = model_answers("ONE NOTE", asked)

        def answer(path, payload=None, timeout=5.0):
            if path == "api/chat":
                time.sleep(0.3)
            return slow(path, payload, timeout)

        with mock.patch.object(server, "ollama", answer):
            jobs = [threading.Thread(target=lambda: results.append(server.write_note(copy.deepcopy(chat))))
                    for _ in range(2)]
            for j in jobs:
                j.start()
            for j in jobs:
                j.join()
        self.assertEqual(len(asked), 1)
        self.assertEqual([r["text"] for r in results], ["ONE NOTE", "ONE NOTE"])


class SettingsTests(NoteBase):
    def test_settings_note_model_and_night_tidy(self):
        self.assertTrue(t.load_settings()["night_tidy"])  # on by default
        self.assertEqual(t.public_settings()["note_model"], "")
        code, out = put("/api/settings", {"note_model": "laguna", "night_tidy": False})
        self.assertEqual(code, 200)
        self.assertEqual((out["note_model"], out["night_tidy"]), ("laguna", False))
        self.assertEqual(t.load_settings()["model_roles"]["notes"], "laguna")
        self.assertEqual(t.load_settings()["model_roles"]["everyday"], "gemma")
        for bad in (CLOUD, "missing:1b"):
            code, out = put("/api/settings", {"note_model": bad})
            self.assertEqual(code, 400)
        self.assertEqual(t.load_settings()["model_roles"]["notes"], "laguna")
        code, out = put("/api/settings", {"note_model": ""})
        self.assertNotIn("notes", t.load_settings()["model_roles"])


if __name__ == "__main__":
    unittest.main()
