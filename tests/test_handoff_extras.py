"""Spec 042: handoff and memory extras. Run: cd tests && python -m unittest test_handoff_extras"""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import chat_memory as cm  # noqa: E402
import server  # noqa: E402

# A made-up chat: the summarised part names a port (in a step's result) and a folder (in the owner's message),
# the part after it a timeout. One line is said twice.
FACTS = {"id": "ffff0001", "title": "Set up the vault", "model": "gemma", "messages": [
    {"role": "user", "content": "Put the cache at D:/work/cache please"},
    {"role": "assistant", "content": "Reading the settings."},
    {"role": "tool", "tool_name": "read_file", "label": "Read vault.conf", "ok": True,
     "content": "plain words\nlisten_port = 7443\nmore plain words"},
    {"role": "tool", "tool_name": "recall", "label": "Recall", "ok": True, "content": "recalled_port = 9999"},
    {"role": "assistant", "content": "The vault listens on listen_port = 7443."},
    {"role": "user", "content": "Now set the timeout"},
    {"role": "tool", "tool_name": "read_file", "label": "Read app.ini", "ok": True,
     "content": "intro\ntimeout=900\nend"},
    {"role": "user", "content": "[carry on]", "resume": True, "mid": True},
    {"role": "assistant", "content": "Done."}],
    "summary": {"text": "Goal: set up the vault.", "upto": 5}}


class FactTests(unittest.TestCase):
    def test_fact_lines_come_from_the_whole_chat_newest_first(self):
        lines = cm.fact_lines(copy.deepcopy(FACTS))
        self.assertEqual(lines, ["timeout=900", "The vault listens on listen_port = 7443.",
                                 "listen_port = 7443", "Put the cache at D:/work/cache please"])
        self.assertFalse(any("9999" in x for x in lines))  # a recall step is the app's own

    def test_fact_lines_stop_at_upto(self):
        lines = cm.fact_lines(copy.deepcopy(FACTS), upto=5)
        self.assertNotIn("timeout=900", lines)
        self.assertIn("listen_port = 7443", lines)

    def test_fact_lines_keep_to_the_budget(self):
        self.assertEqual(cm.fact_lines(copy.deepcopy(FACTS), chars=40), ["timeout=900"])

    def test_a_line_said_again_counts_once_at_its_newest_place(self):
        chat = copy.deepcopy(FACTS)
        chat["messages"][4]["content"] = "listen_port = 7443"
        lines = cm.fact_lines(chat)
        self.assertEqual(lines.count("listen_port = 7443"), 1)
        self.assertEqual(lines[1], "listen_port = 7443")

    def test_left_out_lists_only_lines_whose_names_are_missing(self):
        lines = cm.fact_lines(copy.deepcopy(FACTS))
        note = "listen_port 7443 is set."
        out = cm.left_out(note, lines)
        self.assertEqual(out, ["timeout=900", "Put the cache at D:/work/cache please"])
        for line in out:  # SC-1: no line is listed whose names are all in the note
            self.assertFalse(all(n.lower() in note.lower() for n in cm.names(line)), line)
        self.assertEqual(cm.left_out(note, lines, most=1), ["timeout=900"])

    def test_case_is_ignored(self):
        self.assertEqual(cm.left_out("use d:/WORK/cache", ["Put the cache at D:/work/cache please"]), [])

    def test_kept_facts_counts(self):
        lines = ["listen_port = 7443", "timeout=900", "D:/work/cache"]
        self.assertEqual(cm.kept_facts("listen_port 7443, timeout=900", lines), 2)

    def test_handoff_facts_start_skips_the_older_messages(self):
        text = "\n".join(cm.handoff_facts(copy.deepcopy(FACTS), server.TALK_PART, 12000, start=3))
        self.assertNotIn("D:/work/cache", text)
        self.assertIn("listen_port = 7443", text)  # the reply at 4 is still in the summarised part


if __name__ == "__main__":
    unittest.main()
