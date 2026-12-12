"""Tests for folders that belong to one chat (spec 007).

Run from the app folder:  python -m unittest discover -s tests
The folder window is faked; no command really runs.
"""
import os
import secrets
import shutil
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402
import server  # noqa: E402

A, B = "chataaaa1111", "chatbbbb2222"


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        self.shared, self.work = os.path.join(self.root, "shared"), os.path.join(self.root, "work")
        self.x, self.y = os.path.join(self.root, "project x"), os.path.join(self.root, "project y")
        for folder in (self.shared, self.work, self.x, self.y):
            os.makedirs(folder)
        for folder, text in ((self.x, "x secret"), (self.y, "y secret"), (self.shared, "shared")):
            with open(os.path.join(folder, "notes.txt"), "w", encoding="utf-8") as f:
                f.write(text)
        server.configure(8799, self.root)
        self.save()

    def tearDown(self):
        t._approvals.clear()
        shutil.rmtree(self.root, ignore_errors=True)
        server.configure(8770, server.APP_DIR)

    def save(self, read=True, write=True, commands=True, **more):
        t.save_settings(dict({"access": {"read": read, "web": False, "write": write, "commands": commands,
                                         "documents": False},
                              "folders": [self.shared], "work_folder": self.work,
                              "chat_folders": {A: [self.x], B: [self.y]}}, **more))

    def tool(self, name, args, chat):
        return t.run_tool(name, args, [{"role": "user", "content": "hi"}], chat=chat)

    def pick(self, path, chat):
        with mock.patch.object(t.subprocess, "run", return_value=SimpleNamespace(stdout=path.encode("utf-8"))):
            return t.pick_folder("chat", chat)


class ReadTests(Base):
    def test_each_chat_reads_its_own_folder_and_not_the_others(self):
        self.assertIn("x secret", self.tool("read_file", {"path": os.path.join(self.x, "notes.txt")}, A)["content"])
        refused = self.tool("read_file", {"path": os.path.join(self.y, "notes.txt")}, A)
        self.assertFalse(refused["ok"])
        self.assertNotIn("y secret", refused["content"])
        self.assertIn("y secret", self.tool("read_file", {"path": os.path.join(self.y, "notes.txt")}, B)["content"])
        for chat in (A, B, ""):  # the folders for every chat stay open in every chat
            self.assertIn("shared", self.tool("read_file", {"path": os.path.join(self.shared, "notes.txt")}, chat)["content"])
        for chat in ("", "nochat000000", "../etc", None):
            self.assertFalse(self.tool("read_file", {"path": os.path.join(self.x, "notes.txt")}, chat)["ok"])

    def test_listing_and_finding_cover_the_chats_folders(self):
        listed = self.tool("list_folder", {}, A)["content"]
        self.assertIn(self.x, listed)
        self.assertNotIn(self.y, listed)
        found = self.tool("find_files", {"name": "notes"}, A)["content"]
        self.assertIn(os.path.join(self.x, "notes.txt"), found)
        self.assertNotIn(self.y, found)
        self.assertIn("project x", self.tool("list_folder", {"path": "."}, A)["content"] + listed)

    def test_read_switch_off_closes_the_chats_folders_too(self):
        self.save(read=False)
        self.assertFalse(self.tool("read_file", {"path": os.path.join(self.x, "notes.txt")}, A)["ok"])
        res = self.tool("write_file", {"path": "a.txt", "content": "hi"}, A)
        self.assertTrue(res["ok"])
        self.assertTrue(os.path.isfile(os.path.join(self.work, "a.txt")))  # saved in the work folder, not in X

    def test_a_missing_folder_is_left_out(self):
        shutil.rmtree(self.x)
        self.assertEqual(t.for_chat(t.load_settings(), A)["chat_dirs"], [])
        self.assertIn(self.work, self.tool("list_folder", {}, A)["content"])


