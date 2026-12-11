"""Tests for how the app looks after Ollama itself (server.py): when it may start it, how it notices that
models are not on the graphics card, and how it restarts it.

Run from the app folder:  python -m unittest discover -s tests
"""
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
import server  # noqa: E402

CONFIG = 'time=2026-12-10T22:38:23.250+04:00 level=INFO source=routes.go:2514 msg="server config" env="map[OLLAMA_HOST:x]"\n'
WITH_CARD = CONFIG + (
    'time=2026-12-10T22:38:29.193+04:00 level=INFO source=runner.go:405 msg="dropping integrated GPU; to enable, set '
    'OLLAMA_IGPU_ENABLE=1" id=1 library=Vulkan compute=0.0 name=Vulkan1 description="AMD Radeon(TM) Graphics"\n'
    'time=2026-12-10T22:38:30.000+04:00 level=INFO source=types.go:32 msg="inference compute" id=0 filter_id=0 '
    'library=CUDA compute=12.0 name=CUDA0 description="NVIDIA GeForce RTX 5070" total="11.9 GiB" available="10.8 GiB"\n')
# What Ollama 0.40.21 wrote on 10 Dec 2026 after the app started it in the middle of its own update.
WITHOUT_CARD = CONFIG + (
    'time=2026-12-10T22:16:30.077+04:00 level=INFO source=types.go:50 msg="inference compute" id=cpu library=cpu '
    'compute="" name=cpu description=cpu libdirs=ollama driver="" total="31.1 GiB" available="13.7 GiB"\n')


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        os.makedirs(self.root)
        server.configure(8799, self.root)
        server._start_tried = None

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        server._start_tried = None
        server.configure(8770, server.APP_DIR)

    def log(self, text: str) -> str:
        path = os.path.join(self.root, "server.log")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path


class StartTests(Base):
    def test_ollama_is_not_started_while_its_update_installs(self):
        # 10 Dec 2026: the app started Ollama 20 seconds into Ollama's own update. It came up before its
        # graphics-card files were copied and ran every model on the processor.
        with mock.patch.object(server, "installing", return_value=True), \
                mock.patch.object(server.os.path, "isfile", return_value=True), \
                mock.patch.object(server.subprocess, "Popen") as popen:
            self.assertTrue(server.start_ollama())  # the page shows "Starting Ollama": the installer starts it
            popen.assert_not_called()
            self.assertIsNone(server._start_tried)  # not counted as a try: looked at again at the next check

    def test_ollama_is_started_when_nothing_is_installing(self):
        with mock.patch.object(server, "installing", return_value=False), \
                mock.patch.object(server.os.path, "isfile", return_value=True), \
                mock.patch.object(server.subprocess, "Popen") as popen:
            self.assertTrue(server.start_ollama())
            self.assertEqual(popen.call_count, 1)
            self.assertTrue(server.start_ollama())  # at most once a minute
            self.assertEqual(popen.call_count, 1)

    def test_files_that_just_changed_count_as_an_update_in_progress(self):
        lib = os.path.join(self.root, "lib", "ollama")
        os.makedirs(os.path.join(lib, "cuda_v13"))
        with mock.patch.object(server, "ollama_home", return_value=self.root), \
                mock.patch.object(server, "_running", return_value=False):
            self.assertTrue(server.installing())  # the folder was written this second
            self.assertFalse(server.installing(now=time.time() + server.SETTLE_SECONDS + 5))
        with mock.patch.object(server, "ollama_home", return_value=self.root), \
                mock.patch.object(server, "_running", return_value=True) as running:
            self.assertTrue(server.installing(now=time.time() + 3600))  # the installer itself is running
            self.assertEqual(running.call_args.args, ("OllamaSetup*",))
        with mock.patch.object(server, "ollama_home", return_value=os.path.join(self.root, "nowhere")), \
                mock.patch.object(server, "_running", return_value=False):
            self.assertFalse(server.installing())  # Ollama is not installed here: nothing to wait for


class CardTests(Base):
    def test_what_ollama_found_is_read_from_its_own_log(self):
        self.assertEqual(server.engine_found(self.log(WITH_CARD)), "card")
        self.assertEqual(server.engine_found(self.log(WITHOUT_CARD)), "processor")
        self.assertEqual(server.engine_found(self.log(CONFIG)), "")  # still looking for the card
        self.assertEqual(server.engine_found(os.path.join(self.root, "none.log")), "")

    def test_the_cards_memory_is_read_from_the_same_lines(self):
        self.assertEqual(server.card_bytes(self.log(WITH_CARD)), int(11.9 * 2 ** 30))
        again = WITH_CARD.splitlines()[-1] + "\n"
        self.assertEqual(server.card_bytes(self.log(WITH_CARD + again)), int(11.9 * 2 ** 30))  # the same card named twice
        second = again.replace("id=0 filter_id=0", "id=1 filter_id=1").replace('total="11.9 GiB"', 'total="8.0 GiB"')
        self.assertEqual(server.card_bytes(self.log(WITH_CARD + second)), int(11.9 * 2 ** 30) + 8 * 2 ** 30)  # two cards
        self.assertEqual(server.card_bytes(self.log(WITHOUT_CARD)), 0)  # the processor's memory is not a card's
        self.assertEqual(server.card_bytes(self.log(CONFIG)), 0)
        self.assertEqual(server.card_bytes(os.path.join(self.root, "none.log")), 0)

    def test_the_card_counts_as_lost_only_on_a_pc_that_has_one(self):
        for found, has, want in (("processor", True, "lost"), ("processor", False, ""), ("card", True, ""), ("", True, "")):
            with mock.patch.object(server, "engine_found", return_value=found), \
                    mock.patch.object(server, "has_card", return_value=has):
                self.assertEqual(server.card_state(), want, (found, has))


