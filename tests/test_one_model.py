"""Spec 043: one model on Basalt. The engine layer (engine.py): names, the wire translation, the engine
process with its turns, freezes and retries, and how the server routes each model name to its engine.

No test reaches a real engine: the stand-in is tests/fake_engine.py, on a port the system gives it.

Run from the app folder:  python -m unittest discover -s tests
"""
import email.message
import io
import json
import logging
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
import offline  # noqa: E402,F401  spec 029: no test reaches a real engine

import agent_tools  # noqa: E402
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
        open(os.path.join(self.folder, "bin", engine.EXE), "w").close()
        self.model = os.path.join(self.root, "model.basalt")
        open(self.model, "w").close()
        self.host = fake.FakeHost()
        self.port = fake.free_port()
        self.b = self.basalt()

    def basalt(self, **conf) -> "engine.Basalt":
        b = engine.Basalt()
        b.popen, b.kill, b.alive = self.host.popen, self.host.kill, self.host.alive
        b.free_memory = lambda: 16 * GB
        b.POLL, b.FREEZE = 0.02, 0.3
        b.configure(dict({"folder": self.folder, "model": self.model, "port": self.port, "dlls": "",
                          "options": {}, "engine_options": {}}, **conf), self.root)
        return b

    def tearDown(self):
        self.b.stop("the test is over")
        self.host.stop_all()
        shutil.rmtree(self.root, ignore_errors=True)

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

    def test_stop_ends_a_call(self):
        self.host.script.append(fake.say("a long answer that is given up", pieces=30, gap=0.05))
        began = time.monotonic()
        with self.assertRaises(engine.Stopped):
            self.b.chat(ASK, stop=lambda: time.monotonic() - began > 0.2)
        self.assertLess(time.monotonic() - began, 1.0)
        self.assertEqual(self.host.started, 1)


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
        self.asked = []  # what was asked of Ollama

        def ollama(path, payload=None, timeout=5.0):
            self.asked.append((path, payload))
            if path == "api/ps":
                return {"models": []}
            if path == "api/tags":
                return {"models": [{"name": n, "size": 8 * GB, "digest": n} for n in ROLES.values() if "cloud" not in n]}
            if path == "api/show":
                return {"capabilities": ["completion"]}
            raise AssertionError(f"Ollama was asked for {path}")
        patch = mock.patch.object(server, "ollama", ollama)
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


if __name__ == "__main__":
    unittest.main()
