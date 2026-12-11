"""Tests for the cloud model: which chats may go to it, what it may use, and that the server decides (spec 006).

Run from the app folder:  python -m unittest discover -s tests
Ollama and the internet are faked: nothing is sent anywhere.
"""
import email.message
import io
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

CLOUD = "big:cloud"
ROLES = {"everyday": "gemma", "coder": "laguna", "thinker": "qwen", "cloud": CLOUD}
LOCAL = ["qwen", "laguna", "gemma"]
PORT = 8799
HOME = f"http://127.0.0.1:{PORT}"


def said(text, **more):
    return dict({"role": "user", "content": text}, **more)


def step(tool, ok=True, content="result"):
    return {"role": "tool", "tool_name": tool, "content": content, "ok": ok}


class NameAndRouteTests(unittest.TestCase):
    def test_cloud_names(self):
        for name in ("gemma4:cloud", "gpt-oss:120b-cloud", "Kimi:CLOUD", "cloud"):
            self.assertTrue(models.is_cloud_name(name), name)
        for name in ("gemma4:12b-it-qat", "cloudy:7b", "mycloud", "cloud-thing:latest", ""):
            self.assertFalse(models.is_cloud_name(name), name)

    def test_auto_picks_cloud_only_when_asked_and_only_when_open(self):
        for text in ("Use the best model for this: plan our expansion", "please switch to the cloud model",
                     "ask the strongest model what it thinks", "استخدم أفضل نموذج لهذا السؤال", "جرب النموذج السحابي"):
            self.assertEqual(models.pick(text, "", ROLES, LOCAL, cloud_ok=True), (CLOUD, "cloud"), text)
            self.assertEqual(models.pick(text, "", ROLES, LOCAL), ("qwen", "thinker"), text)  # closed: the best one here
        for text in ("Which is the best model for translation?", "Explain the cloud model of computing",
                     "ما هو أفضل نموذج للترجمة؟", "hello", "Write a Python function that sorts a list"):
            self.assertNotEqual(models.pick(text, "", ROLES, LOCAL, cloud_ok=True)[1], "cloud", text)

    def test_a_short_follow_up_stays_in_the_cloud_while_it_is_open(self):
        self.assertEqual(models.pick("and in Arabic?", CLOUD, ROLES, LOCAL, cloud_ok=True), (CLOUD, "cloud"))
        self.assertEqual(models.pick("fix the bug on line 3", CLOUD, ROLES, LOCAL, cloud_ok=True), (CLOUD, "cloud"))
        self.assertEqual(models.pick("and in Arabic?", CLOUD, ROLES, LOCAL), ("gemma", "everyday"))
        long_new_topic = "Tell me about the history of coffee in Yemen and how it spread to the rest of the world " * 2
        self.assertEqual(models.pick(long_new_topic, CLOUD, ROLES, LOCAL, cloud_ok=True)[1], "everyday")

    def test_thinking_switch_becomes_a_value_the_model_takes(self):
        levels = [False, "low", "medium", "high", "max"]
        self.assertIs(models.think_value(True, [False, True]), True)
        self.assertIs(models.think_value(False, [False, True]), False)
        self.assertEqual(models.think_value(True, levels), "high")
        self.assertIs(models.think_value(False, levels), False)
        self.assertEqual(models.think_value(True, ["low", "high", "max"]), "high")
        self.assertEqual(models.think_value(False, ["low", "high", "max"]), "low")  # cannot be switched off
        self.assertEqual(models.think_value(True, ["max"]), "max")
        self.assertIs(models.think_value(True, None), True)
        self.assertIs(models.think_value(False, []), False)


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        self.docs = os.path.join(self.root, "docs")
        self.work = os.path.join(self.root, "work")
        os.makedirs(self.docs)
        os.makedirs(self.work)
        server.configure(PORT, self.root)
        self.save()
        server._sizes.clear()
        server._sizes.update({"qwen": 18 * 10 ** 9, "laguna": 20 * 10 ** 9, "gemma": 7 * 10 ** 9, "alias": 300})
        server._cloud_models.clear()
        server._cloud_models[CLOUD] = {"caps": ["completion", "tools", "thinking", "vision"],
                                       "think": [False, "low", "high", "max"]}
        self.sign(True)
        # No test may reach Ollama or the internet through the cloud check.
        self.patcher = mock.patch.object(server, "check_cloud", side_effect=AssertionError("asked Ollama about the cloud"))
        self.check = self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        server._sizes.clear()
        server._cloud_models.clear()
        server._signin.update(at=0.0, signed_in=None, url="", busy=False)
        server.configure(8770, server.APP_DIR)

    def save(self, **more):
        t.save_settings(dict({"access": {k: True for k in t.ACCESS_KEYS}, "folders": [self.docs],
                              "doc_folders": [self.docs], "work_folder": self.work, "model_roles": ROLES,
                              "default_model": "gemma"}, **more))

    @staticmethod
    def sign(state, url=""):
        server._signin.update(at=time.monotonic(), signed_in=state, url=url, busy=False)


