"""Spec 031: helpers. The lead model gives a helper one side task that only needs looking; the helper works with
its own memory and steps and reports back.

Run from the app folder:  python -m unittest discover -s tests
Throw-away folders inside tests/; the model is a fake (no Ollama, no internet).
"""
import os
import secrets
import shutil
import socket
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402
import helpers  # noqa: E402
import server  # noqa: E402  it wires helpers.CALL when imported

SWITCHES = ("read", "write", "commands", "web", "documents", "mail", "skills")
ROLES = {"everyday": "gemma4:12b-it-qat", "coder": "mimo-v2.6:9b", "thinker": "bonsai-2:27b",
         "cloud": "kimi-k3.1-pro:cloud"}


def said(text):
    return {"content": text}


def calls(*pairs):
    return {"content": "", "tool_calls": [{"function": {"name": n, "arguments": a}} for n, a in pairs]}


class FakeModel:
    """Answers each helper round from a script and keeps every payload it was sent."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.sent = []

    def __call__(self, payload):
        self.sent.append(payload)
        return self.answers.pop(0) if self.answers else said("Report: done.")


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        self.docs = os.path.join(self.root, "docs")
        self.work = os.path.join(self.root, "work")
        for d in (self.docs, self.work):
            os.makedirs(d)
        with open(os.path.join(self.docs, "notes.txt"), "w", encoding="utf-8") as f:
            f.write("The shop opens at 9.")
        t.configure(self.root)
        self.allow(read=True)
        self.was = helpers.CALL

    def tearDown(self):
        helpers.CALL = self.was
        shutil.rmtree(self.root, ignore_errors=True)

    def allow(self, **on):
        t.save_settings({"access": {k: bool(on.get(k)) for k in SWITCHES}, "folders": [self.docs],
                         "work_folder": self.work, "model_roles": dict(ROLES)})
        return t.load_settings()

    def run_helper(self, model, task="Read notes.txt in the docs folder and say when the shop opens.", **kw):
        return helpers.run(task, "gemma4:12b-it-qat", "Everyday", t.load_settings(), [], call=model, **kw)


class ToolsTests(Base):
    def test_a_helper_only_gets_tools_that_look(self):
        names = [d["function"]["name"] for d in helpers.tools_for(self.allow(**{k: True for k in SWITCHES}), [])]
        self.assertTrue(names)
        self.assertTrue(set(names) <= set(helpers.LOOK_TOOLS), names)
        for never in ("run_command", "write_file", "edit_file", "download_file", "web_search", "open_page",
                      "ask_user", "update_plan", "ask_helper"):
            self.assertNotIn(never, names)

    def test_a_helper_gets_only_what_access_allows(self):
        names = [d["function"]["name"] for d in helpers.tools_for(self.allow(commands=True), [])]
        self.assertEqual(names, ["pc_info", "calculate"])  # spec 033: the calculator looks at nothing


class RunTests(Base):
    def test_it_looks_then_reports(self):
        model = FakeModel(calls(("read_file", {"path": os.path.join(self.docs, "notes.txt")})),
                          said("The shop opens at 9 (notes.txt)."))
        res = self.run_helper(model)
        self.assertTrue(res["ok"])
        self.assertIn("The shop opens at 9 (notes.txt).", res["content"])
        self.assertIn("Everyday", res["label"])
        self.assertEqual(len(res["helper_steps"]), 1)
        # The file's text reached the helper, not the lead: the lead gets the report.
        self.assertIn("The shop opens at 9.", str(model.sent[1]["messages"][-1]["content"]))

    def test_its_instructions_and_request(self):
        model = FakeModel(said("Nothing to look at."))
        self.run_helper(model, task="Say hello.")
        payload = model.sent[0]
        self.assertEqual(payload["model"], "gemma4:12b-it-qat")
        self.assertIs(payload["stream"], False)
        self.assertEqual(payload["messages"][0]["role"], "system")
        system = payload["messages"][0]["content"]
        for words in ("Do only this task", "cannot change anything", "never guess", "start with the answer"):
            self.assertIn(words, system, words)
        self.assertEqual(payload["messages"][1], {"role": "user", "content": "Say hello."})
        self.assertEqual([d["function"]["name"] for d in payload["tools"]],
                         [d["function"]["name"] for d in helpers.tools_for(t.load_settings(), [])])
        self.assertIs(payload["think"], False)

    def test_the_thinker_thinks(self):
        model = FakeModel(said("ok"))
        helpers.run("x", "bonsai-2:27b", "Big thinker", t.load_settings(), [], call=model, think=True)
        self.assertIs(model.sent[0]["think"], True)

    def test_a_tool_it_was_not_given_is_refused_and_not_run(self):
        model = FakeModel(calls(("write_file", {"path": "x.txt", "content": "hi"})), said("I could not save."))
        res = self.run_helper(model)
        self.assertEqual(os.listdir(self.work), [])
        refusal = model.sent[1]["messages"][-1]
        self.assertEqual(refusal["role"], "tool")
        self.assertIn("helper", refusal["content"].lower())
        self.assertTrue(res["ok"])

    def test_after_the_last_step_it_must_report(self):
        looking = [calls(("list_folder", {}))] * (helpers.MAX_STEPS + 3)
        model = FakeModel(*looking)
        res = self.run_helper(model)
        self.assertEqual(len(model.sent), helpers.MAX_STEPS + 1)
        last = model.sent[-1]
        self.assertNotIn("tools", last)
        self.assertIn("report", last["messages"][-1]["content"].lower())
        self.assertEqual(len(res["helper_steps"]), helpers.MAX_STEPS)

    def test_it_stops_when_the_page_has_gone(self):
        model = FakeModel(calls(("list_folder", {})), said("never"))
        res = self.run_helper(model, gone=lambda: True)
        self.assertFalse(res["ok"])
        self.assertEqual(model.sent, [])

    def test_it_stops_after_its_time(self):
        now = [0.0]

        def clock():
            now[0] += 100
            return now[0]

        model = FakeModel(*[calls(("list_folder", {}))] * 10)
        res = self.run_helper(model, clock=clock)
        self.assertLess(len(model.sent), helpers.MAX_STEPS + 1)
        self.assertIn("time", res["content"].lower())

    def test_a_long_report_is_cut(self):
        res = self.run_helper(FakeModel(said("x" * (helpers.REPORT_CHARS * 2))))
        self.assertLess(len(res["content"]), helpers.REPORT_CHARS + 600)

    def test_an_engine_error_is_said(self):
        def broken(payload):
            raise OSError("no engine")

        res = self.run_helper(broken)
        self.assertFalse(res["ok"])
        self.assertIn("helper", res["label"].lower())


class PickTests(Base):
    def test_the_same_model_by_default(self):
        self.assertEqual(helpers.pick({}, "mimo-v2.6:9b", t.load_settings())[0], "mimo-v2.6:9b")
        self.assertEqual(helpers.pick({"helper": "same"}, "mimo-v2.6:9b", t.load_settings())[0], "mimo-v2.6:9b")
        # a model without a role is named shortly on the step ("Helper (qwen4-uncensored): ...")
        self.assertEqual(helpers.pick({}, "qwen4-uncensored:35b", t.load_settings())[1], "qwen4-uncensored")

    def test_a_teammate_by_role(self):
        model, label, think = helpers.pick({"helper": "thinker"}, "gemma4:12b-it-qat", t.load_settings())
        self.assertEqual((model, label, think), ("bonsai-2:27b", "Big thinker", True))
        self.assertEqual(helpers.pick({"helper": "Coder"}, "gemma4:12b-it-qat", t.load_settings())[0],
                         "mimo-v2.6:9b")

    def test_never_a_cloud_model_and_never_an_unknown_one(self):
        for wrong in ("cloud", "boss"):
            with self.assertRaises(t.ToolError):
                helpers.pick({"helper": wrong}, "gemma4:12b-it-qat", t.load_settings())
        with self.assertRaises(t.ToolError):
            helpers.pick({}, "kimi-k3.1-pro:cloud", t.load_settings())


class ServerTests(Base):
    def test_the_server_wires_the_engine(self):
        import server
        self.assertIs(self.was, server.helper_call)

    def test_a_round_gets_the_models_room_and_stops_the_wake_up(self):
        import server
        sent, stopped = [], []
        with mock.patch.object(server, "_ollama_chat", lambda body: sent.append(body) or {"message": {"content": "hi"}}), \
                mock.patch.object(server, "free_other_models", lambda m: None), \
                mock.patch.object(server, "stop_warm", lambda unless="": stopped.append(unless)):
            reply = server.helper_call({"model": "mimo-v2.6:9b", "messages": [], "stream": False, "think": False})
        self.assertEqual(reply, {"content": "hi"})
        self.assertEqual(sent[0]["options"]["num_ctx"], server.room_for("mimo-v2.6:9b"))
        self.assertIs(sent[0]["truncate"], False)
        self.assertEqual(sent[0]["keep_alive"], server.keep_for("mimo-v2.6:9b"))
        self.assertEqual(stopped, ["mimo-v2.6:9b"])

    def test_the_server_sees_when_the_page_has_gone(self):
        import server
        a, b = socket.socketpair()
        try:
            self.assertFalse(server.page_gone(a))
            b.close()
            self.assertTrue(server.page_gone(a))
        finally:
            a.close()


class LeadTests(Base):
    def test_the_lead_gets_the_tool_when_there_is_something_to_look_at(self):
        names = [d["function"]["name"] for d in t.tool_definitions(self.allow(read=True), [])]
        self.assertIn("ask_helper", names)
        names = [d["function"]["name"] for d in t.tool_definitions(self.allow(web=True), [])]
        self.assertNotIn("ask_helper", names)

    def test_a_cloud_lead_never_gets_it(self):
        s = self.allow(read=True, web=True)
        s["keep_private"] = True
        names = [d["function"]["name"] for d in t.tool_definitions(s, [], cloud=True)]
        self.assertNotIn("ask_helper", names)

    def test_it_counts_as_reading_the_owners_material(self):
        used = [{"role": "tool", "tool_name": "ask_helper", "ok": True}]
        self.assertEqual(t.chat_kind(used), (True, False))
        s = self.allow(read=True, web=True)
        s["keep_private"] = True
        self.assertEqual(t.privacy_block("ask_helper", s, [{"role": "tool", "tool_name": "web_search", "ok": True}]),
                         "files")

    def test_the_lead_runs_it_through_run_tool_with_its_model(self):
        model = FakeModel(said("Report: the folder is empty."))
        helpers.CALL = model
        res = t.run_tool("ask_helper", {"task": "Look in the docs folder."}, [], model="mimo-v2.6:9b")
        self.assertTrue(res["ok"], res)
        self.assertEqual(model.sent[0]["model"], "mimo-v2.6:9b")
        self.assertIn("the folder is empty", res["content"])

    def test_without_the_engine_wired_it_says_so(self):
        helpers.CALL = None
        res = t.run_tool("ask_helper", {"task": "x"}, [], model="mimo-v2.6:9b")
        self.assertFalse(res["ok"])

    def test_a_task_is_needed(self):
        helpers.CALL = FakeModel()
        self.assertFalse(t.run_tool("ask_helper", {"task": "  "}, [], model="mimo-v2.6:9b")["ok"])

    def test_the_lead_is_told_it_can_ask_a_helper(self):
        can = t.system_prompt(self.allow(read=True), [])
        self.assertIn("ask_helper", can[:can.index("What you cannot do")])
        self.assertNotIn("ask_helper", t.system_prompt(self.allow(web=True), []))


if __name__ == "__main__":
    unittest.main()
