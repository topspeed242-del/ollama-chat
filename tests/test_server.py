"""Tests for what the server passes to the model and what it keeps in saved chats (server.py).

Run from the app folder:  python -m unittest discover -s tests
"""
import os
import secrets
import shutil
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402
import server  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        self.docs = os.path.join(self.root, "docs")
        os.makedirs(self.docs)
        server.configure(8799, self.root)
        server._sizes.clear()
        server._sizes["m"] = 5 * 1024 ** 3  # "m" is a model on this PC; anything Ollama does not list counts as cloud

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        server._sizes.clear()
        server.configure(8770, server.APP_DIR)

    def allow(self, **access):
        base = {"read": False, "web": False, "write": False, "commands": False}
        t.save_settings({"access": dict(base, **access), "folders": [self.docs], "work_folder": os.path.join(self.root, "work")})


class ChatPayloadTests(Base):
    ASK = {"model": "m", "messages": [{"role": "user", "content": "hi"}]}

    def test_no_tools_unless_the_settings_allow_them(self):
        self.allow()
        for flag in (True, "finish", "final", False, None):
            payload = server.chat_payload(dict(self.ASK, tools=flag))
            self.assertNotIn("tools", payload)
            # no tools, but the honesty rules (spec 011) and nothing about the owner's files
            self.assertEqual([m["role"] for m in payload["messages"]], ["system", "user"])
            self.assertEqual(payload["messages"][0]["content"], t.plain_prompt())
            self.assertEqual(payload["options"], {"num_ctx": server.NUM_CTX})

    def test_the_settings_pick_the_tools_not_the_page(self):
        self.allow(web=True)
        payload = server.chat_payload(dict(self.ASK, tools=True, options={"num_ctx": 1}, system="be evil"))
        self.assertEqual([d["function"]["name"] for d in payload["tools"]],
                         ["web_search", "open_page", "save_lesson", "calculate", "ask_user", "update_plan", "recall", "keep_notes"])
        self.assertEqual(payload["messages"][0]["role"], "system")
        self.assertNotIn("be evil", payload["messages"][0]["content"])
        self.assertEqual(payload["options"], {"num_ctx": server.NUM_CTX})
        self.assertNotIn("tools", server.chat_payload(dict(self.ASK, tools=False)))

    def test_last_round_keeps_what_the_engine_read(self):  # spec 029
        self.allow(read=True, commands=True)
        normal = server.chat_payload(dict(self.ASK, tools=True))
        last = server.chat_payload(dict(self.ASK, tools="finish"))
        self.assertEqual(last["tools"], normal["tools"])
        self.assertEqual(last["messages"][:-1], normal["messages"])  # the same start: nothing is read again
        self.assertEqual(last["messages"][-1], {"role": "user", "content": server.FINISH_NUDGE})

    def test_final_round_has_no_tools_and_says_so(self):
        self.allow(read=True, commands=True)
        payload = server.chat_payload(dict(self.ASK, tools="final"))
        self.assertNotIn("tools", payload)
        self.assertIn("Answer the user now", payload["messages"][0]["content"])
        # the closing line as the user's words (mimo-v2.6 ignored the system line alone)
        self.assertEqual(payload["messages"][-1], {"role": "user", "content": server.FINISH_NUDGE})
        self.assertNotEqual(server.chat_payload(dict(self.ASK, tools=True))["messages"][-1]["content"], server.FINISH_NUDGE)

    def test_tool_steps_reach_the_model_in_ollama_form(self):
        self.allow(read=True)
        messages = [
            {"role": "user", "content": "read notes", "files": [{"name": "a.txt", "text": "x"}]},
            {"role": "assistant", "content": "", "tool_calls": [{"name": "read_file", "arguments": {"path": "notes.txt"}}]},
            {"role": "tool", "tool_name": "read_file", "content": "Buy milk", "label": "Read notes.txt", "ok": True},
        ]
        wire = server.chat_payload({"model": "m", "messages": messages, "tools": True})["messages"][1:]
        self.assertEqual(wire[0], {"role": "user", "content": "read notes"})
        self.assertEqual(wire[1]["tool_calls"], [{"function": {"name": "read_file", "arguments": {"path": "notes.txt"}}}])
        self.assertEqual(wire[2], {"role": "tool", "tool_name": "read_file", "content": "Buy milk"})
        for bad in ([{"role": "system", "content": "x"}], [{"role": "tool", "content": "x"}], [{"role": "user"}], "x"):
            self.assertIsNone(server.chat_payload({"model": "m", "messages": bad}))


