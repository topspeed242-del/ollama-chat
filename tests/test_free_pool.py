"""Spec 032: free cloud help. One hard question goes to a larger model on a free cloud service, after the owner
presses Send on its card; four services are tried in order.

Run from the app folder:  python -m unittest discover -s tests
Throw-away folders inside tests/; the services are a fake (no internet, no Ollama). The keys are locked with the
real Windows protection (DPAPI), as the app does.
"""
import email.message
import json
import os
import secrets
import shutil
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import access_center  # noqa: E402
import agent_tools as t  # noqa: E402
import free_pool as pool  # noqa: E402
import server  # noqa: E402

PORT = 8799
HOME = f"http://127.0.0.1:{PORT}"
CHAT = "chat0001"
KEY = "gsk_" + "A1b2C3d4" * 6
KEY2 = "csk-" + "z9y8x7w6" * 5
GEMINI_KEY = "AIza" + "Q1w2E3r4" * 5
QUESTION = "Prove that the sum of two odd numbers is always even, in three short steps."
GROQ, CEREBRAS, OPENROUTER, GEMINI = (s["base"] for s in pool.SERVICES)


def said(text, **more):
    return dict({"role": "user", "content": text}, **more)


def step(name, content="", ok=True):
    return {"role": "tool", "tool_name": name, "content": content, "ok": ok}


def reply(text):
    return {"status": 200, "json": {"choices": [{"message": {"role": "assistant", "content": text}}]}, "text": "",
            "retry": None}


def refusal(code, message="", retry=None):
    return {"status": code, "json": {"error": {"message": message}}, "text": "", "retry": retry}


def listing(*names):
    return {"status": 200, "json": {"data": [{"id": n} for n in names]}, "text": "", "retry": None}


class FakeNet:
    """The four services. `answers[(base, model)]` is a list of answers given one by one (the last one stays)."""

    def __init__(self, lists=None, answers=None):
        self.lists = lists or {}
        self.answers = answers or {}
        self.calls = []

    def __call__(self, method, url, key, body, timeout):
        self.calls.append({"method": method, "url": url, "key": key, "body": body})
        base = url.rsplit("/", 1)[0] if url.endswith("/models") else url[:-len("/chat/completions")]
        if method == "GET":
            return self.lists.get(base, refusal(404))
        given = self.answers.get((base, body["model"]), [refusal(404, "no such model")])
        return given.pop(0) if len(given) > 1 else given[0]

    def asked(self):
        return [c for c in self.calls if c["method"] == "POST"]


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        self.docs = os.path.join(self.root, "docs")
        os.makedirs(self.docs)
        server.configure(PORT, self.root)
        server._sizes.clear()
        server._sizes["m"] = 5 * 1024 ** 3  # "m" is a model on this PC
        pool.reset()
        self.allow(read=True)
        self.net = FakeNet()
        patcher = mock.patch.object(pool, "HTTP", self.net)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        pool.reset()
        shutil.rmtree(self.root, ignore_errors=True)
        server._sizes.clear()
        server.configure(8770, server.APP_DIR)

    def allow(self, **on):
        t.save_settings({"access": {k: bool(on.get(k)) for k in t.ACCESS_KEYS}, "folders": [self.docs],
                         "work_folder": os.path.join(self.root, "work")})

    def turn_on(self, *keys):
        for service, key in keys or (("groq", KEY),):
            pool.set_key(service, key)
        self.assertTrue(pool.switch(CHAT, True))

    def tool(self, question=QUESTION, messages=None, cloud=False):
        return t.run_tool("ask_free_model", {"question": question}, messages if messages is not None else [said("hi")],
                          chat=CHAT, model="m", cloud=cloud)


