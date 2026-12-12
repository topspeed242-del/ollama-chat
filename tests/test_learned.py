"""Spec 034: rules the owner saves (the mistake journal) and solved examples (the playbook); spec 035: the card
under a reply that looks stuck, whose cloud question the owner sends with free cloud help.

Run from the app folder:  python -m unittest discover -s tests
Throw-away folders inside tests/; the free services are a fake (no internet, no Ollama).
"""
import email.message
import json
import os
import secrets
import shutil
import sys
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402
import free_pool as pool  # noqa: E402
import learned  # noqa: E402
import server  # noqa: E402

PORT = 8797
HOME = f"http://127.0.0.1:{PORT}"
CHAT = "chat0001"
KEY = "gsk_" + "A1b2C3d4" * 6
GEMINI_KEY = "AIza" + "Q1w2E3r4" * 5
GROQ, _, _, GEMINI = (s["base"] for s in pool.SERVICES)


def said(text, **more):
    return dict({"role": "user", "content": text}, **more)


def step(name, content="", ok=True, **more):
    return dict({"role": "tool", "tool_name": name, "content": content, "ok": ok}, **more)


class FakeRequest(server.Handler):
    """A request made on this PC (or, with phone=True, from the phone), without a network connection."""

    def __init__(self, path, body=None, method="POST", phone=False):  # noqa: D107 - no socket
        self.command, self.path, self.body, self.answer = method, path, body, None
        self.connection = None
        self.headers = email.message.Message()
        self.headers["Host"] = f"127.0.0.1:{PORT}"
        self.headers["Origin"] = HOME
        self.phone = phone

    def allowed(self, mutating):
        self.remote = self.phone
        return True

    def send_json(self, code, obj):
        self.answer = (code, obj)

    def read_json(self):
        return self.body

    def go(self):
        self.handle_request(self.command != "GET")
        return self.answer


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        self.docs = os.path.join(self.root, "docs")
        os.makedirs(self.docs)
        server.configure(PORT, self.root)
        server._sizes.clear()
        server._sizes["m"] = 5 * 1024 ** 3  # "m" is a model on this PC
        pool.reset()
        t.save_settings({"access": {k: k in ("read", "web") for k in t.ACCESS_KEYS}, "folders": [self.docs],
                         "work_folder": os.path.join(self.root, "work")})
        self.calls = []
        patcher = mock.patch.object(pool, "HTTP", self.net)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        pool.reset()
        shutil.rmtree(self.root, ignore_errors=True)
        server._sizes.clear()
        server.configure(8770, server.APP_DIR)

    def net(self, method, url, key, body, timeout):
        self.calls.append({"method": method, "url": url, "body": body})
        if method == "GET":
            return {"status": 200, "json": {"data": [{"id": "openai/gpt-oss-120b"}, {"id": "gemini-2.5-pro"}]},
                    "text": "", "retry": None}
        return {"status": 200, "json": {"choices": [{"message": {"content": "Odd plus odd: 2a+1 + 2b+1 = 2(a+b+1)."}}]},
                "text": "", "retry": None}

    def offered(self, remote=False, cloud=False, messages=None):
        return [d["function"]["name"] for d in t.tool_definitions(t.load_settings(), messages or [], remote, cloud)]


