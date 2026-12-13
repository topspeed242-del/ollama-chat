"""Tests for how the app keeps a chat inside the model's room (spec 021, server side): the time of day on each
message instead of in the instructions, results taken out of the model's memory, the summary made in pieces,
and Ollama's refusal of a chat that does not fit.

Run from the app folder:  python -m unittest discover -s tests
Ollama is faked: nothing is loaded and nothing is sent anywhere.
"""
import datetime
import email.message
import io
import json
import os
import secrets
import shutil
import sys
import time
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402
import models  # noqa: E402
import server  # noqa: E402

PORT = 8799
# What Ollama 0.40.21 answers (HTTP 400) when one message alone is larger than the model's room ...
REFUSAL = ('{"error":"the prompt is longer than the context length currently available to the model; shorten the '
           'prompt, adjust the context length in settings, or use a model with a longer context length"}')
# ... and when a chat of several messages is, in a request that said "truncate": false (measured 10 Dec 2026).
COUNTED = '{"error":"request (83151 tokens) exceeds the available context size (65536 tokens), try increasing it"}'


def refused(code=400, body=REFUSAL):
    return urllib.error.HTTPError("x", code, "Bad Request", {}, io.BytesIO(body.encode()))


def at(hour, minute):
    """Milliseconds for 10 December 2026 at this time on this PC's clock, as the page saves them."""
    return int(time.mktime((2026, 12, 10, hour, minute, 30, 0, 0, -1)) * 1000)


class Clock(datetime.datetime):
    moment = None

    @classmethod
    def now(cls, tz=None):
        return cls.moment


class FakeRequest(server.Handler):
    """A request made on this PC, without a network connection. Keeps what the handler sent back."""

    def __init__(self, path, body=None):  # noqa: D107 - no socket
        self.command, self.path, self.body, self.answer = "POST", path, body, None
        self.headers = email.message.Message()
        self.headers["Host"] = f"127.0.0.1:{PORT}"
        self.headers["Origin"] = f"http://127.0.0.1:{PORT}"
        self.sent, self.wfile = {}, io.BytesIO()

    def send_json(self, code, obj):
        self.answer = (code, obj)

    def read_json(self):
        return self.body

    def send_response(self, code, message=None):
        self.sent["code"] = code

    def send_header(self, key, value):
        self.sent[key] = value

    def end_headers(self):
        pass

    def go(self):
        self.handle_request(True)
        return self.answer


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        self.docs = os.path.join(self.root, "docs")
        os.makedirs(self.docs)
        server.configure(PORT, self.root)
        server._sizes.clear()
        server._sizes["m"] = 5 * 1024 ** 3  # "m" is a model on this PC
        t.save_settings({"model_roles": {"everyday": "m"}})

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        server._sizes.clear()
        server.configure(8770, server.APP_DIR)

    def allow(self, **access):
        base = {"read": False, "web": False, "write": False, "commands": False}
        t.save_settings({"access": dict(base, **access), "folders": [self.docs], "work_folder": os.path.join(self.root, "work"),
                         "model_roles": {"everyday": "m"}})

    def ask(self, *messages, **more):
        return dict({"model": "m", "messages": list(messages) or [{"role": "user", "content": "hi"}]}, **more)


