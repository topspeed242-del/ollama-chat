"""Spec 030: the instructions tell a model what it can do, what it cannot do, and how to work.

Run from the app folder:  python -m unittest discover -s tests
Throw-away folders inside tests/; no model and no internet needed.
"""
import os
import secrets
import shutil
import sys
import unittest
from datetime import datetime
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402

SWITCHES = ("read", "write", "commands", "web", "documents", "mail", "skills")
# What each switch is called in the "cannot" part, as the owner sees it in Access.
NAMES = {"read": "reading the user's files", "write": "saving files", "commands": "running commands",
         "web": "the web", "documents": "the document library", "mail": "reading the user's mail",
         "skills": "skills"}


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        self.docs = os.path.join(self.root, "docs")
        self.work = os.path.join(self.root, "work")
        for d in (self.docs, self.work):
            os.makedirs(d)
        t.configure(self.root)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def settings(self, **on):
        t.save_settings({"access": {k: bool(on.get(k)) for k in SWITCHES}, "folders": [self.docs],
                         "work_folder": self.work})
        return t.load_settings()

    @staticmethod
    def part(prompt, heading):
        """The text under one heading, up to the next heading."""
        start = prompt.index(heading)
        rest = prompt[start + len(heading):]
        ends = [rest.index(h) for h in ("\nWhat you can do", "\nWhat you cannot do", "\nHow to work", "\nRules:")
                if h in rest]
        return rest[:min(ends)] if ends else rest


class PartsTests(Base):
    def test_the_instructions_have_four_parts_in_order(self):
        prompt = t.system_prompt(self.settings(read=True, commands=True), [])
        heads = ["What you can do", "What you cannot do", "How to work", "Rules:"]
        places = [prompt.index(h) for h in heads]
        self.assertEqual(places, sorted(places))

    def test_every_switch_that_is_off_is_named_as_off(self):
        on = {"read": True, "commands": True}
        cannot = self.part(t.system_prompt(self.settings(**on), []), "What you cannot do").lower()
        for key in SWITCHES:
            if key in on:
                self.assertNotIn(NAMES[key], cannot, key)
            else:
                self.assertIn(NAMES[key], cannot, key)
        self.assertIn("access", cannot)  # where the owner turns it on
        self.assertIn("another way", cannot)  # and never round it

    def test_a_command_is_not_a_way_round_a_switch_that_is_off(self):
        # The commands line tells the model to find a command rather than say it has no access; that must not
        # cover what the owner turned off (reading files off, commands on).
        prompt = t.system_prompt(self.settings(commands=True), [])
        can = self.part(prompt, "What you can do")
        self.assertIn("unless it is turned off in Access", can)

    def test_with_everything_on_no_switch_is_listed_as_off(self):
        cannot = self.part(t.system_prompt(self.settings(**{k: True for k in SWITCHES}), []),
                           "What you cannot do").lower()
        for key in SWITCHES:
            self.assertNotIn(NAMES[key], cannot, key)

    def test_the_limits_that_are_always_true_are_there(self):
        cannot = self.part(t.system_prompt(self.settings(**{k: True for k in SWITCHES}), []),
                           "What you cannot do").lower()
        for words in ("mouse or keyboard", "other chats", "after your answer", "send", "training"):
            self.assertIn(words, cannot, words)

    def test_ask_and_plan_are_listed_as_things_it_can_do(self):
        can = self.part(t.system_prompt(self.settings(read=True), []), "What you can do")
        self.assertIn("ask_user", can)
        self.assertIn("update_plan", can)


class MethodTests(Base):
    def test_the_steps_come_in_order(self):
        how = self.part(t.system_prompt(self.settings(read=True, write=True, commands=True), []), "How to work")
        steps = ["1.", "2.", "3.", "4.", "5.", "6."]
        places = [how.index(s) for s in steps]
        self.assertEqual(places, sorted(places))
        order = ["ask_user", "update_plan", "only look", "only when you are sure", "result", "answer first"]
        places = [how.lower().index(w.lower()) for w in order]
        self.assertEqual(places, sorted(places))

    def test_changing_things_needs_the_users_request_and_certainty(self):
        how = self.part(t.system_prompt(self.settings(write=True, commands=True), []), "How to work").lower()
        for words in ("deletes", "installs", "setting", "asked for", "exactly", "to see what happens"):
            self.assertIn(words, how, words)

    def test_the_cloud_prompt_gets_the_cannot_part_and_the_method(self):
        s = self.settings(web=True, write=True, read=True)
        s["keep_private"] = True
        prompt = t.system_prompt(s, [], cloud=True)
        for heading in ("What you cannot do", "How to work", "Rules:"):
            self.assertIn(heading, prompt)


class PlainTests(Base):
    def test_a_chat_without_tools_knows_it_has_none(self):
        prompt = t.plain_prompt().lower()
        self.assertIn("no tools", prompt)
        for words in ("files", "mail", "web", "only this chat"):
            self.assertIn(words, prompt, words)


class SizeTests(Base):
    def test_the_instructions_stay_short(self):
        # 4,566 characters with every switch on before spec 030. Each character is read on every new chat and
        # after each summary, so the growth is kept to about 2,000 characters (500 tokens).
        # The prompt holds today's date, whose length changes with the day and the month (a Tuesday in December
        # is one character longer than a Monday): measured on a fixed day, so the limit means the same every day.
        class Fixed(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 14)
        with mock.patch.object(t, "datetime", Fixed):
            prompt = t.system_prompt(self.settings(**{k: True for k in SWITCHES}), [])
        self.assertLess(len(prompt), 6600)


if __name__ == "__main__":
    unittest.main()
