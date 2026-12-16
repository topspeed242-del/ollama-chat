"""Spec 043: one model on Basalt. The engine layer (engine.py): names, the wire translation, the engine
process with its turns, freezes and retries, and how the server routes each model name to its engine.

No test reaches a real engine: the stand-in is tests/fake_engine.py, on a port the system gives it.

Run from the app folder:  python -m unittest discover -s tests
"""
import email.message
import fnmatch
import io
import json
import logging
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches a real engine

import agent_tools  # noqa: E402
import chat_memory  # noqa: E402
import engine  # noqa: E402
import fake_engine as fake  # noqa: E402
import helpers  # noqa: E402
import pictures  # noqa: E402
import server  # noqa: E402

logging.getLogger("ollama-chat").addHandler(logging.NullHandler())  # the freezes played here are meant
GB = 1024 ** 3
ASK = {"model": "qwen4:coder", "messages": [{"role": "user", "content": "hi"}]}

PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABh6FO1AAAAABJRU5ErkJggg=="
JPEG = "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAEBAQEBAQEBAQEBAQEBAQH/wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAACf/Z"


def sse(obj) -> bytes:
    return b"data: " + json.dumps(obj).encode("utf-8")


def delta(**fields) -> bytes:
    return sse({"choices": [{"index": 0, "delta": fields, "finish_reason": None}]})


def finish(reason: str = "stop") -> bytes:
    return sse({"choices": [{"index": 0, "delta": {}, "finish_reason": reason}]})


def usage(prompt: int, reply: int, per_second: float = 150.0) -> bytes:
    return sse({"choices": [], "usage": {"prompt_tokens": prompt, "completion_tokens": reply},
                "timings": {"predicted_per_second": per_second}})


def play(name: str, lines: list[bytes]) -> list[dict]:
    stream, out = engine.Stream(name), []
    for line in lines:
        out.extend(stream.feed(line))
    return out


class TranslateTests(unittest.TestCase):
    def test_mode_names(self):
        self.assertEqual(engine.mode_name("coder"), "qwen4:coder")
        self.assertEqual(engine.mode_of("qwen4:thinker"), "thinker")
        self.assertEqual(engine.mode_of("gemma4:12b"), "")
        self.assertEqual(engine.mode_of("qwen4:latest"), "")
        self.assertTrue(engine.is_mode("qwen4:everyday"))
        self.assertFalse(engine.is_mode("qwen4-slim-160:latest"))
        self.assertFalse(engine.is_mode(None))
        self.assertEqual(engine.title("qwen4:coder"), "Qwen4 · Coder")
        self.assertEqual(engine.title("qwen4:thinker"), "Qwen4 · Big thinker")

    def request(self, **more) -> dict:
        payload = {"model": "qwen4:coder", "stream": True, "keep_alive": "30m", "truncate": False,
                   "options": {"num_ctx": 128000},
                   "messages": [
                       {"role": "system", "content": "Be exact."},
                       {"role": "user", "content": "Read the file."},
                       {"role": "assistant", "content": "", "tool_calls": [
                           {"function": {"name": "read_file", "arguments": {"path": "notes.txt"}}}]},
                       {"role": "tool", "tool_name": "read_file", "content": "three lines"},
                       {"role": "user", "content": "And now?"}]}
        payload.update(more)
        return payload

    def test_a_request_is_put_in_openai_shape(self):
        out = engine.to_openai(self.request(think=True))
        self.assertEqual(out["model"], "qwen4")
        self.assertIs(out["stream"], True)
        self.assertEqual(out["stream_options"], {"include_usage": True})
        for gone in ("keep_alive", "options", "truncate", "think"):
            self.assertNotIn(gone, out)
        system, user, called, result, last = out["messages"]
        self.assertEqual(system, {"role": "system", "content": "Be exact."})
        self.assertEqual(user, {"role": "user", "content": "Read the file."})
        call = called["tool_calls"][0]
        self.assertEqual(call["id"], "call_1")
        self.assertEqual(call["type"], "function")
        self.assertEqual(call["function"]["name"], "read_file")
        self.assertEqual(json.loads(call["function"]["arguments"]), {"path": "notes.txt"})
        self.assertEqual(result["role"], "tool")
        self.assertEqual(result["tool_call_id"], "call_1")
        self.assertEqual(result["content"], "three lines")
        self.assertEqual(last["content"], "And now?")

    def test_two_calls_of_one_tool_keep_their_order(self):
        messages = [
            {"role": "user", "content": "both"},
            {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "read_file", "arguments": {"path": "a"}}},
                {"function": {"name": "read_file", "arguments": {"path": "b"}}}]},
            {"role": "tool", "tool_name": "read_file", "content": "A"},
            {"role": "tool", "tool_name": "read_file", "content": "B"},
            {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "web_search", "arguments": {"query": "x"}}}]},
            {"role": "tool", "tool_name": "web_search", "content": "found"}]
        out = engine.to_openai({"model": "qwen4:everyday", "messages": messages})["messages"]
        self.assertEqual([c["id"] for c in out[1]["tool_calls"]], ["call_1", "call_2"])
        self.assertEqual([out[2]["tool_call_id"], out[3]["tool_call_id"]], ["call_1", "call_2"])
        self.assertEqual(out[4]["tool_calls"][0]["id"], "call_3")
        self.assertEqual(out[5]["tool_call_id"], "call_3")
        # the same request gives the same text every time: the engine keeps its place in the chat
        again = engine.to_openai({"model": "qwen4:everyday", "messages": messages})["messages"]
        self.assertEqual(out, again)

    def test_a_result_without_its_call_still_gets_an_id(self):
        out = engine.to_openai({"model": "qwen4:everyday", "messages": [
            {"role": "tool", "tool_name": "read_file", "content": "left from a summary"}]})["messages"]
        self.assertTrue(out[0]["tool_call_id"])

    def test_a_picture_becomes_a_data_url(self):
        out = engine.to_openai({"model": "qwen4:everyday", "messages": [
            {"role": "user", "content": "What is this?", "images": [PNG, JPEG]}]})["messages"][0]
        self.assertEqual(out["content"][0], {"type": "text", "text": "What is this?"})
        self.assertEqual(out["content"][1], {"type": "image_url", "image_url": {"url": "data:image/png;base64," + PNG}})
        self.assertTrue(out["content"][2]["image_url"]["url"].startswith("data:image/jpeg;base64,/9j/"))
        self.assertNotIn("images", out)

    def effort(self, model: str, **more) -> str:
        return engine.to_openai(dict({"model": model, "messages": [{"role": "user", "content": "hi"}]}, **more))[
            "reasoning_effort"]

    def test_thinking_follows_the_mode(self):
        self.assertEqual(self.effort("qwen4:everyday"), "none")
        self.assertEqual(self.effort("qwen4:everyday", think=True), "low")
        self.assertEqual(self.effort("qwen4:coder"), "high")
        self.assertEqual(self.effort("qwen4:thinker", think=True), "max")
        self.assertEqual(self.effort("qwen4:thinker"), "max")
        self.assertEqual(self.effort("qwen4:coder", think=False), "none")
        self.assertEqual(self.effort("qwen4:coder", think="low"), "low")
        self.assertEqual(self.effort("qwen4:everyday", think="max"), "max")
        self.assertEqual(self.effort("qwen4:coder", think="medium"), "high")
        self.assertEqual(self.effort("qwen4:coder", think="xhigh"), "max")

    def test_the_reply_length_and_temperature(self):
        base = {"model": "qwen4:coder", "messages": [{"role": "user", "content": "hi"}]}
        self.assertEqual(engine.to_openai(base)["max_tokens"], -1)
        self.assertNotIn("temperature", engine.to_openai(base))
        out = engine.to_openai(dict(base, options={"num_ctx": 128000, "num_predict": 1, "temperature": 0.2}))
        self.assertEqual(out["max_tokens"], 1)
        self.assertEqual(out["temperature"], 0.2)

    def test_tools_are_passed_on(self):
        tools = [{"type": "function", "function": {"name": "read_file", "parameters": {"type": "object"}}}]
        out = engine.to_openai({"model": "qwen4:coder", "tools": tools, "messages": [{"role": "user", "content": "x"}]})
        self.assertEqual(out["tools"], tools)

    def test_basalts_too_long_wording_is_read(self):
        one = ("request exceeds the context window: prompt (140211 tokens) leaves no room to answer in the context "
               "(131072); requests are never truncated")
        two = ("request exceeds the context window: prompt (131000 tokens) + max tokens (500) exceeds the context "
               "(131072); requests are never truncated. Send a smaller max_tokens")
        self.assertEqual(engine.too_long(one), {"tokens": 140211, "room": 131072})
        self.assertEqual(engine.too_long(two), {"tokens": 131000, "room": 131072})
        self.assertEqual(engine.too_long("request exceeds the context window: the KV pool is full"),
                         {"tokens": 0, "room": 0})
        self.assertIsNone(engine.too_long("temperature must be a number"))
        self.assertIsNone(engine.too_long(""))


