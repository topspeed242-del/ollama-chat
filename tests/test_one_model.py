"""Spec 043: one model on Basalt. The engine layer (engine.py): names, the wire translation, the engine
process with its turns, freezes and retries, and how the server routes each model name to its engine.

No test reaches a real engine: the stand-in is tests/fake_engine.py, on a port the system gives it.

Run from the app folder:  python -m unittest discover -s tests
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches a real engine

import engine  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()
