"""Spec 041: continue in a new chat, with a handoff. Run: python -m unittest discover -s tests"""
import copy
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402
import server  # noqa: E402
from test_cloud import CLOUD, Base, FakeRequest, said  # noqa: E402
import chat_memory as cm  # noqa: E402
from test_chat_memory import Base as MemoryBase, bot, step, user  # noqa: E402

READ = {"role": "tool", "tool_name": "read_file", "content": "budget line 4200", "label": "Read x", "ok": True}
WEB = {"role": "tool", "tool_name": "web_search", "ok": True, "allowed": True, "label": "Searched",
       "content": "1. A\n   https://a.example/one\n   snippet\n2. B\n   https://b.example/two\n   snippet"}
PLAN = {"role": "tool", "tool_name": "update_plan", "content": "ok", "ok": True, "label": "Plan",
        "plan": [{"step": "Book the hotel", "status": "done"}, {"step": "Book the train", "status": "todo"}]}
NOTES = {"role": "tool", "tool_name": "keep_notes", "content": "ok", "ok": True, "label": "Notes",
         "notes": ["Hotel is booked for two nights"]}
OLD = {"id": "aaaa1111", "title": "Plan a trip", "model": "qwen", "messages": [
    said("Look at https://example.org/guide please"),
    {"role": "assistant", "content": "Reading it now."},
    {"role": "assistant", "content": "", "tool_calls": [{"name": "read_file", "arguments": {"path": "x"}}]},
    READ, WEB,
    said("Here is the file", files=[{"name": "n.txt", "text": "attached text"}]),
    PLAN, NOTES,
    {"role": "assistant", "content": "The hotel is booked; the train is next."}],
    "summary": {"text": "S-EARLY", "upto": 2}}


def model_answers(text="NOTE", asked=None, fail=False):
    """A stand-in for Ollama: every summary-like request is answered with `text`."""
    def fake(path, payload=None, timeout=5.0):
        if path != "api/chat":
            return {"models": []}
        if asked is not None:
            asked.append(payload)
        if fail:
            raise OSError("Ollama is not running")
        return {"message": {"content": text}}
    return fake