PRIVATE_CHATS = {
    "files": [said("read it"), step("read_file")],
    "files (library)": [said("what do we do weekly?"), step("search_documents")],
    "files (folder list)": [said("what is there?"), step("list_folder")],
    "commands": [said("disk space?"), step("run_command")],
    "commands (stopped, with output)": [said("go"), step("run_command", ok=False, content="The user stopped the "
                                                         "command while it was running.\nOutput so far:\nsecret")],
    "attachments": [said("see this", attached=True)],
    "attachments (saved form)": [said("see this", files=[{"name": "a.docx", "text": "x"}])],
    "attachments (picture)": [said("what is this?", images=["aGk="])],
}
OPEN_CHATS = {
    "plain": [said("hello")],
    "web": [said("news?"), step("web_search"), step("open_page")],
    "saved a file": [said("save it"), step("write_file")],
    "a refused step": [said("read it"), step("read_file", ok=False, content="Refused: you run on a cloud service")],
    "a command the owner did not allow": [said("go"), step("run_command", ok=False, content="The user did not allow this command.")],
}


class RuleTests(Base):
    def test_what_keeps_a_chat_on_this_pc(self):
        s = t.load_settings()
        for name, chat in PRIVATE_CHATS.items():
            self.assertEqual(t.cloud_block(s, chat), name.split(" (")[0], name)
        for name, chat in OPEN_CHATS.items():
            self.assertEqual(t.cloud_block(s, chat), "", name)
        self.assertEqual(t.cloud_block(s, None), "")
        self.save(keep_private=False)  # the owner lifted the rule, as for the web
        for name, chat in PRIVATE_CHATS.items():
            self.assertEqual(t.cloud_block(t.load_settings(), chat), "", name)

    def test_the_cloud_model_gets_no_tool_that_reads_this_pc(self):
        s = t.load_settings()
        names = [d["function"]["name"] for d in t.tool_definitions(s, [said("hi")], cloud=True)]
        # spec 033: the calculator reads nothing on this PC, so the cloud model gets it; no rules or examples (034)
        self.assertEqual(names, ["web_search", "open_page", "download_file", "write_file", "calculate", "ask_user",
                                 "update_plan"])
        here = [d["function"]["name"] for d in t.tool_definitions(s, [said("hi")])]
        self.assertTrue({"read_file", "list_folder", "find_files", "search_documents", "run_command"} <= set(here))
        for name in ("read_file", "list_folder", "find_files", "search_documents", "run_command"):
            res = t.run_tool(name, {"path": self.docs, "query": "x", "command": "Get-Date"}, [said("hi")], cloud=True)
            self.assertFalse(res["ok"], name)
            self.assertTrue(res["content"].startswith("Refused"), name)
            self.assertEqual(t.cloud_block(s, [said("hi"), step(name, False, res["content"])]), "", name)
        self.assertEqual(t._approvals, {})  # no command was even put up for approval

    def test_the_text_sent_to_the_cloud_names_no_folder(self):
        s = t.load_settings()
        cloud, here = t.system_prompt(s, [said("hi")], cloud=True), t.system_prompt(s, [said("hi")])
        for secret in (self.root, self.docs, self.work, os.path.basename(self.docs)):
            self.assertNotIn(secret, cloud)
        self.assertIn(self.docs, here)
        self.assertIn("cloud service", cloud)
        self.assertIn("ask_user", cloud)

    def test_saving_from_the_cloud_works_and_hides_where_the_folder_is(self):
        res = t.run_tool("write_file", {"path": "note.txt", "content": "hello"}, [said("save")], cloud=True)
        self.assertTrue(res["ok"], res)
        self.assertNotIn(self.root, res["content"])
        self.assertIn("the work folder: note.txt", res["content"])
        with open(os.path.join(self.work, "note.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "hello")
        res = t.run_tool("write_file", {"path": "note2.txt", "content": "hello"}, [said("save")])
        self.assertIn(self.work, res["content"])  # a model on this PC is told the place as before

    def test_with_the_rule_lifted_the_cloud_model_is_like_any_other(self):
        self.save(keep_private=False)
        s = t.load_settings()
        self.assertIn("read_file", [d["function"]["name"] for d in t.tool_definitions(s, [said("hi")], cloud=True)])
        self.assertIn(self.docs, t.system_prompt(s, [said("hi")], cloud=True))

    def test_the_page_can_switch_cloud_off_but_not_choose_the_model(self):
        self.assertTrue(t.load_settings()["cloud_on"])
        out = t.update_settings({"cloud_on": False, "model_roles": {"cloud": "other:cloud"}})
        self.assertFalse(out["cloud_on"])
        self.assertEqual(t.load_settings()["model_roles"], ROLES)


class FakeRequest(server.Handler):
    """A request made on this PC, without a network connection."""

    def __init__(self, path, body=None, headers=None):  # noqa: D107 - no socket
        self.command, self.path, self.body, self.answer = "POST", path, body, None
        self.headers = email.message.Message()
        for key, value in (headers or {"Host": f"127.0.0.1:{PORT}", "Origin": HOME}).items():
            self.headers[key] = value

    def send_json(self, code, obj):
        self.answer = (code, obj)

    def read_json(self):
        return self.body

    def go(self):
        self.handle_request(True)
        return self.answer


class ServerTests(Base):
    def ask(self, messages, model=CLOUD, **more):
        return dict({"model": model, "messages": messages, "tools": True}, **more)

    def test_which_models_count_as_cloud(self):
        self.assertTrue(server.is_cloud(CLOUD))
        self.assertTrue(server.is_cloud("ghost"))   # Ollama does not list it as installed
        self.assertTrue(server.is_cloud("alias"))   # listed, but far too small to be a model: a pointer
        for name in LOCAL:
            self.assertFalse(server.is_cloud(name))
        self.assertEqual(sorted(server.installed_chat_models()), sorted(LOCAL))

    def test_a_clean_chat_goes_to_the_cloud_with_the_cloud_limits(self):
        payload = server.chat_payload(self.ask([said("hello")], think=True))
        self.assertEqual(payload["model"], CLOUD)
        self.assertNotIn("options", payload)  # the context size is for the graphics card here
        self.assertEqual(payload["think"], "high")
        self.assertIs(server.chat_payload(self.ask([said("hello")], think=False))["think"], False)
        self.assertEqual([d["function"]["name"] for d in payload["tools"]], ["web_search", "open_page", "download_file", "write_file", "calculate", "ask_user", "update_plan"])
        self.assertNotIn(self.root, payload["messages"][0]["content"])
        local = server.chat_payload(self.ask([said("hello")], model="gemma", think=True))
        self.assertEqual(local["options"], {"num_ctx": models.DEFAULT_CTX})
        self.assertIs(local["think"], True)
        self.assertIn("read_file", [d["function"]["name"] for d in local["tools"]])

    def test_private_chats_are_refused_for_the_cloud_and_fine_here(self):
        for name, chat in PRIVATE_CHATS.items():
            for tools in (True, "finish", False):
                with self.assertRaises(server.Refused, msg=name) as caught:
                    server.chat_payload(self.ask(chat, tools=tools))
                self.assertIn("stays on this PC", str(caught.exception))
            self.assertEqual(server.chat_payload(self.ask(chat, model="gemma"))["model"], "gemma")
        for name, chat in OPEN_CHATS.items():
            self.assertEqual(server.chat_payload(self.ask(chat))["model"], CLOUD, name)

    def test_only_the_owners_cloud_model_and_only_while_switched_on(self):
        for model in ("other:cloud", "ghost", "alias"):
            with self.assertRaises(server.Refused, msg=model):
                server.chat_payload(self.ask([said("hello")], model=model))
        self.save(cloud_on=False)
        with self.assertRaises(server.Refused) as caught:
            server.chat_payload(self.ask([said("hello")]))
        self.assertIn("switched off", str(caught.exception))

    def test_with_the_rule_lifted_a_private_chat_may_go(self):
        self.save(keep_private=False)
        payload = server.chat_payload(self.ask(PRIVATE_CHATS["files"]))
        self.assertIn("read_file", [d["function"]["name"] for d in payload["tools"]])

    def test_a_refused_chat_never_reaches_ollama(self):
        with mock.patch.object(server.OPENER, "open") as sent, mock.patch.object(server, "free_other_models") as freed:
            for name, chat in PRIVATE_CHATS.items():
                code, answer = FakeRequest("/api/chat", self.ask(chat)).go()
                self.assertEqual((code, answer["code"]), (409, "stays_here"), name)
                self.assertIn("stays on this PC", answer["error"])
            sent.assert_not_called()
            freed.assert_not_called()

    def test_signed_out_is_said_plainly_and_local_models_stay_loaded(self):
        gone = urllib.error.HTTPError("x", 401, "Unauthorized", {}, io.BytesIO(b'{"error":"Unauthorized"}'))
        with mock.patch.object(server.OPENER, "open", side_effect=gone), \
                mock.patch.object(server, "free_other_models") as freed:
            code, answer = FakeRequest("/api/chat", self.ask([said("hello")])).go()
        self.assertEqual(code, 401)
        self.assertIn("Sign in to Ollama", answer["error"])
        freed.assert_not_called()  # the model on this PC keeps the graphics card
        self.assertIs(server._signin["signed_in"], False)
        broke = urllib.error.HTTPError("x", 402, "Payment Required", {}, io.BytesIO(b'{"error":"no credits"}'))
        with mock.patch.object(server.OPENER, "open", side_effect=broke):
            code, answer = FakeRequest("/api/chat", self.ask([said("hello")])).go()
        self.assertEqual(code, 402)
        self.assertIn("no credits", answer["error"])
        self.assertIn("credits", answer["error"])

    def status(self):
        def fake_ollama(path, payload=None, timeout=5.0):
            if path == "api/version":
                return {"version": "test"}
            if path == "api/tags":
                return {"models": [{"name": n, "size": server._sizes[n], "digest": n} for n in LOCAL]}
            return {"models": []}
        with mock.patch.object(server, "ollama", side_effect=fake_ollama), \
                mock.patch.object(server, "capabilities", return_value=["completion", "tools"]):
            return server.status()

    def test_status_lists_cloud_last_and_never_as_the_default(self):
        st = self.status()
        self.assertEqual([m["name"] for m in st["models"]], LOCAL + [CLOUD])
        cloud = st["models"][-1]
        self.assertEqual((cloud["label"], cloud["cloud"], cloud["ready"], cloud["vision"]), ("Cloud", True, True, True))
        self.assertEqual(st["default"], "gemma")
        self.save(default_model=CLOUD)
        self.assertEqual(self.status()["default"], "")  # a cloud model is never where new chats start
        self.save()
        self.sign(False)
        self.assertFalse(self.status()["models"][-1]["ready"])
        self.sign(None)  # not known yet (no internet): not ready either
        self.assertFalse(self.status()["models"][-1]["ready"])
        self.save(cloud_on=False)
        self.assertEqual([m["name"] for m in self.status()["models"]], LOCAL)

    def test_status_does_not_wait_for_the_internet(self):
        server._signin.update(at=0.0, signed_in=None)
        started = []
        self.check.side_effect = lambda *a: started.append(1) or time.sleep(0.5)
        t0 = time.monotonic()
        st = self.status()
        self.assertLess(time.monotonic() - t0, 0.3)
        self.assertFalse(st["models"][-1]["ready"])
        time.sleep(0.1)
        self.assertEqual(started, [1])  # asked in the background, once
        self.status()
        self.assertEqual(started, [1])

    def route(self, text, outline, current=""):
        code, answer = FakeRequest("/api/route", {"text": text, "current": current, "messages": outline}).go()
        self.assertEqual(code, 200)
        return answer["model"]

    def test_auto_sends_only_open_chats_to_the_cloud(self):
        with mock.patch.object(server, "capabilities", return_value=["completion", "tools", "vision"]):
            self.assertEqual(self.route("use the best model", [said("x")]), CLOUD)
            self.assertEqual(self.route("hello there", [said("x")]), "gemma")
            for name, chat in PRIVATE_CHATS.items():
                self.assertEqual(self.route("use the best model", chat), "qwen", name)
            self.assertEqual(self.route("use the best model", None), CLOUD)
            self.sign(False)
            self.assertEqual(self.route("use the best model", [said("x")]), "qwen")
            self.sign(True)
            self.save(cloud_on=False)
            self.assertEqual(self.route("use the best model", [said("x")]), "qwen")

    def test_a_tool_step_knows_a_cloud_model_asked(self):
        body = {"name": "read_file", "arguments": {"path": "a.txt"}, "messages": [said("x")], "model": CLOUD}
        code, answer = FakeRequest("/api/tool", body).go()
        self.assertEqual(code, 200)
        self.assertTrue(answer["content"].startswith("Refused: you run on a cloud service"))
        with open(os.path.join(self.docs, "a.txt"), "w", encoding="utf-8") as f:
            f.write("milk")
        body.update(model="gemma", arguments={"path": os.path.join(self.docs, "a.txt")})
        self.assertTrue(FakeRequest("/api/tool", body).go()[1]["ok"])

    def test_the_sign_in_link_is_for_the_pc_only(self):
        link = "https://ollama.com/connect?name=pc&key=abc"
        self.check.side_effect = lambda *a: {"model": CLOUD, "signed_in": False, "signin_url": link, "caps": [], "think": None}
        self.assertEqual(FakeRequest("/api/cloud/check").go(),
                         (200, {"model": CLOUD, "signed_in": False, "signin_url": link}))
        self.save(phone={"on": True, "host": "mypc.tail1234.ts.net", "login": "owner@example.com"})
        phone = {"Host": "mypc.tail1234.ts.net", "X-Forwarded-For": "100.64.0.9", "X-Forwarded-Proto": "https",
                 "Tailscale-User-Login": "owner@example.com", "Origin": "https://mypc.tail1234.ts.net"}
        self.assertEqual(FakeRequest("/api/cloud/check", headers=phone).go()[1]["signin_url"], "")
        code, answer = FakeRequest("/api/settings", {"cloud_on": False}, headers=phone).go()
        self.assertEqual(code, 404)  # the phone cannot post settings at all (they are changed with PUT, at the PC)


class CheckTests(Base):
    """The real check, with Ollama's two answers made up."""

    def setUp(self):
        super().setUp()
        self.patcher.stop()
        server._cloud_models.clear()

    def run_check(self, me):
        shown = {"capabilities": ["completion", "tools"], "thinking": {"values": ["low", "high"], "default": "low"}}
        with mock.patch.object(server.OPENER, "open", side_effect=me), \
                mock.patch.object(server, "ollama", return_value=shown):
            return server.check_cloud()

    def test_signed_out_gives_ollamas_own_link_and_nothing_else(self):
        def out(link):
            body = ('{"error":"unauthorized","signin_url":"%s"}' % link).encode()
            return urllib.error.HTTPError("x", 401, "Unauthorized", {}, io.BytesIO(body))
        state = self.run_check(out("https://ollama.com/connect?name=pc&key=abc"))
        self.assertEqual((state["signed_in"], state["signin_url"]), (False, "https://ollama.com/connect?name=pc&key=abc"))
        self.assertEqual((state["caps"], state["think"]), (["completion", "tools"], ["low", "high"]))
        self.assertEqual(self.run_check(out("https://evil.example/ollama.com/"))["signin_url"], "")
        self.assertEqual(self.run_check(out("javascript:alert(1)"))["signin_url"], "")

    def test_no_internet_means_not_known(self):
        state = self.run_check(OSError("no route"))
        self.assertIsNone(state["signed_in"])
        self.assertFalse(server._signin["busy"])

    def test_signed_in(self):
        answer = mock.MagicMock()
        answer.__enter__.return_value.read.return_value = b'{"name":"someone"}'
        with mock.patch.object(server.OPENER, "open", return_value=answer), \
                mock.patch.object(server, "ollama", return_value={"capabilities": ["completion"]}):
            state = server.check_cloud()
        self.assertIs(state["signed_in"], True)
        self.assertEqual(state["think"], None)


if __name__ == "__main__":
    unittest.main()