class TimeTests(Base):
    """The clock is not in the instructions: with it there, the engine read the whole chat again every minute."""

    def test_the_instructions_do_not_change_with_the_minute(self):
        self.allow(read=True, web=True, commands=True)
        settings = t.load_settings()
        seen = []
        for minute in (41, 42):
            Clock.moment = Clock(2026, 12, 10, 22, minute, 5)
            with mock.patch.object(t, "datetime", Clock):
                seen.append((t.system_prompt(settings, []), t.plain_prompt(), t._cloud_prompt(settings)))
        self.assertEqual(seen[0], seen[1])
        for text in seen[0]:
            self.assertIn("Today is Thursday 10 December 2026.", text)  # the date stays
            self.assertNotIn("22:42", text)

    def test_each_message_of_the_user_carries_its_time(self):
        said = {"role": "user", "content": "hi", "at": at(22, 41)}
        again = {"role": "user", "content": "and now?", "at": at(23, 5)}
        reply = {"role": "assistant", "content": "hello"}
        first = server.chat_payload(self.ask(said))["messages"]
        self.assertEqual(first[-1], {"role": "user", "content": "[Thursday 10 December 2026, 22:41]\nhi"})
        later = server.chat_payload(self.ask(said, reply, again))["messages"]
        self.assertEqual(later[1], first[1])  # the same words every time: the engine keeps what it has read
        self.assertEqual(later[3]["content"], "[Thursday 10 December 2026, 23:05]\nand now?")
        self.assertEqual(later[2], reply)  # only the user's messages are marked
        self.assertEqual(said["content"], "hi")  # and the saved message itself is not changed

    def test_a_message_without_a_usable_time_is_sent_as_it_is(self):
        for bad in (None, True, "1796928090000", -5, 12, 10 ** 20, [1], float("nan")):
            sent = server.chat_payload(self.ask({"role": "user", "content": "hi", "at": bad}))["messages"][-1]
            self.assertEqual(sent, {"role": "user", "content": "hi"}, bad)
            self.assertEqual(server._stamp(bad), "")

    def test_saved_chats_keep_when_a_message_was_sent(self):
        kept = server.clean_chat("c1", {"messages": [{"role": "user", "content": "a", "at": at(9, 0) + 0.0},
                                                     {"role": "user", "content": "b", "at": "soon"},
                                                     {"role": "assistant", "content": "c", "at": at(9, 1)}]})
        self.assertEqual(kept["messages"][0]["at"], at(9, 0))
        self.assertIsInstance(kept["messages"][0]["at"], int)
        self.assertNotIn("at", kept["messages"][1])
        self.assertNotIn("at", kept["messages"][2])


class TrimTests(Base):
    """A result the page took out of the model's memory: the model gets its first lines, the chat keeps it all."""
    BIG = "line one\n" + "x" * 400 + "MARK" + "y" * 5000

    def step(self, **more):
        return dict({"role": "tool", "tool_name": "read_file", "content": self.BIG, "ok": True}, **more)

    def test_the_model_gets_the_first_lines_and_a_note(self):
        call = {"role": "assistant", "content": "", "tool_calls": [{"name": "read_file", "arguments": {"path": "a.txt"}}]}
        data = self.ask({"role": "user", "content": "read it"}, call, self.step(trimmed=True), self.step())
        sent = server.chat_payload(data)["messages"]
        self.assertEqual(sent[-2]["content"], self.BIG[:server.TRIM_KEEP] + server.TRIM_NOTE)
        self.assertIn("take the step again", sent[-2]["content"])
        self.assertEqual(sent[-1]["content"], self.BIG)  # not marked: whole
        self.assertEqual(data["messages"][2]["content"], self.BIG)  # the page's own copy is untouched

    def test_only_a_real_mark_on_a_long_result_counts(self):
        for mark in ("yes", 1, None, False):
            self.assertEqual(server._wire_message(self.step(trimmed=mark))["content"], self.BIG, mark)
        short = self.step(trimmed=True, content="short result")
        self.assertEqual(server._wire_message(short)["content"], "short result")
        self.assertEqual(server._wire_message(self.step(trimmed=True), whole=True)["content"], self.BIG)

    def test_the_privacy_rules_still_see_the_whole_result(self):
        # A link from a search result may be opened later, also after that result left the model's memory.
        found = "1. First page\n   https://example.org/first\n   " + "s" * 400 + "\n2. A page\n   https://example.org/deep/page\n   " + "s" * 400
        history = [{"role": "user", "content": "find it"},
                   {"role": "tool", "tool_name": "web_search", "content": found, "ok": True, "trimmed": True}]
        self.assertNotIn("deep/page", server._wire_message(history[1])["content"])  # the model no longer has it
        self.assertIn("https://example.org/deep/page", t.allowed_links(history))    # the rules still do

    def test_saved_chats_keep_the_mark(self):
        kept = server.clean_chat("c1", {"messages": [self.step(trimmed=True), self.step(trimmed="yes"), self.step()]})
        self.assertIs(kept["messages"][0]["trimmed"], True)
        self.assertNotIn("trimmed", kept["messages"][1])
        self.assertNotIn("trimmed", kept["messages"][2])
        self.assertEqual(kept["messages"][0]["content"], self.BIG)

    def test_saved_chats_keep_what_the_count_covers(self):
        msgs = {"messages": [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]}
        kept = server.clean_chat("c1", dict(msgs, used=900, counted=2, fixed=4300))
        self.assertEqual((kept["used"], kept["counted"], kept["fixed"]), (900, 2, 4300))
        for bad in (0, -1, 3, True, "2", 1.5):
            self.assertNotIn("counted", server.clean_chat("c1", dict(msgs, counted=bad)), bad)
        for bad in (0, -1, True, "9", 10 ** 7):
            self.assertNotIn("fixed", server.clean_chat("c1", dict(msgs, fixed=bad)), bad)