class StreamTests(unittest.TestCase):
    def test_text_thinking_and_counts(self):
        out = play("qwen4:coder", [
            delta(role="assistant", content=""),
            delta(reasoning_content="Let me "), delta(reasoning_content="see."),
            delta(content="Four"), delta(content="teen."),
            finish("stop"), usage(1200, 300, 150.0), b"data: [DONE]"])
        self.assertEqual("".join(p["message"].get("thinking", "") for p in out), "Let me see.")
        self.assertEqual("".join(p["message"].get("content", "") for p in out), "Fourteen.")
        self.assertTrue(all(p["model"] == "qwen4:coder" for p in out))
        self.assertEqual([p["done"] for p in out][-1], True)
        self.assertEqual(sum(1 for p in out if p["done"]), 1)
        last = out[-1]
        self.assertEqual(last["done_reason"], "stop")
        self.assertEqual(last["prompt_eval_count"], 1200)
        self.assertEqual(last["eval_count"], 300)
        self.assertEqual(last["eval_duration"], 2_000_000_000)  # 300 tokens at 150 a second, in nanoseconds

    def test_tool_call_pieces_become_one_call(self):
        out = play("qwen4:coder", [
            delta(tool_calls=[{"index": 0, "id": "call_ab", "type": "function",
                               "function": {"name": "read_file", "arguments": ""}}]),
            delta(tool_calls=[{"index": 0, "function": {"arguments": '{"pa'}}]),
            delta(tool_calls=[{"index": 0, "function": {"arguments": 'th": "C:/da'}}]),
            delta(tool_calls=[{"index": 0, "function": {"arguments": 'ta/a.txt"}'}}]),
            delta(tool_calls=[{"index": 1, "id": "call_cd", "type": "function",
                               "function": {"name": "web_search", "arguments": '{"query": "tea"}'}}]),
            finish("tool_calls"), usage(900, 40), b"data: [DONE]"])
        calls = [c for p in out for c in p["message"].get("tool_calls", [])]
        self.assertEqual(calls, [{"function": {"name": "read_file", "arguments": {"path": "C:/data/a.txt"}}},
                                 {"function": {"name": "web_search", "arguments": {"query": "tea"}}}])
        self.assertEqual(out[-1]["done_reason"], "stop")

    def test_arguments_that_do_not_parse_become_empty(self):
        out = play("qwen4:coder", [
            delta(tool_calls=[{"index": 0, "id": "c", "type": "function",
                               "function": {"name": "read_file", "arguments": '{"path": '}}]),
            finish("tool_calls"), usage(10, 5), b"data: [DONE]"])
        calls = [c for p in out for c in p["message"].get("tool_calls", [])]
        self.assertEqual(calls, [{"function": {"name": "read_file", "arguments": {}}}])

    def test_a_reply_cut_by_the_room(self):
        out = play("qwen4:everyday", [delta(content="and so"), finish("length"), usage(127000, 990), b"data: [DONE]"])
        self.assertEqual(out[-1]["done_reason"], "length")

    def test_the_end_without_counts_still_ends(self):
        out = play("qwen4:everyday", [delta(content="ok"), finish("stop"), b"data: [DONE]"])
        self.assertTrue(out[-1]["done"])
        self.assertEqual(out[-1]["eval_count"], 0)

    def test_keep_alive_lines_are_not_progress(self):
        stream = engine.Stream("qwen4:coder")
        self.assertEqual(stream.feed(b": keep-alive"), [])
        self.assertEqual(stream.feed(b""), [])
        self.assertFalse(stream.progress)
        stream.feed(delta(role="assistant", content=""))
        self.assertFalse(stream.progress)  # the opening line carries no text yet
        stream.feed(delta(reasoning_content="hm"))
        self.assertTrue(stream.progress)
        stream.progress = False
        stream.feed(b": keep-alive")
        self.assertFalse(stream.progress)

    def test_an_error_in_the_stream_is_an_error_line(self):
        out = play("qwen4:coder", [delta(content="half"), sse({"error": {"message": "the engine stopped"}})])
        self.assertEqual(out[-1], {"error": "the engine stopped"})


def text_of(lines) -> str:
    return "".join((p.get("message") or {}).get("content", "") for p in lines)


