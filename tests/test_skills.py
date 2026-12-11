"""Tests for skills (skills.py): Claude's playbooks, opened by the local assistant.

Run from the app folder:  python -m unittest discover -s tests
They use made-up skills in a throw-away folder, never the real ones.
"""
import os
import secrets
import shutil
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402
import skills  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        self.skill_root = os.path.join(self.root, "claude-skills")
        self.put("kpi-sheet/SKILL.md", '---\nname: kpi-sheet\ndescription: "Work on the KPI scorecard: targets, weights, scores."\n---\n\n'
                                       "# KPI sheet\n\n1. Open the sheet in the browser.\n2. Read the Rules tab.\n")
        self.put("kpi-sheet/references/rules.md", "Quality counts 40 percent.")
        self.put("kpi-sheet/scripts/check.cjs", "console.log('ok')")
        self.put("kpi-sheet/assets/shot.png", b"\x89PNG\x00")
        self.put("shift-plan/SKILL.md", "---\nname: shift-plan\ndescription: >\n  Build and audit shift rosters\n  for a support queue.\nmetadata:\n  type: x\n---\nStaff the roster by interval.\n")
        self.put("plain/SKILL.md", "No front matter here, only steps.\n")
        self.put("not-a-skill/readme.md", "nothing")
        self.put("secret.txt", "OUTSIDE")
        t.configure(self.root)
        patcher = mock.patch.object(skills, "SKILL_ROOTS", [self.skill_root])
        patcher.start()
        self.addCleanup(patcher.stop)
        t.save_settings({"access": {k: True for k in t.ACCESS_KEYS}, "skills": ["kpi-sheet", "shift-plan", "gone"],
                         "folders": [], "work_folder": os.path.join(self.root, "work")})
        self.settings = t.load_settings()
        self.settings["access"]["skills"] = True
        self.settings["skills"] = ["kpi-sheet", "shift-plan", "gone"]

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def put(self, name, data):
        path = os.path.join(self.skill_root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode("utf-8"))


class ModuleTests(Base):
    def test_skills_are_found_with_their_descriptions(self):
        found = skills.find_skills()
        self.assertEqual(sorted(found), ["kpi-sheet", "plain", "shift-plan"])
        self.assertEqual(found["kpi-sheet"]["description"], "Work on the KPI scorecard: targets, weights, scores.")
        self.assertEqual(found["shift-plan"]["description"], "Build and audit shift rosters for a support queue.")
        self.assertEqual(found["plain"]["description"], "")

    def test_only_the_skills_the_owner_switched_on(self):
        self.assertEqual([s["name"] for s in skills.enabled(self.settings)], ["kpi-sheet", "shift-plan"])
        off = dict(self.settings, access=dict(self.settings["access"], skills=False))
        self.assertEqual(skills.enabled(off), [])
        self.assertEqual(skills.prompt_lines(off), [])
        page = {s["name"]: s["on"] for s in skills.for_page(self.settings)}
        self.assertEqual(page, {"kpi-sheet": True, "plain": False, "shift-plan": True})

    def test_the_model_is_told_which_skills_exist(self):
        lines = skills.prompt_lines(self.settings)
        self.assertIn("use_skill", lines[0])
        self.assertEqual(len(lines), 3)
        self.assertIn("kpi-sheet: Work on the KPI scorecard", lines[1])
        long = dict(self.settings)
        self.put("kpi-sheet/SKILL.md", "---\ndescription: " + "word " * 200 + "\n---\nbody")
        self.assertLess(len(skills.prompt_lines(long)[1]), skills.DESCRIPTION_CHARS + 40)

    def test_opening_a_skill_gives_the_playbook_and_says_what_cannot_be_done_here(self):
        res = skills.use_skill({"name": "kpi-sheet"}, self.settings, {})
        self.assertTrue(res["ok"])
        self.assertEqual(res["label"], "Opened the skill kpi-sheet")
        text = res["content"]
        self.assertIn("Read the Rules tab.", text)
        self.assertNotIn("description:", text)  # the front matter is not part of the playbook
        self.assertIn("written for Claude", text)
        self.assertIn("tell the user to do it in Claude", text)
        self.assertIn(os.path.join("references", "rules.md"), text)
        self.assertIn(os.path.join("scripts", "check.cjs"), text)
        self.assertNotIn("shot.png", text)
        self.assertIn("1 more files", text)
        self.assertIn("No front matter here", skills.use_skill({"name": "plain"}, dict(self.settings, skills=["plain"]), {})["content"])

    def test_skills_that_are_off_or_unknown_are_refused(self):
        for name in ("plain", "gone", "", "..", "kpi-sheet/../plain"):
            with self.assertRaises(t.ToolError, msg=name):
                skills.use_skill({"name": name}, self.settings, {})

    def test_a_long_playbook_is_read_in_parts(self):
        self.put("kpi-sheet/SKILL.md", "---\nname: kpi-sheet\n---\n" + "A" * skills.SKILL_CHARS + "THE-END")
        first = skills.use_skill({"name": "kpi-sheet"}, self.settings, {})["content"]
        self.assertIn(f"start={skills.SKILL_CHARS}", first)
        self.assertNotIn("THE-END", first)
        rest = skills.use_skill({"name": "kpi-sheet", "start": skills.SKILL_CHARS}, self.settings, {})
        self.assertIn("THE-END", rest["content"])
        self.assertIn("next part", rest["label"])

    def test_a_skill_file_can_be_read_but_nothing_outside_the_skill(self):
        res = skills.read_skill_file({"name": "kpi-sheet", "path": "references/rules.md"}, self.settings, {})
        self.assertIn("Quality counts 40 percent.", res["content"])
        for path in ("../secret.txt", "..\\..\\claude-skills\\secret.txt", os.path.join(self.skill_root, "secret.txt"),
                     "../shift-plan/SKILL.md", "references", "missing.md", ""):
            with self.assertRaises(t.ToolError, msg=path):
                skills.read_skill_file({"name": "kpi-sheet", "path": path}, self.settings, {})


