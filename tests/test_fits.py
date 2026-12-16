"""Spec 044: what fits this PC. The list comes from llmfit, a program the owner installs.

No test starts the real llmfit: the look is given stand-ins for "where is the program" and "ask it".

Run from the app folder:  python -m unittest discover -s tests
"""
import email.message
import io
import json
import os
import subprocess
import sys
import threading
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches a real engine

import fits  # noqa: E402
import server  # noqa: E402

SYSTEM = {"cpu_name": "AMD Ryzen 7 9800X3D 8-Core Processor", "cpu_cores": 16, "total_ram_gb": 31.09,
          "available_ram_gb": 19.15, "gpu_name": "NVIDIA GeForce RTX 5070", "gpu_vram_gb": 11.94, "has_gpu": True}


def model(name="Qwen/Qwen2.5-Coder-14B-Instruct-AWQ", **more) -> dict:
    """One model the way llmfit 1.1.26 describes it (only the fields the app reads, and a few it does not)."""
    return dict({"name": name, "provider": "Alibaba", "parameter_count": "14.8B", "params_b": 14.77,
                 "best_quant": "AWQ-4bit", "quantization": "Q4_K_M", "fit_label": "Good", "fit_level": "Good",
                 "run_mode_label": "GPU", "run_mode": "GPU", "memory_required_gb": 9.39, "estimated_tps": 50.0,
                 "effective_context_length": 8192, "installed": False, "score": 95.0, "notes": ["a note"],
                 "gguf_sources": [{"repo": "x/y"}]}, **more)


def answer(*models, system=SYSTEM) -> dict:
    return {"system": system, "models": list(models)}


class Look(unittest.TestCase):
    """A look with stand-ins: self.calls is what llmfit was asked, self.replies what it says for each use."""

    def setUp(self):
        fits.forget()
        self.now = 1_000_000.0
        self.calls = []
        self.replies = {"general": answer(model("a/Everyday-8B")), "coding": answer(model()),
                        "reasoning": answer(model("deepseek-ai/DeepSeek-R1-Distill-Qwen-7B", provider="DeepSeek"))}

        def run(exe, use):
            self.calls.append((exe, use))
            reply = self.replies[use]
            if isinstance(reply, Exception):
                raise reply
            return reply

        for name, stand_in in (("find", lambda: "C:/tools/llmfit.exe"), ("run", run), ("clock", lambda: self.now)):
            patch = mock.patch.object(fits, name, stand_in)
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(fits.forget)


