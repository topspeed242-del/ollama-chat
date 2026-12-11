"""Tests for voice (voice.py): what is read aloud, which voice, and the checks around listening.

Run from the app folder:  python -m unittest discover -s tests
The speech model and the voices are replaced by stand-ins: no sound is processed and nothing is loaded.
"""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import voice as v  # noqa: E402


class FakeVoice:
    def __init__(self, name):
        self.name, self.said = name, []

    def synthesize_wav(self, text, wav):
        self.said.append(text)
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(22050)
        wav.writeframes(b"\x00\x00" * 2205)


class ReadableTests(unittest.TestCase):
    def test_only_what_makes_sense_spoken(self):
        reply = ("## Result\n\nHere is the **answer**: use `sorted()` and see [the docs](https://example.com/x).\n\n"
                 "```python\nprint('never read this')\n```\n\n| Fruit | Colour |\n|---|---|\n| Apple | Red |\n\n"
                 "1. First point\n- Second point\n\nMore at https://example.org/page now.")
        spoken = v.readable(reply)
        for gone in ("never read this", "Fruit", "Apple", "https://", "**", "`", "##", "|", "[", "]("):
            self.assertNotIn(gone, spoken)
        for kept in ("Result", "Here is the answer: use sorted() and see the docs.", "First point", "Second point", "More at"):
            self.assertIn(kept, spoken)
        self.assertEqual(v.readable("```\nonly code\n```"), "")
        self.assertEqual(v.readable("النتيجة **مهمة** جداً"), "النتيجة مهمة جداً")
        self.assertEqual(v.readable("snake_case_name stays"), "snake_case_name stays")

    def test_language_by_letters(self):
        self.assertEqual(v.language_of("What is the plan for today?"), "en")
        self.assertEqual(v.language_of("ما هي خطة اليوم؟"), "ar")
        self.assertEqual(v.language_of("الخطة هي OK"), "ar")
        self.assertEqual(v.language_of("123 !!"), "en")