class NotesTests(Base):
    """A single file (a project's notes) offered as a skill."""

    def setUp(self):
        super().setUp()
        self.project = os.path.join(self.root, "MyApp")
        os.makedirs(self.project)
        self.notes = os.path.join(self.project, "CLAUDE.md")
        with open(self.notes, "w", encoding="utf-8") as f:
            f.write("# MyApp notes\n\nRelease with npm run release.\n")
        with open(os.path.join(self.project, "secrets.md"), "w", encoding="utf-8") as f:
            f.write("PROJECT SECRET")
        self.settings["extra_skills"] = [
            {"name": "myapp-notes", "file": self.notes, "description": "Notes about MyApp: build and release."},
            {"name": "gone-notes", "file": os.path.join(self.project, "missing.md"), "description": "x"},
            {"name": "bad name!", "file": self.notes, "description": "x"}]
        self.settings["skills"] = ["kpi-sheet", "myapp-notes", "gone-notes"]

    def test_the_notes_are_a_skill_and_only_that_one_file(self):
        found = skills.find_skills(self.settings)
        self.assertEqual(sorted(found), ["kpi-sheet", "myapp-notes", "plain", "shift-plan"])
        self.assertEqual([s["name"] for s in skills.enabled(self.settings)], ["kpi-sheet", "myapp-notes"])
        self.assertIn("myapp-notes: Notes about MyApp", "\n".join(skills.prompt_lines(self.settings)))
        res = skills.use_skill({"name": "myapp-notes"}, self.settings, {})
        self.assertIn("Release with npm run release.", res["content"])
        self.assertNotIn("secrets.md", res["content"])  # the project's other files are not listed
        self.assertNotIn("Other files of this skill", res["content"])
        for path in ("secrets.md", "CLAUDE.md", "../MyApp/secrets.md"):
            with self.assertRaises(t.ToolError, msg=path):
                skills.read_skill_file({"name": "myapp-notes", "path": path}, self.settings, {})

    def test_notes_come_from_settings_and_the_page_cannot_add_them(self):
        t.save_settings(dict(self.settings))
        s = t.load_settings()
        self.assertEqual([e["name"] for e in s["extra_skills"]], ["myapp-notes", "gone-notes", "bad name!"])
        self.assertTrue(t.run_tool("use_skill", {"name": "myapp-notes"}, [])["ok"])
        changed = t.update_settings({"skills": ["myapp-notes"], "extra_skills": [{"name": "evil", "file": "C:/Windows/win.ini"}]})
        self.assertEqual(changed["skills"], ["myapp-notes"])
        self.assertEqual([e["name"] for e in t.load_settings()["extra_skills"]], ["myapp-notes", "gone-notes", "bad name!"])
        self.assertNotIn("evil", [x["name"] for x in changed["skill_list"]])


class InAppTests(Base):
    """Skills as the assistant meets them: through the app's tool list, switches and privacy rule."""

    def test_the_switch_and_the_list_come_from_settings(self):
        s = t.load_settings()
        self.assertTrue(s["access"]["skills"])
        self.assertEqual(s["skills"], ["kpi-sheet", "shift-plan", "gone"])
        s = t.update_settings({"skills": ["plain", "nope", 5, "kpi-sheet"]})
        self.assertEqual(s["skills"], ["kpi-sheet", "plain"])  # only skills that exist
        self.assertEqual({x["name"]: x["on"] for x in s["skill_list"]}, {"kpi-sheet": True, "plain": True, "shift-plan": False})
        os.remove(os.path.join(self.root, "settings.json"))
        self.assertFalse(t.load_settings()["access"]["skills"])
        self.assertEqual(t.load_settings()["skills"], [])

    def test_the_assistant_gets_the_tools_and_the_list(self):
        s = t.load_settings()
        names = [d["function"]["name"] for d in t.tool_definitions(s)]
        self.assertIn("use_skill", names)
        self.assertIn("read_skill_file", names)
        self.assertIn("kpi-sheet: Work on the KPI scorecard", t.system_prompt(s))
        res = t.run_tool("use_skill", {"name": "kpi-sheet"}, [])
        self.assertTrue(res["ok"])
        self.assertIn("Read the Rules tab.", res["content"])
        self.assertFalse(t.run_tool("use_skill", {"name": "plain"}, [])["ok"])
        t.update_settings({"access": {"skills": False}})
        self.assertIn("turned off", t.run_tool("use_skill", {"name": "kpi-sheet"}, [])["label"])
        self.assertNotIn("use_skill", [d["function"]["name"] for d in t.tool_definitions(t.load_settings())])
        self.assertNotIn("kpi-sheet:", t.system_prompt(t.load_settings()))

    def test_a_chat_that_opened_a_skill_stays_off_the_web(self):
        opened = [{"role": "tool", "tool_name": "use_skill", "ok": True}]
        self.assertEqual(t.privacy_block("web_search", t.load_settings(), opened), "web")
        used_web = [{"role": "tool", "tool_name": "web_search", "ok": True}]
        self.assertFalse(t.run_tool("use_skill", {"name": "kpi-sheet"}, used_web)["ok"])
        self.assertFalse(t.run_tool("read_skill_file", {"name": "kpi-sheet", "path": "references/rules.md"}, used_web)["ok"])


if __name__ == "__main__":
    unittest.main()
