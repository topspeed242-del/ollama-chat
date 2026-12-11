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
