"""Spec 042: handoff and memory extras. Run: cd tests && python -m unittest test_handoff_extras"""
import copy
import datetime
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
import tidy  # noqa: E402
from test_cloud import CLOUD, Base, FakeRequest, said  # noqa: E402
from test_continue import NOTES, OLD, READ, model_answers  # noqa: E402
from test_chat_memory import Base as MemoryBase, bot, step, user  # noqa: E402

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

    def test_a_name_at_the_end_of_a_sentence_is_not_left_out(self):
        note = "Set level = 6 in backup.ini; the disk is D:\\vault, and logs go to /var/log/app."
        lines = ["Set: level = 6 in backup.ini. Anything else?", "Set: backup_disk = D:\\vault. Done.",
                 "Logs: /var/log/app.", "Mail goes to mail.ini."]
        self.assertEqual(cm.names(lines[0]), ["backup.ini"])
        self.assertEqual(cm.left_out(note, lines), ["Set: backup_disk = D:\\vault. Done.", "Mail goes to mail.ini."])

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

    def ready(self, chat, upto, text="READY NOTE", **more):
        r = dict({"text": text, "upto": upto, "at": 1, "model": "gemma", "mark": mark(chat, upto)}, **more)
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


LONG = {"id": "eeee0001", "title": "Long work", "model": "gemma", "messages": [
    said(f"question {i} about part_{i}.cfg") if i % 2 == 0 else {"role": "assistant", "content": "answer " + "w" * 300}
    for i in range(40)], "summary": {"text": "Goal: long work.", "upto": 10}}


def engine(loaded=("gemma",), asked=None, text="READY", on_chat=None):
    """A stand-in for Ollama with `loaded` models in memory; records every request but api/ps."""
    def fake(path, payload=None, timeout=5.0):
        if path == "api/ps":
            return {"models": [{"name": n, "size_vram": 1} for n in loaded]}
        if asked is not None:
            asked.append((path, payload))
        if path == "api/chat":
            if on_chat:
                on_chat()
            return {"message": {"content": text}}
        return {"models": []}
    return fake


class ReadyTests(NoteBase):
    def setUp(self):
        super().setUp()
        self.idle = mock.patch.object(server, "idle_seconds", return_value=120.0)
        self.idle.start()
        self.addCleanup(self.idle.stop)
        self.addCleanup(setattr, server, "_replying", 0)

    def test_a_ready_note_is_written_when_the_model_is_loaded_and_the_app_idle(self):
        self.keep(LONG)
        asked = []
        with mock.patch.object(server, "ollama", engine(asked=asked)):
            self.assertEqual(server.ready_tick(), LONG["id"])
        ready = server.STORE.get(LONG["id"])["ready"]
        self.assertEqual((ready["text"], ready["upto"]), ("READY", 40))
        self.assertEqual([p for p, _ in asked], ["api/chat"])  # nothing loaded or unloaded besides
        with mock.patch.object(server, "ollama", engine(asked=asked)):
            self.assertEqual(server.ready_tick(), "")  # fresh now

    def test_no_ready_note_while_a_reply_runs_or_within_a_minute_of_a_request(self):
        self.keep(LONG)
        asked = []
        with mock.patch.object(server, "ollama", engine(asked=asked)):
            server._replying = 1
            self.assertEqual(server.ready_tick(), "")
            server._replying = 0
            with mock.patch.object(server, "idle_seconds", return_value=59.0):
                self.assertEqual(server.ready_tick(), "")
        self.assertEqual(asked, [])

    def test_no_ready_note_when_the_note_model_is_not_loaded(self):
        self.keep(LONG)
        asked = []
        with mock.patch.object(server, "ollama", engine(loaded=("qwen",), asked=asked)):
            self.assertEqual(server.ready_tick(), "")
        self.assertEqual(asked, [])  # no request: nothing loaded, nothing unloaded

    def test_a_short_chat_or_a_fresh_ready_note_is_not_due(self):
        self.assertFalse(server.ready_due(dict(LONG, summary=None)))
        self.assertTrue(server.ready_due(copy.deepcopy(LONG)))
        chat = self.ready(self.keep(LONG), 21)
        self.assertFalse(server.ready_due(chat))  # 19 messages old
        chat = self.ready(chat, 20)
        self.assertTrue(server.ready_due(chat))  # 20 messages old

    def test_a_reply_stops_the_ready_note(self):
        self.keep(LONG)
        asked = []
        with mock.patch.object(server, "ollama", engine(asked=asked, on_chat=lambda: setattr(server, "_replying", 1))), \
                mock.patch.object(server, "room_for", return_value=100):
            self.assertEqual(server.ready_tick(), "")
        self.assertEqual(len(asked), 1)  # the second piece was never asked for
        self.assertNotIn("ready", server.STORE.get(LONG["id"]))

    def test_continue_while_a_ready_note_is_written_uses_that_note(self):
        self.keep(LONG)
        asked, started, release, out = [], threading.Event(), threading.Event(), {}

        def slow():
            started.set()
            release.wait(5)

        def go():
            out["answer"] = FakeRequest("/api/continue", {"chat": LONG["id"]}).go()

        with mock.patch.object(server, "ollama", engine(asked=asked, on_chat=slow)), \
                mock.patch.object(server, "room_for", return_value=65536), mock.patch.object(cm, "start_index"):
            tick = threading.Thread(target=server.ready_tick)
            tick.start()
            self.assertTrue(started.wait(5))
            cont = threading.Thread(target=go)
            cont.start()
            time.sleep(0.3)  # Continue now waits for the note being written
            release.set()
            tick.join(5)
            cont.join(5)
        self.assertEqual(out["answer"][0], 200, out["answer"])
        self.assertEqual(out["answer"][1]["chat"]["handoff"]["text"], "READY")
        self.assertEqual([p for p, _ in asked if p == "api/chat"], ["api/chat"])  # one note, used by both

    def test_polls_do_not_count_as_asked(self):
        self.idle.stop()
        server.mark_asked()
        server._asked_at -= 100
        for path in ("/api/ping", "/api/settings"):
            r = FakeRequest(path)
            r.command = "GET"
            r.handle_request(False)
        self.assertGreater(server.idle_seconds(), 99)
        put("/api/chats/" + LONG["id"], copy.deepcopy(LONG))
        self.assertLess(server.idle_seconds(), 5)
        self.idle.start()

    def test_the_loop_calls_the_tick_and_survives_errors(self):
        import tidy
        calls = []

        def tick():
            calls.append(1)
            if len(calls) == 1:
                raise ValueError("first one fails")
        loop = tidy.Loop(tick, 0.01)
        loop.start()
        for _ in range(200):
            if len(calls) >= 3:
                break
            time.sleep(0.01)
        loop.stop()
        self.assertGreaterEqual(len(calls), 3)