class SaveAndCommandTests(Base):
    def test_saving_goes_to_the_chats_folder_with_backups_kept_by_the_app(self):
        res = self.tool("write_file", {"path": "notes.txt", "content": "new"}, A)
        self.assertTrue(res["ok"], res)
        with open(os.path.join(self.x, "notes.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "new")
        self.assertEqual(sorted(os.listdir(self.x)), ["notes.txt"])  # no .backup folder in the owner's folder
        kept = os.path.join(self.root, "backups", A, "project_x")
        backups = os.listdir(kept)
        self.assertEqual(len(backups), 1)
        with open(os.path.join(kept, backups[0]), encoding="utf-8") as f:
            self.assertEqual(f.read(), "x secret")
        self.assertFalse(self.tool("write_file", {"path": os.path.join(self.y, "z.txt"), "content": "no"}, A)["ok"])
        self.assertFalse(self.tool("write_file", {"path": "run.bat", "content": "no"}, A)["ok"])  # .ps1 is allowed (spec 038)
        self.assertTrue(self.tool("write_file", {"path": "plain.txt", "content": "hi"}, "")["ok"])
        self.assertTrue(os.path.isfile(os.path.join(self.work, "plain.txt")))

    def test_commands_start_in_the_chats_folder(self):
        ran = []
        with mock.patch.object(t, "run_powershell", side_effect=lambda c, folder, key="": ran.append(folder) or {"ok": True}):
            for chat, where in ((A, self.x), ("", self.work)):
                card = self.tool("run_command", {"command": "Get-ChildItem"}, chat)
                t.answer_command(card["approval"], True)
                self.assertEqual(ran[-1], where)

    def test_a_command_card_carries_its_plain_purpose(self):
        card = self.tool("run_command", {"command": "Get-ChildItem C:\\", "purpose": "  Lists what   is on drive C. "}, A)
        self.assertEqual(card["purpose"], "Lists what is on drive C.")
        self.assertEqual(self.tool("run_command", {"command": "Get-Date"}, A)["purpose"], "")
        defs = {d["function"]["name"]: d for d in t.tool_definitions(t.load_settings())}
        self.assertIn("purpose", defs["run_command"]["function"]["parameters"]["required"])

    def test_the_model_is_told_the_chats_folder(self):
        s = t.for_chat(t.load_settings(), A)
        prompt = t.system_prompt(s, [])
        self.assertIn("This chat's own folder: " + self.x, prompt)
        self.assertIn("Saving text files, only in the work folder (this chat's folder)", prompt)
        self.assertIn("Commands you run start in " + self.x, prompt)
        self.assertNotIn(self.y, prompt)
        self.assertNotIn("own folder", t.system_prompt(t.for_chat(t.load_settings(), ""), []))


class PickAndRemoveTests(Base):
    def test_only_the_folder_window_adds_a_folder_to_a_chat(self):
        extra = os.path.join(self.root, "extra")
        os.makedirs(extra)
        self.assertEqual(self.pick(extra, A)["chat_folders"][A], [self.x, extra])
        self.assertEqual(self.pick(extra, A)["chat_folders"][A], [self.x, extra])  # once only
        self.assertEqual(self.pick(extra, "newchat12345")["chat_folders"]["newchat12345"], [extra])
        with self.assertRaises(t.ToolError):
            self.pick(t.HOME, A)
        with self.assertRaises(t.ToolError):
            self.pick(extra, "../bad")
        t.update_settings({"chat_folders": {A: ["C:\\Windows"]}, "folders": ["C:\\"]})  # the page cannot add paths
        self.assertEqual(t.load_settings()["chat_folders"][A], [self.x, extra])

    def test_a_folder_can_be_taken_off_a_chat(self):
        out = t.update_settings({"remove_chat_folder": {"chat": A, "path": self.x}})
        self.assertNotIn(A, out["chat_folders"])
        self.assertEqual(out["chat_folders"][B], [self.y])

    def test_the_server_passes_the_chat_on(self):
        server._sizes.clear()
        server._sizes["m"] = 5 * 1024 ** 3
        try:
            payload = server.chat_payload({"model": "m", "chat": A, "tools": True,
                                           "messages": [{"role": "user", "content": "hi"}]})
            self.assertIn(self.x, payload["messages"][0]["content"])
            self.assertNotIn(self.y, payload["messages"][0]["content"])
        finally:
            server._sizes.clear()


if __name__ == "__main__":
    unittest.main()