class KeyTests(Base):
    def test_keys_are_locked_on_this_pc_and_never_given_back(self):
        pool.set_key("groq", KEY)
        with open(os.path.join(self.root, pool.KEY_FILE), "rb") as f:
            self.assertNotIn(KEY.encode(), f.read())  # locked with Windows' own protection, not plain text
        page = json.dumps(t.public_settings())
        self.assertNotIn(KEY, page)
        groq = next(s for s in t.public_settings()["pool"]["services"] if s["id"] == "groq")
        self.assertTrue(groq["key"])
        pool.reset()  # a restart: read back from the file
        self.assertEqual(pool._all_keys(), {"groq": KEY})

    def test_a_pasted_key_loses_spaces_and_odd_keys_are_refused(self):
        pool.set_key("cerebras", "  " + KEY2 + "\r\n")
        self.assertEqual(pool._all_keys()["cerebras"], KEY2)
        for bad in ("short", "has a space inside it all", "x" * 500):
            with self.assertRaises(pool.PoolError):
                pool.set_key("groq", bad)
        with self.assertRaises(pool.PoolError):
            pool.set_key("somewhere", KEY)

    def test_removing_the_last_key_turns_it_off_everywhere(self):
        self.turn_on()
        pool.set_key("groq", "")
        self.assertIsNone(pool.state(CHAT))
        self.assertFalse(os.path.exists(os.path.join(self.root, pool.KEY_FILE)))
        self.assertFalse(pool.switch(CHAT, True))

    def test_the_key_routes_are_at_the_pc_only_and_answer_without_the_key(self):
        code, answer = FakeRequest("/api/pool/key", {"service": "groq", "key": KEY}).go()
        self.assertEqual(code, 200)
        self.assertNotIn(KEY, json.dumps(answer))
        self.assertTrue(answer["pool"]["services"][0]["key"])
        phone = mock.patch.object(server.Handler, "allowed", lambda self, mutating: setattr(self, "remote", True) or True)
        with phone:
            for path in ("/api/pool/key", "/api/pool/check"):
                self.assertEqual(FakeRequest(path, {"service": "groq", "key": ""}).go()[0], 403)
        self.assertEqual(pool._all_keys(), {"groq": KEY})
        self.assertEqual(FakeRequest("/api/pool/key", {"service": "groq", "key": "bad key"}).go()[0], 400)

    def test_check_reads_the_model_list_and_sends_no_question(self):
        pool.set_key("groq", KEY)
        self.net.lists[GROQ] = listing("whisper-large-v3", "openai/gpt-oss-20b", "openai/gpt-oss-120b")
        self.assertEqual(pool.check("groq"), {"ok": True, "model": "openai/gpt-oss-120b", "models": 2})
        self.assertEqual(self.net.asked(), [])
        self.net.lists[GROQ] = refusal(401, "Invalid API Key " + KEY)
        out = pool.check("groq")
        self.assertFalse(out["ok"])
        self.assertIn("did not accept the key", out["error"])
        self.assertNotIn(KEY, out["error"])
        self.assertEqual(pool.check("cerebras"), {"ok": False, "error": "No key is saved for Cerebras."})


class SwitchTests(Base):
    def test_it_needs_a_key_and_a_real_chat(self):
        self.assertFalse(pool.switch(CHAT, True))
        pool.set_key("groq", KEY)
        self.assertFalse(pool.switch("../x", True))
        self.assertTrue(pool.switch(CHAT, True))
        self.assertEqual(pool.state(CHAT)["left"], pool.QUESTIONS)
        self.assertIsNone(pool.state("chat0002"))  # on in one chat only

    def test_the_page_turns_it_on_and_off_through_the_settings(self):
        pool.set_key("groq", KEY)
        on = t.update_settings({"pool_chat": {"chat": CHAT, "on": True}})
        self.assertIn(CHAT, on["pool"]["chats"])
        off = t.update_settings({"pool_chat": {"chat": CHAT, "on": False}})
        self.assertEqual(off["pool"]["chats"], {})

    def test_it_turns_itself_off_after_the_hours(self):
        self.turn_on()
        later = pool._now() + pool.HOURS * 3600 + 1
        with mock.patch.object(pool, "_now", return_value=later):
            self.assertIsNone(pool.state(CHAT))
            self.assertEqual(self.tool()["label"], "Refused: free cloud help is off in this chat")

    def test_it_turns_itself_off_after_the_questions(self):
        self.turn_on()
        self.net.lists[GROQ] = listing("openai/gpt-oss-120b")
        self.net.answers[(GROQ, "openai/gpt-oss-120b")] = [reply("Yes.")]
        for n in range(pool.QUESTIONS):
            card = self.tool(messages=[said("question %d" % n)])
            out = pool.answer(card["pool_ask"], True)
            self.assertTrue(out["ok"])
            self.assertEqual(out["left"], pool.QUESTIONS - n - 1)
        self.assertIsNone(pool.state(CHAT))
        names = [d["function"]["name"] for d in t.tool_definitions(t.for_chat(t.load_settings(), CHAT))]
        self.assertNotIn("ask_free_model", names)


