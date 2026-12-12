"""Runs the page's memory counter tests (tests/budget_test.js for web/budget.js, spec 021) and the tests of its
reply loop, waiting messages and stuck card (tests/page_test.js for web/app.js, code review of 12 Dec 2026) with node.

Run from the app folder:  python -m unittest discover -s tests
Skipped on a PC without node: the page itself does not need it.
"""
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import server  # noqa: E402


def node(*args, script="budget_test.js"):
    return subprocess.run([shutil.which("node"), os.path.join(HERE, script), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=120)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class BudgetTests(unittest.TestCase):
    def test_the_memory_counter(self):
        done = node()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(" passed", done.stdout)

    def test_the_page_counts_what_the_server_keeps_of_a_result(self):
        """The page works out what a result costs once it was taken out; the server decides what is sent."""
        done = node("constants")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        page = json.loads(done.stdout)
        self.assertEqual((page["TRIM_KEEP"], page["TRIM_NOTE"]), (server.TRIM_KEEP, len(server.TRIM_NOTE)))
        # spec 029: the page counts a step's arguments as the server cuts them
        self.assertEqual((page["CUT_ARG"], page["CUT_MARK"]), (server.CUT_ARG, server.CUT_MARK))
        self.assertEqual(page["CUT_SAMPLE"], server.cut_args({"command": "c" * 500, "n": 3, "list": ["s" * 300, "short"]}))

    def test_the_pages_reply_loop(self):
        done = node(script="page_test.js")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(" passed", done.stdout)


if __name__ == "__main__":
    unittest.main()
