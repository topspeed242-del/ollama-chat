"""Tests for the document library (doc_search.py) and for keeping files and the web apart.

Run from the app folder:  python -m unittest discover -s tests
The search model is replaced by a small stand-in, so no Ollama and no internet are needed.
"""
import array
import hashlib
import math
import os
import secrets
import shutil
import sys
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402
import doc_search as d  # noqa: E402
from test_agent_tools import make_docx, make_pptx, make_xlsx  # noqa: E402


def fake_embed(texts):
    """Stand-in for the search model: texts that share words get similar numbers."""
    out = []
    for text in texts:
        v = [0.0] * 1024
        for w in d.words(text):
            v[int(hashlib.md5(w.encode("utf-8")).hexdigest(), 16) % 1024] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        out.append(array.array("f", (x / norm for x in v)))
    return out


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        self.docs = os.path.join(self.root, "library")
        os.makedirs(self.docs)
        t.configure(self.root)
        t.save_settings({"access": {k: True for k in t.ACCESS_KEYS}, "folders": [], "doc_folders": [self.docs],
                         "work_folder": os.path.join(self.root, "work")})
        patcher = mock.patch.object(d, "embed", side_effect=fake_embed)
        self.embed = patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def put(self, name, data):
        path = os.path.join(self.docs, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path

    def library(self):
        self.put("Refund policy.docx", make_docx(["Customers may ask for a refund within 14 days of delivery.",
                                                  "Refunds go back to the original payment method."]))
        self.put("Scenarios.xlsx", make_xlsx([["Code", "Scenario", "Action"],
                                              ["S16", "Shop closed early", "Call the shop owner"],
                                              ["S17", "Missing order reported", "Check driver status then offer redelivery"]]))
        self.put("Deck.pptx", make_pptx([["Welcome"], ["Tone of voice", "Always greet the shop by name"]]))
        self.put("notes.md", "Weekly proactive checks: review cancelled orders every Monday.")
        return d.update([self.docs])


class PassageTests(Base):
    def test_text_is_cut_at_line_ends_with_overlap(self):
        text = "\n".join(f"Line number {i} of the long document about procedures." for i in range(200))
        pieces = d.split_text(text, size=400, overlap=80)
        self.assertGreater(len(pieces), 10)
        self.assertTrue(all(len(p) <= 460 for p in pieces))
        self.assertTrue(pieces[1].startswith(pieces[0].split("\n")[-1]))  # starts with the end of the one before
        self.assertEqual(d.split_text("word " * 500, size=300, overlap=0)[0].count("word") > 40, True)

    def test_places_in_the_file(self):
        sheet = d.passages("s.xlsx", make_xlsx([["Code", "Action"]] + [[f"S{i}", "x" * 200] for i in range(30)]))
        self.assertTrue(all(where == "sheet Sales" for where, _ in sheet))
        self.assertGreater(len(sheet), 3)
        self.assertTrue(all(text.startswith("Code\tAction") for _, text in sheet))  # header on every piece
        slides = d.passages("p.pptx", make_pptx([["One"], ["Two", "More"]]))
        self.assertEqual(slides, [("slide 1", "One"), ("slide 2", "Two\nMore")])
        self.assertEqual(d.passages("a.txt", b"short note"), [("", "short note")])

    def test_arabic_spelling_variants_match(self):
        self.assertEqual(d.words("الإدارة"), d.words("الاداره"))
        self.assertEqual(d.words("مُحَمَّد"), d.words("محمد"))
        self.assertIn("s17", d.words("Scenario S17: missing"))


class LibraryTests(Base):
    def test_build_search_and_cite(self):
        summary = self.library()
        self.assertEqual(summary["skipped"], [])
        status = d.status()
        self.assertEqual(status["files"], 4)
        self.assertGreaterEqual(status["passages"], 5)
        top = d.LIBRARY.search("how many days for a refund")[0]
        self.assertEqual(top["file"], "Refund policy.docx")
        self.assertEqual(d.LIBRARY.search("S17")[0]["file"], "Scenarios.xlsx")
        self.assertEqual(d.LIBRARY.search("greet the shop")[0]["where"], "slide 2")
        res = t.run_tool("search_documents", {"query": "refund within 14 days"}, [])
        self.assertTrue(res["ok"])
        self.assertIn("[1] File: Refund policy.docx", res["content"])
        self.assertIn("name the files you used", res["content"])
        self.assertEqual(res["label"], 'Searched your documents: "refund within 14 days"')

    def test_what_is_left_out_and_why(self):
        self.library()
        for name in ("Archive - old versions\\old.docx", "v1\\superseded\\x.docx"):
            self.put(name, make_docx(["OLDSECRET refund text"]))
        self.put("node_modules\\pkg\\readme.md", "OLDSECRET program text")
        self.put("~$Refund policy.docx", b"lock")
        self.put(".hidden.md", "OLDSECRET hidden")
        self.put("passwords.txt", "OLDSECRET private")
        self.put("photo.png", b"\x89PNG\x00")
        self.put("broken.docx", b"this is not a real word file")
        self.put("scan.pdf", b"%PDF-1.4 not really")
        self.put("export.txt", "row of exported data\n" * 3000)
        with mock.patch.object(d, "MAX_FILE_CHARS", 20000):
            summary = d.update([self.docs])
        why = {s["file"]: s["why"] for s in summary["skipped"]}
        self.assertEqual(set(why), {"broken.docx", "scan.pdf", "export.txt"})
        self.assertIn("too large", why["export.txt"])
        self.assertIn("damaged", why["broken.docx"])
        self.assertTrue(all("OLDSECRET" not in e["text"] for e in d.LIBRARY.entries))
        self.assertEqual({e["file"] for e in d.LIBRARY.entries},
                         {"Refund policy.docx", "Scenarios.xlsx", "Deck.pptx", "notes.md"})

    def test_update_reads_only_what_changed(self):
        self.library()
        self.embed.reset_mock()
        d.update([self.docs])
        self.embed.assert_not_called()
        path = self.put("notes.md", "Weekly proactive checks moved to Tuesday. Also review late deliveries.")
        os.utime(path, (time.time() + 5, time.time() + 5))
        d.update([self.docs])
        self.assertEqual(self.embed.call_count, 1)
        self.assertEqual(d.LIBRARY.search("Tuesday late deliveries")[0]["file"], "notes.md")
        os.remove(os.path.join(self.docs, "Deck.pptx"))
        d.update([self.docs])
        self.assertNotIn("Deck.pptx", {e["file"] for e in d.LIBRARY.entries})
        self.assertEqual(len([n for n in os.listdir(d.index_dir()) if n.endswith(".vec")]), 3)
        d.update([])
        self.assertEqual(d.LIBRARY.entries, [])

    def test_empty_library_and_missing_search_model(self):
        res = t.run_tool("search_documents", {"query": "anything"}, [])
        self.assertFalse(res["ok"])
        self.assertEqual(res["label"], "Your document library is empty")
        self.library()
        self.embed.side_effect = t.ToolError("The search model (bge-m3) is not installed in Ollama.", "The search model is not installed")
        self.assertEqual(t.run_tool("search_documents", {"query": "refund"}, [])["label"], "The search model is not installed")
        t.update_settings({"access": {"documents": False}})
        self.assertIn("turned off", t.run_tool("search_documents", {"query": "refund"}, [])["label"])


class PrivacyTests(Base):
    READ = [{"role": "tool", "tool_name": "search_documents", "ok": True}]
    WEB = [{"role": "tool", "tool_name": "web_search", "ok": True}]

    def test_a_chat_that_read_private_material_asks_before_the_web(self):
        # Spec 010: no refusal and no request either; a card waits for the owner's click.
        link = "https://example.com/page"
        for history in (self.READ, [{"role": "tool", "tool_name": "read_file", "ok": True}],
                        [{"role": "user", "content": "see file", "attached": True}],
                        [{"role": "user", "content": "x", "files": [{"name": "a.txt", "text": "t"}]}]):
            history = history + [{"role": "user", "content": "open " + link}]
            with NoWeb():
                for tool in ("web_search", "open_page"):
                    res = t.run_tool(tool, {"query": "x", "url": link}, history)
                    self.assertIn("web_ask", res)
                    self.assertNotIn("ok", res)
        t._web_asks.clear()

    def test_a_chat_that_used_the_web_cannot_read_private_material(self):
        self.library()
        for tool, args in (("search_documents", {"query": "refund"}), ("read_file", {"path": "x.txt"}),
                           ("list_folder", {}), ("find_files", {"name": "x"})):
            res = t.run_tool(tool, args, self.WEB)
            self.assertFalse(res["ok"])
            self.assertIn("cannot read your files", res["label"])
            self.assertNotIn("refund", res["content"].lower().replace("refused", ""))

    def test_failed_steps_do_not_count_and_the_owner_can_switch_it_off(self):
        s = t.load_settings()
        self.assertEqual(t.privacy_block("web_search", s, [{"role": "tool", "tool_name": "read_file", "ok": False}]), "")
        self.assertEqual(t.privacy_block("web_search", s, self.READ), "web")
        self.assertEqual(t.privacy_block("search_documents", s, self.WEB), "files")
        self.assertEqual(t.privacy_block("write_file", s, self.WEB + self.READ), "")
        s = t.update_settings({"keep_private": False})
        self.assertFalse(s["keep_private"])
        self.assertEqual(t.privacy_block("web_search", t.load_settings(), self.READ), "")

    def test_the_model_is_only_offered_what_is_open_in_this_chat(self):
        s = t.load_settings()
        names = lambda history: {x["function"]["name"] for x in t.tool_definitions(s, history)}  # noqa: E731
        self.assertTrue({"web_search", "search_documents", "read_file"} <= names([]))
        self.assertTrue({"web_search", "open_page"} <= names(self.READ))  # offered: each step asks the owner
        self.assertIn("search_documents", names(self.READ))
        self.assertFalse(t.PRIVATE_TOOLS & names(self.WEB))
        self.assertIn("web_search", names(self.WEB))
        self.assertIn("runs the step only if they allow it", t.system_prompt(s, self.READ))
        self.assertNotIn("runs the step only if they allow it", t.system_prompt(s, []))


class HonestyTests(Base):
    """Spec 011: every chat is told to say "I'm not sure" or "I don't know" rather than guess."""

    def test_every_prompt_carries_the_honesty_rules(self):
        s = t.load_settings()
        for prompt in (t.system_prompt(s), t.system_prompt(s, cloud=True), t.plain_prompt()):
            self.assertIn("I don't know", prompt)
            self.assertIn("Never make up facts", prompt)
            self.assertIn("ask the user before answering", prompt)


class NoWeb:
    """Replaces the web tools with ones that fail the test if they are called, and records allowed calls."""

    def __init__(self, result=None):
        self.result, self.calls, self.saved = result, [], {}

    def __enter__(self):
        for name in t.WEB_TOOLS:
            needs, _, definition = self.saved[name] = t.TOOLS[name]

            def fake(args, settings, ctx, name=name):
                if self.result is None:
                    raise AssertionError(name + " reached the web without the owner's click")
                self.calls.append((name, args))
                return dict(self.result)
            t.TOOLS[name] = (needs, fake, definition)
        return self

    def __exit__(self, *exc):
        t.TOOLS.update(self.saved)


class WebAskTests(Base):
    """Spec 010: in a chat that read the owner's files, each web step waits for Allow once."""
    READ = [{"role": "tool", "tool_name": "read_file", "ok": True}]
    FOUND = {"ok": True, "content": "1. Foxhound\n   https://github.com/SAP/project-foxhound\n   text", "label": "Searched"}

    def tearDown(self):
        t._web_asks.clear()
        super().tearDown()

    def card(self, tool="web_search", history=None, **args):
        with NoWeb():
            return t.run_tool(tool, args or {"query": "  foxhound   github  "}, history or self.READ)

    def test_the_card_shows_exactly_what_would_be_sent(self):
        res = self.card()
        self.assertEqual((res["kind"], res["sends"]), ("search", "foxhound github"))
        link = "https://github.com/SAP/project-foxhound"
        page = self.card("open_page", self.READ + [{"role": "user", "content": "read " + link}], url=link)
        self.assertEqual((page["kind"], page["sends"]), ("page", link))
        # a link nobody gave is refused at once, without a card
        odd = self.card("open_page", self.READ, url="https://elsewhere.example/x")
        self.assertFalse(odd["ok"])
        self.assertNotIn("web_ask", odd)

    def test_allow_runs_that_one_step_once(self):
        ask = self.card()["web_ask"]
        with NoWeb(self.FOUND) as web:
            res = t.answer_web(ask, True)
            self.assertEqual(web.calls, [("web_search", {"query": "foxhound github"})])
            self.assertTrue(res["ok"] and res["allowed"])
            self.assertEqual(res["label"], 'You allowed: search for "foxhound github"')
            self.assertFalse(t.answer_web(ask, True)["ok"])  # one click, one step
            self.assertEqual(len(web.calls), 1)

    def test_no_stop_expiry_and_switch_off_send_nothing(self):
        with NoWeb():  # any call would fail the test
            denied = t.answer_web(self.card()["web_ask"], False)
            self.assertFalse(denied["ok"])
            self.assertTrue(denied["label"].startswith("You did not allow"))
            old = self.card()["web_ask"]
            t._web_asks[old]["created"] -= t.APPROVAL_SECONDS + 1
            self.assertEqual(t.answer_web(old, True)["label"], "The approval ran out")
            later = self.card()["web_ask"]
            t.update_settings({"access": {"web": False}})
            self.assertIn("web access is off", t.answer_web(later, True)["label"])
            self.assertEqual(t.answer_web("0" * 32, True)["label"], "The approval ran out")

    def test_an_allowed_step_keeps_the_files_open_but_an_unasked_one_does_not(self):
        s = t.load_settings()
        allowed = self.READ + [{"role": "tool", "tool_name": "web_search", "ok": True, "allowed": True}]
        self.assertEqual(t.privacy_block("read_file", s, allowed), "")
        self.assertEqual(t.privacy_block("web_search", s, allowed), "web")  # the next web step asks again
        unasked = [{"role": "tool", "tool_name": "web_search", "ok": True}]
        self.assertEqual(t.privacy_block("read_file", s, unasked), "files")


if __name__ == "__main__":
    unittest.main()