class HandoffTests(Base):
    def made(self, source=OLD, text="NOTE", asked=None, gone=None):
        with mock.patch.object(server, "ollama", model_answers(text, asked)), \
                mock.patch.object(server, "capabilities", lambda *a: []):
            return server.continue_chat(copy.deepcopy(source), "bbbb2222", gone)

    def test_the_outline_keeps_the_standing(self):
        outline = server.handoff_outline(OLD)
        self.assertEqual(t.chat_kind(outline), (True, False))  # the web step was allowed on its card
        self.assertTrue(t.chat_kind(server.handoff_outline(dict(OLD, messages=[dict(WEB, allowed=False)])))[1])
        links = t.allowed_links(outline)
        for url in ("https://example.org/guide", "https://a.example/one", "https://b.example/two"):
            self.assertIn(t.norm_url(url), links)
        self.assertNotIn("budget line 4200", json.dumps(outline))
        self.assertNotIn("attached text", json.dumps(outline))
        self.assertTrue(all(m["role"] in ("user", "tool") for m in outline))
        # a step that was stopped while it ran brought its output so far: still private
        stopped = {"role": "tool", "tool_name": "run_command", "ok": False, "content": "x" * 500 + "\nOutput so far:\nabc"}
        self.assertEqual(t.cloud_block({"keep_private": True}, server.handoff_outline(dict(OLD, messages=[stopped]))),
                         "commands")
        # a chat that was itself continued passes its own standing on
        chained = dict(OLD, messages=[said("hi")], handoff={"text": "N0", "from": "cccc3333", "title": "First",
                                                              "outline": outline})
        self.assertEqual(server.handoff_outline(chained)[:len(outline)], outline)

    def test_the_outline_is_small_and_capped_keeping_the_standing(self):
        # only what carries standing or links is kept, each once: 5,000 plain messages and 300 file reads are one entry
        plain = [said(f"message {i}") for i in range(5000)] + [dict(READ, label=f"Read {i}") for i in range(300)]
        self.assertEqual(len(server.handoff_outline(dict(OLD, messages=plain))), 1)
        searches = [dict(WEB, allowed=False, content=f"1. A\n   https://a.example/{i}") for i in range(5000)]
        outline = server.handoff_outline(dict(OLD, messages=searches + [READ]))
        self.assertEqual(len(outline), server.HANDOFF_OUTLINE)
        self.assertEqual(t.chat_kind(outline), (True, True))
        self.assertIn(t.norm_url("https://a.example/4999"), t.allowed_links(outline))  # the newest links are kept

    def test_a_continued_chat_is_made(self):
        out = self.made()
        new = out["chat"]
        self.assertEqual(new["title"], "Continued: Plan a trip")
        self.assertEqual((new["kind"], new["parent"], new["model"], new["messages"]), ("continued", "aaaa1111", "qwen", []))
        h = new["handoff"]
        self.assertEqual((h["text"], h["from"], h["title"]), ("NOTE", "aaaa1111", "Plan a trip"))
        self.assertEqual(h["notes"], ["Hotel is booked for two nights"])
        self.assertEqual(h["plan"], PLAN["plan"])
        self.assertEqual(h["outline"], server.handoff_outline(OLD))
        again = self.made(dict(OLD, title="Continued: Plan a trip"))["chat"]
        self.assertEqual(again["title"], "Continued: Plan a trip")
        finished = dict(OLD, messages=OLD["messages"][:6] + [{"role": "assistant", "content": "done"}])
        self.assertNotIn("plan", self.made(finished)["chat"]["handoff"])  # no open plan: nothing to carry

    def test_the_note_reads_the_summary_and_what_came_after(self):
        asked = []
        self.made(asked=asked)
        self.assertEqual(asked[0]["messages"][0]["content"], server.HANDOFF_PROMPT)
        text = asked[0]["messages"][1]["content"]
        self.assertTrue(text.startswith("Summary so far:\nS-EARLY"), text[:80])
        self.assertNotIn("example.org/guide please", text)  # before the summary's end: in the summary already
        self.assertIn("The hotel is booked; the train is next.", text)
        self.assertIn("budget line 4200", text)  # the model reads the results; the outline keeps none of them
        asked = []
        self.made(dict(OLD, handoff={"text": "N-FIRST", "from": "cccc3333", "title": "First", "outline": []}), asked=asked)
        self.assertTrue(asked[0]["messages"][1]["content"].startswith("Summary so far:\nN-FIRST\n\nS-EARLY"))

    def test_written_on_this_pc(self):
        asked = []
        self.made(dict(OLD, model=CLOUD), asked=asked)
        self.assertEqual(asked[0]["model"], "gemma")  # the everyday model, never the cloud one
        asked = []
        self.made(asked=asked)
        self.assertEqual(asked[0]["model"], "qwen")

    def test_carry_on(self):
        msgs = OLD["messages"]
        done = {"role": "assistant", "content": "All done."}
        self.assertTrue(server.carries_on(dict(OLD)))  # the plan still has a step to do
        self.assertFalse(server.carries_on(dict(OLD, messages=msgs[:6] + [done])))
        for last in (READ, {"role": "assistant", "content": "", "tool_calls": [{"name": "read_file", "arguments": {}}]},
                     {"role": "assistant", "content": "half an ans", "stopped": True}, said("And the train?")):
            self.assertTrue(server.carries_on(dict(OLD, messages=msgs[:6] + [done, last])), last)
        self.assertFalse(server.carries_on(dict(OLD, messages=[])))

    def test_failure_and_cancel_make_nothing(self):
        with mock.patch.object(server, "ollama", model_answers(fail=True)), \
                mock.patch.object(server, "capabilities", lambda *a: []):
            self.assertIn("error", server.continue_chat(copy.deepcopy(OLD), "bbbb2222"))
        self.assertIn("error", self.made(gone=lambda: True))
        self.assertIn("error", server.continue_chat(dict(OLD, messages=[]), "bbbb2222"))

    def test_the_endpoint_saves_links_folders_and_leaves_the_old_file(self):
        os.makedirs(server.CHATS_DIR, exist_ok=True)
        server.STORE.index = None
        self.assertTrue(server.STORE.put("aaaa1111", copy.deepcopy(OLD)))
        path = server.STORE._path("aaaa1111")
        with open(path, "rb") as f:
            before = f.read()
        s = t.load_settings()
        s["chat_folders"]["aaaa1111"] = [self.docs]
        t.save_settings(s)
        with mock.patch.object(server, "ollama", model_answers()), mock.patch.object(server, "capabilities", lambda *a: []):
            code, out = FakeRequest("/api/continue", {"chat": "aaaa1111"}).go()
        self.assertEqual(code, 200)
        self.assertTrue(out["carry_on"])
        new_id = out["chat"]["id"]
        listed = [c for c in server.STORE.list() if c["id"] == new_id][0]
        self.assertEqual((listed["kind"], listed["parent"]), ("continued", "aaaa1111"))
        self.assertEqual(server.STORE.get(new_id)["handoff"]["text"], "NOTE")
        self.assertEqual(t.load_settings()["chat_folders"][new_id], [self.docs])
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(FakeRequest("/api/continue", {"chat": "ffff0000"}).go()[0], 404)
        with mock.patch.object(server, "ollama", model_answers(fail=True)):
            code, out = FakeRequest("/api/continue", {"chat": "aaaa1111"}).go()
        self.assertEqual(code, 400)
        self.assertEqual(len([c for c in server.STORE.list() if c.get("kind") == "continued"]), 1)

    def test_a_save_keeps_the_handoff(self):
        os.makedirs(server.CHATS_DIR, exist_ok=True)
        server.STORE.index = None
        new = self.made()["chat"]
        self.assertTrue(server.STORE.put(new["id"], new))
        kept = server.STORE.get(new["id"])["handoff"]
        page = dict(copy.deepcopy(new), messages=[said("go on")])
        del page["handoff"]
        self.assertTrue(server.STORE.put(new["id"], page))
        self.assertEqual(server.STORE.get(new["id"])["handoff"], kept)
        page["handoff"] = dict(kept, outline=[], text="other")
        self.assertTrue(server.STORE.put(new["id"], page))
        self.assertEqual(server.STORE.get(new["id"])["handoff"], kept)
        self.assertEqual(server.STORE.get(new["id"])["messages"][0]["content"], "go on")
        # what the page may not make: a handoff on a chat that is not a continued one
        self.assertNotIn("handoff", server.clean_chat("dddd4444", dict(page, kind="fork", handoff=kept)))