class LookTests(Look):
    def test_llmfit_is_asked_once_for_each_kind_of_work(self):
        got = fits.look()
        self.assertEqual(sorted(self.calls), [("C:/tools/llmfit.exe", "coding"), ("C:/tools/llmfit.exe", "general"),
                                              ("C:/tools/llmfit.exe", "reasoning")])
        self.assertEqual(got["found"], True)
        self.assertEqual(got["error"], "")
        self.assertEqual(list(got["lists"]), ["everyday", "coder", "thinker"])
        self.assertEqual([r["name"] for r in got["lists"]["everyday"]], ["Everyday-8B"])
        self.assertEqual([r["name"] for r in got["lists"]["coder"]], ["Qwen2.5-Coder-14B-Instruct-AWQ"])
        self.assertEqual([r["name"] for r in got["lists"]["thinker"]], ["DeepSeek-R1-Distill-Qwen-7B"])

    def test_the_command_only_reads(self):
        self.assertEqual(fits.command("C:/tools/llmfit.exe", "coding"),
                         ["C:/tools/llmfit.exe", "recommend", "--json", "--use-case", "coding", "--min-fit", "good",
                          "-n", "5"])

    def test_a_row_says_what_the_page_shows(self):
        row = fits.look()["lists"]["coder"][0]
        self.assertEqual(row, {"name": "Qwen2.5-Coder-14B-Instruct-AWQ", "by": "Alibaba", "size": "14.8B",
                               "kind": "AWQ-4bit", "needs_gb": 9.4, "context": 8192, "speed": 50, "fit": "Good",
                               "where": "GPU", "here": False})

    def test_a_model_ollama_has_is_marked(self):
        self.replies["coding"] = answer(model(installed=True))
        self.assertIs(fits.look()["lists"]["coder"][0]["here"], True)

    def test_the_pc_as_llmfit_read_it(self):
        self.assertEqual(fits.look()["pc"], {"cpu": "AMD Ryzen 7 9800X3D", "ram_gb": 31.1,
                                             "gpu": "NVIDIA GeForce RTX 5070", "vram_gb": 11.9})

    def test_a_pc_without_a_graphics_card(self):
        for use in self.replies:
            self.replies[use] = answer(model(), system={"cpu_name": "Some CPU", "total_ram_gb": 16, "has_gpu": False,
                                                        "gpu_name": None, "gpu_vram_gb": None})
        self.assertEqual(fits.look()["pc"], {"cpu": "Some CPU", "ram_gb": 16.0, "gpu": "", "vram_gb": None})

    def test_the_answer_is_kept_for_an_hour(self):
        first = fits.look()
        self.now += 3599
        self.assertEqual(fits.look(), first)
        self.assertEqual(len(self.calls), 3)
        self.now += 2
        fits.look()
        self.assertEqual(len(self.calls), 6)

    def test_check_again_asks_anew_but_not_within_20_seconds(self):
        fits.look()
        self.now += 19
        fits.look(fresh=True)
        self.assertEqual(len(self.calls), 3, "too soon: the kept answer")
        self.now += 2
        self.replies["coding"] = answer(model("Qwen/Another-7B"))
        got = fits.look(fresh=True)
        self.assertEqual(len(self.calls), 6)
        self.assertEqual(got["lists"]["coder"][0]["name"], "Another-7B")

    def test_without_the_program_nothing_is_asked(self):
        with mock.patch.object(fits, "find", lambda: None):
            self.assertEqual(fits.look(), {"found": False})
        self.assertEqual(self.calls, [])

    def test_a_program_installed_later_is_found_at_the_next_look(self):
        with mock.patch.object(fits, "find", lambda: None):
            fits.look()
        self.assertEqual(fits.look()["found"], True)

    def test_one_list_that_fails_leaves_the_others(self):
        self.replies["reasoning"] = fits.Failed("no answer in 30 seconds")
        got = fits.look()
        self.assertEqual(got["error"], "")
        self.assertEqual(got["lists"]["thinker"], [])
        self.assertEqual(len(got["lists"]["coder"]), 1)
        self.assertEqual(got["pc"]["cpu"], "AMD Ryzen 7 9800X3D")

    def test_when_every_call_fails_it_says_so_and_asks_again_soon(self):
        for use in self.replies:
            self.replies[use] = fits.Failed("no answer in 30 seconds")
        got = fits.look()
        self.assertEqual(got, {"found": True, "error": "llmfit did not answer", "at": 1_000_000, "pc": None,
                               "lists": {"everyday": [], "coder": [], "thinker": []}})
        self.now += 19
        fits.look()
        self.assertEqual(len(self.calls), 3, "not asked on every look")
        self.now += 2
        fits.look()
        self.assertEqual(len(self.calls), 6, "an error is not kept for the hour")

    def test_a_stand_in_that_breaks_in_another_way_is_a_failed_list_too(self):
        self.replies["general"] = RuntimeError("odd")
        self.assertEqual(fits.look()["lists"]["everyday"], [])

    def test_odd_data_is_left_out(self):
        self.replies["coding"] = answer(
            "a string", None, {"name": ""}, {"name": 7}, {"provider": "nobody"},
            model("x/No-Numbers", memory_required_gb="much", estimated_tps=None, effective_context_length=-1,
                  parameter_count=None, params_b="?", best_quant=None, fit_label=None, fit_level=None,
                  run_mode_label=["GPU"], run_mode=None, provider=None),
            model("x/Negative", memory_required_gb=-3, estimated_tps=float("nan")))
        rows = fits.look()["lists"]["coder"]
        self.assertEqual([r["name"] for r in rows], ["No-Numbers", "Negative"])
        self.assertEqual(rows[0], {"name": "No-Numbers", "by": "x", "size": "", "kind": "", "needs_gb": None,
                                   "context": None, "speed": None, "fit": "", "where": "", "here": False})
        self.assertEqual((rows[1]["needs_gb"], rows[1]["speed"]), (None, None))
        self.replies["general"] = {"models": "none", "system": "a pc"}
        self.replies["reasoning"] = ["not", "a", "dict"]
        self.now += 4000
        got = fits.look()
        self.assertEqual((got["lists"]["everyday"], got["lists"]["thinker"]), ([], []))

    def test_codes_are_read_when_the_labels_are_gone(self):
        self.replies["coding"] = answer(model(fit_label=None, fit_level="perfect", run_mode_label=None,
                                              run_mode="cpu_gpu"))
        row = fits.look()["lists"]["coder"][0]
        self.assertEqual((row["fit"], row["where"]), ("perfect", "cpu_gpu"))

    def test_the_size_comes_from_the_number_when_the_words_are_missing(self):
        self.replies["coding"] = answer(model(parameter_count=None, params_b=7.62))
        self.assertEqual(fits.look()["lists"]["coder"][0]["size"], "7.6B")

    def test_long_and_odd_text_is_cut_and_cleaned(self):
        self.replies["coding"] = answer(model("someone/" + "N" * 300 + "\n<b>x</b>\x07", provider="P" * 300,
                                              best_quant="Q" * 300))
        row = fits.look()["lists"]["coder"][0]
        self.assertEqual(len(row["name"]), 80)
        self.assertEqual(len(row["by"]), 40)
        self.assertEqual(len(row["kind"]), 20)
        self.replies["coding"] = answer(model("someone/A\nB\x07C  D"))
        self.now += 4000
        self.assertEqual(fits.look()["lists"]["coder"][0]["name"], "A B C D")

    def test_no_more_than_five_rows_a_list(self):
        self.replies["coding"] = answer(*[model(f"x/M{i}") for i in range(9)])
        self.assertEqual([r["name"] for r in fits.look()["lists"]["coder"]], ["M0", "M1", "M2", "M3", "M4"])

    def test_two_askers_at_once_ask_llmfit_once(self):
        gate, entered = threading.Event(), threading.Event()
        calls = []

        def slow(exe, use):
            calls.append(use)
            entered.set()
            gate.wait(5)
            return answer(model())

        got = []
        with mock.patch.object(fits, "run", slow):
            threads = [threading.Thread(target=lambda: got.append(fits.look())) for _ in range(2)]
            for t in threads:
                t.start()
            self.assertTrue(entered.wait(5))
            gate.set()
            for t in threads:
                t.join(10)
        self.assertEqual(len(calls), 3)
        self.assertEqual(got[0], got[1])