MAIL_FOR_PINS = {"id": "bbbb0005", "title": "Mail", "model": "qwen", "messages": [
    said("Set up the mail please"), {"role": "assistant", "content": "On it."},
    {"role": "assistant", "content": "Mail works now."}], "pins": ["Seat 12A"]}


class PinTests(NoteBase):
    PINS = ["Keep 14 days of backups, not 30.", "listen_port = 7443"]

    def ask(self, model="qwen", **more):
        return dict({"model": model, "messages": [said("go on")], "tools": True, "pins": list(self.PINS)}, **more)

    def test_pins_are_cleaned_to_the_limits(self):
        many = [f"fact {i}" for i in range(31)]
        self.assertEqual(len(server.clean_pins(many)), 30)
        self.assertEqual(len(server.clean_pins(["x" * 600])[0]), 500)
        self.assertEqual(server.clean_pins(["a  b", "a b", "", 5, None]), ["a b"])
        big = server.clean_pins(["y" * 499 + str(i) for i in range(10)])
        self.assertLessEqual(sum(len(p) for p in big), 4000)
        self.assertEqual(len(big), 8)
        self.assertEqual(server.clean_pins("not a list"), [])
        kept = server.clean_chat("abcd1234", dict(copy.deepcopy(OLD), pins=self.PINS + ["x" * 600]))
        self.assertEqual(kept["pins"], self.PINS + ["x" * 500])
        self.assertNotIn("pins", server.clean_chat("abcd1234", copy.deepcopy(OLD)))

    def test_every_request_carries_the_pins(self):
        parts = {}
        payload = server.chat_payload(self.ask(), parts=parts)
        system = payload["messages"][0]["content"]
        note = server.pins_note(self.PINS)
        self.assertEqual(note, "\n\nFacts the user pinned in this chat; keep to them exactly:\n"
                               "- Keep 14 days of backups, not 30.\n- listen_port = 7443")
        prompt = t.system_prompt(t.for_chat(t.load_settings(), None), [said("go on")], False)
        self.assertTrue(system.startswith(prompt + note), "right after the instructions")
        self.assertEqual(parts["pins"], len(note) // 4)
        self.assertLessEqual(abs(sum(parts.values()) - (server.fixed_tokens(payload) - 40)), 8)
        self.save(access={k: False for k in t.ACCESS_KEYS})  # the plain instructions get them too
        plain = server.chat_payload(self.ask())["messages"][0]["content"]
        self.assertIn(note, plain)
        self.assertNotIn("pinned", server.chat_payload(self.ask(pins=[]))["messages"][0]["content"])

    def test_pins_go_to_forks_side_chats_and_continued_chats(self):
        src = dict(copy.deepcopy(OLD), pins=list(self.PINS))
        for kind in ("fork", "side"):
            self.assertEqual(server.fork_chat(src, None, kind, "dddd4444")["pins"], self.PINS)
        with mock.patch.object(server, "ollama", model_answers("NOTE")):
            self.assertEqual(server.continue_chat(src, "bbbb2222")["chat"]["pins"], self.PINS)
        self.assertNotIn("pins", server.fork_chat(copy.deepcopy(OLD), None, "fork", "dddd4444"))

    def test_pins_do_not_open_the_cloud(self):
        private = [said("read it"), {"role": "tool", "tool_name": "read_file", "content": "x", "ok": True}]
        with self.assertRaises(server.Refused):
            server.chat_payload(self.ask(model=CLOUD, messages=private))
        self.assertIsNotNone(server.chat_payload(self.ask(model=CLOUD)))  # a chat that may go, goes with its pins

    def test_pins_from_a_private_chat_stay_private_after_a_fork_or_an_edit(self):
        cid = "bbbb0006"
        private = dict(copy.deepcopy(MAIL_FOR_PINS), id=cid, messages=MAIL_FOR_PINS["messages"] + [READ],
                       pins=["listen_port = 7443"])
        self.assertTrue(self.keep(private)["pins_private"])
        ask = lambda chat_id, **more: dict({"model": CLOUD, "messages": [said("go on")], "tools": True,  # noqa: E731
                                            "pins": ["listen_port = 7443"], "chat": chat_id}, **more)
        edited = dict(copy.deepcopy(private), messages=MAIL_FOR_PINS["messages"][:2], pins_private=False)
        self.keep(edited)  # the owner edited an earlier message: the private step is gone, the pin is not
        self.assertTrue(server.STORE.get(cid)["pins_private"], "the page cannot clear it")
        with self.assertRaises(server.Refused):
            server.chat_payload(ask(cid))
        fork = server.fork_chat(server.STORE.get(cid), 1, "fork", "dddd5555")
        self.assertTrue(fork["pins_private"])
        self.keep(fork)
        with self.assertRaises(server.Refused):
            server.chat_payload(ask("dddd5555"))
        with self.assertRaises(server.Refused):  # a chat not saved yet says so itself
            server.chat_payload(ask("ffff0009", pins_private=True))
        with mock.patch.object(server, "ollama", model_answers("NOTE")):
            self.assertTrue(server.continue_chat(server.STORE.get(cid), "dddd6666")["chat"]["pins_private"])
        self.keep(dict(copy.deepcopy(edited), pins=[]))  # no pins left: nothing to keep private
        self.assertNotIn("pins_private", server.STORE.get(cid))
        clean = self.keep(dict(copy.deepcopy(MAIL_FOR_PINS), id="bbbb0007"))
        self.assertNotIn("pins_private", clean)
        self.assertIsNotNone(server.chat_payload(ask("bbbb0007")))


class BriefTests(NoteBase):
    def test_the_brief_has_its_headings_and_leaves_out_empty_ones(self):
        chat = dict(copy.deepcopy(OLD), pins=["listen_port = 7443"])
        text = server.brief_text(chat, "NOTE")
        self.assertEqual(text, "## Goal of the chat\nPlan a trip\n\n## Handoff\nNOTE\n\n"
                               "## Plan\n- [done] Book the hotel\n- [todo] Book the train\n\n"
                               "## Pinned facts\n- listen_port = 7443\n\n## Notes\n- Hotel is booked for two nights\n\n"
                               "## Last request\nHere is the file")
        bare = {"id": "abcd1234", "title": "Hi", "messages": [said("hello there")]}
        self.assertEqual(server.brief_text(bare, "N"), "## Goal of the chat\nHi\n\n## Handoff\nN\n\n"
                                                       "## Last request\nhello there")

    def test_the_last_request_is_the_owners_words(self):
        chat = {"id": "abcd1234", "title": "T", "messages": [said("Book the train for Friday"),
                {"role": "assistant", "content": "ok"}, said("[carry on]", resume=True, mid=True)]}
        self.assertTrue(server.brief_text(chat, "N").endswith("## Last request\nBook the train for Friday"))

    def test_the_brief_uses_a_fresh_ready_note(self):
        chat = self.ready(self.keep(OLD), len(OLD["messages"]))
        asked = []
        with mock.patch.object(server, "ollama", model_answers("NEW", asked)):
            code, out = FakeRequest("/api/brief", {"chat": chat["id"]}).go()
        self.assertEqual(code, 200)
        self.assertIn("## Handoff\nREADY NOTE", out["text"])
        self.assertEqual(out["ready"]["upto"], len(OLD["messages"]))
        self.assertEqual(asked, [])
        self.assertEqual(FakeRequest("/api/brief", {"chat": "ffff0000"}).go()[0], 404)
        with mock.patch.object(server, "ollama", model_answers(fail=True)):
            server.STORE.set_owned(chat["id"], ready=None)
            self.assertEqual(FakeRequest("/api/brief", {"chat": chat["id"]}).go()[0], 400)

    def test_the_ready_note_can_be_asked_for(self):
        chat = self.ready(self.keep(OLD), 4)
        r = FakeRequest("/api/chats/" + chat["id"] + "/ready")
        r.command = "GET"
        r.handle_request(False)
        self.assertEqual(r.answer[1]["ready"]["upto"], 4)


MB = 1024 ** 2
NIGHT = dict(copy.deepcopy(LONG), id="eeee0002")
SMALLER = dict(copy.deepcopy(LONG), id="eeee0003", messages=copy.deepcopy(LONG["messages"][:30]))
FACTFUL = "Goal: long work.\nFiles: part_0.cfg, part_2.cfg, part_4.cfg"
OLD_SUMMARY = {"text": "Goal: long work.", "upto": 10}
NEW_SUMMARY = {"text": FACTFUL, "upto": 10}


class NightTests(NoteBase):
    def setUp(self):
        super().setUp()
        self.idle = mock.patch.object(server, "idle_seconds", return_value=3600.0)
        self.idle.start()
        self.addCleanup(self.idle.stop)
        self.addCleanup(setattr, server, "_replying", 0)
        server._night_on, server._card_next = "", None
        self.addCleanup(setattr, server, "_night_on", "")
        self.addCleanup(setattr, server, "_card_next", None)
        index = mock.patch.object(cm, "index", return_value=0)
        index.start()
        self.addCleanup(index.stop)

    def tidied(self, chat=NIGHT):
        self.keep(chat)
        with mock.patch.object(server, "ollama", engine(text=FACTFUL)):
            self.assertTrue(server.night_summary(chat["id"], lambda: False))
        return server.STORE.get(chat["id"])

    def test_the_window_is_one_to_six_or_forced(self):
        at = lambda h, m=0: datetime.datetime(2026, 12, 14, h, m)  # noqa: E731
        self.assertFalse(tidy.night_open(at(0, 59), False))
        self.assertTrue(tidy.night_open(at(1), False))
        self.assertTrue(tidy.night_open(at(5, 59), False))
        self.assertFalse(tidy.night_open(at(6), False))
        self.assertTrue(tidy.night_open(at(14), True))

    def test_the_card_must_be_quiet_three_times_and_have_no_big_other_program(self):
        naps = []
        uses = iter([3, 4, 2])
        self.assertTrue(tidy.card_quiet(lambda: next(uses), lambda: 100 * MB, naps.append))
        self.assertEqual(naps, [15, 15])  # three readings over 30 seconds
        uses = iter([3, 40, 2])
        self.assertFalse(tidy.card_quiet(lambda: next(uses), lambda: 0, lambda s: None))
        uses = iter([3, 4, 2])
        self.assertFalse(tidy.card_quiet(lambda: next(uses), lambda: 600 * MB, lambda s: None))
        users = {"card_users": [{"name": "Windows desktop", "card": 900 * MB}, {"name": "Game", "card": 300 * MB}]}
        with mock.patch.object(server.background, "pc", return_value=users):
            self.assertEqual(tidy.card_others(), 300 * MB)  # the desktop does not count

    def test_no_nvidia_smi_no_tidy_up(self):
        self.assertFalse(tidy.card_quiet(lambda: None, lambda: 0, lambda s: None))
        with mock.patch.object(tidy.subprocess, "run", side_effect=FileNotFoundError):
            self.assertIsNone(tidy.card_use())
        done = mock.Mock(stdout="7\n", returncode=0)
        with mock.patch.object(tidy.subprocess, "run", return_value=done):
            self.assertEqual(tidy.card_use(), 7)

    def test_the_tidy_up_runs_once_a_night_when_unused_for_30_minutes(self):
        night = datetime.datetime(2026, 12, 14, 2, 0)
        later = datetime.timedelta
        ran = []
        with mock.patch.object(server, "night_work", lambda stop: ran.append(1) or []):
            with mock.patch.object(server, "idle_seconds", return_value=1799.0):
                self.assertFalse(server.night_tick(night, quiet=lambda: True))
            self.assertFalse(server.night_tick(datetime.datetime(2026, 12, 14, 12, 0), quiet=lambda: True))
            server._replying = 1
            self.assertFalse(server.night_tick(night, quiet=lambda: True))
            server._replying = 0
            self.assertFalse(server.night_tick(night, quiet=lambda: False))  # the card is busy
            self.assertFalse(server.night_tick(night + later(minutes=1), quiet=lambda: True))  # asked again later
            self.assertTrue(server.night_tick(night + later(minutes=6), quiet=lambda: True))
            self.assertFalse(server.night_tick(night + later(hours=1), quiet=lambda: True))  # once a night
            self.assertTrue(server.night_tick(night + later(days=1), quiet=lambda: True))
            self.save(night_tidy=False)
            self.assertFalse(server.night_tick(night + later(days=2), quiet=lambda: True))
        self.assertEqual(len(ran), 2)

    def test_the_tidy_up_stops_at_six(self):
        seen = []
        with mock.patch.object(server, "night_work", lambda stop: seen.append(stop()) or []), \
                mock.patch.object(server, "datetime") as clock:
            clock.now.return_value = datetime.datetime(2026, 12, 14, 5, 30)
            self.assertTrue(server.night_tick(datetime.datetime(2026, 12, 14, 5, 30), quiet=lambda: True))
            clock.now.return_value = datetime.datetime(2026, 12, 14, 6, 1)
            self.assertTrue(server.night_tick(datetime.datetime(2026, 12, 15, 5, 59), quiet=lambda: True))
        self.assertEqual(seen, [False, True])  # past 06:00 the next step does not start

    def test_the_work_comes_in_order_and_stops_when_asked(self):
        self.keep(SMALLER)
        self.keep(NIGHT)
        steps = []
        indexed = lambda cid, patient=False: steps.append(("index", cid)) or 1  # noqa: E731
        noted = lambda chat, gone=None, quiet=False: steps.append(("note", chat["id"])) or {"text": "N", "model": "gemma"}  # noqa: E731
        summed = lambda cid, stop, used=None: steps.append(("summary", cid)) or False  # noqa: E731
        with mock.patch.object(cm, "index", indexed), mock.patch.object(server, "write_note", noted), \
                mock.patch.object(server, "night_summary", summed), mock.patch.object(server, "ollama", engine()):
            server.night_work(lambda: False)
            self.assertEqual([k for k, _ in steps], ["index", "index", "note", "note", "summary", "summary"])
            self.assertEqual([c for k, c in steps if k == "summary"], [NIGHT["id"], SMALLER["id"]])  # largest first
            steps.clear()
            asked = iter([False])
            server.night_work(lambda: next(asked, True))
        self.assertEqual(steps, [("index", NIGHT["id"])])

    def test_a_fresh_summary_is_kept_only_when_it_keeps_more_facts(self):
        self.keep(NIGHT)
        asked = []
        with mock.patch.object(server, "ollama", engine(text="Goal: long work, done well.", asked=asked)):
            self.assertFalse(server.night_summary(NIGHT["id"], lambda: False))
        stored = server.STORE.get(NIGHT["id"])
        self.assertEqual(stored["summary"], OLD_SUMMARY)
        self.assertNotIn("night", stored)
        chat = [p for path, p in asked if path == "api/chat"][0]
        self.assertEqual(chat["messages"][0]["content"], server.SUMMARY_PROMPT)
        self.assertIn("question 8 about part_8.cfg", chat["messages"][1]["content"])
        self.assertNotIn("question 10 about", chat["messages"][1]["content"])  # only what the summary stands for
        stored = self.tidied()
        self.assertEqual(stored["summary"], NEW_SUMMARY)
        self.assertEqual((stored["night"]["old"], stored["night"]["new"]), (OLD_SUMMARY, NEW_SUMMARY))
        asked.clear()
        with mock.patch.object(server, "ollama", engine(text=FACTFUL + "\nmore part_6.cfg", asked=asked)):
            self.assertFalse(server.night_summary(NIGHT["id"], lambda: False))  # tidied already: not again
        self.assertEqual([p for p, _ in asked if p == "api/chat"], [])

    def test_a_chat_that_changed_is_left(self):
        self.keep(NIGHT)
        more = dict(copy.deepcopy(NIGHT), messages=NIGHT["messages"] + [said("one more")])
        with mock.patch.object(server, "ollama", engine(text=FACTFUL, on_chat=lambda: self.keep(more))):
            self.assertFalse(server.night_summary(NIGHT["id"], lambda: False))
        stored = server.STORE.get(NIGHT["id"])
        self.assertEqual((stored["summary"], len(stored["messages"])), (OLD_SUMMARY, 41))
        self.assertNotIn("night", stored)

    def test_a_stale_page_save_keeps_the_night_summary(self):
        self.tidied()
        stale = dict(copy.deepcopy(NIGHT), messages=NIGHT["messages"] + [said("one more")])
        with mock.patch.object(cm, "start_index"):
            self.assertEqual(put("/api/chats/" + NIGHT["id"], stale), (200, {"ok": True, "summary": NEW_SUMMARY}))
            stored = server.STORE.get(NIGHT["id"])
            self.assertEqual((stored["summary"], len(stored["messages"])), (NEW_SUMMARY, 41))
            own = dict(stale, summary={"text": "Mine.", "upto": 20})  # a newer summary of the page's own wins
            self.assertEqual(put("/api/chats/" + NIGHT["id"], own), (200, {"ok": True}))
        self.assertEqual(server.STORE.get(NIGHT["id"])["summary"], {"text": "Mine.", "upto": 20})

    def test_undo_brings_back_the_old_summary(self):
        self.tidied()
        self.assertEqual(FakeRequest("/api/night/undo", {"chat": NIGHT["id"]}).go(), (200, {"summary": OLD_SUMMARY}))
        stored = server.STORE.get(NIGHT["id"])
        self.assertEqual(stored["summary"], OLD_SUMMARY)
        self.assertTrue(stored["night"]["undone"])
        with mock.patch.object(cm, "start_index"):
            stale = dict(copy.deepcopy(NIGHT), summary=NEW_SUMMARY)  # a page that took the night's summary
            self.assertEqual(put("/api/chats/" + NIGHT["id"], stale), (200, {"ok": True, "summary": OLD_SUMMARY}))
        self.assertEqual(FakeRequest("/api/night/undo", {"chat": NIGHT["id"]}).go()[0], 404)  # once
        self.assertEqual(FakeRequest("/api/night/undo", {"chat": "ffff0000"}).go()[0], 404)
        with mock.patch.object(server, "ollama", engine(text=FACTFUL + " part_6.cfg")):
            self.assertFalse(server.night_summary(NIGHT["id"], lambda: False))  # undone: left alone

    def test_the_note_model_is_unloaded_at_the_end(self):
        self.keep(NIGHT)
        asked = []
        with mock.patch.object(server, "ollama", engine(text=FACTFUL, asked=asked)):
            done = server.night_work(lambda: False)
        unloads = [p["model"] for path, p in asked if path == "api/generate" and p.get("keep_alive") == 0]
        self.assertEqual(unloads, ["gemma"])
        self.assertTrue(any("summary" in line for line in done), done)
        self.assertTrue(any("ready note" in line for line in done), done)


MAIL = {"id": "bbbb0001", "title": "Mail", "model": "qwen", "messages": [
    said("Set up the mail please"), {"role": "assistant", "content": "On it."},
    dict(NOTES, notes=["Train at 9", "Hotel is booked for two nights"]),
    {"role": "assistant", "content": "Mail works now."}], "pins": ["Seat 12A"]}


class MergeTests(NoteBase):
    def merged(self, a, b, text="NOTE"):
        with mock.patch.object(server, "ollama", model_answers(text)):
            return server.merge_chats(self.keep(a), self.keep(b), "cccc3333")

    def test_a_merged_chat_has_both_notes_pins_and_notes_and_no_plan(self):
        out = self.merged(dict(OLD, pins=["listen_port = 7443", "Seat 12A"]), MAIL)
        chat, h = out["chat"], out["chat"]["handoff"]
        self.assertEqual(h["text"], "From \u201cPlan a trip\u201d:\nNOTE\n\nFrom \u201cMail\u201d:\nNOTE")
        self.assertEqual((h["from"], h["title"], h["with"]), (OLD["id"], "Plan a trip", {"id": MAIL["id"], "title": "Mail"}))
        self.assertEqual(h["line"], [OLD["id"], MAIL["id"]])
        self.assertEqual(h["notes"], ["Hotel is booked for two nights", "Train at 9"])
        self.assertNotIn("plan", h)
        self.assertEqual(chat["pins"], ["listen_port = 7443", "Seat 12A"])
        self.assertEqual((chat["title"], chat["kind"], chat["parent"]), ("Continued: Plan a trip + Mail", "continued", OLD["id"]))
        self.assertEqual(chat["messages"], [])
        self.assertEqual(server.STORE.ready_of(OLD["id"])["text"], "NOTE")  # each note is its chat's ready note
        self.assertEqual(server.STORE.ready_of(MAIL["id"])["text"], "NOTE")
        self.assertEqual(server.clean_handoff(h), h)

    def test_the_title_is_cut_and_each_note_kept_to_its_part(self):
        long = "\n".join("line %d %s" % (i, "w" * 60) for i in range(90))
        out = self.merged(dict(OLD, title="Continued: " + "x" * 300), MAIL, text=long)
        chat = out["chat"]
        self.assertEqual(len(chat["title"]), 180)
        self.assertTrue(chat["title"].startswith("Continued: xxx"))
        parts = chat["handoff"]["text"].split("\n\nFrom \u201c")
        self.assertEqual(len(parts), 2)
        self.assertLessEqual(len(parts[0].split(":\n", 1)[1]), server.MERGE_PART)
        self.assertTrue(parts[0].endswith(("w" * 60)))  # cut at a line end
        self.assertLessEqual(len(chat["handoff"]["text"]), server.HANDOFF_MOST)

    def test_the_left_out_list_has_lines_of_both_chats(self):
        many = dict(copy.deepcopy(MAIL), id="bbbb0008", title="Many",
                    messages=[said(f"set port_{i} = {7000 + i} in cfg_{i}.ini") for i in range(50)])
        one = dict(copy.deepcopy(MAIL), id="bbbb0009", title="One", messages=[said("smtp_port = 2525 in mail.ini")])
        left = self.merged(many, one)["chat"]["handoff"]["left_out"]
        self.assertEqual(len(left), 40)
        self.assertTrue(any("smtp_port" in x for x in left), left[-3:])

    def test_a_merged_chat_is_private_when_either_is(self):
        clean = dict(copy.deepcopy(MAIL), id="bbbb0002", title="Clean")
        private = dict(copy.deepcopy(MAIL), messages=MAIL["messages"] + [READ])
        out = self.merged(clean, private)
        self.assertTrue(t.chat_kind(out["chat"]["handoff"]["outline"])[0])
        ask = {"model": CLOUD, "messages": [said("go on")], "tools": True, "handoff": out["chat"]["handoff"]}
        with self.assertRaises(server.Refused):
            server.chat_payload(ask)
        out = self.merged(clean, dict(copy.deepcopy(MAIL), id="bbbb0003"))
        self.assertFalse(t.chat_kind(out["chat"]["handoff"]["outline"])[0])

    def test_both_from_one_chat_keep_it_once(self):
        root = {"text": "R", "from": "ffff0001", "title": "Root", "outline": [server._outline_entry(READ)], "line": ["ffff0001"]}
        a = dict(copy.deepcopy(MAIL), id="bbbb0004", title="A", handoff=root, kind="continued", parent="ffff0001")
        b = dict(copy.deepcopy(MAIL), id="bbbb0005", title="B", handoff=root, kind="continued", parent="ffff0001")
        h = self.merged(a, b)["chat"]["handoff"]
        self.assertEqual(h["line"], ["bbbb0004", "ffff0001", "bbbb0005"])
        self.assertEqual(h["outline"].count(server._outline_entry(READ)), 1)

    def test_merging_a_chat_with_itself_is_refused(self):
        a, b = self.keep(OLD), self.keep(MAIL)
        self.assertEqual(FakeRequest("/api/merge", {"chat": a["id"], "with": a["id"]}).go()[0], 400)
        self.assertEqual(FakeRequest("/api/merge", {"chat": a["id"], "with": "ffff0000"}).go()[0], 404)
        self.assertEqual(FakeRequest("/api/merge", {"chat": "ffff0000", "with": a["id"]}).go()[0], 404)
        settings = t.load_settings()
        settings["chat_folders"] = {a["id"]: [self.docs], b["id"]: [self.work]}
        t.save_settings(settings)
        with mock.patch.object(server, "ollama", model_answers("NOTE")), mock.patch.object(cm, "start_index"):
            code, out = FakeRequest("/api/merge", {"chat": a["id"], "with": b["id"]}).go()
        self.assertEqual(code, 200)
        new = out["chat"]
        self.assertEqual(server.STORE.get(new["id"])["handoff"]["with"]["id"], b["id"])
        self.assertEqual(t.load_settings()["chat_folders"][new["id"]], [self.docs, self.work])  # folders of both


class WhoWroteTests(NoteBase):
    """Spec 042 FR-9 (42.1): which model wrote a note, and how long it took."""
    def test_a_written_note_keeps_its_model_and_seconds(self):
        chat = self.keep(OLD)
        with mock.patch.object(server, "ollama", model_answers("NOTE")), \
                mock.patch.object(server, "note_clock", side_effect=[100.0, 125.4]):
            out = server.continue_chat(chat, "bbbb2222")
        ready = server.STORE.ready_of(OLD["id"])
        self.assertEqual((ready["model"], ready["secs"]), ("qwen", 25))
        h = out["chat"]["handoff"]
        self.assertEqual((h["model"], h["secs"]), ("qwen", 25))
        self.assertEqual(server.clean_handoff(h), h)

    def test_a_fresh_ready_note_brings_its_model_and_seconds(self):
        chat = self.ready(self.keep(OLD), len(OLD["messages"]), secs=18)
        with mock.patch.object(server, "ollama", model_answers("NEW")):
            h = server.continue_chat(chat, "bbbb2222")["chat"]["handoff"]
        self.assertEqual((h["model"], h["secs"]), ("gemma", 18))
        chat = self.ready(self.keep(OLD), len(OLD["messages"]))  # a note from 42, without a time
        with mock.patch.object(server, "ollama", model_answers("NEW")):
            h = server.continue_chat(chat, "bbbb2222")["chat"]["handoff"]
        self.assertEqual(h["model"], "gemma")
        self.assertNotIn("secs", h)

    def test_seconds_that_are_not_a_time_are_dropped(self):
        msgs = OLD["messages"]
        r = {"text": "N", "upto": len(msgs), "at": 1, "model": "gemma", "mark": mark(OLD, len(msgs))}
        for bad in ("25", -3, True, None, float("nan"), float("inf")):
            self.assertNotIn("secs", server.clean_ready(dict(r, secs=bad), msgs), bad)
        self.assertEqual(server.clean_ready(dict(r, secs=25.6), msgs)["secs"], 26)
        self.assertEqual(server.clean_ready(dict(r, secs=10 ** 9), msgs)["secs"], server.NOTE_SECS_MOST)
        clean = server.clean_handoff({"text": "N", "from": OLD["id"], "model": "m" * 300, "secs": "x"})
        self.assertEqual(len(clean["model"]), 200)
        self.assertNotIn("secs", clean)
        self.assertNotIn("model", server.clean_handoff({"text": "N", "from": OLD["id"]}))

    def test_a_merged_chat_names_both_models_and_adds_the_times(self):
        a = self.ready(self.keep(OLD), len(OLD["messages"]), secs=10)
        b = self.ready(self.keep(MAIL), len(MAIL["messages"]), secs=15, model="qwen")
        with mock.patch.object(server, "ollama", model_answers("X")):
            h = server.merge_chats(a, b, "cccc3333")["chat"]["handoff"]
        self.assertEqual((h["model"], h["secs"]), ("gemma + qwen", 25))
        b = self.ready(self.keep(MAIL), len(MAIL["messages"]), secs=15)
        with mock.patch.object(server, "ollama", model_answers("X")):
            h = server.merge_chats(a, b, "cccc3333")["chat"]["handoff"]
        self.assertEqual((h["model"], h["secs"]), ("gemma", 25))


class MergeRecallTests(MemoryBase):
    def test_recall_in_a_merged_chat_finds_a_line_of_each(self):
        a = {"id": "srv00001", "title": "Server setup", "model": "m", "messages": [
            user("Check the server config please"), bot("", [("read_file", {"path": "C:/srv/server.ini"})]),
            step("read_file", "[main]\nlisten_port = 8443\n" + "x = 1\n" * 40, "Read server.ini"), bot("Port 8443.")]}
        b = {"id": "mail0001", "title": "Mail setup", "model": "m", "messages": [
            user("Check the mail config please"), bot("", [("read_file", {"path": "C:/srv/mail.ini"})]),
            step("read_file", "[smtp]\nsmtp_port = 2525\n" + "y = 2\n" * 40, "Read mail.ini"), bot("Port 2525.")]}
        with mock.patch.object(cm, "start_index"):
            server.STORE.put(a["id"], a)
            server.STORE.put(b["id"], b)
            with mock.patch.object(server, "ollama", model_answers("NOTE")):
                out = server.merge_chats(server.STORE.get(a["id"]), server.STORE.get(b["id"]), "both0001")
            self.assertTrue(server.STORE.put("both0001", out["chat"]))
        self.assertIn("listen_port = 8443", cm.recall({"query": "listen_port"}, "both0001")["content"])
        self.assertIn("smtp_port = 2525", cm.recall({"query": "smtp_port"}, "both0001")["content"])


if __name__ == "__main__":
    unittest.main()