class ReplyTests(Base):
    HANDOFF = {"text": "Goal: a trip. Next step: book the train.", "title": "Plan a trip", "notes": ["Hotel is booked"],
               "plan": PLAN["plan"]}

    def ask(self, model="qwen", **more):
        return dict({"model": model, "messages": [said("go on")], "tools": True,
                     "handoff": dict(self.HANDOFF, outline=server.handoff_outline(OLD))}, **more)

    def test_a_reply_gets_the_handoff(self):
        payload = server.chat_payload(self.ask())
        system = payload["messages"][0]["content"]
        self.assertIn("This chat continues an earlier chat", system)
        self.assertIn("Goal: a trip. Next step: book the train.", system)
        self.assertIn("- [done] Book the hotel\n- [todo] Book the train", system)
        self.assertEqual(server.fixed_tokens(payload), (len(system) + len(json.dumps(payload["tools"]))) // 4 + 40)
        self.save(access={k: False for k in t.ACCESS_KEYS})  # no tools: the plain instructions get it too
        plain = server.chat_payload(self.ask())["messages"][0]["content"]
        self.assertIn("Goal: a trip. Next step: book the train.", plain)
        self.assertNotIn("Goal: a trip", server.chat_payload(self.ask(handoff=None))["messages"][0]["content"])

    def test_the_handoff_keeps_private_chats_off_the_cloud(self):
        with self.assertRaises(server.Refused):
            server.chat_payload(self.ask(model=CLOUD))
        # only the outline decides: the same handoff with a clean outline may go
        self.assertIsNotNone(server.chat_payload(self.ask(model=CLOUD, handoff=dict(self.HANDOFF, outline=[]))))
        with self.assertRaises(server.Refused):  # and without its text, the outline still counts
            server.chat_payload(self.ask(model=CLOUD, handoff={"outline": server.handoff_outline(OLD)}))

    def test_the_notes_come_from_the_handoff_until_there_are_newer(self):
        system = server.chat_payload(self.ask())["messages"][0]["content"]
        self.assertIn("Hotel is booked", system)
        summary = {"text": "S", "outline": [], "notes": ["Newer note"]}
        system = server.chat_payload(self.ask(summary=summary))["messages"][0]["content"]
        self.assertIn("Newer note", system)
        self.assertNotIn("Hotel is booked", system)


class RecallLineTests(MemoryBase):
    """Spec 041, FR-7: recall in a continued chat also looks in the chats it was continued from."""
    OLD_ID, NEW_ID = "old00001", "new00001"

    def chats(self, old_summary=False):
        old = {"id": self.OLD_ID, "title": "Server setup", "model": "m", "messages": [
            user("Check the server config please, the uploads fail"),
            bot("", [("read_file", {"path": "C:/srv/server.ini"})]),
            step("read_file", "[main]\nlisten_port = 8443\nmax_upload_mb = 50\n" + "x = 1\n" * 40, "Read server.ini"),
            bot("The server listens on port 8443 and takes uploads of 50 MB at most.")]}
        if old_summary:
            old["summary"] = {"text": "The owner asked about the server config.", "upto": 1}
        new = {"id": self.NEW_ID, "title": "Continued: Server setup", "model": "m", "kind": "continued",
               "parent": self.OLD_ID, "messages": [user("go on")],
               "handoff": {"text": "Goal: fix uploads.", "from": self.OLD_ID, "title": "Server setup", "outline": []}}
        with mock.patch.object(cm, "start_index"):
            self.assertTrue(server.STORE.put(self.OLD_ID, old))
            self.assertTrue(server.STORE.put(self.NEW_ID, new))
        return old, new

    def test_recall_finds_it_in_the_earlier_chat(self):
        self.chats()
        res = cm.recall({"query": "listen_port"}, self.NEW_ID)
        self.assertIn("listen_port = 8443", res["content"])
        self.assertIn("Earlier chat \u201cServer setup\u201d", res["content"])
        found = cm.search(self.NEW_ID, "server config uploads", hidden_only=True)
        self.assertTrue(found and all(p["meaning"] is None for p in found))  # words only, before indexing
        cm.index(self.NEW_ID)
        found = cm.search(self.NEW_ID, "server config uploads", hidden_only=True)
        self.assertTrue(any(p.get("chat") == self.OLD_ID and p["meaning"] is not None for p in found))

    def test_the_automatic_lookup_reaches_back(self):
        self.chats()
        cm.index(self.NEW_ID)
        res = cm.auto(self.NEW_ID, "What did the server.ini say about listen_port and max_upload_mb?")
        self.assertIn("listen_port = 8443", res["text"])
        self.assertEqual(res["steps"], [])  # an earlier chat's steps are not this chat's steps

    def test_index_covers_the_earlier_chat(self):
        self.chats(old_summary=True)
        cm.index(self.OLD_ID)  # the old chat's own hidden part: its first message
        own = set(self.texts_embedded())
        self.assertTrue(own)
        self.embedded.reset_mock()
        self.assertGreater(cm.index(self.NEW_ID), 0)
        self.assertTrue(any("listen_port" in text for text in self.texts_embedded()))
        self.assertFalse(own & set(self.texts_embedded()))  # taken from the old chat's file, not worked out again
        self.embedded.reset_mock()
        self.assertEqual(cm.index(self.NEW_ID), 0)
        self.embedded.assert_not_called()

    def test_a_deleted_earlier_chat_is_no_error(self):
        self.chats()
        os.remove(server.STORE._path(self.OLD_ID))
        server.STORE.index = None
        res = cm.recall({"query": "listen_port"}, self.NEW_ID)
        self.assertNotIn("8443", res["content"])
        self.assertEqual(cm.auto(self.NEW_ID, "What was the listen_port?")["text"], "")

    def test_the_line_stops_at_a_loop(self):
        old, new = self.chats()
        old.update(kind="continued", parent=self.NEW_ID,
                   handoff={"text": "N", "from": self.NEW_ID, "title": "x", "outline": []})
        with mock.patch.object(cm, "start_index"):
            self.assertTrue(server.STORE.put(self.OLD_ID, old))
        self.assertEqual([c["id"] for c in cm._line(server.STORE.get(self.NEW_ID))], [self.OLD_ID])

    def test_steps_stay_apart(self):
        self.chats()
        with self.assertRaises(t.ToolError):
            cm.recall({"step": 1}, self.NEW_ID)  # the new chat has no steps; the old chat's step 1 is not its


if __name__ == "__main__":
    unittest.main()