class AskTests(unittest.TestCase):
    """The one place the program is started. subprocess.run is a stand-in here."""

    def ask(self, **result):
        done = mock.Mock(returncode=result.get("code", 0), stdout=result.get("out", b"{}"), stderr=b"")
        with mock.patch.object(fits.subprocess, "run", return_value=done) as run:
            try:
                return fits.ask("C:/tools/llmfit.exe", "coding"), run
            except fits.Failed as exc:
                return exc, run

    def test_how_the_program_is_started(self):
        got, run = self.ask(out=json.dumps(answer(model())).encode())
        self.assertEqual(got["models"][0]["provider"], "Alibaba")
        (args,), kwargs = run.call_args
        self.assertEqual(args, fits.command("C:/tools/llmfit.exe", "coding"))
        self.assertEqual(kwargs["timeout"], 30)
        self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
        self.assertIs(kwargs["capture_output"], True)
        self.assertNotIn("shell", kwargs)
        self.assertEqual(kwargs["creationflags"], 0x08000000 if os.name == "nt" else 0)

    def test_an_error_code_is_a_failure(self):
        self.assertIsInstance(self.ask(code=1)[0], fits.Failed)

    def test_an_answer_that_is_not_json_is_a_failure(self):
        self.assertIsInstance(self.ask(out=b"Usage: llmfit")[0], fits.Failed)
        self.assertIsInstance(self.ask(out=b"[1, 2]")[0], fits.Failed)
        self.assertIsInstance(self.ask(out=b"\xff\xfe")[0], fits.Failed)

    def test_no_answer_in_time_is_a_failure(self):
        for broke in (subprocess.TimeoutExpired("llmfit", 30), FileNotFoundError("gone"), PermissionError("no")):
            with mock.patch.object(fits.subprocess, "run", side_effect=broke):
                with self.assertRaises(fits.Failed):
                    fits.ask("C:/tools/llmfit.exe", "coding")


class ProgramTests(unittest.TestCase):
    def test_the_program_on_the_path_is_used(self):
        with mock.patch.object(fits.shutil, "which", lambda name: "C:/on/path/llmfit.exe" if name == "llmfit" else None):
            self.assertEqual(fits.program(), "C:/on/path/llmfit.exe")

    def test_the_users_own_tools_folder_is_looked_in_too(self):
        home = os.path.join(os.path.expanduser("~"), ".local", "bin")
        there = os.path.join(home, "llmfit.exe" if os.name == "nt" else "llmfit")
        with mock.patch.object(fits.shutil, "which", lambda name: None):
            with mock.patch.object(fits.os.path, "isfile", lambda p: p == there):
                self.assertEqual(fits.program(), there)
            with mock.patch.object(fits.os.path, "isfile", lambda p: False):
                self.assertIsNone(fits.program())


class Page(server.Handler):
    """A request without a network connection. Keeps what the handler sent back."""

    def __init__(self, path, command="GET"):  # noqa: D107 - no socket
        self.command, self.path, self.answer = command, path, None
        self.headers = email.message.Message()
        self.headers["Host"] = f"127.0.0.1:{server.PORT}"
        self.headers["Origin"] = f"http://127.0.0.1:{server.PORT}"
        self.wfile = io.BytesIO()

    def send_json(self, code, obj):
        self.answer = (code, obj)

    def read_json(self):
        return {}

    def go(self):
        self.handle_request(self.command != "GET")
        return self.answer


class RouteTests(unittest.TestCase):
    def test_the_page_reads_the_list(self):
        with mock.patch.object(fits, "look", return_value={"found": False}) as look:
            self.assertEqual(Page("/api/fits").go(), (200, {"found": False}))
        look.assert_called_once_with()

    def test_check_again_looks_anew(self):
        with mock.patch.object(fits, "look", return_value={"found": False}) as look:
            self.assertEqual(Page("/api/fits", "POST").go(), (200, {"found": False}))
        look.assert_called_once_with(fresh=True)

    def test_check_again_from_the_phone_reads_the_kept_list(self):
        phone = mock.patch.object(server.Handler, "allowed", lambda self, mutating: setattr(self, "remote", True) or True)
        with phone, mock.patch.object(fits, "look", return_value={"found": False}) as look:
            self.assertEqual(Page("/api/fits", "POST").go()[0], 200)
        look.assert_called_once_with(fresh=False)

    def test_reading_the_list_is_not_the_owner_asking_the_model(self):
        self.assertFalse(server.asking("GET", "/api/fits"))


if __name__ == "__main__":
    unittest.main()