class SpeakTests(unittest.TestCase):
    def setUp(self):
        self.voices = {"ar": FakeVoice("ar"), "en": FakeVoice("en")}
        for target, value in (("_voices", self.voices), ("_has", lambda module: True),
                              ("voice_path", lambda lang: lang + ".onnx")):
            patcher = mock.patch.object(v, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_voice_follows_the_language_and_gives_sound(self):
        sound = v.speak("The **refund** takes 14 days.")
        self.assertTrue(sound.startswith(b"RIFF") and b"WAVE" in sound[:16])
        self.assertEqual(self.voices["en"].said, ["The refund takes 14 days."])
        v.speak("الاسترجاع خلال 14 يوماً.")
        self.assertEqual(self.voices["ar"].said, ["الاسترجاع خلال 14 يوماً."])

    def test_missing_voice_falls_back_to_the_other(self):
        with mock.patch.object(v, "voice_path", lambda lang: "en.onnx" if lang == "en" else ""):
            v.speak("مرحبا بك")
        self.assertEqual(self.voices["en"].said, ["مرحبا بك"])

    def test_refusals(self):
        for bad in ("", "```\ncode only\n```", "word " * 400):
            with self.assertRaises(v.VoiceError):
                v.speak(bad)
        with mock.patch.object(v, "_has", lambda module: False), self.assertRaises(v.VoiceError):
            v.speak("hello")
        with mock.patch.object(v, "voice_path", lambda lang: ""), self.assertRaises(v.VoiceError):
            v.speak("hello")


class ListenTests(unittest.TestCase):
    def test_writes_down_what_the_model_heard(self):
        heard = (iter([SimpleNamespace(text=" Hello there, "), SimpleNamespace(text="how are you? ")]),
                 SimpleNamespace(language="en", duration=3.21))
        model = SimpleNamespace(transcribe=mock.Mock(return_value=heard))
        with mock.patch.object(v, "_whisper", model), mock.patch.object(v, "_has", lambda m: True), \
                mock.patch.object(v, "whisper_path", lambda: "model"):
            out = v.transcribe(b"some sound")
        self.assertEqual(out, {"text": "Hello there, how are you?", "language": "en", "seconds": 3.2})
        self.assertTrue(model.transcribe.call_args.kwargs["vad_filter"])  # silence is cut, not guessed at

    def test_refusals_and_broken_recordings(self):
        with self.assertRaises(v.VoiceError):
            v.transcribe(b"")
        with self.assertRaises(v.VoiceError):
            v.transcribe(b"x" * (v.MAX_AUDIO_BYTES + 1))
        with mock.patch.object(v, "_has", lambda m: False), self.assertRaises(v.VoiceError):
            v.transcribe(b"sound")
        broken = SimpleNamespace(transcribe=mock.Mock(side_effect=RuntimeError("bad container")))
        with mock.patch.object(v, "_whisper", broken), mock.patch.object(v, "_has", lambda m: True), \
                mock.patch.object(v, "whisper_path", lambda: "model"), self.assertRaises(v.VoiceError):
            v.transcribe(b"not sound")

    def test_status_says_what_is_missing(self):
        with mock.patch.object(v, "_has", lambda m: False):
            self.assertEqual(v.status(), {"listen": False, "speak": False, "voices": [],
                                          "missing": ["the speech-to-text part", "the voices"]})
        with mock.patch.object(v, "_has", lambda m: True), mock.patch.object(v, "whisper_path", lambda: "m"), \
                mock.patch.object(v, "voice_path", lambda lang: "x" if lang == "ar" else ""):
            self.assertEqual(v.status(), {"listen": True, "speak": True, "voices": ["ar"], "missing": []})



class RouteTests(unittest.TestCase):
    """The three voice addresses of the server, with voice.py faked."""

    def call(self, method, path, body=None):
        import email.message

        import server

        class Request(server.Handler):
            def __init__(self):  # no network connection
                self.command, self.path, self.out = method, path, None
                self.headers = email.message.Message()
                self.headers["Host"] = f"127.0.0.1:{server.PORT}"
                if method != "GET":
                    self.headers["Origin"] = f"http://127.0.0.1:{server.PORT}"

            def send_json(self, code, obj):
                self.out = (code, obj)

            def send_body(self, code, data, ctype, extra=None):
                self.out = (code, ctype, data)

            def read_json(self):
                return body

        request = Request()
        request.handle_request(method != "GET")
        return request.out

    def test_status_listen_and_speak(self):
        import base64
        with mock.patch.object(v, "status", return_value={"listen": True, "speak": True}):
            self.assertEqual(self.call("GET", "/api/voice/status"), (200, {"listen": True, "speak": True}))
        with mock.patch.object(v, "transcribe", return_value={"text": "hello"}) as heard:
            sound = base64.b64encode(b"sound bytes").decode()
            self.assertEqual(self.call("POST", "/api/voice/transcribe", {"audio": sound}), (200, {"text": "hello"}))
            heard.assert_called_once_with(b"sound bytes")
        with mock.patch.object(v, "speak", return_value=b"RIFFxxxxWAVE") as said:
            self.assertEqual(self.call("POST", "/api/voice/speak", {"text": "Hello"}), (200, "audio/wav", b"RIFFxxxxWAVE"))
            said.assert_called_once_with("Hello")

    def test_problems_come_back_as_plain_messages(self):
        code, answer = self.call("POST", "/api/voice/transcribe", {"audio": "not base64 !!"})
        self.assertEqual((code, answer["error"]), (400, "That recording could not be received."))
        with mock.patch.object(v, "speak", side_effect=v.VoiceError("There is nothing to read aloud in that.")):
            self.assertEqual(self.call("POST", "/api/voice/speak", {"text": "```x```"}),
                             (400, {"error": "There is nothing to read aloud in that."}))
        self.assertEqual(self.call("POST", "/api/voice/speak", None)[0], 400)


if __name__ == "__main__":
    unittest.main()
