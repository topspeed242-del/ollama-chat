"""Spec 027: the Background section's PC part (background.py). Run: python -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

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