class RoomTests(Base):
    """What a request may hold: the app's own part, and what happens when the engine says it is too much."""

    def stream(self, lines=(b'{"message":{"content":"hello"}}\n', b'{"done":true,"prompt_eval_count":50,"eval_count":2}\n')):
        return io.BytesIO(b"".join(lines))

    def test_the_apps_own_part_is_counted(self):
        self.allow()
        plain = server.chat_payload(self.ask(tools=True))
        self.assertLess(server.fixed_tokens(plain), 400)  # no tools: only the short instructions
        self.allow(read=True, web=True, commands=True)
        full = server.chat_payload(self.ask(tools=True))
        chars = len(full["messages"][0]["content"]) + len(json.dumps(full["tools"]))
        self.assertEqual(server.fixed_tokens(full), chars // 4 + 40)
        self.assertGreater(server.fixed_tokens(full), 1000)
        # the summary of a long chat is not the app's own part: the page counts it itself
        note = {"text": "- The user is called Mo. " * 40, "outline": []}
        with_summary = server.chat_payload(self.ask(tools=True, summary=note))
        self.assertEqual(server.fixed_tokens(with_summary, server.earlier_part(note)["text"]), server.fixed_tokens(full))

    def test_the_page_is_told_what_the_apps_part_is_made_of(self):
        # 13 Dec 2026: the app's own part had grown to 8,322 tokens of a Coder's 16,384; the memory panel now
        # shows which part takes what.
        self.allow(read=True, web=True, commands=True)
        parts = {}
        full = server.chat_payload(self.ask(tools=True), parts=parts)
        self.assertEqual(set(parts), {"instructions", "skills", "rules", "notes", "memory", "tools"})
        self.assertEqual(parts["tools"], len(json.dumps(full["tools"])) // 4)
        self.assertGreater(parts["instructions"], 200)
        self.assertLessEqual(abs(sum(parts.values()) - (server.fixed_tokens(full) - 40)), 6)  # each part rounds down
        self.assertNotIn("parts", full)  # nothing of it goes to the engine
        with mock.patch.object(server, "ollama", return_value={"models": []}), \
                mock.patch.object(server.OPENER, "open", return_value=self.stream()):
            req = FakeRequest("/api/chat", self.ask(tools=True))
            req.go()
        self.assertEqual(json.loads(req.sent["X-Fixed-Parts"]), parts)

    def test_the_page_is_told_the_size_with_each_reply(self):
        self.allow(read=True)
        with mock.patch.object(server, "ollama", return_value={"models": []}), \
                mock.patch.object(server.OPENER, "open", return_value=self.stream()):
            req = FakeRequest("/api/chat", self.ask(tools=True))
            req.go()
        self.assertEqual(req.sent["code"], 200)
        self.assertEqual(int(req.sent["X-Fixed-Tokens"]), server.fixed_tokens(server.chat_payload(self.ask(tools=True))))
        self.assertIn(b'"prompt_eval_count":50', req.wfile.getvalue())  # the reply is passed on as it came

    def test_the_engine_may_not_cut_a_chat_by_itself(self):
        # Left to itself Ollama drops the oldest messages of a chat that is too large, without a word, and
        # reads the rest again from the start. Told not to, it refuses and says the size.
        self.allow()
        self.assertIs(server.chat_payload(self.ask())["truncate"], False)
        self.allow(read=True)
        for tools in (True, "finish"):
            self.assertIs(server.chat_payload(self.ask(tools=tools))["truncate"], False)
        # a model that does not run on this PC is asked as before: what its servers do with this is not known
        t.save_settings({"cloud_on": True, "model_roles": {"everyday": "m", "cloud": "big:cloud"}})
        far = server.chat_payload(self.ask(model="big:cloud"))
        self.assertNotIn("truncate", far)
        self.assertNotIn("options", far)

    def test_what_the_engine_says_about_a_request_that_is_too_large(self):
        said = json.loads(COUNTED)["error"]
        self.assertEqual(server.too_long(said), {"tokens": 83151, "room": 65536})
        self.assertEqual(server.too_long(json.loads(REFUSAL)["error"]), {"tokens": 0, "room": 0})  # no numbers given
        for other in ("", "model is broken", "request (12 tokens) is fine", "context"):
            self.assertIsNone(server.too_long(other), other)

    def test_a_chat_that_does_not_fit_gets_its_own_answer(self):
        self.allow()
        with mock.patch.object(server, "ollama", return_value={"models": []}), \
                mock.patch.object(server.OPENER, "open", side_effect=refused()):
            code, answer = FakeRequest("/api/chat", self.ask()).go()
        self.assertEqual((code, answer["code"]), (413, "too_long"))
        self.assertIn("no longer fits", answer["error"])
        self.assertEqual(answer["tokens"], 0)  # this refusal gives no size
        # the refusal of a whole chat says how large the request was: the page gets the engine's own count,
        # and the app's own part of the request, as with a reply
        self.allow(read=True)
        with mock.patch.object(server, "ollama", return_value={"models": []}), \
                mock.patch.object(server.OPENER, "open", side_effect=refused(body=COUNTED)):
            code, answer = FakeRequest("/api/chat", self.ask(tools=True)).go()
        self.assertEqual((code, answer["code"], answer["tokens"], answer["room"]), (413, "too_long", 83151, 65536))
        self.assertEqual(answer["fixed"], server.fixed_tokens(server.chat_payload(self.ask(tools=True))))
        self.allow()
        with mock.patch.object(server, "ollama", return_value={"models": []}), \
                mock.patch.object(server.OPENER, "open", side_effect=refused(body='{"error":"model is broken"}')):
            code, answer = FakeRequest("/api/chat", self.ask()).go()
        self.assertEqual((code, answer), (400, {"error": "model is broken"}))  # any other refusal as before

    def test_every_model_has_a_room_for_the_page(self):
        tags = {"models": [{"name": "m", "size": 5 * 1024 ** 3, "details": {}}]}
        cloud = {"model": "big:cloud", "signed_in": True, "signin_url": "", "caps": ["completion"], "think": None,
                 "ctx": models.CLOUD_CTX}
        with mock.patch.object(server, "ollama", side_effect=lambda path, *a, **k: {"version": "1"} if path == "api/version"
                               else tags if path == "api/tags" else {"models": []}), \
                mock.patch.object(server, "capabilities", return_value=["completion"]), \
                mock.patch.object(server, "cloud_state", return_value=cloud), \
                mock.patch.object(server, "card_state", return_value=""):
            rooms = {m["name"]: m["ctx"] for m in server.status()["models"]}
        # Without a room for the cloud model the page took 4,096 and summarised its chats after nearly every reply.
        self.assertEqual(rooms, {"m": models.DEFAULT_CTX, "big:cloud": models.CLOUD_CTX})

    def test_the_cloud_models_room_is_what_ollama_says(self):
        server._cloud_models.clear()
        t.save_settings({"cloud_on": True, "model_roles": {"everyday": "m", "cloud": "big:cloud"}})
        shown = {"capabilities": ["completion"], "model_info": {"general.architecture": "x", "x.context_length": 200000,
                                                               "x.embedding_length": 4096}}
        try:
            with mock.patch.object(server.OPENER, "open", side_effect=OSError("no internet")), \
                    mock.patch.object(server, "ollama", return_value=shown):
                self.assertEqual(server.check_cloud()["ctx"], 200000)
            server._cloud_models.clear()
            with mock.patch.object(server.OPENER, "open", side_effect=OSError("no internet")), \
                    mock.patch.object(server, "ollama", return_value={"capabilities": ["completion"]}):
                self.assertEqual(server.check_cloud()["ctx"], models.CLOUD_CTX)  # it does not say: a careful guess
        finally:
            server._cloud_models.clear()
            server._signin.update(at=0.0, signed_in=None, url="", busy=False)

    def test_the_everyday_model_has_the_larger_room(self):
        # Measured 10 Dec 2026: its memory hardly grows with the room, and it still found a number at the
        # start of a 52,000 token text.
        self.assertEqual(models.context_for(7_200_000_000, "gemma4:12b-it-qat"), 65536)
        self.assertEqual(server.room_for("m"), models.DEFAULT_CTX)


class SummaryTests(Base):
    """The older part of a long chat is summarised in pieces that fit the model's room."""

    def talk(self, turns, size=3000):
        out = []
        for i in range(turns):
            out += [{"role": "user", "content": f"question {i} " + "q" * size},
                    {"role": "assistant", "content": f"answer {i} " + "a" * size}]
        return out

    def run_compact(self, data, replies=None, fail=None, body=REFUSAL):
        asked = []

        def fake(path, payload=None, timeout=5.0):
            if path != "api/chat":
                return {"models": []}
            asked.append(payload)
            if fail and fail(payload):
                raise refused(body=body)
            return {"message": {"content": replies[len(asked) - 1] if replies else f"- notes {len(asked)}"}}
        with mock.patch.object(server, "ollama", fake), mock.patch.object(server, "capabilities", lambda *a: []):
            return server.compact(data), asked

    def test_pieces_are_cut_between_messages(self):
        lines = ["a" * 40, "b" * 40, "c" * 40]
        self.assertEqual(server._pieces(lines, 100), ["a" * 40 + "\n\n" + "b" * 40, "c" * 40])
        self.assertEqual(server._pieces(lines, 1000), ["\n\n".join(lines)])
        self.assertEqual(server._pieces([], 100), [])
        cut = server._pieces(["s" * 10, "L" * 250, "e" * 10], 100)  # one message longer than a piece
        self.assertEqual("".join(cut).replace("\n", ""), "s" * 10 + "L" * 250 + "e" * 10)
        self.assertTrue(all(len(p) <= 100 for p in cut))

    def test_a_short_part_is_one_request(self):
        res, asked = self.run_compact({"model": "m", "summary": "- before", "messages": self.talk(2, 50)})
        self.assertEqual(res, {"summary": "- notes 1", "model": "m"})
        self.assertEqual(len(asked), 1)
        options = asked[0]["options"]
        self.assertEqual(options, {"num_ctx": models.DEFAULT_CTX, "temperature": 0.2, "num_predict": server.SUMMARY_TOKENS})
        self.assertEqual(asked[0]["keep_alive"], "5m")  # spec 029: as long as after a chat (30m for a model larger than the card)
        self.assertIs(asked[0]["truncate"], False)  # a piece that is too large is refused, never cut by the engine
        self.assertIn("Summary so far:\n- before", asked[0]["messages"][1]["content"])

    def test_a_summary_asks_for_the_models_own_read_batch(self):
        # Spec 036: the same options as its chat, or Ollama would load Qwen4 again (about 22 s) for the summary
        server._sizes["qwen4-uncensored:35b"] = 30 * 1024 ** 3  # on this PC (the setup's cleanup empties it)
        res, asked = self.run_compact({"model": "qwen4-uncensored:35b", "summary": "", "messages": self.talk(2, 50)})
        self.assertEqual(asked[0]["options"], {"num_ctx": 65536, "num_batch": 4096, "temperature": 0.2,
                                               "num_predict": server.SUMMARY_TOKENS})
        self.assertIn("Still open", asked[0]["messages"][0]["content"])

    def test_a_long_part_is_read_in_pieces_each_added_to_the_summary_so_far(self):
        limit = int(models.DEFAULT_CTX * 1.25)  # 20,480 characters: six of these messages
        data = {"model": "m", "messages": self.talk(9)}  # 18 messages of about 3,000 characters: three pieces
        res, asked = self.run_compact(data)
        self.assertEqual(len(asked), 3)
        self.assertEqual(res["summary"], "- notes 3")
        texts = [a["messages"][1]["content"] for a in asked]
        self.assertTrue(texts[0].startswith("The conversation:\n"))
        self.assertTrue(texts[1].startswith("Summary so far:\n- notes 1\n\nThe conversation that follows it:\n"))
        self.assertTrue(texts[2].startswith("Summary so far:\n- notes 2\n\n"))
        self.assertTrue(all(len(x) <= limit + 200 for x in texts))
        self.assertIn("question 0 ", texts[0])   # nothing is left out: first and last message are both read
        self.assertIn("answer 8 ", texts[2])
        self.assertEqual(sum(x.count("User: question") for x in texts), 9)  # and each message once

    def test_a_piece_the_engine_refuses_is_read_in_two_halves(self):
        seen = []

        def first_only(payload):
            seen.append(1)
            return len(seen) == 1
        res, asked = self.run_compact({"model": "m", "messages": self.talk(1, 4000)}, fail=first_only)
        self.assertEqual(len(asked), 3)  # the refused one, then its two halves
        self.assertEqual(res["summary"], "- notes 3")
        whole = asked[0]["messages"][1]["content"]
        halves = [a["messages"][1]["content"] for a in asked[1:]]
        self.assertLess(len(halves[0]), len(whole))
        self.assertIn("Summary so far:\n- notes 2", halves[1])

    def test_a_piece_refused_with_its_size_is_read_in_two_halves_too(self):
        seen = []

        def first_only(payload):
            seen.append(1)
            return len(seen) == 1
        res, asked = self.run_compact({"model": "m", "messages": self.talk(1, 4000)}, fail=first_only, body=COUNTED)
        self.assertEqual(len(asked), 3)
        self.assertEqual(res["summary"], "- notes 3")

    def test_no_summary_when_it_cannot_be_made(self):
        res, asked = self.run_compact({"model": "m", "messages": self.talk(1, 100)}, fail=lambda p: True)
        self.assertEqual(res, {"error": "The summary could not be made."})  # too short to halve: given up at once
        self.assertEqual(len(asked), 1)
        res, _ = self.run_compact({"model": "m", "messages": self.talk(1, 100)}, replies=["  "])
        self.assertIn("error", res)

    def test_the_summary_reads_a_result_that_left_the_models_memory(self):
        step = {"role": "tool", "tool_name": "read_file", "content": "x" * 400 + "MARK" + "y" * 5000, "trimmed": True}
        _, asked = self.run_compact({"model": "m", "messages": [{"role": "user", "content": "read"}, step]})
        text = asked[0]["messages"][1]["content"]
        self.assertIn("MARK", text)
        self.assertLess(len(text), 2500)  # but still only its first 1,500 characters


if __name__ == "__main__":
    unittest.main()