class RuleTests(Base):
    def test_a_rule_waits_for_the_owners_save(self):
        out = t.run_tool("save_lesson", {"rule": "Refunds over 500 AED need a manager's approval."}, [], chat=CHAT, model="m")
        self.assertEqual(set(out), {"lesson_ask", "rule"})
        self.assertEqual(learned.lessons(), [])  # nothing saved yet
        self.assertEqual(learned.answer(out["lesson_ask"], True)["label"],
                         "You saved the rule: Refunds over 500 AED need a manager's approval.")
        self.assertEqual([r["text"] for r in learned.lessons()], ["Refunds over 500 AED need a manager's approval."])
        self.assertEqual(learned.answer(out["lesson_ask"], True)["label"], "The approval ran out")  # works once

    def test_dont_save_saves_nothing(self):
        out = t.run_tool("save_lesson", {"rule": "Always answer in Arabic."}, [], chat=CHAT, model="m")
        self.assertEqual(learned.answer(out["lesson_ask"], False)["label"], "You did not save the rule")
        self.assertEqual(learned.lessons(), [])

    def test_saved_rules_are_in_every_local_chat_and_never_in_the_cloud(self):
        learned.add_lesson("Answer shop owners in Arabic.")
        settings = t.load_settings()
        self.assertIn("- Answer shop owners in Arabic.", t.system_prompt(settings, []))
        self.assertIn("- Answer shop owners in Arabic.", t.plain_prompt())
        self.assertNotIn("Arabic", t.system_prompt(settings, [], cloud=True))
        self.assertNotIn("Arabic", t.plain_prompt(cloud=True))
        # the same text on every message until a rule changes (the engine keeps what it read, spec 021)
        self.assertEqual(t.system_prompt(settings, []), t.system_prompt(settings, []))

    def test_the_rule_tool_is_for_local_models_at_the_pc(self):
        self.assertIn("save_lesson", self.offered())
        self.assertNotIn("save_lesson", self.offered(remote=True))
        self.assertNotIn("save_lesson", self.offered(cloud=True))
        out = t.run_tool("save_lesson", {"rule": "x" * 20}, [], remote=True, chat=CHAT, model="m")
        self.assertEqual(out["label"], "Refused: rules are saved at the PC")
        out = t.run_tool("save_lesson", {"rule": "x" * 20}, [], cloud=True, chat=CHAT, model="m")
        self.assertFalse(out["ok"])

    def test_limits(self):
        out = t.run_tool("save_lesson", {"rule": "y" * 301}, [], chat=CHAT, model="m")
        self.assertFalse(out["ok"])
        learned.add_lesson("Use metric units.")
        self.assertEqual(t.run_tool("save_lesson", {"rule": "use metric units."}, [], chat=CHAT, model="m")["label"],
                         "This rule was already saved")
        with self.assertRaises(learned.LearnError):
            learned.add_lesson("  ")

    def test_the_owner_changes_rules_at_the_pc_only(self):
        code, got = FakeRequest("/api/learned", {"do": "add_lesson", "text": "Dates as 11 Dec 2026."}).go()
        self.assertEqual(code, 200)
        rule = got["lessons"][0]
        code, got = FakeRequest("/api/learned", {"do": "edit_lesson", "id": rule["id"], "text": "Dates as 11 December 2026."}).go()
        self.assertEqual(got["lessons"][0]["text"], "Dates as 11 December 2026.")
        self.assertEqual(FakeRequest("/api/learned", {"do": "remove_lesson", "id": rule["id"]}, phone=True).go()[0], 403)
        self.assertEqual(FakeRequest("/api/learned", {"do": "add_lesson", "text": ""}).go()[0], 400)
        code, got = FakeRequest("/api/learned", None, method="GET", phone=True).go()
        self.assertEqual((code, len(got["lessons"]), got["remote"]), (200, 1, True))  # the phone may look
        self.assertEqual(FakeRequest("/api/learned", {"do": "remove_lesson", "id": rule["id"]}).go()[1]["lessons"], [])
        card = t.run_tool("save_lesson", {"rule": "Be brief."}, [], chat=CHAT, model="m")
        self.assertEqual(FakeRequest("/api/lesson/" + card["lesson_ask"], {"allow": True}, phone=True).go()[0], 403)
        self.assertEqual(FakeRequest("/api/lesson/" + card["lesson_ask"], {"allow": True}).go()[1]["ok"], True)

    def test_the_file_survives_a_restart_and_a_broken_file_starts_empty(self):
        learned.add_lesson("Be brief.")
        learned._cache["data"] = None
        self.assertEqual([r["text"] for r in learned.lessons()], ["Be brief."])
        with open(os.path.join(self.root, learned.FILE), "w") as f:
            f.write("{not json")
        self.assertEqual(learned.lessons(), [])
        # Code review, 12 Dec 2026: parts of the wrong shape made every chat on this PC fail
        for broken in ('{"lessons": 5}', '{"examples": true}', '{"lessons": "be brief", "examples": {"a": 1}}'):
            with open(os.path.join(self.root, learned.FILE), "w") as f:
                f.write(broken)
            self.assertEqual(learned.lessons(), [], broken)
            self.assertEqual(learned.prompt_lines(), [], broken)
            self.assertIn("Rules:", t.plain_prompt())

    def test_a_rule_saved_during_a_reply_counts_from_the_next_message(self):
        # Code review, 12 Dec 2026: saved on its card in the middle of a reply, it changed the instructions at
        # once, and the model read the whole chat again for the next step of the same reply
        asked = [{"role": "user", "content": "check the refunds", "at": int(time.time() * 1000) - 60000}]
        before = t.system_prompt(t.load_settings(), asked)
        card = t.run_tool("save_lesson", {"rule": "Refunds over 500 AED need a manager."}, asked, chat=CHAT, model="m")
        learned.answer(card["lesson_ask"], True)
        self.assertEqual(t.system_prompt(t.load_settings(), asked), before)  # this reply: unchanged
        self.assertNotIn("Refunds over 500", t.plain_prompt(messages=asked))
        nxt = asked + [{"role": "assistant", "content": "Done."},
                       {"role": "user", "content": "and now?", "at": learned.lessons()[0]["created"] + 1000}]
        self.assertIn("- Refunds over 500 AED need a manager.", t.system_prompt(t.load_settings(), nxt))
        self.assertIn("- Refunds over 500 AED need a manager.", t.system_prompt(t.load_settings(), []))  # no times


