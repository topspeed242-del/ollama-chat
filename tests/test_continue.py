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
        # Before the summary's end: only the owner's own words come again, among the facts (FR-12)
        self.assertIn(server.FACTS_HEAD + "\n\nUser:\nLook at https://example.org/guide please", text)
        self.assertEqual(text.count("example.org/guide please"), 1)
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
        with open(path, "rb") as f:  # spec 042 FR-2: only the ready note was added to the old chat
            after = json.loads(f.read().decode("utf-8"))
        self.assertEqual(after.pop("ready")["text"], "NOTE")
        self.assertEqual(after, json.loads(before.decode("utf-8")))
        self.assertEqual(FakeRequest("/api/continue", {"chat": "ffff0000"}).go()[0], 404)
        server.STORE.set_owned("aaaa1111", ready=None)  # spec 042: else the ready note is used, with no request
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
        # what the page may not make: a handoff on a chat that is not continued, forked or a side chat
        plain = dict(page, handoff=kept)
        del plain["kind"], plain["parent"]
        self.assertNotIn("handoff", server.clean_chat("dddd4444", plain))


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

    def test_the_memory_panel_shows_the_handoff_on_its_own(self):
        parts = {}
        payload = server.chat_payload(self.ask(), parts=parts)  # FR-10: its own line in the breakdown
        recall = any(x["function"]["name"] == "recall" for x in payload["tools"])
        note = server.handoff_note(server.handoff_part(self.ask()["handoff"]), recall)
        self.assertIn(note, payload["messages"][0]["content"])
        self.assertEqual(parts["handoff"], len(note) // 4)
        self.assertLessEqual(abs(sum(parts.values()) - (server.fixed_tokens(payload) - 40)), 8)
        parts = {}
        server.chat_payload(self.ask(handoff=None), parts=parts)
        self.assertNotIn("handoff", parts)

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

    def test_a_deleted_middle_chat_leaves_the_rest_of_the_line(self):
        old, new = self.chats()
        mid = {"id": "mid00001", "title": "Continued: Server setup", "model": "m", "kind": "continued",
               "parent": self.OLD_ID, "messages": [user("hello")],
               "handoff": {"text": "Goal: fix uploads.", "from": self.OLD_ID, "title": "Server setup", "outline": [],
                           "line": [self.OLD_ID]}}
        last = dict(new, id="new00002", parent="mid00001",
                    handoff=dict(new["handoff"], **{"from": "mid00001", "line": ["mid00001", self.OLD_ID]}))
        with mock.patch.object(cm, "start_index"):
            self.assertTrue(server.STORE.put("mid00001", mid))
            self.assertTrue(server.STORE.put("new00002", last))
        self.assertEqual([c["id"] for c in cm._line(server.STORE.get("new00002"))], ["mid00001", self.OLD_ID])
        os.remove(server.STORE._path("mid00001"))
        server.STORE.index = None
        self.assertEqual([c["id"] for c in cm._line(server.STORE.get("new00002"))], [self.OLD_ID])
        self.assertIn("listen_port = 8443", cm.recall({"query": "listen_port"}, "new00002")["content"])

    def test_an_earlier_chat_names_its_own_steps(self):
        self.chats()
        res = cm.recall({"query": "listen_port"}, self.NEW_ID)
        self.assertIn("Earlier chat \u201cServer setup\u201d, its step 1", res["content"])
        note = server.handoff_note(server.handoff_part({"text": "x", "title": "t", "outline": []}), True)
        self.assertIn("not a step of this chat", note)

    def test_steps_stay_apart(self):
        self.chats()
        with self.assertRaises(t.ToolError):
            cm.recall({"step": 1}, self.NEW_ID)  # the new chat has no steps; the old chat's step 1 is not its


class ReviewTests(Base):
    """The final review of spec 041 (13 Dec 2026)."""

    def stored(self):
        os.makedirs(server.CHATS_DIR, exist_ok=True)
        server.STORE.index = None
        self.assertTrue(server.STORE.put("aaaa1111", copy.deepcopy(OLD)))
        with mock.patch.object(server, "ollama", model_answers()), mock.patch.object(server, "capabilities", lambda *a: []):
            code, out = FakeRequest("/api/continue", {"chat": "aaaa1111"}).go()
        self.assertEqual(code, 200)
        return out["chat"]["id"]

    def test_a_side_chat_or_fork_of_a_continued_chat_stays_off_the_cloud(self):
        new_id = self.stored()
        for kind in ("side", "fork"):
            code, made = FakeRequest("/api/fork", {"chat": new_id, "kind": kind}).go()
            self.assertEqual(code, 200)
            self.assertEqual(made["handoff"], server.STORE.get(new_id)["handoff"])
            page = dict(made, messages=[said("hi")])
            del page["handoff"]
            self.assertTrue(server.STORE.put(made["id"], page))  # a save from the page cannot drop it
            self.assertEqual(server.STORE.get(made["id"])["handoff"], made["handoff"])
            with self.assertRaises(server.Refused):
                server.chat_payload({"model": CLOUD, "messages": [said("hi")], "tools": True, "chat": made["id"]})

    def test_a_page_that_sends_no_handoff_still_keeps_the_standing(self):
        new_id = self.stored()
        ask = {"model": CLOUD, "messages": [said("hi")], "tools": True, "chat": new_id}
        with self.assertRaises(server.Refused):
            server.chat_payload(ask)
        self.assertIn("NOTE", server.chat_payload(dict(ask, model="qwen"))["messages"][0]["content"])

    def test_the_other_privacy_calls_read_the_standing_by_chat_id(self):
        new_id = self.stored()
        clean = [said("hi")]
        with mock.patch.object(server.learned, "add_example") as add:
            server.learn_change({"do": "keep_example", "chat": new_id, "question": "q", "answer": "a", "messages": clean})
        self.assertTrue(add.call_args[0][4], "an example kept in a continued private chat is private")
        seen = []
        with mock.patch.object(t, "run_tool", lambda name, args, messages, **k: seen.append(messages) or {"ok": True}):
            FakeRequest("/api/tool", {"name": "x", "arguments": {}, "messages": clean, "chat": new_id}).go()
        with mock.patch.object(server.free_pool, "direct", lambda q, messages, gone=None: seen.append(messages) or {}):
            FakeRequest("/api/pool/direct", {"question": "q", "messages": clean, "chat": new_id}).go()
        self.assertEqual(len(seen), 2)
        for messages in seen:
            self.assertTrue(t.chat_kind(messages)[0])
        asked = []

        def pick(text, current, roles, installed, cloud_ok):
            asked.append(cloud_ok)
            return "qwen", "everyday"
        with mock.patch.object(server, "cloud_state", lambda s: {"model": CLOUD, "signed_in": True}), \
                mock.patch.object(server.model_roles, "pick", pick), \
                mock.patch.object(server, "installed_chat_models", lambda: []):
            FakeRequest("/api/route", {"text": "hi", "messages": clean}).go()
            FakeRequest("/api/route", {"text": "hi", "messages": clean, "chat": new_id}).go()
        self.assertEqual(asked, [True, False])

    def test_cancel_while_the_model_writes_makes_nothing(self):
        asked = []
        with mock.patch.object(server, "ollama", model_answers(asked=asked)), \
                mock.patch.object(server, "capabilities", lambda *a: []):
            self.assertIn("error", server.continue_chat(copy.deepcopy(OLD), "bbbb2222", lambda: bool(asked)))
        os.makedirs(server.CHATS_DIR, exist_ok=True)
        server.STORE.index = None
        self.assertTrue(server.STORE.put("aaaa1111", copy.deepcopy(OLD)))
        asked.clear()
        req = FakeRequest("/api/continue", {"chat": "aaaa1111"})
        req.connection = object()
        with mock.patch.object(server, "ollama", model_answers(asked=asked)), \
                mock.patch.object(server, "capabilities", lambda *a: []), \
                mock.patch.object(server, "page_gone", lambda conn: bool(asked)):
            code, out = req.go()
        self.assertNotEqual(code, 200)
        self.assertEqual([c for c in server.STORE.list() if c.get("kind") == "continued"], [])

    def test_the_handoff_names_the_whole_line(self):
        src = dict(copy.deepcopy(OLD), id="cccc3333", kind="continued", parent="aaaa1111",
                   handoff={"text": "N", "from": "aaaa1111", "title": "t", "outline": [], "line": ["aaaa1111", "9999aaaa"]})
        with mock.patch.object(server, "ollama", model_answers()), mock.patch.object(server, "capabilities", lambda *a: []):
            h = server.continue_chat(src, "dddd4444")["chat"]["handoff"]
        self.assertEqual(h["line"], ["cccc3333", "aaaa1111", "9999aaaa"])
        self.assertEqual(server.clean_handoff(h)["line"], h["line"])

    def test_the_note_fits_the_room(self):
        with mock.patch.object(server, "ollama", model_answers("- a fact that matters\n" * 400)), \
                mock.patch.object(server, "capabilities", lambda *a: []):
            h = server.continue_chat(copy.deepcopy(OLD), "bbbb2222")["chat"]["handoff"]
        self.assertLessEqual(len(h["text"]), 4000)  # FR-10: about 1,000 tokens
        self.assertTrue(h["text"].endswith("matters"), "cut at the end of a line")
        self.assertIn("at most about 500 words", server.HANDOFF_PROMPT)



FACT_CHAT = {"id": "dddd4444", "title": "Vault", "model": "qwen", "messages": [
    said("Keep 14 days of backups, not 30."),
    {"role": "assistant", "content": "", "tool_calls": [{"name": "read_file", "arguments": {"path": "C:/work/vault.conf"}}]},
    {"role": "tool", "tool_name": "read_file", "ok": True, "label": "Read vault.conf",
     "content": "intro line\nlisten_port = 7443\nhost = vault.harbor-lane.example\nplain words here"},
    {"role": "assistant", "content": "The vault listens on 7443.\nThat is all for now."},
    {"role": "tool", "tool_name": "keep_notes", "ok": True, "content": "notes 9999", "notes": ["n"]},
    said("Write the handover note"),
    {"role": "tool", "tool_name": "read_file", "ok": True, "label": "Read settings",
     "content": "a" * 1600 + "\nadmin_email = ops@harbor-lane.example\nmore plain words"}],
    "summary": {"text": "Goal: set up the vault.", "upto": 5}}


class FactsTests(Base):
    """FR-12: the facts of the part the note's writer does not read itself (handoff test, 13 Dec 2026)."""

    def facts(self, chat=FACT_CHAT, chars=12000):
        return "\n\n".join(cm.handoff_facts(copy.deepcopy(chat), server.TALK_PART, chars))

    def test_the_summarised_part_gives_the_user_messages_and_the_named_lines(self):
        text = self.facts()
        for kept in ("Keep 14 days of backups, not 30.", "listen_port = 7443", "host = vault.harbor-lane.example",
                     "The vault listens on 7443.", "C:/work/vault.conf"):
            self.assertIn(kept, text)
        for left in ("intro line", "plain words here", "That is all for now.", "notes 9999"):
            self.assertNotIn(left, text)
        self.assertLess(text.index("Keep 14 days"), text.index("listen_port"))  # oldest first

    def test_a_long_result_gives_its_named_lines_past_what_the_writer_reads(self):
        text = self.facts()
        self.assertIn("admin_email = ops@harbor-lane.example", text)
        self.assertNotIn("Write the handover note", text)  # after the summary: the writer reads it whole
        self.assertNotIn("more plain words", text)
        self.assertNotIn("aaaa", text)

    def test_the_newest_come_first_when_there_is_too_much(self):
        text = self.facts(chars=120)
        self.assertIn("admin_email", text)
        self.assertNotIn("Keep 14 days", text)

    def test_a_line_said_again_comes_once_where_it_was_said_last(self):
        chat = copy.deepcopy(FACT_CHAT)
        chat["messages"][3]["content"] = "listen_port = 7443"
        text = self.facts(chat)
        self.assertEqual(text.count("listen_port = 7443"), 1)
        self.assertLess(text.index("vault.harbor-lane.example"), text.index("listen_port = 7443"))

    def test_a_short_chat_has_none(self):
        self.assertEqual(self.facts(dict(FACT_CHAT, messages=FACT_CHAT["messages"][:4], summary=None)), "")

    def test_the_note_writer_gets_them(self):
        asked = []
        with mock.patch.object(server, "ollama", model_answers("NOTE", asked)), \
                mock.patch.object(server, "capabilities", lambda *a: []):
            server.continue_chat(copy.deepcopy(FACT_CHAT), "eeee5555")
        text = asked[0]["messages"][1]["content"]
        self.assertTrue(text.startswith("Summary so far:\nGoal: set up the vault."), text[:80])
        self.assertIn(server.FACTS_HEAD, text)
        self.assertLess(text.index("listen_port = 7443"), text.index("Write the handover note"))
        self.assertEqual(len(asked), 1)  # no extra request to the model


if __name__ == "__main__":
    unittest.main()
