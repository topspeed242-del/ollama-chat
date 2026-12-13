"""Spec 028: forks and side chats (server.fork_chat, /api/fork's saving). Run: python -m unittest discover -s tests"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402
import server  # noqa: E402
from test_server import Base  # noqa: E402

CHAT = {"id": "aaaa1111", "title": "Plan a trip", "model": "m", "messages": [
    {"role": "user", "content": "q1"},
    {"role": "assistant", "content": "a1"},
    {"role": "user", "content": "q2"},
    {"role": "assistant", "content": "", "tool_calls": [{"name": "read_file", "arguments": {"path": "x"}}]},
    {"role": "tool", "tool_name": "read_file", "content": "r", "label": "Read x", "ok": True},
    {"role": "assistant", "content": "a2"}],
    "summary": {"text": "earlier", "upto": 2}}


class ForkTests(Base):
    def test_fork_up_to_an_answer_and_side_chat_of_all(self):
        fork = server.fork_chat(CHAT, 2, "fork", "bbbb2222")
        self.assertEqual([m["content"] for m in fork["messages"]], ["q1", "a1"])
        self.assertEqual((fork["kind"], fork["parent"], fork["title"]), ("fork", "aaaa1111", "Fork: Plan a trip"))
        self.assertEqual(fork["summary"]["upto"], 2)
        side = server.fork_chat(CHAT, None, "side", "cccc3333")
        self.assertEqual(len(side["messages"]), 6)
        self.assertEqual(side["title"], "Side chat: Plan a trip")

    def test_never_ends_halfway_through_a_step(self):
        self.assertEqual([m["content"] for m in server.fork_chat(CHAT, 5, "fork", "dddd4444")["messages"]],
                         ["q1", "a1", "q2"])
        early = server.fork_chat(CHAT, 1, "fork", "eeee5555")
        self.assertNotIn("summary", early)  # it covered a message that is not kept

    def test_saved_with_its_link_and_folders(self):
        os.makedirs(server.CHATS_DIR, exist_ok=True)
        server.STORE.index = None
        chat = server.fork_chat(CHAT, 2, "side", "ffff6666")
        self.assertTrue(server.STORE.put("ffff6666", chat))
        listed = [c for c in server.STORE.list() if c["id"] == "ffff6666"][0]
        self.assertEqual((listed["kind"], listed["parent"]), ("side", "aaaa1111"))
        bad = dict(chat, parent="../x")
        self.assertNotIn("parent", server.clean_chat("ffff6666", bad))
        s = t.load_settings()
        s["chat_folders"]["aaaa1111"] = [self.docs]
        t.save_settings(s)
        t.copy_chat_folders("aaaa1111", "ffff6666")
        self.assertEqual(t.load_settings()["chat_folders"]["ffff6666"], [self.docs])

    def test_a_fork_keeps_the_chapters_before_its_end(self):
        # spec 040: as Try again does, a fork before the summary's end gets the newest chapter before it as its summary
        msgs = []
        for i in range(15):
            msgs += [{"role": "user", "content": f"q{i}"}, {"role": "assistant", "content": f"a{i}"}]
        chat = {"id": "aaaa1111", "title": "Long", "model": "m", "messages": msgs,
                "summary": {"text": "S3", "upto": 24},
                "chapters": [{"text": "S1", "from": 0, "upto": 8}, {"text": "S2", "from": 8, "upto": 16}]}
        fork = server.fork_chat(chat, 20, "fork", "bbbb2222")
        self.assertEqual(fork["summary"], {"text": "S2", "upto": 16})
        self.assertEqual(fork["chapters"], [{"text": "S1", "from": 0, "upto": 8}])
        whole = server.fork_chat(chat, None, "side", "cccc3333")
        self.assertEqual(whole["summary"], {"text": "S3", "upto": 24})
        self.assertEqual(len(whole["chapters"]), 2)
        early = server.fork_chat(chat, 6, "fork", "dddd4444")
        self.assertNotIn("summary", early)
        self.assertNotIn("chapters", early)
        self.assertIsNot(whole["chapters"][0], chat["chapters"][0], "the fork has its own copy")