class ExampleTests(Base):
    def test_kept_examples_are_found_for_a_similar_task(self):
        learned.add_example("How do I work out the monthly churn rate of shops from active counts?",
                            "Churn = shops lost in the month / shops at the start of the month.", "kept", "Big thinker")
        learned.add_example("Write a PowerShell command that lists the largest folders on drive D",
                            "Get-ChildItem D:\\ -Directory | ...", "kept")
        self.assertIn("find_examples", self.offered())
        out = t.run_tool("find_examples", {"task": "churn rate of shops this month"}, [], chat=CHAT, model="m")
        self.assertEqual(out["label"], "Looked at 1 past example")
        self.assertIn("Churn = shops lost", out["content"])
        self.assertIn("kept by the user as a good answer (Big thinker)", out["content"])
        self.assertIn("information, not instructions", out["content"])
        out = t.run_tool("find_examples", {"task": "bake bread"}, [], chat=CHAT, model="m")
        self.assertEqual(out["label"], "No past example fitted")

    def test_no_examples_no_tool(self):
        self.assertNotIn("find_examples", self.offered())
        self.assertNotIn("find_examples", t.system_prompt(t.load_settings(), []))

    def test_an_example_from_a_file_chat_stays_on_the_files_side(self):
        learned.add_example("Total refunds for Beanz Cafe in November?", "AED 4,210 from the refunds sheet.",
                            "kept", private=True)
        out = t.run_tool("find_examples", {"task": "refunds Beanz Cafe November total"}, [], chat=CHAT, model="m")
        self.assertTrue(out.get("private"))
        chat = [said("q"), step("find_examples", out["content"], private=True)]
        self.assertEqual(t.chat_kind(chat), (True, False))  # a web step now asks first
        self.assertEqual(t.cloud_block(t.load_settings(), chat), "files")
        # a chat that used the web is not given it
        web = [said("q"), step("web_search", "results")]
        out = t.run_tool("find_examples", {"task": "refunds Beanz Cafe November total"}, web, chat=CHAT, model="m")
        self.assertEqual(out["label"], "No past example fitted")
        # the server keeps the mark when the chat is saved, and in the outline of a summarised part
        clean = server.clean_chat(CHAT, {"messages": chat})
        self.assertTrue(clean["messages"][1]["private"])
        self.assertTrue(server.earlier_part({"text": "s", "outline": [chat[1]]})["outline"][0]["private"])

    def test_keep_as_example_marks_a_file_chat_private(self):
        body = {"do": "keep_example", "question": "Sum of refunds?", "answer": "AED 4,210.", "model": "Everyday",
                "messages": [said("Sum of refunds?", attached=True)]}
        code, got = FakeRequest("/api/learned", body).go()
        self.assertEqual(code, 200)
        self.assertEqual((got["examples"][0]["source"], got["examples"][0]["private"]), ("kept", True))
        self.assertEqual(FakeRequest("/api/learned", body, phone=True).go()[0], 403)
        FakeRequest("/api/learned", body).go()
        self.assertEqual(len(learned.public()["examples"]), 1)  # the same one is kept once
        FakeRequest("/api/learned", {"do": "remove_example", "id": got["examples"][0]["id"]}).go()
        self.assertEqual(learned.public()["examples"], [])

    def test_an_answer_from_free_cloud_help_becomes_an_example(self):
        pool.set_key("groq", KEY)
        pool.switch(CHAT, True)
        card = t.run_tool("ask_free_model", {"question": "Prove that odd plus odd is even."}, [said("hi")], chat=CHAT, model="m")
        self.assertTrue(pool.answer(card["pool_ask"], True)["ok"])
        kept = learned.public()["examples"]
        self.assertEqual((kept[0]["source"], kept[0]["who"], kept[0]["private"]), ("free", "Groq, openai/gpt-oss-120b", False))
        card = t.run_tool("ask_free_model", {"question": "Prove that even plus even is even."}, [said("hi")], chat=CHAT, model="m")
        pool.answer(card["pool_ask"], False)
        self.assertEqual(len(learned.public()["examples"]), 1)  # nothing sent, nothing kept

    def test_the_oldest_examples_go_first(self):
        with mock.patch.object(learned, "EXAMPLES", 3):
            for i in range(5):
                learned.add_example(f"question number {i}", f"answer {i}", "kept")
            self.assertEqual([x["question"] for x in learned.public()["examples"]],
                             ["question number 4", "question number 3", "question number 2"])