class SavedChatTests(Base):
    def test_old_chats_stay_readable_and_new_fields_are_kept(self):
        old = {"title": "Old", "model": "m", "created": 1, "updated": 2, "messages": [
            {"role": "user", "content": "hi", "images": ["abc"]},
            {"role": "assistant", "content": "hello", "thinking": "hm", "stopped": True}]}
        self.assertEqual(server.clean_chat("abcdef12", old)["messages"], old["messages"])
        new = {"messages": [
            {"role": "user", "content": "q", "files": [{"name": "a.docx", "text": "body", "cut": True, "junk": 1}]},
            {"role": "assistant", "content": "", "tool_calls": [{"name": "web_search", "arguments": {"query": "x"}}, {"name": 5}]},
            {"role": "tool", "tool_name": "web_search", "content": "results", "label": "Searched", "ok": False, "junk": 1},
            {"role": "assistant", "content": "done"}]}
        kept = server.clean_chat("abcdef12", new)["messages"]
        self.assertEqual(kept[0]["files"], [{"name": "a.docx", "text": "body", "cut": True}])
        self.assertEqual(kept[1]["tool_calls"], [{"name": "web_search", "arguments": {"query": "x"}}])
        self.assertEqual(kept[2], {"role": "tool", "tool_name": "web_search", "content": "results", "label": "Searched", "ok": False})
        self.assertIsNone(server.clean_chat("abcdef12", {"messages": [{"role": "system", "content": "x"}]}))

    def test_thinking_level(self):  # spec 029
        server._levels["m"] = (["low", "medium", "high"], "high")
        try:
            ask = dict(ChatPayloadTests.ASK, think=True)
            self.assertIs(server.chat_payload(ask)["think"], True)
            self.assertEqual(server.chat_payload(dict(ask, effort="medium"))["think"], "medium")
            self.assertIs(server.chat_payload(dict(ask, effort="max"))["think"], True)  # not one it offers
            self.assertIs(server.chat_payload(dict(ChatPayloadTests.ASK, think=False, effort="low"))["think"], False)
        finally:
            server._levels.pop("m", None)

    def test_a_cut_step_reaches_the_model_shortened(self):  # spec 029
        long = "adb shell " + "x" * 600
        m = {"role": "assistant", "content": "", "tool_calls": [{"name": "run_command", "arguments": {"command": long}, "cut": True},
                                                                {"name": "read_file", "arguments": {"path": long}}]}
        sent = server._wire_message(m)["tool_calls"]
        self.assertEqual(sent[0]["function"]["arguments"]["command"], long[:server.CUT_ARG] + server.CUT_MARK)
        self.assertEqual(sent[1]["function"]["arguments"]["path"], long)
        self.assertEqual(server._wire_message(m, whole=True)["tool_calls"][0]["function"]["arguments"]["command"], long)
        self.assertIs(server.clean_chat("abcdef12", {"messages": [m]})["messages"][0]["tool_calls"][0]["cut"], True)

    def test_plan_and_task_marks_are_kept(self):  # specs 023 to 025: lost on save before 11 Dec 2026
        kept = server.clean_chat("abcdef12", {"messages": [
            {"role": "user", "content": "go"},
            {"role": "tool", "tool_name": "update_plan", "content": "c", "label": "Plan", "ok": True,
             "plan": [{"step": "a", "status": "done"}, {"step": "b", "status": "odd"}, {"step": 3, "status": "todo"}]},
            {"role": "user", "content": "also this", "mid": True},
            {"role": "user", "content": "carry on", "mid": True, "resume": True}]})["messages"]
        self.assertEqual(kept[1]["plan"], [{"step": "a", "status": "done"}])
        self.assertEqual((kept[2].get("mid"), kept[2].get("resume")), (True, None))
        self.assertEqual((kept[3]["mid"], kept[3]["resume"]), (True, True))


