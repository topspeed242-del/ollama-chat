"""Tests for model roles and Auto routing (models.py) and for keeping one chat model in memory (server.py).

Run from the app folder:  python -m unittest discover -s tests
Ollama is faked; nothing is loaded or unloaded for real.
"""
import os
import secrets
import shutil
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402
import models  # noqa: E402
import server  # noqa: E402

ROLES = {"everyday": "gemma", "coder": "laguna", "thinker": "qwen"}
ALL = ["qwen", "laguna", "gemma"]

CODE = [
    "Write a Python function that removes duplicates from a list",
    "Why does this JavaScript throw an exception? ```js\nfoo()\n```",
    "Fix the bug in my script, it crashes on line 12",
    "Give me a SQL query for orders per branch last month",
    "How do I write a regex that matches a phone number?",
    "Refactor this class so the method is shorter",
    "I need an Excel formula that sums column B when A is Amman",
    "What does this error mean in main.py?",
    "اكتب لي كود بايثون يقرأ ملف اكسل",
    "عندي خطأ في السكربت، ممكن تساعدني في البرمجة؟",
]
THINK = [
    "Think hard about whether we should open a second shift",
    "Think carefully: which of these two suppliers is the better choice?",
    "Give me the pros and cons of moving the team to four-day weeks",
    "Reason step by step through why response times went up in July",
    "I need a deep analysis of our refund complaints",
    "What are the trade-offs between hiring two agents and adding a chatbot?",
    "Analyze this carefully and find the root cause",
    "فكر بعمق في أفضل طريقة لتوزيع الورديات",
    "أريد تحليل عميق لأسباب تأخر الردود",
    "ما هي إيجابيات وسلبيات فتح فرع جديد؟",
]
EVERYDAY = [
    "Translate this message to Arabic: thank you for your patience",
    "Summarize this text in three points",
    "What is the capital of Jordan?",
    "Write a polite reply to a shop asking about a late order",
    "Explain what specialty coffee means in simple words",
    "What does our framework say about scenario S17?",
    "Make this email shorter and friendlier",
    "ترجم هذه الرسالة إلى الإنجليزية",
    "اكتب رد مهذب على متجر يسأل عن طلب متأخر",
    "ما هي فحوصات المتاجر الأسبوعية عندنا؟",
]


class AutoTests(unittest.TestCase):
    def roles_for(self, messages, current=""):
        return [models.pick(m, current, ROLES, ALL)[1] for m in messages]

    def test_thirty_sample_messages(self):
        got = self.roles_for(CODE) + self.roles_for(THINK) + self.roles_for(EVERYDAY)
        want = ["coder"] * 10 + ["thinker"] * 10 + ["everyday"] * 10
        wrong = [(m, g) for m, g, w in zip(CODE + THINK + EVERYDAY, got, want) if g != w]
        self.assertLessEqual(len(wrong), 3, wrong)  # SC-001: at least 27 of 30
        self.assertEqual(self.roles_for(EVERYDAY), ["everyday"] * 10)  # a plain question never gets a slow model

    def test_short_follow_up_stays_with_the_model_that_answered(self):
        self.assertEqual(models.pick("make it shorter", "laguna", ROLES, ALL), ("laguna", "coder"))
        self.assertEqual(models.pick("and what about option B?", "qwen", ROLES, ALL), ("qwen", "thinker"))
        self.assertEqual(models.pick("make it shorter", "gemma", ROLES, ALL), ("gemma", "everyday"))
        long_new_topic = "Now something else entirely: " + "please translate this long paragraph for the shop owner " * 4
        self.assertEqual(models.pick(long_new_topic, "laguna", ROLES, ALL)[1], "everyday")
        self.assertEqual(models.pick("think hard about this design", "laguna", ROLES, ALL)[1], "thinker")

    def test_missing_models_fall_back_to_everyday(self):
        self.assertEqual(models.pick(CODE[0], "", ROLES, ["gemma"]), ("gemma", "everyday"))
        self.assertEqual(models.pick(THINK[0], "", ROLES, ["gemma", "laguna"]), ("gemma", "everyday"))
        self.assertEqual(models.pick("hello", "", {}, ["other"]), ("other", ""))
        self.assertEqual(models.pick("hello", "", {}, []), ("", ""))

    def test_roles_labels_and_context(self):
        self.assertEqual(models.role_of("laguna", ROLES), "coder")
        self.assertEqual(models.label_of("qwen", ROLES), "Big thinker")
        self.assertEqual(models.label_of("unknown", ROLES), "")
        self.assertEqual(models.available(ROLES, ["gemma", "qwen"]), {"everyday": "gemma", "thinker": "qwen"})
        self.assertEqual(models.context_for(7_200_000_000), models.DEFAULT_CTX)
        self.assertEqual(models.context_for(None), models.DEFAULT_CTX)
        self.assertEqual(models.context_for(18_000_000_000), models.BIG_MODEL_CTX)
        # measured 3 Dec 2026 with Ollama's memory-saving settings on: all 100% on the graphics card
        # bonsai: 49152 until 12 Dec 2026, 72K since its picture reader runs on the processor (spec 037);
        # 49152 again since 17 Dec 2026: with 1,536 MiB of the card kept free, 72K no longer fits whole
        self.assertEqual(models.context_for(8_300_000_000, "bonsai-2:27b"), 49152)
        self.assertEqual(models.context_for(6_600_000_000, "mimo-v2.6:9b"), 65536)
        self.assertEqual(models.context_for(7_200_000_000, "gemma4:12b-it-qat"), 65536)  # 32768 until 10 Dec 2026
        # a model larger than the card with a room of its own (measured 11 Dec 2026); another such model gets 16K
        self.assertEqual(models.context_for(30_000_000_000, "qwen4-uncensored:35b"), 65536)
        self.assertEqual(models.context_for(30_000_000_000, "some-other:35b"), models.BIG_MODEL_CTX)

    def test_the_slim_coder_gets_the_room_and_batch_it_was_tested_with(self):
        # 13 Dec 2026: the Coder is qwen4-slim-160, Qwen4 with 160 of its 256 experts per layer (E:\Ollama\slim,
        # report.md). It passed its checks at 64K with a read batch of 4096, like the original. The page and
        # settings use Ollama's listed name, "qwen4-slim-160:latest"; the bare name must get the same.
        for name in ("qwen4-slim-160:latest", "qwen4-slim-160"):
            self.assertEqual(models.context_for(24_626_508_032, name), 65536, name)
            self.assertEqual(models.batch_for(name), 4096, name)