class RankTests(unittest.TestCase):
    def rank(self, service, names, **item):
        return pool.rank(pool.BY_ID[service], [dict({"id": n}, **item) for n in names])

    def test_the_largest_general_model_first_and_no_speech_or_guards(self):
        self.assertEqual(self.rank("groq", ["whisper-large-v3", "llama-3.1-8b-instant", "openai/gpt-oss-120b",
                                            "openai/gpt-oss-20b", "meta-llama/llama-guard-4-12b", "playai-tts"]),
                         ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.1-8b-instant"])

    def test_openrouter_only_free_models_and_its_router_last(self):
        data = [{"id": "big/paid-400b", "pricing": {"prompt": "0.000001", "completion": "0.000002"}},
                {"id": "openrouter/free", "pricing": {"prompt": "0", "completion": "0"}},
                {"id": "liquid/lfm-3-1.7b:free"}, {"id": "google/gemma-4-31b-it:free"},
                {"id": "x/picture-maker:free", "architecture": {"output_modalities": ["image"]}}]
        self.assertEqual(pool.rank(pool.BY_ID["openrouter"], data),
                         ["google/gemma-4-31b-it:free", "liquid/lfm-3-1.7b:free", "openrouter/free"])

    def test_gemini_names_lose_their_prefix_and_small_variants_come_last(self):
        self.assertEqual(self.rank("gemini", ["models/gemini-3.1-flash-lite", "models/gemini-embedding-001",
                                              "models/gemini-3-flash", "models/imagen-4"]),
                         ["gemini-3-flash", "gemini-3.1-flash-lite"])

    def test_a_name_that_is_not_a_plain_name_is_left_out(self):
        self.assertEqual(self.rank("groq", ["bad name with spaces", "a" * 300, "ok-model-70b"]), ["ok-model-70b"])


class CopyTests(unittest.TestCase):
    PASSAGE = ("The quarterly audit of the Dubai Marina branch found three late refunds and one missing "
               "temperature log for the cold room.")

    def test_a_copied_passage_is_found_whatever_its_spaces_and_capitals(self):
        question = "Please check this:   " + self.PASSAGE.upper().replace(" ", "  ") + " What should be done first?"
        self.assertTrue(pool.copied(question, ["Notes.\n" + self.PASSAGE + "\nEnd."]))

    def test_a_short_shared_piece_is_not_a_copy(self):
        piece = self.PASSAGE[:pool.COPY_RUN - 5]
        self.assertEqual(pool.copied("About this: " + piece + " - is that normal for shops in general?",
                                     [self.PASSAGE]), "")
        self.assertEqual(pool.copied(QUESTION, [self.PASSAGE]), "")

    def test_what_counts_as_read_on_this_pc(self):
        texts = pool.read_here([said("hi", read=["attached text"]), step("read_file", "file text"),
                                step("ask_helper", "helper report"), step("run_command", "command output"),
                                step("web_search", "web results"), step("ask_user", "The user answered: yes"),
                                step("ask_free_model", "outside answer")])
        self.assertEqual(texts, ["attached text", "file text", "helper report", "command output"])


class CardTests(Base):
    def test_off_in_this_chat_nothing_is_offered_or_sent(self):
        pool.set_key("groq", KEY)
        self.assertEqual(self.tool()["label"], "Refused: free cloud help is off in this chat")
        names = [d["function"]["name"] for d in t.tool_definitions(t.for_chat(t.load_settings(), CHAT))]
        self.assertNotIn("ask_free_model", names)
        self.assertEqual(self.net.calls, [])

    def test_the_card_shows_the_exact_question_and_sends_nothing_yet(self):
        self.turn_on(("groq", KEY), ("cerebras", KEY2))
        card = self.tool()
        self.assertRegex(card["pool_ask"], r"^[0-9a-f]{32}$")
        self.assertEqual(card["sends"], QUESTION)
        self.assertEqual(card["to"], ["Groq", "Cerebras"])
        self.assertEqual(card["left"], pool.QUESTIONS)
        self.assertEqual(self.net.calls, [])

    def test_a_question_that_copies_from_a_file_is_refused_before_any_card(self):
        self.turn_on()
        read = step("read_file", "Notes:\n" + CopyTests.PASSAGE)
        out = self.tool("Is this serious? " + CopyTests.PASSAGE, messages=[said("check my notes"), read])
        self.assertEqual(out["label"], "Refused: the question copied from your files")
        self.assertNotIn("pool_ask", out)
        self.assertEqual(pool._asks, {})
        fine = self.tool("A shop log shows three late refunds in one quarter. Is that a sign of a process problem?",
                         messages=[said("check my notes"), read])
        self.assertIn("pool_ask", fine)

    def test_too_long_too_many_and_cloud_leads_are_refused(self):
        self.turn_on()
        self.assertEqual(self.tool("x" * (pool.QUESTION_CHARS + 1))["label"], "Refused: the question was too long")
        twice = [said("hard one"), step("ask_free_model", "a"), step("ask_free_model", "b")]
        self.assertEqual(self.tool(messages=twice)["label"], "Refused: enough questions for one message")
        self.assertIn("pool_ask", self.tool(messages=twice + [said("next one")]))
        self.assertFalse(self.tool(cloud=True)["ok"])
        names = [d["function"]["name"] for d in t.tool_definitions(t.for_chat(t.load_settings(), CHAT), cloud=True)]
        self.assertNotIn("ask_free_model", names)

    def test_a_chat_with_private_material_never_goes_to_gemini(self):
        self.turn_on(("gemini", GEMINI_KEY))
        private = [said("read it"), step("read_file", "x")]
        self.assertEqual(self.tool(messages=private)["label"], "Refused: only Google Gemini has a key, and this chat read your files")
        self.assertEqual(self.tool(messages=[said("hi", attached=True)])["label"],
                         "Refused: only Google Gemini has a key, and this chat read your files")
        self.assertEqual(self.tool()["to"], ["Google Gemini"])  # a plain chat may use it
        # Code review, 12 Dec 2026: a command's output, a picture and a stopped command's output count too
        for messages in ([said("read it"), step("run_command", "salary 9,000 AED")],
                         [said("what is this?", images=True)],
                         [said("go"), step("run_command", "Stopped. Output so far: salary 9,000", ok=False)],
                         [said("disk?"), step("pc_info", "PC name DESKTOP-1")]):
            self.assertEqual(self.tool(messages=messages)["label"],
                             "Refused: only Google Gemini has a key, and this chat read your files", messages)
        self.assertEqual(self.tool(messages=[said("go"), step("run_command", "refused", ok=False)])["to"],
                         ["Google Gemini"])  # a refused command brought nothing into the chat
        pool.set_key("groq", KEY)
        self.assertEqual(self.tool(messages=private)["to"], ["Groq"])

    def test_the_card_count_goes_on_across_notes_of_the_same_task(self):
        # Code review, 12 Dec 2026: a message written while the model worked (spec 024) or the note to carry on
        # (spec 025) started the count of 2 cards again
        self.turn_on()
        twice = [said("hard one"), step("ask_free_model", "a"), said("also this", mid=True),
                 step("ask_free_model", "b"), said("Carry on.", resume=True)]
        self.assertEqual(self.tool(messages=twice)["label"], "Refused: enough questions for one message")

    def test_the_tool_is_offered_with_every_access_switch_off(self):
        self.allow()  # all off
        self.turn_on()
        payload = server.chat_payload({"model": "m", "messages": [said("hi")], "tools": True, "chat": CHAT})
        self.assertEqual([d["function"]["name"] for d in payload["tools"]],
                         ["ask_free_model", "save_lesson", "calculate", "ask_user", "update_plan", "recall", "keep_notes"])
        self.assertIn("ask_free_model", payload["messages"][0]["content"])
        pool.switch(CHAT, False)
        self.assertNotIn("tools", server.chat_payload({"model": "m", "messages": [said("hi")], "tools": True, "chat": CHAT}))


class AnswerTests(Base):
    def card(self, messages=None):
        return self.tool(messages=messages)["pool_ask"]

    def test_dont_send_sends_nothing(self):
        self.turn_on()
        out = pool.answer(self.card(), False)
        self.assertFalse(out["ok"])
        self.assertEqual(out["label"], "You did not send the question")
        self.assertEqual(self.net.calls, [])
        self.assertEqual(pool.state(CHAT)["left"], pool.QUESTIONS)

    def test_only_the_question_goes_out_with_its_own_key(self):
        self.turn_on(("groq", KEY), ("cerebras", KEY2))
        self.net.lists[GROQ] = listing("openai/gpt-oss-120b")
        self.net.answers[(GROQ, "openai/gpt-oss-120b")] = [reply("<think>hmm</think>Odd plus odd is even.")]
        out = pool.answer(self.card(messages=[said("my secret plan"), step("read_file", "secret file text")]), True)
        self.assertTrue(out["ok"])
        self.assertTrue(out["allowed"])
        self.assertEqual(out["label"], "You allowed: asked Groq, openai/gpt-oss-120b")
        self.assertTrue(out["content"].startswith("Answer from a free cloud model (Groq, openai/gpt-oss-120b)."))
        self.assertTrue(out["content"].endswith("Odd plus odd is even."))
        [sent] = self.net.asked()
        self.assertEqual(sent["body"]["messages"], [{"role": "system", "content": pool.SYSTEM},
                                                    {"role": "user", "content": QUESTION}])
        self.assertNotIn("secret", json.dumps(sent["body"]))
        for call in self.net.calls:
            self.assertEqual(call["key"], KEY)
            self.assertTrue(call["url"].startswith(GROQ + "/"))

    def test_a_used_up_service_hands_over_to_the_next(self):
        self.turn_on(("groq", KEY), ("cerebras", KEY2))
        self.net.lists[GROQ] = listing("openai/gpt-oss-120b", "openai/gpt-oss-20b")
        self.net.lists[CEREBRAS] = listing("gpt-oss-120b")
        self.net.answers[(GROQ, "openai/gpt-oss-120b")] = [refusal(429, "Rate limit reached for tokens per day", "3600")]
        self.net.answers[(GROQ, "openai/gpt-oss-20b")] = [refusal(503)]
        self.net.answers[(CEREBRAS, "gpt-oss-120b")] = [reply("Done.")]
        out = pool.answer(self.card(), True)
        self.assertEqual((out["service"], out["model"]), ("Cerebras", "gpt-oss-120b"))
        cerebras = [c for c in self.net.calls if c["url"].startswith(CEREBRAS)]
        self.assertTrue(cerebras and all(c["key"] == KEY2 for c in cerebras))
        # the models that refused are left alone for a while (the used-up one for the time the service named)
        self.assertGreaterEqual(pool._resting[("groq", "openai/gpt-oss-120b")] - pool._now(), 3500)
        before = len(self.net.asked())
        out = pool.answer(self.card(messages=[said("another")]), True)
        self.assertEqual(out["service"], "Cerebras")
        self.assertEqual([c["url"] for c in self.net.asked()[before:]], [CEREBRAS + "/chat/completions"])

    def test_openrouter_out_for_the_day_goes_straight_to_the_next_service(self):
        self.turn_on(("openrouter", KEY), ("gemini", GEMINI_KEY))
        self.net.lists[OPENROUTER] = {"status": 200, "json": {"data": [{"id": "a/one-70b:free"}, {"id": "b/two-30b:free"}]},
                                      "text": "", "retry": None}
        self.net.answers[(OPENROUTER, "a/one-70b:free")] = [refusal(429, "free-models-per-day")]
        self.net.lists[GEMINI] = listing("models/gemini-3-flash")
        self.net.answers[(GEMINI, "gemini-3-flash")] = [reply("Answer.")]
        out = pool.answer(self.card(), True)
        self.assertEqual(out["service"], "Google Gemini")
        self.assertNotIn("b/two-30b:free", json.dumps([c["body"] for c in self.net.asked()]))

    def test_a_wrong_key_is_marked_and_the_next_service_asked(self):
        self.turn_on(("groq", KEY), ("cerebras", KEY2))
        self.net.lists[GROQ] = refusal(401, "Invalid API Key")
        self.net.lists[CEREBRAS] = listing("gpt-oss-120b")
        self.net.answers[(CEREBRAS, "gpt-oss-120b")] = [reply("Yes.")]
        self.assertEqual(pool.answer(self.card(), True)["service"], "Cerebras")
        groq = next(s for s in pool.public()["services"] if s["id"] == "groq")
        self.assertEqual(groq["refused"], "it did not accept the key")

    def test_when_none_answers_it_says_why_without_the_key(self):
        self.turn_on(("groq", KEY), ("cerebras", KEY2))
        self.net.lists[GROQ] = listing("openai/gpt-oss-120b")
        self.net.answers[(GROQ, "openai/gpt-oss-120b")] = [refusal(429, "limit for key " + KEY)]
        self.net.lists[CEREBRAS] = {"status": 0, "json": None, "text": "it could not be reached", "retry": None}
        out = pool.answer(self.card(), True)
        self.assertFalse(out["ok"])
        self.assertTrue(out["allowed"])
        self.assertIn("free allowance is used up", out["content"])
        self.assertIn("Cerebras: it could not be reached", out["content"])
        self.assertNotIn(KEY, out["content"])
        self.assertEqual(pool.state(CHAT)["left"], pool.QUESTIONS)  # nothing was answered, nothing was used

    def test_a_private_chat_skips_gemini_also_when_sending(self):
        self.turn_on(("groq", KEY), ("gemini", GEMINI_KEY))
        self.net.lists[GROQ] = listing("openai/gpt-oss-120b")
        self.net.answers[(GROQ, "openai/gpt-oss-120b")] = [refusal(500)]
        out = pool.answer(self.card(messages=[said("look"), step("search_mail", "mail")]), True)
        self.assertFalse(out["ok"])
        self.assertFalse([c for c in self.net.calls if c["url"].startswith(GEMINI)])

    def test_the_answer_is_kept_as_private_as_its_chat(self):
        # Code review, 12 Dec 2026: answers were always kept as not private, so a chat that uses the web could
        # be given what a file chat asked (spec 034)
        import learned
        self.turn_on()
        self.net.lists[GROQ] = listing("openai/gpt-oss-120b")
        self.net.answers[(GROQ, "openai/gpt-oss-120b")] = [reply("First."), reply("Second.")]
        self.assertTrue(pool.answer(self.card(messages=[said("look"), step("read_file", "notes")]), True)["ok"])
        self.assertTrue(pool.answer(self.card(), True)["ok"])
        kept = {x["answer"]: x["private"] for x in learned._load()["examples"]}
        self.assertEqual(kept, {"First.": True, "Second.": False})

    def test_each_card_works_once_and_runs_out(self):
        self.turn_on()
        ask = self.card()
        pool.answer(ask, False)
        self.assertEqual(pool.answer(ask, True)["label"], "The approval ran out")
        late = self.card()
        pool._asks[late]["created"] -= t.APPROVAL_SECONDS + 1
        self.assertEqual(pool.answer(late, True)["label"], "The approval ran out")
        self.assertEqual(self.net.calls, [])

    def test_turned_off_meanwhile_nothing_is_sent(self):
        self.turn_on()
        ask = self.card()
        pool.switch(CHAT, False)
        self.assertEqual(pool.answer(ask, True)["label"], "Free cloud help is off in this chat")
        self.assertEqual(self.net.calls, [])

    def test_the_card_route_answers_from_the_page(self):
        self.turn_on()
        code, out = FakeRequest("/api/pool/" + self.card(), {"allow": False}).go()
        self.assertEqual((code, out["label"]), (200, "You did not send the question"))
        self.assertEqual(self.net.calls, [])


class PlaceTests(unittest.TestCase):
    def test_activity_lists_it_under_phone_and_cloud(self):
        self.assertEqual(access_center.SECTION_OF["ask_free_model"], "phone")

    def test_every_service_is_https_and_in_the_promised_order(self):
        self.assertEqual([s["id"] for s in pool.SERVICES], ["groq", "cerebras", "openrouter", "gemini"])
        for s in pool.SERVICES:
            self.assertTrue(s["base"].startswith("https://") and s["keys_url"].startswith("https://"))


class FakeRequest(server.Handler):
    """A request made on this PC, without a network connection."""

    def __init__(self, path, body=None):  # noqa: D107 - no socket
        self.command, self.path, self.body, self.answer = "POST", path, body, None
        self.connection = None
        self.headers = email.message.Message()
        self.headers["Host"] = f"127.0.0.1:{PORT}"
        self.headers["Origin"] = HOME

    def send_json(self, code, obj):
        self.answer = (code, obj)

    def read_json(self):
        return self.body

    def go(self):
        self.handle_request(True)
        return self.answer


if __name__ == "__main__":
    unittest.main()