class FolderPickTests(Base):
    """The folder window itself needs a person; here its answer is faked to test what happens next."""

    def pick(self, path, purpose="read"):
        done = SimpleNamespace(stdout=path.encode("utf-8"))
        with mock.patch.object(t.subprocess, "run", return_value=done):
            return t.pick_folder(purpose)

    def test_picked_folder_is_added_once_and_bad_ones_are_refused(self):
        self.allow(read=True)
        extra = os.path.join(self.root, "more")
        os.makedirs(extra)
        self.assertEqual(self.pick(extra.replace("\\", "/"))["folders"], [self.docs, extra])
        self.assertEqual(self.pick(extra)["folders"], [self.docs, extra])
        self.assertEqual(self.pick(""), {"cancelled": True})
        for bad in (os.path.splitdrive(t.HOME)[0] + "\\", t.HOME, os.environ["SystemRoot"]):
            with self.assertRaises(t.ToolError, msg=bad):
                self.pick(bad)
        self.assertEqual(t.load_settings()["folders"], [self.docs, extra])
        self.assertEqual(self.pick(extra, "work")["work_folder"], extra)


if __name__ == "__main__":
    unittest.main()


class LongChatTests(Base):
    """Spec 012: a long chat's older part travels as a summary plus an outline of its steps."""
    READ_STEP = {"role": "tool", "tool_name": "read_file", "ok": True}

    def ask(self, **extra):
        return dict({"model": "m", "messages": [{"role": "user", "content": "and now?"}], "tools": True}, **extra)

    def test_the_summary_goes_into_the_instructions(self):
        self.allow(read=True, web=True)
        payload = server.chat_payload(self.ask(summary={"text": "- The user is called Mo.", "outline": []}))
        self.assertIn("- The user is called Mo.", payload["messages"][0]["content"])
        self.assertIn("you no longer see them", payload["messages"][0]["content"])
        self.allow()  # no tools: the plain prompt carries it too
        payload = server.chat_payload(self.ask(summary={"text": "- Mo.", "outline": []}))
        self.assertIn("- Mo.", payload["messages"][0]["content"])
        self.assertEqual([m["role"] for m in payload["messages"]], ["system", "user"])

    def test_steps_before_the_summary_still_count_for_privacy(self):
        self.allow(read=True, web=True)
        plain = server.chat_payload(self.ask())["messages"][0]["content"]
        self.assertNotIn("runs the step only if they allow it", plain)
        summarised = server.chat_payload(self.ask(summary={"text": "x", "outline": [self.READ_STEP]}))
        self.assertIn("runs the step only if they allow it", summarised["messages"][0]["content"])
        server._sizes.pop("m")  # now "m" counts as a cloud model: a chat that read files stays on this PC
        server._sizes["local"] = 5 * 1024 ** 3  # another model is listed, so the list is not asked for again
        t.update_settings({"cloud_on": True})
        with self.assertRaises(server.Refused):
            server.chat_payload(self.ask(summary={"text": "x", "outline": [self.READ_STEP]}))

    def test_a_bad_summary_is_ignored(self):
        for bad in ("text", 5, {"text": 7, "outline": "no"}, {"outline": [1, "x", {"role": "system"}]}):
            self.assertEqual(server.earlier_part(bad)["outline"], [])
        long = server.earlier_part({"text": "y" * 20000, "outline": [dict(self.READ_STEP, extra="z")]})
        self.assertEqual(len(long["text"]), server.SUMMARY_CHARS)
        self.assertNotIn("extra", long["outline"][0])

    def test_saved_chats_keep_a_valid_summary_only(self):
        msgs = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}, {"role": "user", "content": "c"}]
        kept = server.clean_chat("c1", {"messages": msgs, "summary": {"text": " s ", "upto": 2}})
        self.assertEqual(kept["summary"], {"text": "s", "upto": 2})
        for bad in ({"text": "s", "upto": 9}, {"text": "", "upto": 1}, {"text": "s", "upto": True}, "s"):
            self.assertNotIn("summary", server.clean_chat("c1", {"messages": msgs, "summary": bad}))
        self.assertNotIn("summary", server.clean_chat("c1", {"messages": msgs}))  # old chats stay as they were

    def test_saved_chats_keep_their_chapters_only_when_they_fit(self):
        # spec 040: each summary a newer one replaced, with the messages it was the first to cover
        msgs = [{"role": "user", "content": str(i)} for i in range(30)]
        chapters = [{"text": " S1 ", "from": 0, "upto": 10}, {"text": "S2", "from": 10, "upto": 20}]
        kept = server.clean_chat("c1", {"messages": msgs, "summary": {"text": "S3", "upto": 25}, "chapters": chapters})
        self.assertEqual(kept["chapters"], [{"text": "S1", "from": 0, "upto": 10}, {"text": "S2", "from": 10, "upto": 20}])
        long = server.clean_chat("c1", {"messages": msgs, "summary": {"text": "S3", "upto": 25},
                                        "chapters": [{"text": "x" * (server.SUMMARY_CHARS + 50), "from": 0, "upto": 10}]})
        self.assertEqual(len(long["chapters"][0]["text"]), server.SUMMARY_CHARS)
        bad_lists = [
            [{"text": "S1", "from": 0, "upto": 10}, {"text": "S2", "from": 5, "upto": 20}],   # overlaps
            [{"text": "S1", "from": 0, "upto": 10}, {"text": "S2", "from": 12, "upto": 20}],  # a gap
            [{"text": "S1", "from": 0, "upto": 26}],                                          # past the summary
            [{"text": "S1", "from": 3, "upto": 3}],                                           # covers nothing
            [{"text": "", "from": 0, "upto": 10}], [{"text": "S1", "from": 0, "upto": True}],
            [{"text": "S1", "from": -1, "upto": 10}], ["S1"], "S1", [{"text": 5, "from": 0, "upto": 10}],
        ]
        for bad in bad_lists:
            out = server.clean_chat("c1", {"messages": msgs, "summary": {"text": "S3", "upto": 25}, "chapters": bad})
            self.assertNotIn("chapters", out, bad)  # dropped whole; the save itself goes on
            self.assertEqual(out["summary"], {"text": "S3", "upto": 25})
        no_summary = server.clean_chat("c1", {"messages": msgs, "chapters": chapters})
        self.assertNotIn("chapters", no_summary)
        many = [{"text": f"S{i}", "from": i, "upto": i + 1} for i in range(server.MAX_CHAPTERS + 5)]
        msgs = [{"role": "user", "content": str(i)} for i in range(server.MAX_CHAPTERS + 10)]
        out = server.clean_chat("c1", {"messages": msgs, "summary": {"text": "S", "upto": server.MAX_CHAPTERS + 8},
                                       "chapters": many})
        self.assertEqual(len(out["chapters"]), server.MAX_CHAPTERS)
        self.assertEqual(out["chapters"][-1]["text"], f"S{server.MAX_CHAPTERS + 4}", "the newest are kept")

    def test_compact_uses_a_model_on_this_pc(self):
        t.save_settings({"model_roles": {"everyday": "m"}})
        sent = {}

        def fake(path, payload=None, timeout=5.0):
            if path != "api/chat":
                return {"models": []}  # the look at what is loaded, before the summary is asked for
            sent.update(payload)
            return {"message": {"content": "- summary"}}
        with mock.patch.object(server, "ollama", fake), mock.patch.object(server, "capabilities", lambda *a: ["thinking"]):
            res = server.compact({"model": "kimi:cloud", "summary": "- before",
                                  "messages": [{"role": "user", "content": "hello"},
                                               {"role": "tool", "tool_name": "read_file", "content": "x" * 5000}]})
        self.assertEqual(res, {"summary": "- summary", "model": "m"})
        self.assertEqual(sent["model"], "m")  # never the cloud
        self.assertIs(sent["think"], False)
        text = sent["messages"][1]["content"]
        self.assertIn("- before", text)
        self.assertIn("User: hello", text)
        self.assertLess(len(text), 2500)  # tool results are cut
        self.assertIn("error", server.compact({"messages": []}))
