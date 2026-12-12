"""Tests for waking the model while the owner types (spec 021, R7).

As soon as the owner starts to write, the page asks the server to load the model and let it read the chat so
far. Measured on 11 Dec 2026 (chat of 18,800 tokens after a rest): the first word came after 0.1 to 0.2 s
instead of 7 to 39 s, because the request that follows starts with exactly what the wake-up read.

Run from the app folder:  python -m unittest discover -s tests
Ollama is faked: nothing is loaded and nothing is sent anywhere.
"""
import email.message
import io
import os
import secrets
import shutil
import sys
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402
import server  # noqa: E402

PORT = 8798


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

    def go(self):
        self.handle_request(True)
        return self.answer


class Engine:
    """Stands in for Ollama's answer to a wake-up: it 'reads' until released or stopped."""

    def __init__(self):
        self.calls, self.release, self.started = [], threading.Event(), threading.Event()
        self.stopped = []

    def __call__(self, payload, stop):
        self.calls.append(payload)
        self.started.set()
        while not self.release.is_set():
            if stop.is_set():
                self.stopped.append(payload["model"])
                return
            time.sleep(0.01)


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        os.makedirs(self.root)
        server.configure(PORT, self.root)
        server._sizes.clear()
        server._sizes.update({"m": 5 * 1024 ** 3, "n": 5 * 1024 ** 3})  # two models on this PC
        t.save_settings({"model_roles": {"everyday": "m", "coder": "n"}})
        self.engine = Engine()
        for target, value in (("_warm_call", self.engine), ("free_other_models", lambda model: None),
                              ("capabilities", lambda name, key: ["completion"])):
            patcher = mock.patch.object(server, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        self.engine.release.set()
        server.stop_warm()
        deadline = time.monotonic() + 2
        while server.warming() and time.monotonic() < deadline:
            time.sleep(0.01)
        shutil.rmtree(self.root, ignore_errors=True)
        server._sizes.clear()
        server.configure(8770, server.APP_DIR)

    def chat(self, **more):
        return dict({"model": "m", "chat": "abcdefgh12", "tools": False,
                     "messages": [{"role": "user", "content": "hello", "at": 1765440000000},
                                  {"role": "assistant", "content": "Hi."}]}, **more)

    def started(self):
        self.assertTrue(self.engine.started.wait(2), "the wake-up never reached the engine")


class VersionTests(unittest.TestCase):
    def test_the_page_and_the_server_carry_the_same_version(self):
        # spec 038: Settings shows it; a page older than the server asks to be reloaded
        import re
        with open(os.path.join(os.path.dirname(HERE), "web", "app.js"), encoding="utf-8") as f:
            page = re.search(r'const PAGE_VERSION = "([^"]+)"', f.read())
        self.assertIsNotNone(page)
        self.assertEqual(page.group(1), server.APP_VERSION)
        self.assertRegex(server.APP_DATE, r"^\d{1,2} [A-Z][a-z]{2} \d{4}$")


class WarmRequestTests(Base):
    def test_it_is_the_next_request_without_the_owners_message(self):
        data = self.chat()
        payload = server.warm_payload(data)
        ask = dict(data, messages=data["messages"] + [{"role": "user", "content": "what now?"}])
        real = server.chat_payload(ask)
        # Everything before the new message is the same, so the engine keeps what the wake-up read. Nothing
        # comes after it: an empty message of the owner there made Qwen4 and Big thinker (models that can only
        # go back to saved points) read up to 2,048 tokens again (measured 11 Dec 2026: 9.6 s on Qwen4).
        self.assertEqual(payload["messages"], real["messages"][:-1])
        self.assertEqual(payload.get("tools"), real.get("tools"))
        self.assertEqual(payload["options"]["num_ctx"], real["options"]["num_ctx"])
        self.assertIs(payload["truncate"], False)
        # It writes one token and is not streamed.
        self.assertEqual(payload["options"]["num_predict"], 1)
        self.assertIs(payload["stream"], False)

    def test_qwen4_reads_in_larger_batches_in_every_request(self):
        # Spec 036: 4096 tokens at a time read 13% faster than its Modelfile's 2048; the wake-up must ask for the
        # same, or Ollama would load the model again for the real request.
        server._sizes["qwen4-uncensored:35b"] = 30 * 1024 ** 3
        data = self.chat(model="qwen4-uncensored:35b")
        real = server.chat_payload(dict(data, messages=data["messages"] + [{"role": "user", "content": "go on"}]))
        self.assertEqual(real["options"], {"num_ctx": 65536, "num_batch": 4096})
        warm = server.warm_payload(data)
        self.assertEqual({k: v for k, v in warm["options"].items() if k != "num_predict"}, real["options"])
        self.assertNotIn("num_batch", server.chat_payload(self.chat())["options"])  # the others keep the default

    def test_the_phone_is_woken_with_the_phones_tools(self):
        # Code review, 12 Dec 2026: the wake-up used the PC's tools, so every phone message read the chat again.
        t.save_settings({"model_roles": {"everyday": "m", "coder": "n"},
                         "access": {"commands": True, "web": True}})  # commands: at the PC only
        data = self.chat(tools=True)
        ask = dict(data, messages=data["messages"] + [{"role": "user", "content": "go on"}])
        with mock.patch.object(server, "capabilities", lambda name, key: ["completion", "tools"]):
            phone, pc = server.chat_payload(ask, remote=True), server.chat_payload(ask)
            self.assertTrue(phone.get("tools"))
            self.assertNotEqual(phone.get("tools"), pc.get("tools"))  # else this test proves nothing
            warm = server.warm_payload(data, remote=True)
            self.assertEqual(warm.get("tools"), phone.get("tools"))
            self.assertEqual(warm["messages"], phone["messages"][:-1])
            server.warm(data, remote=True)
            self.started()
        self.assertEqual(self.engine.calls[0].get("tools"), phone.get("tools"))

    def test_a_new_chat_is_woken_with_the_instructions_alone(self):
        payload = server.warm_payload({"model": "m", "messages": []})
        self.assertEqual([m["role"] for m in payload["messages"]], ["system"])
        # Some models refuse a chat without a message of the user ("no user query found"): then an empty one.
        blank = server.warm_payload({"model": "m", "messages": []}, blank=True)
        self.assertEqual(blank["messages"][1:], [{"role": "user", "content": ""}])

    def test_nonsense_is_not_sent(self):
        for data in (None, [], {"model": 3}, {"model": "m", "messages": "x"}, {"model": "m", "messages": [{"role": "x"}]}):
            self.assertIsNone(server.warm_payload(data))


class WarmTests(Base):
    def test_the_model_is_woken_in_the_background(self):
        answer = server.warm(self.chat())
        self.assertTrue(answer["started"])
        self.started()
        self.assertEqual(server.warming(), "m")
        self.engine.release.set()
        deadline = time.monotonic() + 2
        while server.warming() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(server.warming(), "")

    def test_a_new_chat_the_model_refuses_is_woken_again_with_an_empty_message(self):
        sent = []

        def engine(payload, stop):
            sent.append([m["role"] for m in payload["messages"]])
            return len(sent) > 1  # the first one is refused

        with mock.patch.object(server, "_warm_call", engine):
            server.warm({"model": "m", "messages": []})
            deadline = time.monotonic() + 2
            while server.warming() and time.monotonic() < deadline:
                time.sleep(0.01)
        self.assertEqual(sent, [["system"], ["system", "user"]])

    def test_the_cloud_model_is_never_woken(self):
        with mock.patch.object(server, "is_cloud", return_value=True):
            answer = server.warm(self.chat())
        self.assertFalse(answer["started"])
        self.assertEqual(self.engine.calls, [])

    def test_one_wake_up_at_a_time(self):
        server.warm(self.chat())
        self.started()
        answer = server.warm(self.chat(model="n"))
        self.assertFalse(answer["started"])
        self.assertEqual(len(self.engine.calls), 1)

    def wait_done(self):
        deadline = time.monotonic() + 2
        while server.warming() and time.monotonic() < deadline:
            time.sleep(0.01)

    # Spec 036: the model wakes when a chat is opened or the owner comes back to the app (soft), not only on words.
    def test_a_soft_wake_up_waits_while_a_game_holds_the_card(self):
        with mock.patch.object(server, "card_busy", return_value=True):
            answer = server.warm(self.chat(soft=True))
            self.assertEqual(answer, {"started": False, "why": "card busy"})
            self.assertEqual(self.engine.calls, [])
            # the owner's words wake it all the same
            self.assertTrue(server.warm(self.chat())["started"])
        self.started()

    def test_a_soft_wake_up_gives_way_to_another_chat_or_model(self):
        with mock.patch.object(server, "card_busy", return_value=False):
            server.warm(self.chat(soft=True))
            self.started()
            self.engine.started.clear()
            answer = server.warm(self.chat(model="n"))  # the first words go to another model
        self.assertTrue(answer["started"])
        self.started()
        self.assertEqual(self.engine.stopped, ["m"])
        self.assertEqual([c["model"] for c in self.engine.calls], ["m", "n"])
        self.assertEqual(server.warming(), "n")

    def test_the_same_chat_is_not_read_twice(self):
        with mock.patch.object(server, "card_busy", return_value=False):
            server.warm(self.chat(soft=True))
            self.started()
            answer = server.warm(self.chat())  # the owner starts to write in it
        self.assertFalse(answer["started"])
        self.assertTrue(answer["same"])  # the page counts it as woken
        self.assertEqual(len(self.engine.calls), 1)
        self.assertEqual(self.engine.stopped, [])

    def test_words_are_not_given_up_for_a_soft_wake_up(self):
        server.warm(self.chat())
        self.started()
        with mock.patch.object(server, "card_busy", return_value=False):
            answer = server.warm(self.chat(model="n", soft=True))
        self.assertFalse(answer["started"])
        self.assertNotIn("same", answer)
        self.assertEqual(self.engine.stopped, [])

    # Spec 038: watched 12 Dec 2026, Qwen4 and the Big thinker swapped four times in a minute: a page opened before
    # the owner picked Qwen4 still showed the Big thinker and woke it when the chat was opened.
    def use_store(self):
        os.makedirs(server.CHATS_DIR, exist_ok=True)
        patcher = mock.patch.object(server, "STORE", server.Store())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_soft_wake_up_for_a_model_the_chat_no_longer_uses_is_skipped(self):
        self.use_store()
        self.assertTrue(server.STORE.put("abcdefgh12", self.chat()))
        self.assertTrue(server.STORE.set_model("abcdefgh12", "n"))  # picked in the menu on another page
        with mock.patch.object(server, "card_busy", return_value=False):
            answer = server.warm(self.chat(soft=True))  # this page still shows "m"
            self.assertEqual(answer, {"started": False, "why": "the chat uses another model now"})
            self.assertEqual(self.engine.calls, [])
            self.assertTrue(server.warm(self.chat(model="n", soft=True))["started"])  # the chat's own model wakes
        self.started()
        self.assertEqual([c["model"] for c in self.engine.calls], ["n"])

    def test_a_soft_wake_up_does_not_push_aside_a_model_at_work(self):
        # watched 12 Dec 2026: a test copy of the app, opened, woke the Everyday model and pushed aside Qwen4,
        # which was waiting for the owner's answer. Ollama says when each model's keep time ends.
        from datetime import datetime, timedelta, timezone
        def ps(minutes_ago):
            ends = datetime.now(timezone.utc) + timedelta(minutes=5 - minutes_ago)  # "n" is kept 5 minutes
            stamp = ends.isoformat().replace("+00:00", "Z")[:-1] + "123Z"  # Go writes nanoseconds
            return {"models": [{"name": "n", "size_vram": 5 * 1024 ** 3, "expires_at": stamp},
                               {"name": "bge-m3", "size_vram": 0, "expires_at": stamp}]}
        with mock.patch.object(server, "card_busy", return_value=False):
            with mock.patch.object(server, "ollama", return_value=ps(2)):
                self.assertEqual(server.warm(self.chat(soft=True)), {"started": False, "why": "n is in use"})
                self.assertEqual(server.in_use_elsewhere("n"), "")  # its own model is not "another"
                self.assertTrue(server.warm(self.chat())["started"])  # the owner's words still wake it
            self.started()
            self.wait_done()
            self.engine.release.set()
            with mock.patch.object(server, "ollama", return_value=ps(12)):  # idle for 12 minutes
                self.assertEqual(server.in_use_elsewhere("m"), "")

    def test_the_owners_words_wake_the_model_the_page_shows(self):
        self.use_store()
        server.STORE.put("abcdefgh12", dict(self.chat(), model="n"))
        self.assertTrue(server.warm(self.chat())["started"])  # not soft: the owner writes to "m" on this page
        self.started()

    def test_a_pick_saves_only_the_model_and_keeps_the_chats_place(self):
        self.use_store()
        server.STORE.put("abcdefgh12", dict(self.chat(), updated=5, title="Old"))
        req = FakeRequest("/api/chats/abcdefgh12/model", {"model": "n"})
        req.command = "PUT"
        self.assertEqual(req.go(), (200, {"ok": True}))
        saved = server.STORE.get("abcdefgh12")
        self.assertEqual((saved["model"], saved["updated"], saved["title"], len(saved["messages"])), ("n", 5, "Old", 2))
        self.assertEqual(server.STORE.model_of("abcdefgh12"), "n")
        for body in ({"model": ""}, {"model": 5}, {}):
            req = FakeRequest("/api/chats/abcdefgh12/model", body)
            req.command = "PUT"
            self.assertEqual(req.go()[0], 404)
        req = FakeRequest("/api/chats/zzzzzzzz99/model", {"model": "n"})  # no such chat
        req.command = "PUT"
        self.assertEqual(req.go()[0], 404)
        req = FakeRequest("/api/chats/abcdefgh12/model", {})  # POST is not a restore
        self.assertEqual(req.go()[0], 404)

    def test_the_card_is_busy_only_when_others_hold_it_and_no_model_is_on_it(self):
        gb = 1024 ** 3
        cases = ((0, 3 * gb, True),           # a game holds 3 GB, no model loaded
                 (0, 1 * gb, False),          # the desktop alone
                 (8 * gb, 11 * gb, False),    # a model is on the card: waking it costs nothing more
                 (0, 0, False))               # the card cannot be read: as before
        for on_card, used, busy in cases:
            ps = {"models": [{"name": "m", "size_vram": on_card}]} if on_card else {"models": []}
            with mock.patch.object(server, "ollama", return_value=ps), \
                    mock.patch.object(server.background, "_card", return_value=(used, 12 * gb if used else 0)):
                self.assertIs(server.card_busy(), busy, (on_card, used))
        with mock.patch.object(server, "ollama", side_effect=OSError):
            self.assertFalse(server.card_busy())

    def test_nothing_is_woken_while_a_reply_is_being_written(self):
        with server.replying():
            answer = server.warm(self.chat())
        self.assertFalse(answer["started"])
        self.assertEqual(self.engine.calls, [])

    def test_a_reply_by_another_model_stops_the_wake_up(self):
        server.warm(self.chat())
        self.started()
        server.stop_warm(unless="n")
        deadline = time.monotonic() + 2
        while server.warming() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(self.engine.stopped, ["m"])
        self.assertEqual(server.warming(), "")

    def test_a_reply_by_the_same_model_lets_it_finish(self):
        # Ollama answers the reply right after the wake-up, which has then read the chat already.
        server.warm(self.chat())
        self.started()
        server.stop_warm(unless="m")
        time.sleep(0.1)
        self.assertEqual(self.engine.stopped, [])
        self.assertEqual(server.warming(), "m")

    def test_the_status_says_which_model_wakes_up(self):
        server.warm(self.chat())
        self.started()
        with mock.patch.object(server, "ollama", side_effect=OSError("no engine")), \
                mock.patch.object(server, "start_ollama", return_value=True):
            self.assertEqual(server.status().get("waking"), "m")


class RouteTests(Base):
    def test_the_page_asks_for_it(self):
        code, answer = FakeRequest("/api/warm", self.chat()).go()
        self.assertEqual(code, 200)
        self.assertTrue(answer["started"])
        self.started()

    def test_a_bad_request_is_refused(self):
        code, answer = FakeRequest("/api/warm", {"model": "m"}).go()
        self.assertEqual(code, 400)
        self.assertFalse(self.engine.calls)

    def test_a_chat_request_for_another_model_stops_the_wake_up(self):
        server.warm(self.chat())
        self.started()
        with mock.patch.object(server.OPENER, "open", side_effect=OSError("no engine")), \
                mock.patch.object(server, "start_ollama", return_value=True):
            FakeRequest("/api/chat", self.chat(model="n")).go()
        deadline = time.monotonic() + 2
        while server.warming() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(self.engine.stopped, ["m"])


if __name__ == "__main__":
    unittest.main()