class EngineBase(unittest.TestCase):
    """A Basalt whose engine is a FakeEngine started by a FakeHost; timings are a fraction of the real ones."""

    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        self.folder = os.path.join(self.root, "basalt")
        os.makedirs(os.path.join(self.folder, "bin"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        open(os.path.join(self.folder, "bin", engine.EXE), "w").close()
        self.model = os.path.join(self.root, "model.basalt")
        open(self.model, "w").close()
        self.host = fake.FakeHost()
        self.port = fake.free_port()
        self.b = self.basalt()

    def basalt(self, **conf) -> "engine.Basalt":
        b = engine.Basalt()
        b.popen, b.kill, b.alive, b.born = self.host.popen, self.host.kill, self.host.alive, self.host.born
        b.free_memory = lambda: 24 * GB  # plenty: over LOW_FREE, so no answer carries the low-memory word
        b.POLL, b.FREEZE, b.SETTLE = 0.02, 0.3, 0.4
        b.configure(dict({"folder": self.folder, "model": self.model, "port": self.port, "dlls": "",
                          "options": {}, "engine_options": {}}, **conf), self.root)
        return b

    def tearDown(self):
        self.b.stop("the test is over")
        self.host.stop_all()

    def config(self) -> dict:
        with open(os.path.join(self.root, "basalt.json"), encoding="utf-8") as f:
            return json.load(f)


class ProcessTests(EngineBase):
    def test_the_config_file_the_engine_gets(self):
        dlls = os.path.join(self.root, "dlls")
        self.b = self.basalt(dlls=dlls, options={"drafter": "mtp"}, engine_options={"stall-seconds": 30})
        self.b.ensure()
        c = self.config()
        self.assertEqual(c["version"], 2)
        self.assertEqual(c["models"], [{"model": self.model.replace("\\", "/"), "alias": "qwen4", "gpu": 0,
                                        "kv": "int8", "max-context": 131072, "vision": "dynamic", "drafter": "mtp"}])
        self.assertEqual(c["engine"], {"ram-reserve-mib": 5120, "stall-seconds": 30})
        self.assertEqual(c["server"], {"host": "127.0.0.1", "port": self.port})
        cmd, kwargs = self.host.commands[0]
        self.assertEqual(cmd[0], os.path.join(self.folder, "bin", engine.EXE))
        self.assertEqual(cmd[1:3], ["serve", "--config"])
        self.assertEqual(kwargs["cwd"], self.folder)
        self.assertTrue(kwargs["env"]["PATH"].startswith(dlls + os.pathsep))

    def test_start_waits_until_loaded(self):
        self.host.engine["slow_start"] = 0.4
        seen = []
        thread = threading.Thread(target=self.b.ensure)
        thread.start()
        while thread.is_alive():
            seen.append(self.b.state())
            time.sleep(0.02)
        thread.join()
        self.assertIn("starting", [s["state"] for s in seen])
        self.assertTrue(any(s["percent"] > 0 for s in seen if s["state"] == "starting"))
        self.assertEqual(self.b.state()["state"], "ready")
        self.assertTrue(self.b.ready())

    def test_not_set_up_says_what_is_missing(self):
        self.b = self.basalt(folder="")
        self.assertIn("folder", self.b.problem())
        with self.assertRaises(engine.NotSetUp):
            self.b.ensure()
        self.b = self.basalt(model=os.path.join(self.root, "gone.basalt"))
        self.assertIn("model file", self.b.problem())
        self.b = self.basalt(folder=os.path.join(self.root, "elsewhere"))
        self.assertIn("not found", self.b.problem())
        self.assertEqual(self.host.started, 0)
        self.assertEqual(self.basalt().problem(), "")

    def test_low_memory_stops_the_start_until_forced(self):
        self.b.free_memory = lambda: 3 * GB
        with self.assertRaises(engine.LowMemory) as caught:
            self.b.ensure()
        self.assertEqual(caught.exception.free_gb, 3.0)
        self.assertEqual(self.host.started, 0)
        self.b.ensure(force=True)
        self.assertTrue(self.b.ready())

    def test_an_engine_left_running_is_adopted(self):
        self.b.ensure()
        later = self.basalt()  # the app was killed and started again: nothing remembered but the pid file
        later.ensure()
        self.assertEqual(self.host.started, 1)
        self.assertTrue(later.ready())
        self.assertEqual(later.chat(ASK)["message"]["content"], "ok")
        self.assertTrue(later.stop("checked"))
        self.assertEqual(self.host.engines, {})

    def test_a_pid_file_of_a_dead_engine_is_not_trusted(self):
        self.b.ensure()
        self.host.stop_all()  # it died with the PC; its pid file stayed
        later = self.basalt()
        later.ensure()
        self.assertEqual(self.host.started, 2)
        self.b = later

    def test_a_stranger_on_the_port_is_not_adopted(self):
        stranger = fake.FakeEngine(port=self.port, service="something else")
        try:
            self.b.ensure()
            self.assertNotEqual(self.config()["server"]["port"], self.port)
            self.assertTrue(self.b.ready())
            self.assertEqual(self.b.chat(ASK)["message"]["content"], "ok")
            self.assertEqual(stranger.log["requests"], [])
        finally:
            stranger.stop()

    # ---- the final review: a pid alone does not say whose process it is

    def test_the_pid_file_says_when_the_engine_began(self):
        self.b.ensure()
        with open(os.path.join(self.root, "basalt.pid"), encoding="utf-8") as f:
            left = json.load(f)
        self.assertEqual(left["born"], self.host.born(left["pid"]))

    def test_another_program_with_the_old_pid_is_not_adopted_and_never_killed(self):
        """The PC went off with the engine loaded. After the restart the pid in the file belongs to another
        program, and an engine that somebody else started answers on the port."""
        self.b.ensure()
        pid = next(iter(self.host.engines))
        self.host.births[pid] += 500  # the same number, a program that began later
        killed = []
        later = self.basalt()
        later.kill = lambda p: (killed.append(p), self.host.kill(p))
        later.ensure()
        self.assertEqual(self.host.started, 2)  # an engine of its own, on the next port
        self.assertNotEqual(self.config()["server"]["port"], self.port)
        self.assertTrue(later.stop("checked"))
        self.assertNotIn(pid, killed)
        self.assertIn(pid, self.host.engines)  # the other program still runs
        self.b = later

    def test_a_pid_file_that_does_not_say_when_is_not_trusted(self):
        self.b.ensure()
        path = os.path.join(self.root, "basalt.pid")
        with open(path, encoding="utf-8") as f:
            left = json.load(f)
        del left["born"]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(left, f)
        later = self.basalt()
        later.ensure()
        self.assertEqual(self.host.started, 2)
        self.b = later

    def test_an_adopted_engine_whose_pid_changed_hands_is_not_killed(self):
        self.b.ensure()
        pid = next(iter(self.host.engines))
        killed = []
        later = self.basalt()
        later.kill = lambda p: (killed.append(p), self.host.kill(p))
        later.ensure()
        self.assertEqual(self.host.started, 1)  # adopted
        self.host.births[pid] += 500  # that engine ended and its number went to another program
        later.stop("the owner pressed Unload")
        self.assertEqual(killed, [])
        self.assertEqual(later.state()["state"], "stopped")

    def test_an_engine_that_ended_by_itself_is_not_killed_by_its_number(self):
        self.b.ensure()
        pid = next(iter(self.host.engines))
        killed = []
        self.b.kill = lambda p: (killed.append(p), self.host.kill(p))
        self.host.kill(pid)  # it ended by itself: the number is free for any program
        self.b.stop("the owner pressed Unload")
        self.assertEqual(killed, [])
        self.assertEqual(self.b.state()["state"], "stopped")

    # ---- the final review: an engine nobody waits for is still looked after

    def test_a_start_nobody_waits_for_is_finished_by_the_tick(self):
        """The owner pressed Stop while the model was starting and wrote nothing more."""
        self.host.engine["slow_start"] = 0.3
        now = [1000.0]
        self.b.clock = lambda: now[0]
        with self.assertRaises(engine.Stopped):
            self.b.ensure(stop=lambda: True)
        self.assertEqual(self.b.state()["state"], "starting")
        time.sleep(0.5)  # it finishes loading by itself
        self.assertFalse(self.b.tick(False))
        self.assertEqual(self.b.state()["state"], "ready")
        self.assertTrue(self.b.ready())
        now[0] += 1801
        self.assertTrue(self.b.tick(False))  # and the 30 minutes count for it
        self.assertEqual(self.host.engines, {})

    def test_a_start_nobody_waits_for_that_dies_is_noticed_by_the_tick(self):
        self.host.engine["slow_start"] = 5.0
        with self.assertRaises(engine.Stopped):
            self.b.ensure(stop=lambda: True)
        self.host.stop_all()  # it died while loading
        self.b.tick(False)
        self.assertEqual(self.b.state()["state"], "stopped")
        self.assertIn("basalt.log", self.b.state()["note"])

    def test_a_start_nobody_waits_for_gets_no_more_than_its_three_minutes(self):
        self.host.engine["slow_start"] = 60.0
        self.b.START_WAIT = 0.2
        with self.assertRaises(engine.Stopped):
            self.b.ensure(stop=lambda: True)
        time.sleep(0.3)
        self.b.tick(False)
        self.assertEqual(self.b.state()["state"], "stopped")
        self.assertEqual(self.host.engines, {})
        self.assertIn("three minutes", self.b.state()["note"])

    def test_the_tick_leaves_a_start_alone_while_somebody_waits_for_it(self):
        self.host.engine["slow_start"] = 0.4
        thread = threading.Thread(target=self.b.ensure)
        thread.start()
        while thread.is_alive():
            self.assertFalse(self.b.tick(False))
            time.sleep(0.02)
        thread.join()
        self.assertTrue(self.b.ready())
        self.assertEqual(self.host.started, 1)

    def test_an_engine_left_running_is_found_by_the_tick(self):
        """The app was killed and started again, and nobody writes a message: the engine left running is
        still the app's to stop."""
        self.b.ensure()
        later = self.basalt()
        now = [5000.0]
        later.clock = lambda: now[0]
        self.assertFalse(later.tick(False))
        self.assertFalse(later.tick(False))
        self.assertTrue(later.ready())
        self.assertEqual(self.host.started, 1)
        now[0] += 1801
        self.assertTrue(later.tick(False))
        self.assertEqual(self.host.engines, {})

    def test_stop_kills_it_and_removes_the_pid_file(self):
        self.b.ensure()
        self.assertTrue(os.path.isfile(os.path.join(self.root, "basalt.pid")))
        self.assertTrue(self.b.stop("asked"))
        self.assertEqual(self.host.engines, {})
        self.assertFalse(os.path.exists(os.path.join(self.root, "basalt.pid")))
        self.assertEqual(self.b.state()["state"], "stopped")
        self.assertFalse(self.b.stop("again"))

    def test_idle_for_30_minutes_stops_it(self):
        now = [1000.0]
        self.b.clock = lambda: now[0]
        self.b.ensure()
        now[0] += 1799
        self.assertFalse(self.b.tick(False))
        now[0] += 2
        self.assertFalse(self.b.tick(True))   # the app is busy with a reply: not now
        self.assertTrue(self.b.ready())
        self.assertTrue(self.b.tick(False))
        self.assertFalse(self.b.ready())
        self.assertFalse(self.b.tick(False))  # nothing left to stop

    def test_ollamas_models_are_freed_before_a_start(self):
        freed = []
        self.b.before_start = lambda: freed.append(1)
        self.b.ensure()
        self.b.ensure()
        self.assertEqual(freed, [1])

    def test_a_stop_during_the_start_leaves_no_complaint(self):
        self.host.engine["slow_start"] = 5.0
        failed = []

        def start():
            try:
                self.b.ensure()
            except engine.EngineError as exc:
                failed.append(exc)
        thread = threading.Thread(target=start)
        thread.start()
        while self.b.state()["state"] != "starting":
            time.sleep(0.01)
        self.b.stop("the owner pressed Unload")
        thread.join(5)
        self.assertEqual(len(failed), 1)
        self.assertEqual(self.b.state(), {"state": "stopped", "percent": 0, "note": ""})

    def test_an_engine_that_dies_at_start_is_an_error(self):
        self.host.dies_at_start = True
        with self.assertRaises(engine.EngineError):
            self.b.ensure()
        self.assertEqual(self.b.state()["state"], "stopped")


class CallTests(EngineBase):
    def test_a_reply_arrives_in_ollamas_shape(self):
        self.host.script.append(fake.say("Fourteen.", thinking="Let me see.", prompt=1200, reply=300, speed=150.0,
                                         calls=[("read_file", {"path": "a.txt"})]))
        reply = self.b.chat(ASK)
        self.assertEqual(reply["message"]["content"], "Fourteen.")
        self.assertEqual(reply["message"]["thinking"], "Let me see.")
        self.assertEqual(reply["message"]["tool_calls"], [{"function": {"name": "read_file", "arguments": {"path": "a.txt"}}}])
        self.assertTrue(reply["done"])
        self.assertEqual((reply["prompt_eval_count"], reply["eval_count"]), (1200, 300))
        sent = self.host.log["requests"][0]
        self.assertEqual(sent["model"], "qwen4")
        self.assertEqual(sent["reasoning_effort"], "high")

    def test_a_stream_gives_ollama_lines(self):
        self.host.script.append(fake.say("one two three", pieces=3))
        lines = list(self.b.stream(ASK))
        self.assertEqual(text_of(lines), "one two three")
        self.assertTrue(lines[-1]["done"])
        self.assertGreaterEqual(sum(1 for p in lines if p["message"].get("content")), 3)

    def test_too_long_is_raised_with_its_numbers(self):
        self.host.script.append(fake.refuse(140211, 131072))
        with self.assertRaises(engine.TooLong) as caught:
            list(self.b.stream(ASK))
        self.assertEqual((caught.exception.tokens, caught.exception.room), (140211, 131072))
        self.assertEqual(self.host.started, 1)  # a refusal is no reason to restart the engine
        self.assertEqual(self.b.chat(ASK)["message"]["content"], "ok")  # and the engine is free again

    def test_another_refusal_is_an_error_without_a_restart(self):
        self.host.script.append(fake.fail(400, "temperature must be a number"))
        with self.assertRaises(engine.EngineError) as caught:
            self.b.chat(ASK)
        self.assertIn("temperature", str(caught.exception))
        self.assertEqual(self.host.started, 1)

    def test_two_requests_take_turns(self):
        self.host.script += [fake.say("first", pieces=5, gap=0.12), fake.say("second")]
        got = {}
        one = threading.Thread(target=lambda: got.update(a=self.b.chat(ASK)["message"]["content"]))
        two = threading.Thread(target=lambda: got.update(b=self.b.chat(ASK)["message"]["content"]))
        one.start()
        time.sleep(0.1)
        two.start()  # waits 0.5 s for its turn: longer than FREEZE, and no freeze
        one.join(10)
        two.join(10)
        self.assertEqual(got, {"a": "first", "b": "second"})
        self.assertEqual(self.host.log["most"], 1)
        self.assertEqual(self.host.started, 1)

    def test_a_closed_stream_frees_the_engine(self):
        self.host.script += [fake.say("a long answer that is given up", pieces=30, gap=0.05), fake.say("next")]
        lines = self.b.stream(ASK)
        next(lines)
        lines.close()  # the page pressed Stop
        began = time.monotonic()
        self.assertEqual(self.b.chat(ASK)["message"]["content"], "next")
        self.assertLess(time.monotonic() - began, 1.0)
        self.assertEqual(self.host.started, 1)

    def test_a_call_that_takes_too_long_is_an_error_not_a_cancel(self):
        self.b.FREEZE = 10
        self.host.script.append(fake.silent(3, "late"))
        with self.assertRaises(engine.EngineError) as caught:
            self.b.chat(ASK, timeout=0.3)
        self.assertNotIsInstance(caught.exception, engine.Stopped)
        self.assertIn("longer than", str(caught.exception))

    def test_stop_ends_a_call(self):
        self.host.script.append(fake.say("a long answer that is given up", pieces=30, gap=0.05))
        began = time.monotonic()
        with self.assertRaises(engine.Stopped):
            self.b.chat(ASK, stop=lambda: time.monotonic() - began > 0.2)
        self.assertLess(time.monotonic() - began, 1.0)
        self.assertEqual(self.host.started, 1)

    def test_stop_hangs_up_on_the_engine(self):
        # Seen on the real engine (15 Dec 2026): the app gave the answer up, but the engine wrote on for half a
        # minute and the next message waited behind it. The engine only stops when its client hangs up.
        self.host.script.append(fake.say("word " * 400, pieces=400, gap=0.02))  # 8 seconds if nobody hangs up
        began = time.monotonic()
        lines = self.b.stream(ASK, stop=lambda: time.monotonic() - began > 0.3)
        with self.assertRaises(engine.Stopped):
            for _ in lines:
                pass
        self.assertTrue(until(lambda: self.host.log["left_early"] == 1, 1.5), "the engine was not hung up on")
        self.assertEqual(self.host.log["now"], 0)

    def test_a_page_that_stops_reading_hangs_up_on_the_engine(self):
        self.host.script.append(fake.say("word " * 400, pieces=400, gap=0.02))
        lines = self.b.stream(ASK)
        for n, _ in enumerate(lines):
            if n == 5:
                break
        lines.close()  # what the server does when the page went away
        self.assertTrue(until(lambda: self.host.log["left_early"] == 1, 1.5), "the engine was not hung up on")
        self.assertEqual(self.b.chat(ASK)["message"]["content"], "ok")  # the next message is answered at once


class LowFreeTests(EngineBase):
    """43.2: a start with little free memory is said once, with the first line of the next answer in a chat."""

    def low(self, lines) -> list:
        return [line["low_free"] for line in lines if "low_free" in line]

    def test_a_start_with_little_free_memory_is_said_with_the_first_line(self):
        self.b.free_memory = lambda: int(15.4 * GB)
        self.host.script.append(fake.say("fine", pieces=3))
        lines = list(self.b.stream(ASK, kind="chat"))
        self.assertEqual(lines[0].get("low_free"), 15.4)
        self.assertEqual(self.low(lines), [15.4])  # one line carries it, the others are as they were
        self.assertEqual(text_of(lines), "fine")
        self.assertTrue(lines[-1]["done"])

    def test_enough_free_memory_says_nothing(self):
        self.b.free_memory = lambda: engine.Basalt.LOW_FREE
        self.host.script.append(fake.say("fine"))
        self.assertEqual(self.low(list(self.b.stream(ASK, kind="chat"))), [])

    def test_the_line_is_18_gib_as_the_app_counts_it(self):
        # the engine counts about 4 GiB less than the app (measured 15 Dec 2026: 16.4 against 20.5);
        # under 14 GiB of the engine's own count the freezes came
        self.assertEqual(engine.Basalt.LOW_FREE, 18 * GB)
        self.assertGreater(engine.Basalt.LOW_FREE, engine.Basalt.MIN_FREE)

    def test_it_is_said_once_for_a_start(self):
        self.b.free_memory = lambda: 15 * GB
        self.host.script += [fake.say("one"), fake.say("two")]
        self.assertEqual(self.low(list(self.b.stream(ASK, kind="chat"))), [15.0])
        self.assertEqual(self.low(list(self.b.stream(ASK, kind="chat"))), [])
        self.assertEqual(self.host.started, 1)

    def test_work_that_is_not_a_chat_does_not_use_it_up(self):
        self.b.free_memory = lambda: 15 * GB
        self.host.script += [fake.say("awake"), fake.say("fine"), fake.say("whole")]
        self.assertEqual(self.low(list(self.b.stream(ASK, kind="wake-up"))), [])
        self.assertEqual(self.b.chat(ASK, kind="helper")["message"]["content"], "fine")
        whole = self.b.chat(ASK)  # an answer taken whole is never the page's: nobody would read the word
        self.assertEqual(whole["message"]["content"], "whole")
        self.assertNotIn("low_free", whole)
        self.host.script.append(fake.say("answer"))
        self.assertEqual(self.low(list(self.b.stream(ASK, kind="chat"))), [15.0])

    def test_a_restart_says_what_it_found_free_itself(self):
        self.b.free_memory = lambda: (16 if self.host.started else 15) * GB  # the first start, then the second
        self.host.script += [fake.freeze(first="half "), fake.say("whole")]
        lines = list(self.b.stream(ASK, kind="chat"))
        at = lines.index({"restart": True})
        self.assertEqual(self.low(lines[:at]), [15.0])
        self.assertEqual(self.low(lines[at + 1:]), [16.0])
        self.assertEqual(text_of(lines[at + 1:]), "whole")

    def test_a_restart_with_enough_memory_says_nothing_more(self):
        self.b.free_memory = lambda: (24 if self.host.started else 15) * GB
        self.host.script += [fake.freeze(first="half "), fake.say("whole")]
        lines = list(self.b.stream(ASK, kind="chat"))
        at = lines.index({"restart": True})
        self.assertEqual(self.low(lines[:at]), [15.0])
        self.assertEqual(self.low(lines[at:]), [])

    def test_a_restart_waits_until_the_killed_engines_memory_is_back(self):
        # measured 15 Dec 2026: 7 GiB free for half a second after the kill, 20.5 after 1.6 s. Without the wait
        # the restart would read 7 and call the memory low.
        after_kill = iter([7, 7, 7.2, 9.9, 14, 20.5])
        looks = []

        def free():
            if not self.host.started or not self.host.script:  # the first start, and the second one's own look
                return int(20.5 * GB)
            looks.append(next(after_kill, 20.5))
            return int(looks[-1] * GB)
        self.b.free_memory = free
        self.host.script += [fake.freeze(first="half "), fake.say("whole")]
        lines = list(self.b.stream(ASK, kind="chat"))
        self.assertEqual(text_of(lines[lines.index({"restart": True}):]), "whole")
        self.assertEqual(self.low(lines), [])
        self.assertEqual(looks[-1], 20.5, "it looked until the memory was back")
        self.assertGreaterEqual(len(looks), 6)

    def test_the_wait_ends_when_the_memory_stopped_rising_lower_than_before(self):
        # another program took some of it meanwhile: 16 GiB is all that comes back
        after_kill = iter([7, 7, 12, 16])
        self.b.free_memory = lambda: int((20.5 if not self.host.started else next(after_kill, 16)) * GB)
        self.host.script += [fake.freeze(), fake.say("whole")]
        began = time.monotonic()
        lines = list(self.b.stream(ASK, kind="chat"))
        self.assertEqual(self.low(lines), [16.0])
        self.assertLess(time.monotonic() - began, 2.5)

    def test_the_wait_is_short_when_nothing_comes_back(self):
        self.b.SETTLE = 0.2
        self.b.free_memory = lambda: (20 if not self.host.started else 7) * GB
        self.host.script += [fake.freeze(), fake.say("whole")]
        began = time.monotonic()
        lines = list(self.b.stream(ASK, kind="chat"))
        self.assertEqual(text_of(lines), "whole")
        self.assertEqual(self.low(lines), [7.0])
        self.assertLess(time.monotonic() - began, 2.5)

    def test_an_engine_that_was_left_running_is_not_guessed_at(self):
        self.b.free_memory = lambda: 15 * GB
        self.b.ensure()
        again = self.basalt()            # the app was closed and opened: it finds the engine and uses it
        again.free_memory = lambda: 15 * GB
        self.host.script.append(fake.say("fine"))
        self.assertEqual(self.low(list(again.stream(ASK, kind="chat"))), [])
        self.assertEqual(self.host.started, 1)
        again.stop("the test is over")


class MemoryTests(EngineBase):
    """43.3: what the page shows under the model's name: the PC's free memory, in GB."""

    def test_while_the_model_rests_it_is_what_is_free_now(self):
        self.b.free_memory = lambda: int(21.04 * GB)
        self.assertEqual(self.b.memory(), {"gb": 21.0, "at": "now", "low": False})
        self.assertEqual(self.host.started, 0)  # looking starts nothing

    def test_while_it_is_loaded_it_is_what_was_free_at_its_start(self):
        self.b.free_memory = lambda: (7 if self.host.started else 21) * GB  # the engine holds the rest itself
        self.b.ensure()
        self.assertEqual(self.b.memory(), {"gb": 21.0, "at": "start", "low": False})
        self.b.stop("the test goes on")
        self.assertEqual(self.b.memory(), {"gb": 7.0, "at": "now", "low": True})  # resting again: what is free now

    def test_it_is_the_start_s_number_while_the_model_is_still_starting(self):
        self.host.engine["slow_start"] = 0.4
        self.b.free_memory = lambda: (7 if self.host.started else 21) * GB
        thread = threading.Thread(target=self.b.ensure)
        thread.start()
        self.assertTrue(until(lambda: self.b.state()["state"] == "starting" and self.host.started == 1))
        self.assertEqual(self.b.memory(), {"gb": 21.0, "at": "start", "low": False})
        thread.join(5)

    def test_little_free_memory_is_marked_by_the_line_of_the_note(self):
        self.b.free_memory = lambda: int(15.4 * GB)
        self.assertEqual(self.b.memory(), {"gb": 15.4, "at": "now", "low": True})
        self.b.ensure()
        self.assertEqual(self.b.memory(), {"gb": 15.4, "at": "start", "low": True})
        self.b.stop("the test goes on")
        self.b.free_memory = lambda: engine.Basalt.LOW_FREE
        self.assertEqual(self.b.memory(), {"gb": 18.0, "at": "now", "low": False})

    def test_an_engine_that_was_left_running_says_nothing(self):
        self.b.ensure()
        again = self.basalt()  # the app was closed and opened: it finds the engine and uses it
        again.ensure()
        self.assertEqual(self.host.started, 1)
        self.assertIsNone(again.memory())
        again.stop("the test is over")

    def test_memory_that_cannot_be_read_says_nothing(self):
        self.b.free_memory = lambda: None
        self.assertIsNone(self.b.memory())


class FreezeTests(EngineBase):
    SECRET = {"model": "qwen4:coder", "messages": [{"role": "user", "content": "the quince orchard"}]}

    def test_a_freeze_restarts_and_asks_again(self):
        self.host.script += [fake.freeze(first="half "), fake.say("whole")]
        lines = list(self.b.stream(self.SECRET, kind="chat"))
        at = lines.index({"restart": True})
        self.assertEqual(text_of(lines[:at]), "half ")
        self.assertEqual(text_of(lines[at + 1:]), "whole")
        self.assertTrue(lines[-1]["done"])
        self.assertEqual(self.host.started, 2)
        with open(os.path.join(self.root, "freezes.log"), encoding="utf-8") as f:
            log = f.read().splitlines()
        self.assertEqual(len(log), 1)
        self.assertIn("chat", log[0])
        self.assertIn("coder", log[0])
        self.assertNotIn("quince", log[0])

    def test_a_second_freeze_is_an_error_line(self):
        self.host.script += [fake.freeze(), fake.freeze()]
        lines = list(self.b.stream(ASK))
        self.assertEqual(lines[0], {"restart": True})
        self.assertEqual(lines[-1]["code"], "engine_froze")
        self.assertIn("error", lines[-1])
        self.assertEqual(self.host.started, 2)
        self.assertEqual(self.host.engines, {})  # a frozen engine is not left holding the card

    def test_two_freezes_do_not_blame_the_memory(self):
        # 43.2: measured on 15 Dec 2026, little free memory makes answers slower and does not make them stop
        # (54 requests with 10 GiB of the model on the SSD, no freeze). The error keeps its words.
        self.b.free_memory = lambda: int(15.4 * GB)
        self.host.script += [fake.freeze(), fake.freeze()]
        lines = list(self.b.stream(ASK))
        self.assertEqual(lines[-1]["code"], "engine_froze")
        self.assertEqual(lines[-1]["error"], "The engine stopped twice on this request. Try again in a moment.")

    def test_a_long_read_is_not_a_freeze(self):
        self.b.READ_SPEED = 20000.0  # 60,000 characters: one second to read, on top of FREEZE
        long_chat = {"model": "qwen4:coder", "messages": [{"role": "user", "content": "x" * 60000}]}
        self.host.script.append(fake.silent(0.9, "read it"))
        lines = list(self.b.stream(long_chat))
        self.assertNotIn({"restart": True}, lines)
        self.assertEqual(text_of(lines), "read it")
        self.assertEqual(self.host.started, 1)

    def test_silence_before_the_first_word_of_a_short_chat_is_a_freeze(self):
        self.host.script += [fake.silent(5.0, "too late"), fake.say("fine")]
        began = time.monotonic()
        lines = list(self.b.stream(ASK))
        self.assertIn({"restart": True}, lines)
        self.assertEqual(text_of(lines), "fine")
        self.assertLess(time.monotonic() - began, 3.0)

    def test_a_dropped_engine_is_retried(self):
        self.host.script += [fake.drop(first="ha"), fake.say("fine")]
        lines = list(self.b.stream(ASK))
        self.assertIn({"restart": True}, lines)
        self.assertEqual(text_of(lines[lines.index({"restart": True}):]), "fine")

    def test_the_restart_does_not_stop_at_low_memory(self):
        # the owner got past the memory warning once; the restart after a freeze must not ask again
        self.b.ensure()
        self.b.free_memory = lambda: 3 * GB
        self.host.script += [fake.freeze(), fake.say("fine")]
        self.assertEqual(text_of(self.b.stream(ASK)), "fine")

    def test_a_5xx_is_retried(self):
        self.host.script += [fake.fail(503, "the engine exited"), fake.say("fine")]
        self.assertEqual(self.b.chat(ASK)["message"]["content"], "fine")
        self.assertEqual(self.host.started, 2)

    def test_chat_starts_over_after_a_restart(self):
        self.host.script += [fake.freeze(first="half "), fake.say("whole", thinking="again")]
        reply = self.b.chat(ASK)
        self.assertEqual(reply["message"]["content"], "whole")
        self.assertEqual(reply["message"]["thinking"], "again")

    def test_a_second_freeze_in_chat_is_an_error(self):
        self.host.script += [fake.freeze(), fake.freeze()]
        with self.assertRaises(engine.EngineError):
            self.b.chat(ASK)

    def test_an_unload_in_the_middle_is_not_retried(self):
        self.host.script.append(fake.say("a long answer that is cut off", pieces=30, gap=0.05))
        lines = self.b.stream(ASK)
        first = next(lines)
        self.assertIn("message", first)
        self.b.stop("the owner pressed Unload")
        rest = list(lines)
        self.assertEqual(rest[-1]["code"], "engine_stopped")
        self.assertNotIn({"restart": True}, rest)
        self.assertEqual(self.host.started, 1)


# ---------------------------------------------------------------- the server routes each name to its engine

ROLES = {"everyday": "gemma:12b", "coder": "slim:latest", "thinker": "bonsai:27b", "cloud": "kimi:cloud",
         "notes": "slim:latest"}
APP_PORT = 8796


class Page(server.Handler):
    """A request made on this PC, without a network connection. Keeps what the handler sent back."""

    def __init__(self, path, body=None, command="POST"):  # noqa: D107 - no socket
        self.command, self.path, self.body, self.answer = command, path, body, None
        self.headers = email.message.Message()
        self.headers["Host"] = f"127.0.0.1:{APP_PORT}"
        self.headers["Origin"] = f"http://127.0.0.1:{APP_PORT}"
        self.status, self.sent, self.wfile = 0, {}, io.BytesIO()

    def send_json(self, code, obj):
        self.answer = (code, obj)

    def read_json(self):
        return self.body

    def send_response(self, code, message=None):
        self.status = code

    def send_header(self, name, value):
        self.sent[name] = value

    def end_headers(self):
        pass

    def go(self):
        self.handle_request(True)
        return self.answer

    def lines(self) -> list[dict]:
        return [json.loads(x) for x in self.wfile.getvalue().decode("utf-8").splitlines() if x.strip()]


class ServerBase(EngineBase):
    """The app with its settings in a folder of the test, Basalt played by the fake, and an Ollama that fails
    the test when a chat is sent to it."""
    ENGINE = "basalt"

    def setUp(self):
        super().setUp()
        server.configure(APP_PORT, self.root)
        self.settings(engine=self.ENGINE)
        self.kept = server.BASALT
        server.BASALT = self.b
        for known in (server._sizes, server._caps, server._levels):
            known.clear()
        server._ollama_looked = 0.0
        self.asked = []  # what was asked of Ollama

        def ollama(path, payload=None, timeout=5.0):
            self.asked.append((path, payload))
            if path == "api/ps":
                return {"models": []}
            if path == "api/version":
                return {"version": "0.40.22"}
            if path == "api/tags":
                return {"models": [{"name": n, "size": 8 * GB, "digest": n}
                                   for n in dict.fromkeys(ROLES.values()) if "cloud" not in n]}
            if path == "api/show":
                return {"capabilities": ["completion"]}
            raise AssertionError(f"Ollama was asked for {path}")
        patch = mock.patch.object(server, "ollama", ollama)
        patch.start()
        self.addCleanup(patch.stop)
        for real in ("start_ollama", "restart_ollama"):  # the owner's Ollama is not a test's to start or stop
            patch = mock.patch.object(server, real, side_effect=AssertionError(f"a test reached {real}()"))
            patch.start()
            self.addCleanup(patch.stop)

    def tearDown(self):
        server.stop_warm()
        server.BASALT = self.kept
        super().tearDown()
        server.configure(8770, server.APP_DIR)

    def settings(self, **more):
        data = {"model_roles": dict(ROLES), "cloud_on": False,
                "basalt": {"folder": self.folder, "model": self.model, "port": self.port}}
        data.update(more)
        with open(os.path.join(self.root, "settings.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)

    def sent(self, i: int = -1) -> dict:
        return self.host.log["requests"][i]


class RoutingTests(ServerBase):
    def test_settings_default_to_ollama(self):
        os.remove(os.path.join(self.root, "settings.json"))
        s = agent_tools.load_settings()
        self.assertEqual(s["engine"], "ollama")
        self.assertEqual(s["basalt"], {"folder": "", "model": "", "port": 8091, "dlls": "", "options": {},
                                       "engine_options": {}})
        self.assertEqual(server.engine_kind(), "ollama")

    def test_the_page_never_gets_the_engines_folders(self):
        self.assertEqual(agent_tools.public_settings()["engine"], "basalt")
        self.assertNotIn("basalt", agent_tools.public_settings())

    def test_roles_with_basalt_are_the_three_modes(self):
        self.assertEqual(server.roles_now(), {"everyday": "qwen4:everyday", "coder": "qwen4:coder",
                                              "thinker": "qwen4:thinker", "cloud": "kimi:cloud"})
        self.assertEqual(server.installed_chat_models(), ["qwen4:everyday", "qwen4:coder", "qwen4:thinker"])
        self.settings(engine="ollama")
        self.assertEqual(server.roles_now(), ROLES)

    def test_a_stale_name_is_mapped_not_cloud(self):
        ask = {"model": "slim:latest", "messages": [{"role": "user", "content": "hi"}]}
        payload = server.chat_payload(ask)
        self.assertEqual(payload["model"], "qwen4:coder")
        self.assertEqual(payload["options"]["num_ctx"], 128000)  # a model on this PC: it has a room
        self.assertFalse(server.is_cloud("qwen4:coder"))
        self.assertEqual(server.resolve_model("bonsai:27b"), "qwen4:thinker")
        self.assertEqual(server.resolve_model("something:else"), "qwen4:everyday")
        self.assertEqual(server.resolve_model("kimi:cloud"), "kimi:cloud")
        self.settings(engine="ollama")
        self.assertEqual(server.resolve_model("qwen4:thinker"), "bonsai:27b")
        self.assertEqual(server.resolve_model("gemma:12b"), "gemma:12b")
        self.assertEqual(server.resolve_model("something:else"), "something:else")

    def chat(self, **more) -> Page:
        page = Page("/api/chat", dict({"model": "qwen4:coder", "messages": [{"role": "user", "content": "hi"}]}, **more))
        page.go()
        return page

    def test_a_chat_is_streamed_from_basalt(self):
        self.host.script.append(fake.say("Fourteen.", thinking="Let me see.", prompt=900, reply=30))
        page = self.chat()
        self.assertIsNone(page.answer)
        self.assertEqual(page.status, 200)
        self.assertIn("ndjson", page.sent["Content-Type"])
        self.assertGreater(int(page.sent["X-Fixed-Tokens"]), 0)
        lines = page.lines()
        self.assertEqual(text_of(lines), "Fourteen.")
        self.assertEqual("".join(p["message"].get("thinking", "") for p in lines), "Let me see.")
        self.assertEqual((lines[-1]["prompt_eval_count"], lines[-1]["eval_count"]), (900, 30))
        self.assertEqual(self.sent()["messages"][0]["role"], "system")  # the app's instructions went along
        self.assertNotIn(("api/chat", mock.ANY), self.asked)

    def test_a_freeze_reaches_the_page_as_a_restart_line(self):
        self.host.script += [fake.freeze(first="half "), fake.say("whole")]
        lines = self.chat().lines()
        self.assertIn({"restart": True}, lines)
        self.assertEqual(text_of(lines[lines.index({"restart": True}):]), "whole")

    def test_too_long_is_a_413_with_numbers(self):
        self.host.script.append(fake.refuse(140211, 131072))
        code, told = self.chat().answer
        self.assertEqual(code, 413)
        self.assertEqual((told["code"], told["tokens"], told["room"]), ("too_long", 140211, 131072))
        self.assertGreater(told["fixed"], 0)

    def test_low_memory_is_a_503_with_programs(self):
        self.b.free_memory = lambda: 3 * GB
        with mock.patch.object(server.background, "pc", return_value={
                "programs": [{"name": "Game", "mem": 9 * GB}, {"name": "Browser", "mem": 4 * GB},
                             {"name": "Small", "mem": 1 * GB}, {"name": "Tiny", "mem": 1000}]}):
            code, told = self.chat().answer
        self.assertEqual(code, 503)
        self.assertEqual(told["code"], "low_memory")
        self.assertEqual(told["free_gb"], 3.0)
        self.assertEqual([p["name"] for p in told["programs"]], ["Game", "Browser", "Small"])
        self.assertEqual(self.host.started, 0)

    def test_basalt_not_set_up_is_a_502_that_says_why(self):
        self.settings(engine="basalt", basalt={"folder": "", "model": self.model, "port": self.port})
        code, told = self.chat().answer
        self.assertEqual((code, told["code"]), (502, "engine_down"))
        self.assertIn("folder", told["error"])

    def test_the_thinking_switch_and_level_reach_the_engine(self):
        self.chat(think=False)
        self.assertEqual(self.sent()["reasoning_effort"], "none")
        self.chat(think=True)
        self.assertEqual(self.sent()["reasoning_effort"], "high")
        self.chat(think=True, effort="low")
        self.assertEqual(self.sent()["reasoning_effort"], "low")
        self.chat(model="qwen4:thinker", think=True)
        self.assertEqual(self.sent()["reasoning_effort"], "max")
        self.chat(model="qwen4:everyday", think=False)
        self.assertEqual(self.sent()["reasoning_effort"], "none")
        self.assertEqual(server.think_levels("qwen4:everyday"), (["low", "high", "max"], "low"))

    def test_a_picture_goes_to_the_model_itself(self):
        with mock.patch.object(pictures, "describe", side_effect=AssertionError("no picture reader with Basalt")):
            self.chat(model="qwen4:everyday", messages=[{"role": "user", "content": "What is it?", "images": [PNG]}])
        content = self.sent()["messages"][-1]["content"]
        self.assertEqual(content[1]["type"], "image_url")
        self.assertEqual(server.seer_model(), "qwen4:everyday")

    def test_the_picture_tool_asks_basalt(self):
        self.host.script.append(fake.say("A teal square."))
        with mock.patch.object(pictures, "_post", side_effect=AssertionError("Ollama was asked")):
            text = pictures.describe([PNG + "AA"], server.seer_model())
        self.assertEqual(text, "A teal square.")
        self.assertEqual(self.sent()["reasoning_effort"], "none")

    def test_a_summary_is_written_by_basalt(self):
        self.host.script.append(fake.say("Goal: tea."))
        out = server.compact({"model": "slim:latest", "messages": [{"role": "user", "content": "I like smoked tea."},
                                                                  {"role": "assistant", "content": "Noted."}]})
        self.assertEqual(out["summary"], "Goal: tea.")
        self.assertEqual(out["model"], "qwen4:coder")
        self.assertEqual(self.sent()["reasoning_effort"], "none")
        self.assertEqual(self.sent()["temperature"], 0.2)
        self.assertGreater(self.sent()["max_tokens"], 0)

    def test_a_summary_too_long_is_halved(self):
        self.host.script += [fake.refuse(140000, 131072), fake.say("first half"), fake.say("both halves")]
        long_talk = [{"role": "user", "content": "word " * 1500}, {"role": "assistant", "content": "ok"}]
        out = server.compact({"model": "qwen4:coder", "messages": long_talk})
        self.assertEqual(out["summary"], "both halves")
        self.assertEqual(len(self.host.log["requests"]), 3)

    def test_notes_are_written_by_the_chats_own_mode(self):
        self.assertEqual(server.note_model("qwen4:thinker"), "qwen4:thinker")
        self.assertEqual(server.note_model("slim:latest"), "qwen4:coder")
        self.assertEqual(server.note_model("kimi:cloud"), "qwen4:everyday")
        self.assertEqual(server.note_model(""), "qwen4:everyday")

    def test_a_helper_round_goes_to_basalt(self):
        self.host.script.append(fake.say("", calls=[("read_file", {"path": "a.txt"})]))
        message = server.helper_call({"model": "qwen4:coder", "stream": False, "think": False,
                                      "messages": [{"role": "user", "content": "look"}],
                                      "tools": [{"type": "function", "function": {"name": "read_file"}}]})
        self.assertEqual(message["tool_calls"], [{"function": {"name": "read_file", "arguments": {"path": "a.txt"}}}])
        self.assertEqual(self.sent()["tools"][0]["function"]["name"], "read_file")
        model, label, think = helpers.pick({"helper": "thinker"}, "qwen4:coder", agent_tools.load_settings())
        self.assertEqual((model, label, think), ("qwen4:thinker", "Big thinker", True))
        self.assertEqual(helpers.pick({}, "qwen4:coder", agent_tools.load_settings())[:2], ("qwen4:coder", "Coder"))

    def test_the_wake_up_starts_the_engine(self):
        out = server.warm({"model": "slim:latest", "messages": [{"role": "user", "content": "hi"},
                                                               {"role": "assistant", "content": "hello"}]})
        self.assertEqual(out, {"started": True})
        until = time.monotonic() + 5
        while server.warming() and time.monotonic() < until:
            time.sleep(0.02)
        self.assertEqual(server.warming(), "")
        self.assertTrue(self.b.ready())
        self.assertEqual(self.sent()["max_tokens"], 1)
        self.assertEqual(self.sent()["model"], "qwen4")

    def test_unload_stops_basalt(self):
        self.b.ensure()
        self.assertEqual(server.unload_all(), ["Qwen4"])
        self.assertFalse(self.b.ready())
        self.assertEqual(server.unload_all(), [])

    def test_an_ollama_request_stops_basalt_first(self):
        self.b.ensure()
        server.free_other_models("gemma:12b")
        self.assertFalse(self.b.ready())
        self.assertEqual(self.host.engines, {})

    def test_ollamas_models_leave_the_card_before_basalt_starts(self):
        gone = []
        with mock.patch.object(server, "_free_ollama_models", lambda keep="": gone.append(keep)):
            self.chat()
        self.assertEqual(gone, [""])

    def test_the_engine_switch_is_saved_at_the_pc_only(self):
        self.b.ensure()
        code, told = Page("/api/settings", {"engine": "ollama"}, "PUT").go()
        self.assertEqual((code, told["engine"]), (200, "ollama"))
        self.assertEqual(agent_tools.load_settings()["engine"], "ollama")
        self.assertFalse(self.b.ready())  # the card is free for Ollama's models
        Page("/api/settings", {"engine": "strata"}, "PUT").go()
        self.assertEqual(agent_tools.load_settings()["engine"], "ollama")
        self.assertEqual(agent_tools.update_settings({"engine": "basalt"})["engine"], "basalt")
        with open(os.path.join(self.root, "settings.json"), encoding="utf-8") as f:
            kept = json.load(f)
        self.assertEqual(kept["basalt"]["folder"], self.folder)  # saving a switch keeps the engine's folders
        self.assertEqual(kept["model_roles"], ROLES)

    def test_route_picks_modes(self):
        def route(text, current="qwen4:everyday"):
            return Page("/api/route", {"text": text, "current": current, "messages": []}).go()[1]
        self.assertEqual(route("fix this python function")["model"], "qwen4:coder")
        self.assertEqual(route("think hard about the trade-offs")["model"], "qwen4:thinker")
        self.assertEqual(route("good morning")["model"], "qwen4:everyday")
        self.assertEqual(route("good morning")["label"], "Everyday")


class SpareTests(ServerBase):
    """Spec 046: Basalt froze twice on a message, and the page asks for Ollama's model with the same part."""

    def ask(self, **more):
        page = Page("/api/chat", dict({"model": "qwen4:coder", "spare": True, "think": True,
                                       "messages": [{"role": "user", "content": "hi"}]}, **more))
        sent = []

        def urlopen(req, timeout=None):
            sent.append(json.loads(req.data))
            return io.BytesIO(json.dumps({"model": sent[-1]["model"], "message": {"content": "ok"}, "done": True}).encode()
                              + b"\n")
        with mock.patch.object(server, "OPENER", mock.Mock(open=urlopen)):
            page.go()
        return page, sent

    def test_the_coders_message_goes_to_ollamas_coder(self):
        self.host.script.append(fake.say("warm"))
        list(self.b.stream(ASK))  # Basalt runs
        page, sent = self.ask()
        self.assertEqual(page.status, 200)
        self.assertEqual(sent[0]["model"], "slim:latest")
        self.assertEqual(sent[0]["options"]["num_ctx"], server.room_for("slim:latest"))
        self.assertEqual(page.lines()[0]["message"]["content"], "ok")
        self.assertEqual(self.host.engines, {})  # the two engines never hold the card together
        self.assertEqual(server.engine_kind(), "basalt")
        self.assertEqual(server.chat_payload({"model": "qwen4:coder", "messages": []})["model"], "qwen4:coder")

    def test_each_mode_has_its_own(self):
        self.assertEqual(self.ask(model="qwen4:thinker")[1][0]["model"], "bonsai:27b")
        self.assertEqual(self.ask(model="qwen4:everyday")[1][0]["model"], "gemma:12b")

    def test_thinking_is_not_asked_of_a_model_that_cannot(self):
        self.assertNotIn("think", self.ask()[1][0])  # the stand-in models can only complete

    def test_only_a_model_installed_on_this_pc(self):
        for coder in ("missing:7b", "kimi:cloud", ""):
            self.settings(engine="basalt", model_roles=dict(ROLES, coder=coder))
            page, sent = self.ask()
            self.assertEqual(sent, [], coder)
            self.assertEqual((page.answer[0], page.answer[1]["code"]), (503, "no_spare"), coder)

    def test_with_ollama_as_the_engine_the_mark_means_nothing(self):
        self.settings(engine="ollama")
        self.assertEqual(self.ask(model="gemma:12b")[1][0]["model"], "gemma:12b")

    def test_ollama_is_started_when_it_is_not_running(self):
        real, down = server.ollama, [True]

        def ollama(path, payload=None, timeout=5.0):
            if path == "api/tags" and down[0]:
                raise OSError("refused")
            return real(path, payload, timeout)
        with mock.patch.object(server, "ollama", ollama), mock.patch.object(server, "SPARE_WAIT", 2.0), \
                mock.patch.object(server, "start_ollama", side_effect=lambda: down.__setitem__(0, False)) as start:
            self.assertEqual(self.ask()[1][0]["model"], "slim:latest")
        start.assert_called_once()

    def test_the_mark_is_kept_with_the_chat(self):
        chat = server.clean_chat("a" * 12, {"messages": [
            {"role": "assistant", "content": "x", "spare": True}, {"role": "assistant", "content": "y", "spare": "yes"}]})
        self.assertIs(chat["messages"][0]["spare"], True)
        self.assertNotIn("spare", chat["messages"][1])

    def test_basalt_starts_again_once_ollamas_model_is_out_of_memory(self):
        held = [True]
        self.b.free_memory = lambda: (2 if held[0] else 24) * GB
        self.b.before_start = lambda: held.__setitem__(0, False)
        self.host.script.append(fake.say("back"))
        self.assertEqual(text_of(self.b.stream(ASK)), "back")
        held[0], self.b.before_start = True, None
        self.b.stop("again")
        with self.assertRaises(engine.LowMemory):
            list(self.b.stream(ASK))


class OllamaStaysTests(ServerBase):
    ENGINE = "ollama"

    def test_with_ollama_a_chat_goes_to_ollama_as_before(self):
        self.assertEqual(server.engine_kind(), "ollama")
        server._sizes.update({n: 8 * GB for n in ROLES.values() if "cloud" not in n})
        payload = server.chat_payload({"model": "gemma:12b", "messages": [{"role": "user", "content": "hi"}]})
        self.assertEqual(payload["model"], "gemma:12b")
        self.assertEqual(payload["keep_alive"], "5m")
        self.assertEqual(server.note_model("gemma:12b"), "slim:latest")
        self.assertEqual(server.seer_model(), "")  # none of the stand-in's models can see
        self.assertEqual(self.host.started, 0)

    def test_a_mode_name_left_in_a_chat_goes_to_the_same_role(self):
        server._sizes.update({n: 8 * GB for n in ROLES.values() if "cloud" not in n})
        payload = server.chat_payload({"model": "qwen4:coder", "messages": [{"role": "user", "content": "hi"}]})
        self.assertEqual(payload["model"], "slim:latest")


class RepoTests(unittest.TestCase):
    def test_the_files_the_engine_writes_stay_out_of_git(self):
        """The final review: the engine's config file holds the path of the model on this PC."""
        with open(os.path.join(os.path.dirname(HERE), ".gitignore"), encoding="utf-8") as f:
            patterns = [line.strip() for line in f if line.strip() and not line.startswith("#")]
        for name in ("basalt.json", "basalt.pid", "basalt.totals.json", "basalt.log", "freezes.log"):
            self.assertTrue(any(fnmatch.fnmatch(name, p) for p in patterns), name)


class OfflineTests(unittest.TestCase):
    """On 15 Dec 2026 a test of this file reached the app's real "restart Ollama" step (the route it asked did
    not yet know Basalt) and the owner's Ollama was stopped and started four times. No test may stop or start a
    real program: offline.py refuses it."""

    def test_no_test_can_stop_a_program_by_name(self):
        with self.assertRaises(offline.ProgramBlocked):
            subprocess.run(["taskkill", "/IM", "no-such-program-of-a-test.exe", "/F"], capture_output=True)
        with self.assertRaises(offline.ProgramBlocked):
            subprocess.run("taskkill /im no-such-program-of-a-test.exe /f", capture_output=True)

    @unittest.skipUnless(os.name == "nt", "taskkill is a Windows program")
    def test_a_test_can_still_stop_the_process_it_started(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"], capture_output=True, timeout=20)
            self.assertIsNotNone(child.wait(10))
        finally:
            child.kill()

    def test_no_test_can_start_a_real_engine(self):
        for program in (r"C:\somewhere\ollama app.exe", "ollama", os.path.join("x", "bin", engine.EXE)):
            with self.assertRaises(offline.ProgramBlocked, msg=program):
                subprocess.Popen([program, "serve"])

    def test_other_programs_still_run(self):
        out = subprocess.run([sys.executable, "-c", "print(6 * 7)"], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.stdout.strip(), "42")

    def test_a_blocked_program_is_not_mistaken_for_a_missing_one(self):
        self.assertFalse(issubclass(offline.ProgramBlocked, OSError))  # code that expects OSError would hide it


# ---------------------------------------------------------------- status, the card rules, background work

MODES = ["qwen4:everyday", "qwen4:coder", "qwen4:thinker"]
TALK = {"id": "aaaa0043", "title": "The tea shop", "model": "qwen4:coder", "messages": [
    {"role": "user", "content": "I like smoked tea."},
    {"role": "assistant", "content": "Noted: smoked tea."},
    {"role": "user", "content": "And oolong."},
    {"role": "assistant", "content": "Oolong too."},
    {"role": "user", "content": "What did I say first?"},
    {"role": "assistant", "content": "Smoked tea."}],
    "summary": {"text": "Goal: remember the teas.", "upto": 4}}


def until(test, seconds: float = 5.0) -> bool:
    end = time.monotonic() + seconds
    while not test() and time.monotonic() < end:
        time.sleep(0.02)
    return bool(test())


class StatusTests(ServerBase):
    def test_status_with_basalt_lists_three_modes(self):
        s = server.status()
        self.assertEqual((s["kind"], s["engine_name"], s["engine"]), ("basalt", "Basalt", "up"))
        self.assertEqual([m["name"] for m in s["models"]], MODES)
        coder = s["models"][1]
        self.assertEqual((coder["title"], coder["role"], coder["label"]), ("Qwen4 · Coder", "coder", "Coder"))
        self.assertEqual((coder["vision"], coder["thinking"], coder["think"]), (True, True, True))
        self.assertEqual((coder["levels"], coder["level"]), (["low", "high", "max"], "high"))
        self.assertEqual((coder["ctx"], coder["keep"]), (128000, 30))
        self.assertFalse(s["models"][0]["think"])  # Everyday answers without thinking unless asked
        self.assertEqual(s["models"][2]["level"], "max")
        self.assertEqual((s["default"], s["auto"], s["loaded"]), ("qwen4:everyday", True, {}))
        self.assertEqual((s["engine_state"], s["engine_note"]), ("stopped", ""))
        self.assertEqual((s["app"], s["card"], s["too_big"], s["waking"]), (server.APP_VERSION, "", [], ""))
        self.assertFalse([path for path, _ in self.asked if path in ("api/tags", "api/ps")])
        self.assertEqual(self.host.started, 0)  # looking at the status starts nothing

    def test_status_says_the_free_memory_for_the_line_under_the_model(self):
        # 43.3: resting, what is free now; loaded, what was free at the start
        self.b.free_memory = lambda: (7 if self.host.started else 21) * GB
        self.assertEqual(server.status()["free"], {"gb": 21.0, "at": "now", "low": False})
        self.assertEqual(self.host.started, 0)
        self.b.ensure()
        self.assertEqual(server.status()["free"], {"gb": 21.0, "at": "start", "low": False})

    def test_status_says_no_free_memory_without_basalt(self):
        os.remove(self.model)  # Basalt is not set up: there is no model to start
        self.assertIsNone(server.status()["free"])
        self.settings(engine="ollama")
        with mock.patch.object(server, "card_state", return_value=""), \
                mock.patch.object(server, "card_bytes", return_value=0):
            self.assertNotIn("free", server.status())

    def test_the_saved_default_keeps_its_part(self):
        self.settings(engine="basalt", default_model="slim:latest")
        self.assertEqual(server.status()["default"], "qwen4:coder")
        self.settings(engine="basalt", default_model="qwen4:thinker")
        self.assertEqual(server.status()["default"], "qwen4:thinker")

    def test_status_while_starting_and_when_ready(self):
        self.host.engine["slow_start"] = 0.4
        thread = threading.Thread(target=self.b.ensure)
        thread.start()
        self.assertTrue(until(lambda: self.b.state()["state"] == "starting"))
        s = server.status()
        self.assertEqual((s["engine"], s["engine_state"], s["loaded"]), ("up", "starting", {}))
        thread.join(5)
        s = server.status()
        self.assertEqual((s["engine_state"], s["engine_percent"]), ("ready", 100))
        self.assertEqual(s["loaded"], {name: 128000 for name in MODES})
        self.assertEqual(s["on_card"], {name: 100 for name in MODES})
        self.assertEqual(server.loaded_models(), MODES)

    def test_status_when_basalt_is_not_set_up(self):
        os.remove(self.model)
        s = server.status()
        self.assertEqual(s["engine"], "down")
        self.assertIn("model file", s["engine_note"])
        self.assertEqual(s["kind"], "basalt")
        self.assertEqual(server.loaded_models(), [])

    def test_aliases_both_ways(self):
        self.assertEqual(server.status()["aliases"], {"gemma:12b": "qwen4:everyday", "slim:latest": "qwen4:coder",
                                                      "bonsai:27b": "qwen4:thinker"})
        self.settings(engine="ollama")
        with mock.patch.object(server, "card_state", return_value=""), \
                mock.patch.object(server, "card_bytes", return_value=0):
            s = server.status()
        self.assertEqual(s["aliases"], {"qwen4:everyday": "gemma:12b", "qwen4:coder": "slim:latest",
                                        "qwen4:thinker": "bonsai:27b"})

    def test_status_with_ollama_is_as_before_plus_kind(self):
        self.settings(engine="ollama")
        with mock.patch.object(server, "card_state", return_value=""), \
                mock.patch.object(server, "card_bytes", return_value=0):
            s = server.status()
        self.assertEqual((s["kind"], s["engine_name"], s["engine"]), ("ollama", "Ollama", "up"))
        self.assertEqual([m["name"] for m in s["models"]], ["gemma:12b", "slim:latest", "bonsai:27b"])
        self.assertNotIn("engine_state", s)
        self.assertNotIn("title", s["models"][0])
        self.assertEqual(self.host.started, 0)

    def test_ollama_down_is_said_with_its_kind(self):
        self.settings(engine="ollama")

        def down(path, payload=None, timeout=5.0):
            raise OSError("refused")
        with mock.patch.object(server, "ollama", down), mock.patch.object(server, "start_ollama", return_value=False):
            s = server.status()
        self.assertEqual((s["engine"], s["kind"], s["engine_name"], s["models"]), ("down", "ollama", "Ollama", []))

    def test_ollama_is_still_started_for_search(self):
        # FR-14: search and recall keep Ollama; with Basalt the status still starts it when it does not run
        def down(path, payload=None, timeout=5.0):
            raise OSError("refused")
        with mock.patch.object(server, "ollama", down), \
                mock.patch.object(server, "start_ollama", return_value=True) as start:
            s = server.status()
        self.assertEqual(s["engine"], "up")
        start.assert_called_once()

    def test_the_cloud_model_is_listed_last(self):
        cloud = {"model": "kimi:cloud", "signed_in": True, "signin_url": "", "caps": ["completion", "tools"],
                 "think": None, "ctx": 200000}
        with mock.patch.object(server, "cloud_state", return_value=cloud):
            s = server.status()
        self.assertEqual([m["name"] for m in s["models"]], MODES + ["kimi:cloud"])
        self.assertEqual((s["models"][-1]["cloud"], s["models"][-1]["ready"], s["models"][-1]["ctx"]), (True, True, 200000))
        self.assertEqual(s["default"], "qwen4:everyday")

    def test_status_names_the_modes_with_either_engine(self):
        titles = {"qwen4:everyday": "Qwen4 \u00b7 Everyday", "qwen4:coder": "Qwen4 \u00b7 Coder",
                  "qwen4:thinker": "Qwen4 \u00b7 Big thinker"}
        self.assertEqual(server.status()["titles"], titles)
        self.settings(engine="ollama")
        with mock.patch.object(server, "card_state", return_value=""), \
                mock.patch.object(server, "card_bytes", return_value=0):
            self.assertEqual(server.status()["titles"], titles)  # an answer written in a mode is still named

    def test_the_thinking_of_tries_that_stopped_is_saved_with_the_chat(self):
        # 43.4 (FR-19): with the answer that came after them, or with the chat when no answer came
        os.makedirs(server.CHATS_DIR, exist_ok=True)
        server.STORE.index = None
        self.addCleanup(setattr, server.STORE, "index", None)
        many = [f"try {i}" for i in range(1, 9)]
        chat = {"id": "bbbb0044", "title": "t", "model": "qwen4:coder", "messages": [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "hello", "thinking": "last", "earlier": ["first try", "", 7, "  ", "second try"]},
            {"role": "user", "content": "again"},
            {"role": "assistant", "content": "hello again", "earlier": many},
            {"role": "user", "content": "more"},
            {"role": "assistant", "content": "plain", "earlier": "not a list"},
            {"role": "user", "content": "and now"}],
            "lost": {"n": 7, "texts": ["thought a", None, "thought b"]}}
        with mock.patch.object(chat_memory, "start_index"):
            self.assertTrue(server.STORE.put(chat["id"], chat))
        kept = server.STORE.get(chat["id"])
        self.assertEqual(kept["messages"][1]["earlier"], ["first try", "second try"])
        self.assertEqual(kept["messages"][1]["thinking"], "last")
        self.assertEqual(kept["messages"][3]["earlier"], many[-6:])  # the newest six
        self.assertNotIn("earlier", kept["messages"][5])
        self.assertEqual(kept["lost"], {"n": 7, "texts": ["thought a", "thought b"]})
        for odd in ({"n": 8, "texts": ["a"]}, {"n": 0, "texts": ["a"]}, {"n": True, "texts": ["a"]},
                    {"n": 2, "texts": []}, {"n": 2, "texts": "a"}, {"n": 2}, "x"):
            chat["lost"] = odd
            with mock.patch.object(chat_memory, "start_index"):
                self.assertTrue(server.STORE.put(chat["id"], chat))
            self.assertNotIn("lost", server.STORE.get(chat["id"]), odd)

    def test_a_restarted_answer_keeps_its_mark(self):
        os.makedirs(server.CHATS_DIR, exist_ok=True)
        server.STORE.index = None
        self.addCleanup(setattr, server.STORE, "index", None)
        chat = {"id": "bbbb0043", "title": "t", "model": "qwen4:coder", "messages": [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "hello", "model": "qwen4:coder", "restarted": True},
            {"role": "user", "content": "again"},
            {"role": "assistant", "content": "hello again", "model": "qwen4:coder", "restarted": "yes"}]}
        with mock.patch.object(chat_memory, "start_index"):
            self.assertTrue(server.STORE.put(chat["id"], chat))
        kept = server.STORE.get(chat["id"])["messages"]
        self.assertIs(kept[1]["restarted"], True)
        self.assertNotIn("restarted", kept[3])

    def test_the_app_is_version_44(self):  # 44: what fits this PC (spec 044)
        self.assertEqual(server.APP_VERSION, "46.1")
        self.assertEqual(server.status()["app"], "46.1")
        self.assertEqual(server.APP_DATE, "17 Dec 2026")

    def test_basalt_is_named_and_counts_as_the_model(self):
        out = server.background.shape({
            "programs": [{"name": "basalt", "cpu": 1, "mem": 5 * GB, "card": 9 * GB, "count": 2},
                         {"name": "game", "cpu": 30, "mem": 2 * GB, "card": 3 * GB, "count": 1}],
            "mem_total": 32 * GB, "mem_free": 8 * GB, "cpu": 40, "card_used": 12 * GB, "card_total": 12 * GB})
        self.assertEqual(out["card_engine"], 9 * GB)
        self.assertEqual([p["name"] for p in out["programs"] if p["model"]], ["Basalt (model engine)"])
        self.assertEqual(out["card_users"], [{"name": "game", "card": 3 * GB}])

    def test_background_says_the_model_is_loaded(self):
        machine = {"ok": True, "card_used": 12 * GB, "card_engine": 8 * GB, "card_total": 12 * GB,
                   "mem_total": 32 * GB, "mem_free": 8 * GB, "cpu_others": 0}

        def slow():
            with mock.patch.object(server.background, "pc", return_value=dict(machine)), \
                    mock.patch.object(server.doc_search, "status", return_value={}):
                code, told = Page("/api/background", command="GET").go()
            self.assertEqual(code, 200)
            return told["pc"]["slow"]
        self.assertEqual(slow(), [])  # no model is loaded: nothing can slow it
        self.b.ensure()
        self.assertEqual(len(slow()), 1)
        self.assertIn("4.0 GB of the graphics card", slow()[0])
        self.assertFalse([path for path, _ in self.asked if path == "api/ps"])


class GuardTests(ServerBase):
    def setUp(self):
        super().setUp()
        self.addCleanup(setattr, server, "_replying", 0)
        server._guard_seen = 0
        self.b.ensure()

    def unused(self, seconds: float) -> None:
        self.b.clock = lambda: time.monotonic() + seconds

    def test_a_game_on_the_card_stops_the_engine_after_two_readings(self):
        self.unused(61)
        self.assertFalse(server.engine_guard(lambda: True))
        self.assertTrue(self.b.ready())
        self.assertTrue(server.engine_guard(lambda: True))
        self.assertFalse(self.b.ready())
        self.assertEqual(self.host.engines, {})

    def test_the_guard_finds_an_engine_left_running_before_any_request(self):
        """The final review: the app was restarted with the model loaded and the owner starts a game without
        writing first. The guard itself gives the engine layer its settings and finds the engine."""
        again = engine.Basalt()  # the app after its restart: it knows nothing yet
        again.popen, again.kill, again.alive, again.born = self.host.popen, self.host.kill, self.host.alive, self.host.born
        again.POLL = 0.02
        server.BASALT = again
        server.engine_guard(lambda: False)
        server.engine_guard(lambda: False)
        self.assertTrue(again.ready())
        self.assertEqual(self.host.started, 1)
        again.clock = lambda: time.monotonic() + 61
        self.assertFalse(server.engine_guard(lambda: True))
        self.assertTrue(server.engine_guard(lambda: True))
        self.assertEqual(self.host.engines, {})

    def test_one_reading_is_not_enough(self):
        self.unused(61)
        for wanted in (True, False, True, False):
            self.assertFalse(server.engine_guard(lambda: wanted))
        self.assertTrue(self.b.ready())

    def test_not_while_a_reply_runs(self):
        self.unused(61)
        with server.replying():
            server.engine_guard(lambda: True)
            server.engine_guard(lambda: True)
        self.assertTrue(self.b.ready())

    def test_not_in_the_first_minute_after_a_request(self):
        self.unused(30)
        wanted = mock.Mock(return_value=True)
        server.engine_guard(wanted)
        server.engine_guard(wanted)
        self.assertTrue(self.b.ready())
        wanted.assert_not_called()  # the card is not even read

    def test_not_while_the_engine_works_on_a_request(self):
        self.unused(61)
        self.host.script.append(fake.silent(0.6, "done"))
        self.b.FREEZE = 5
        lines = self.b.stream(ASK)
        thread = threading.Thread(target=lambda: list(lines))
        thread.start()
        self.assertTrue(until(self.b.working))
        server.engine_guard(lambda: True)
        server.engine_guard(lambda: True)
        self.assertTrue(self.b.ready())
        thread.join(5)

    def test_the_card_is_wanted_when_it_is_in_use_and_a_program_holds_much_of_it(self):
        def wanted(use, others):
            with mock.patch.object(server.tidy, "card_use", return_value=use), \
                    mock.patch.object(server.tidy, "card_others", return_value=others) as read:
                return server.card_wanted(), read.called
        self.assertEqual(wanted(60, 4 * GB), (True, True))     # a game
        self.assertEqual(wanted(60, 1 * GB), (False, True))    # a video in the browser
        self.assertEqual(wanted(3, 6 * GB), (False, False))    # a paused game: the programs are not even read
        self.assertEqual(wanted(None, 6 * GB), (False, False))
        self.assertEqual(wanted(60, None), (False, True))

    def test_unused_for_30_minutes_it_is_stopped(self):
        self.unused(1801)
        self.assertFalse(server.engine_guard(lambda: False))
        self.assertFalse(self.b.ready())

    def test_the_card_is_not_busy_while_the_engine_holds_it(self):
        with mock.patch.object(server.background, "_card", return_value=(11 * GB, 12 * GB)):
            self.assertFalse(server.card_busy())
            self.b.stop("a game")
            self.assertTrue(server.card_busy())
        with mock.patch.object(server.background, "_card", return_value=(1 * GB, 12 * GB)):
            self.assertFalse(server.card_busy())
        self.assertEqual(server.in_use_elsewhere("qwen4:coder"), "")
        self.assertFalse([path for path, _ in self.asked if path == "api/ps"])

    def test_a_soft_wake_up_waits_while_the_card_is_busy_and_the_engine_is_stopped(self):
        self.b.stop("a game")
        ask = {"model": "qwen4:coder", "messages": [], "soft": True}
        with mock.patch.object(server.background, "_card", return_value=(9 * GB, 12 * GB)):
            self.assertEqual(server.warm(dict(ask)), {"started": False, "why": "card busy"})
            self.assertEqual(self.host.started, 1)
            self.assertEqual(server.warm(dict(ask, soft=False)), {"started": True})  # the owner's words start it
        self.assertTrue(until(lambda: server.warming() == ""))
        self.assertTrue(self.b.ready())
        self.assertEqual(self.host.started, 2)

    def chats(self, chat=TALK):
        os.makedirs(server.CHATS_DIR, exist_ok=True)
        server.STORE.index = None
        self.addCleanup(setattr, server.STORE, "index", None)
        with mock.patch.object(chat_memory, "start_index"):
            self.assertTrue(server.STORE.put(chat["id"], json.loads(json.dumps(chat))))

    def test_ready_notes_by_day_need_a_loaded_engine(self):
        self.chats()
        with mock.patch.object(server, "idle_seconds", return_value=120.0):
            self.b.stop("unused")
            self.assertEqual(server.ready_tick(), "")
            self.assertEqual(self.host.started, 1)  # never started for a note by day
            self.b.ensure()
            self.host.script.append(fake.say("READY NOTE"))
            self.assertEqual(server.ready_tick(), TALK["id"])
        ready = server.STORE.ready_of(TALK["id"])
        self.assertEqual((ready["text"], ready["model"]), ("READY NOTE", "qwen4:coder"))
        self.assertEqual(self.sent()["reasoning_effort"], "none")

    def test_the_night_stops_the_engine_it_started(self):
        self.chats()
        self.b.stop("unused")
        self.host.script += [fake.say("READY NOTE"), fake.say("Goal: remember the teas.")]
        with mock.patch.object(chat_memory, "index", return_value=0):
            done = server.night_work(lambda: False)
        self.assertIn(f"wrote a ready note for {TALK['id']}", done)
        self.assertEqual(done[-1], "stopped the model")
        self.assertFalse(self.b.ready())
        self.assertEqual(self.host.started, 2)
        self.assertFalse([path for path, _ in self.asked if path == "api/generate"])

    def test_the_night_leaves_a_loaded_engine_loaded(self):
        self.chats()
        self.host.script += [fake.say("READY NOTE"), fake.say("Goal: remember the teas.")]
        with mock.patch.object(chat_memory, "index", return_value=0):
            done = server.night_work(lambda: False)
        self.assertNotIn("stopped the model", done)
        self.assertTrue(self.b.ready())

    def test_engine_start_route_forces_past_low_memory(self):
        self.b.stop("unused")
        self.b.free_memory = lambda: 3 * GB
        with mock.patch.object(server.background, "pc", return_value={"programs": [{"name": "Game", "mem": 9 * GB}]}):
            code, told = Page("/api/engine/start", {}).go()
        self.assertEqual((code, told["code"], told["free_gb"]), (503, "low_memory", 3.0))
        self.assertEqual(told["programs"], [{"name": "Game", "mem": 9 * GB}])
        self.assertEqual(self.host.started, 1)
        code, told = Page("/api/engine/start", {"force": True}).go()
        self.assertEqual((code, told["ok"]), (200, True))
        self.assertTrue(until(self.b.ready))
        self.assertEqual(self.host.started, 2)

    def test_engine_start_route_says_why_it_cannot(self):
        self.b.stop("unused")
        os.remove(self.model)
        code, told = Page("/api/engine/start", {}).go()
        self.assertEqual((code, told["code"]), (502, "engine_down"))
        self.assertIn("model file", told["error"])

    def test_engine_restart_route_starts_basalt_afresh(self):
        code, told = Page("/api/engine/restart", {}).go()
        self.assertEqual((code, told["ok"]), (200, True))
        self.assertTrue(until(self.b.ready))
        self.assertEqual(self.host.started, 2)


if __name__ == "__main__":
    unittest.main()