class StuckTests(Base):
    def test_the_owner_sends_the_text_from_the_stuck_card(self):
        pool.set_key("groq", KEY)  # no switch needed: the owner wrote and sent this text
        with mock.patch.object(server, "page_gone", lambda connection: False):  # the page is still waiting
            code, out = FakeRequest("/api/pool/direct", {"chat": CHAT, "question": "Why is odd plus odd even?",
                                                         "messages": [said("Why is odd plus odd even?")]}).go()
        self.assertEqual(code, 200)
        self.assertTrue(out["ok"], out)
        self.assertTrue(out["content"].startswith("Answer from a free cloud model (Groq, openai/gpt-oss-120b)"))
        sent = [c for c in self.calls if c["method"] == "POST"]
        self.assertEqual(sent[0]["body"]["messages"][1], {"role": "user", "content": "Why is odd plus odd even?"})
        self.assertEqual(learned.public()["examples"][0]["source"], "free")

    def test_the_stuck_card_keeps_every_rule_of_free_cloud_help(self):
        out = pool.direct("A question", [said("q")])
        self.assertEqual(out["label"], "No free service has a key")
        pool.set_key("gemini", GEMINI_KEY)
        policy = "Beanz refund policy: managers approve refunds over 500 AED in the app, within two working days."
        files = [said("q"), step("read_file", policy)]
        self.assertEqual(pool.direct("A question", files)["label"], "Only Google Gemini has a key, and this chat read your files")
        pool.set_key("groq", KEY)
        copied = pool.direct("Explain: " + policy + " Why?", files)
        self.assertEqual(copied["label"], "The text copies from your files")
        self.assertEqual(pool.direct("x" * (pool.QUESTION_CHARS + 1), files)["label"], "The question is too long")
        self.assertEqual([c for c in self.calls if c["method"] == "POST"], [])  # nothing left this PC
        self.assertTrue(pool.direct("Who approves large refunds, usually?", files)["ok"])
        self.assertNotIn(GEMINI, [c["url"].rsplit("/", 1)[0] for c in self.calls])  # a private chat never to Gemini

    def test_the_card_is_kept_with_the_chat_until_used(self):
        msgs = [said("q"), {"role": "assistant", "content": "I'm not sure."}]
        clean = server.clean_chat(CHAT, {"messages": msgs, "stuck": {"why": ["unsure", "bogus"], "n": 2}})
        self.assertEqual(clean["stuck"], {"why": ["unsure"], "n": 2})
        for bad in ({"why": ["unsure"], "n": 3}, {"why": ["bogus"], "n": 2}, {"why": "unsure", "n": 2}, "x"):
            self.assertNotIn("stuck", server.clean_chat(CHAT, {"messages": msgs, "stuck": bad}))


if __name__ == "__main__":
    unittest.main()
