"""Spec 027: the Background section's PC part (background.py). Run: python -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import background  # noqa: E402

GB = 1024 ** 3


class ShapeTests(unittest.TestCase):
    def test_names_order_and_windows_parts_left_out(self):
        raw = {"cpu": 61, "mem_total": 32 * GB, "mem_free": 4 * GB, "programs": [
            {"name": "svchost", "title": "Host", "cpu": 9, "mem": 1 * GB, "count": 80},
            {"name": "chrome", "title": "Google Chrome", "cpu": 1, "mem": 2 * GB, "count": 18},
            {"name": "llama-server", "title": "", "cpu": 40, "mem": 13 * GB, "count": 1},
            {"name": "MuMuNxDevice", "title": "", "cpu": 12, "mem": 3 * GB, "count": 1}]}
        out = background.shape(raw)
        self.assertEqual([p["name"] for p in out["programs"]],
                         ["Ollama (model engine)", "MuMu Player (Android emulator)", "Google Chrome"])
        self.assertTrue(out["programs"][0]["model"])
        self.assertEqual((out["cpu"], out["mem_free"]), (61, 4 * GB))

    def test_graphics_card_and_other_programs(self):  # spec 029
        MB = 1024 ** 2
        raw = {"cpu": 70, "mem_total": 32 * GB, "mem_free": 2 * GB, "card_used": 11800 * MB, "card_total": 12227 * MB,
               "programs": [
                   {"name": "llama-server", "cpu": 40, "mem": 20 * GB, "card": 9700 * MB},
                   {"name": "dwm", "cpu": 1, "mem": GB, "card": 1132 * MB},
                   {"name": "sunshine", "cpu": 8, "mem": GB, "card": 257 * MB},
                   {"name": "chrome", "title": "Google Chrome", "cpu": 2, "mem": GB, "card": 50 * MB}]}
        out = background.shape(raw)
        self.assertEqual(out["card_engine"], 9700 * MB)
        self.assertEqual(out["cpu_others"], 30)
        self.assertEqual([p["name"] for p in out["card_users"]], ["Windows desktop", "Sunshine (game streaming)"])
        self.assertEqual((out["card_used"], out["card_total"]), (11800 * MB, 12227 * MB))

    def test_no_warning_for_a_fast_qwen4(self):  # spec 029: measured at 54 tokens/s
        pc = {"ok": True, "card_used": int(11.1 * GB), "card_total": int(11.9 * GB), "card_engine": int(10.1 * GB),
              "mem_total": int(31.1 * GB), "mem_free": int(3.4 * GB), "cpu": 55, "cpu_others": 4}
        self.assertEqual(background.slow_reasons(pc, True, True), [])

    def test_warnings_when_others_take_room(self):  # spec 029
        pc = {"ok": True, "card_used": int(11.8 * GB), "card_total": int(11.9 * GB), "card_engine": int(8.5 * GB),
              "mem_total": int(31.1 * GB), "mem_free": int(0.8 * GB), "cpu": 80, "cpu_others": 40}
        why = background.slow_reasons(pc, True, True)
        self.assertEqual(len(why), 3)
        self.assertIn("3.3 GB of the graphics card", why[0])
        self.assertIn("0.8 GB of memory", why[1])
        self.assertIn("40%", why[2])
        self.assertEqual(background.slow_reasons(pc, False, True), [])  # no model loaded: nothing to slow down

    def test_nothing_read(self):
        self.assertEqual(background.shape(None), {"ok": False})

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_reads_this_pc(self):
        out = background.shape(background._measure())
        self.assertTrue(out["ok"])
        self.assertGreater(out["mem_total"], out["mem_free"])
        self.assertTrue(out["programs"])


if __name__ == "__main__":
    unittest.main()