class StatusTests(Base):
    def setUp(self):
        super().setUp()
        t.save_settings({"access": {}, "default_model": "gemma", "model_roles": {"everyday": "gemma", "thinker": "big"}})
        self.running = [
            {"name": "gemma", "digest": "gemma", "context_length": 32768, "size": 8 * 2 ** 30, "size_vram": 8 * 2 ** 30},
            {"name": "bge", "digest": "bge", "context_length": 8192, "size": 2 ** 30, "size_vram": 0},
        ]

        def fake_ollama(path, payload=None, timeout=5.0):
            if path == "api/version":
                return {"version": "test"}
            if path == "api/tags":
                return {"models": [{"name": n, "size": s, "digest": n} for n, s in (("big", 8e9), ("bge", 1.2e9), ("gemma", 7.2e9))]}
            if path == "api/ps":
                return {"models": self.running}
            return {}

        caps = {"bge": ["embedding"]}
        self.card = 0  # the card's memory in bytes, as read from Ollama's log (0: not known)
        for target, replacement in (("ollama", fake_ollama), ("capabilities", lambda name, key: caps.get(name, ["completion"])),
                                    ("card_bytes", lambda path=None: self.card)):
            patcher = mock.patch.object(server, target, side_effect=replacement)
            patcher.start()
            self.addCleanup(patcher.stop)
        server._sizes.clear()
        self.addCleanup(server._sizes.clear)

    def test_status_says_how_much_of_each_loaded_chat_model_is_on_the_card(self):
        with mock.patch.object(server, "card_state", return_value=""):
            st = server.status()
        self.assertEqual(st["card"], "")
        self.assertEqual(st["on_card"], {"gemma": 100})  # the search model runs on the processor on purpose
        self.running[0] = dict(self.running[0], name="big", digest="big", size=10 * 2 ** 30, size_vram=6 * 2 ** 30)
        with mock.patch.object(server, "card_state", return_value=""):
            self.assertEqual(server.status()["on_card"], {"big": 60})

    def test_status_names_a_model_that_needs_more_than_the_card_has(self):
        # 11 Dec 2026: a 30 GB model showed "Ready, but slow" on the 12 GB card with the reason "other programs
        # are using the card's memory". Closing them would not have helped: the page now gives the real reason.
        self.card = int(11.9 * 2 ** 30)
        self.running[0] = dict(self.running[0], name="big", digest="big", size=29 * 2 ** 30, size_vram=9 * 2 ** 30)
        with mock.patch.object(server, "card_state", return_value=""):
            st = server.status()
        self.assertEqual((st["on_card"], st["too_big"]), ({"big": 31}, ["big"]))
        self.running[0] = dict(self.running[0], size=11 * 2 ** 30)  # this one fits when the card is empty
        with mock.patch.object(server, "card_state", return_value=""):
            st = server.status()
        self.assertEqual((st["on_card"], st["too_big"]), ({"big": 82}, []))
        self.card = 0  # the card's memory is not known: nothing is said about it
        self.running[0] = dict(self.running[0], size=29 * 2 ** 30)
        with mock.patch.object(server, "card_state", return_value=""):
            self.assertEqual(server.status()["too_big"], [])

    def test_status_says_when_ollama_runs_without_the_card(self):
        with mock.patch.object(server, "card_state", return_value="lost"):
            self.assertEqual(server.status()["card"], "lost")


class RestartTests(Base):
    def test_restart_stops_ollama_and_what_it_started_then_starts_it_again(self):
        with mock.patch.object(server, "installing", return_value=False), \
                mock.patch.object(server.subprocess, "run") as run, \
                mock.patch.object(server.time, "sleep"), \
                mock.patch.object(server, "start_ollama", return_value=True) as start:
            with mock.patch.object(server.os, "name", "nt"):
                self.assertEqual(server.restart_ollama(), {"ok": True})
        stopped = [call.args[0] for call in run.call_args_list]
        self.assertEqual([cmd[:3] for cmd in stopped], [["taskkill", "/IM", "ollama app.exe"], ["taskkill", "/IM", "ollama.exe"]])
        # /T takes the models Ollama started with it; another program's llama-server is never named
        self.assertTrue(all("/T" in cmd and "/F" in cmd for cmd in stopped))
        self.assertFalse(any("llama-server" in " ".join(cmd) for cmd in stopped))
        start.assert_called_once()

    def test_restart_waits_while_an_update_installs(self):
        with mock.patch.object(server, "installing", return_value=True), \
                mock.patch.object(server.subprocess, "run") as run, \
                mock.patch.object(server, "start_ollama") as start:
            with mock.patch.object(server.os, "name", "nt"):
                result = server.restart_ollama()
        self.assertFalse(result["ok"])
        self.assertIn("updating", result["error"])
        run.assert_not_called()
        start.assert_not_called()


if __name__ == "__main__":
    unittest.main()
