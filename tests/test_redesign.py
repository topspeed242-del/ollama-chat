"""Tests for what spec 022 (the whole app, redesigned) needs the server to keep: pins and answer speed.

Run from the app folder:  python -m unittest discover -s tests
"""
import os
import secrets
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import server  # noqa: E402

MSGS = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello", "model": "m", "speed": 74}]


class PinAndSpeedTests(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        server.configure(8799, self.root)
        os.makedirs(server.TRASH_DIR)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        server.configure(8770, server.APP_DIR)

    def test_pinned_is_kept_only_when_true(self):
        self.assertTrue(server.clean_chat("abcdef12", {"messages": MSGS, "pinned": True})["pinned"])
        for junk in (False, "yes", 1, None):
            self.assertNotIn("pinned", server.clean_chat("abcdef12", {"messages": MSGS, "pinned": junk}))

    def test_speed_is_kept_on_answers_only(self):
        kept = server.clean_chat("abcdef12", {"messages": MSGS})["messages"]
        self.assertEqual(kept[1]["speed"], 74)
        self.assertNotIn("speed", kept[0])
        for junk in (0, -3, True, "74", 10 ** 6):
            msgs = [MSGS[0], dict(MSGS[1], speed=junk)]
            self.assertNotIn("speed", server.clean_chat("abcdef12", {"messages": msgs})["messages"][1])

    def test_the_list_shows_pins(self):
        store = server.Store()
        self.assertTrue(store.put("abcdef12", {"messages": MSGS, "title": "A", "pinned": True}))
        self.assertTrue(store.put("abcdef34", {"messages": MSGS, "title": "B"}))
        listed = {c["id"]: c for c in store.list()}
        self.assertTrue(listed["abcdef12"]["pinned"])
        self.assertNotIn("pinned", listed["abcdef34"])

    def test_theme_script_is_served(self):
        self.assertIn("/theme.js", server.STATIC)
        self.assertTrue(os.path.isfile(os.path.join(server.WEB_DIR, server.STATIC["/theme.js"][0])))


if __name__ == "__main__":
    unittest.main()