class ServerModelTests(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        os.makedirs(self.root)
        server.configure(8799, self.root)
        t.save_settings({"access": {}, "default_model": "gemma", "model_roles": ROLES})
        self.calls = []
        self.loaded = ["gemma", "bge", "qwen"]

        def fake_ollama(path, payload=None, timeout=5.0):
            self.calls.append((path, payload))
            if path == "api/version":
                return {"version": "test"}
            if path == "api/tags":
                return {"models": [{"name": n, "size": s, "digest": n} for n, s in
                                   (("qwen", 18e9), ("laguna", 20e9), ("bge", 1.2e9), ("gemma", 7.2e9))]}
            if path == "api/ps":
                return {"models": [{"name": n, "digest": n, "context_length": 16384} for n in self.loaded]}
            return {}

        caps = {"bge": ["embedding"], "laguna": ["completion", "tools", "thinking"]}
        for target, replacement in (("ollama", fake_ollama),
                                    ("capabilities", lambda name, key: caps.get(name, ["completion", "tools", "vision"]))):
            patcher = mock.patch.object(server, target, side_effect=replacement)
            patcher.start()
            self.addCleanup(patcher.stop)
        server._sizes.clear()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        server._sizes.clear()
        server.configure(8770, server.APP_DIR)

    def test_status_names_the_roles_and_hides_the_search_model(self):
        st = server.status()
        self.assertEqual([m["name"] for m in st["models"]], ["qwen", "laguna", "gemma"])
        self.assertEqual({m["name"]: m["label"] for m in st["models"]},
                         {"qwen": "Big thinker", "laguna": "Coder", "gemma": "Everyday"})
        self.assertEqual(st["default"], "gemma")  # not the newest or the largest
        self.assertTrue(st["auto"])
        self.assertFalse(next(m for m in st["models"] if m["name"] == "laguna")["vision"])
        # the room each model gets, for the memory bar
        self.assertEqual({m["name"]: m["ctx"] for m in st["models"]},
                         {"qwen": models.BIG_MODEL_CTX, "laguna": models.BIG_MODEL_CTX, "gemma": models.DEFAULT_CTX})

    def test_only_one_chat_model_stays_loaded(self):
        server.free_other_models("laguna")
        unloaded = [p["model"] for path, p in self.calls if path == "api/generate"]
        self.assertEqual(sorted(unloaded), ["gemma", "qwen"])  # the search model "bge" is left alone
        self.assertTrue(all(p["keep_alive"] == 0 for path, p in self.calls if path == "api/generate"))
        self.calls.clear()
        self.loaded = ["gemma", "bge"]
        server.free_other_models("gemma")
        self.assertEqual([c for c in self.calls if c[0] == "api/generate"], [])

    def test_context_follows_the_model_size(self):
        server.status()
        ask = {"messages": [{"role": "user", "content": "hi"}]}
        self.assertEqual(server.chat_payload(dict(ask, model="gemma"))["options"]["num_ctx"], models.DEFAULT_CTX)
        self.assertEqual(server.chat_payload(dict(ask, model="qwen"))["options"]["num_ctx"], models.BIG_MODEL_CTX)

    def test_saved_reply_remembers_its_model(self):
        chat = server.clean_chat("abcdef12", {"messages": [
            {"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello", "model": "laguna"}]})
        self.assertEqual(chat["messages"][1]["model"], "laguna")

    def test_saved_chat_keeps_how_full_its_memory_is(self):
        msgs = {"messages": [{"role": "user", "content": "hi"}]}
        self.assertEqual(server.clean_chat("abcdef12", dict(msgs, used=5120))["used"], 5120)
        for bad in (-1, 0, True, "9", 1.5, 10**9):
            self.assertNotIn("used", server.clean_chat("abcdef12", dict(msgs, used=bad)), bad)




class KeepTests(unittest.TestCase):  # spec 029
    def test_a_model_larger_than_the_card_stays_longer(self):
        self.assertEqual(models.keep_minutes(30 * 1024 ** 3), models.BIG_KEEP_MINUTES)
        self.assertEqual(models.keep_minutes(7 * 1024 ** 3), models.KEEP_MINUTES)
        self.assertEqual(models.keep_minutes(None), models.KEEP_MINUTES)


if __name__ == "__main__":
    unittest.main()
