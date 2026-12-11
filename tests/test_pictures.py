"""Spec 026: pictures and videos for models that cannot see (pictures.py, server.describe_pictures, look_at_file).

No model is loaded: the picture reader is replaced by a stand-in. Run from the app folder:
python -m unittest discover -s tests
"""
import os
import shutil
import subprocess
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402
import pictures  # noqa: E402
import server  # noqa: E402
from test_server import Base  # noqa: E402


def fake_caps(name, key):
    return ["completion", "vision"] if name == "seer" else ["completion"]


class DescribeTests(Base):
    def setUp(self):
        super().setUp()
        pictures._cache.clear()
        self.calls = []

    def fake_post(self, path, payload, timeout):
        self.calls.append(payload)
        return {"message": {"content": "A login screen with the words Sign in."}}

    def test_text_model_gets_a_description_once(self):
        payload = {"model": "m", "messages": [{"role": "user", "content": "what is this?", "images": ["AAAA"]}]}
        with mock.patch.object(server, "capabilities", fake_caps), \
                mock.patch.object(server, "seer_model", return_value="seer"), \
                mock.patch.object(pictures, "_post", self.fake_post), \
                mock.patch.object(pictures, "free_others", None):
            server.describe_pictures(payload)
            again = {"model": "m", "messages": [{"role": "user", "content": "and now?", "images": ["AAAA"]}]}
            server.describe_pictures(again)
        m = payload["messages"][0]
        self.assertNotIn("images", m)
        self.assertIn("Sign in", m["content"])
        self.assertTrue(m["content"].startswith("what is this?"))
        self.assertEqual(len(self.calls), 1)  # the second time the kept description is used
        self.assertEqual(self.calls[0]["keep_alive"], 0)  # the reader leaves the card at once
        self.assertIn("Sign in", again["messages"][0]["content"])

    def test_a_model_that_sees_keeps_the_picture(self):
        payload = {"model": "seer", "messages": [{"role": "user", "content": "q", "images": ["AAAA"]}]}
        with mock.patch.object(server, "capabilities", fake_caps):
            server.describe_pictures(payload)
        self.assertEqual(payload["messages"][0]["images"], ["AAAA"])

    def test_wake_up_never_describes(self):
        payload = {"model": "m", "messages": [{"role": "user", "content": "q", "images": ["BBBB"]}]}
        with mock.patch.object(server, "capabilities", fake_caps), mock.patch.object(pictures, "_post") as post:
            self.assertFalse(server.describe_pictures(payload, new=False))
        post.assert_not_called()

    def test_no_reader_says_so(self):
        payload = {"model": "m", "messages": [{"role": "user", "content": "q", "images": ["CCCC"]}]}
        with mock.patch.object(server, "capabilities", fake_caps), mock.patch.object(server, "seer_model", return_value=""):
            server.describe_pictures(payload)
        self.assertIn("could not be described", payload["messages"][0]["content"])
        self.assertNotIn("images", payload["messages"][0])


class LookAtFileTests(Base):
    def test_refuses_other_files_and_outside_folders(self):
        self.allow(read=True)
        with open(os.path.join(self.docs, "a.txt"), "w") as f:
            f.write("x")
        with self.assertRaises(t.ToolError):
            t.look_at_file({"path": os.path.join(self.docs, "a.txt")}, t.load_settings(), {})
        with self.assertRaises(t.ToolError):
            t.look_at_file({"path": os.path.join(self.root, "b.png")}, t.load_settings(), {})

    def test_reads_a_picture(self):
        self.allow(read=True)
        path = os.path.join(self.docs, "shot.png")
        with open(path, "wb") as f:
            f.write(b"\x89PNG fake")
        pictures._cache.clear()
        with mock.patch.object(pictures, "seer_for", lambda: "seer"), \
                mock.patch.object(pictures, "free_others", None), \
                mock.patch.object(pictures, "_post", return_value={"message": {"content": "A red button."}}):
            out = t.look_at_file({"path": path, "question": "what colour?"}, t.load_settings(), {})
        self.assertIn("A red button.", out["content"])
        self.assertEqual(out["label"], "Looked at shot.png")

    def test_offered_with_file_reading(self):
        self.allow(read=True)
        names = [d["function"]["name"] for d in t.tool_definitions(t.load_settings(), [])]
        self.assertIn("look_at_file", names)


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg is not installed")
class VideoTests(unittest.TestCase):
    def test_frames_from_a_short_video(self):
        folder = os.path.join(HERE, "_tmp_video")
        os.makedirs(folder, exist_ok=True)
        try:
            clip = os.path.join(folder, "clip.mp4")
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=3:size=320x240:rate=10",
                            "-y", clip], check=True, capture_output=True, timeout=60)
            frames, length = pictures.video_frames(clip, 3)
            self.assertEqual(len(frames), 3)
            self.assertAlmostEqual(length, 3, delta=0.5)
        finally:
            shutil.rmtree(folder, ignore_errors=True)


class OfflineTests(unittest.TestCase):
    def test_no_test_reaches_ollama(self):  # spec 029
        import offline
        with self.assertRaises(OSError) as caught:  # urllib wraps it in URLError, also an OSError
            server.ollama("api/ps", timeout=2)
        self.assertIn("tests may not reach Ollama", str(caught.exception))
        self.assertTrue(issubclass(offline.EngineBlocked, OSError))


if __name__ == "__main__":
    unittest.main()
