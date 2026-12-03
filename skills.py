"""Ollama Chat - skills: the playbooks written for Claude, opened by the local assistant when a task calls for one.

A skill is a folder with a SKILL.md (what to do, step by step) and sometimes more files (references, scripts).
They are read where Claude keeps them, so a skill that is improved in Claude is improved here too. The owner
chooses in Access which skills the assistant may open. The assistant sees a short list (name and what it is
for); `use_skill` gives it the playbook, `read_skill_file` one of the skill's other files.

The skills were written for Claude, which has tools this app does not have (a signed-in browser, Google,
Slack, Jira). The text handed to the model says so, so that it does the steps it can and names the rest.
"""
from __future__ import annotations

import os
import re

import agent_tools
from agent_tools import ToolError

SKILL_ROOTS = [os.path.join(os.path.expanduser("~"), ".claude", "skills")]
SKILL_CHARS = 20000       # of a playbook per call; `start` continues
DESCRIPTION_CHARS = 220   # of each skill in the list the model always sees
LISTED_FILES = 40
READABLE = {".md", ".txt", ".json", ".csv", ".yml", ".yaml", ".html", ".htm", ".py", ".js", ".cjs", ".mjs", ".ts",
            ".ps1", ".sh", ".css", ".xml", ".toml"}
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")


def _front_matter(text: str) -> tuple[dict, str]:
    """({name, description, ...}, body) of a SKILL.md. Tolerant: quoted values, values that run over lines."""
    m = re.match(r"﻿?---\s*\n(.*?)\n---\s*(?:\n|$)", text, re.S)
    if not m:
        return {}, text
    fields: dict[str, str] = {}
    key = ""
    for line in m.group(1).split("\n"):
        top = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
        if top:
            key, value = top.group(1).lower(), top.group(2).strip()
            fields[key] = "" if value in (">", "|", ">-", "|-") else value
        elif key and line.strip() and line[:1] in " \t":
            fields[key] = (fields[key] + " " + line.strip()).strip()
    for k, v in fields.items():
        if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'":
            fields[k] = v[1:-1]
    return fields, text[m.end():]


def find_skills(settings: dict | None = None) -> dict[str, dict]:
    """Every skill on this PC: name -> {name, description, folder}.

    Also the single files the owner had added as skills (settings "extra_skills"): a project's notes for
    Claude, for example. Those have `file` and `single`: the assistant gets that one file and nothing else
    from its folder.
    """
    found: dict[str, dict] = {}
    for root in SKILL_ROOTS:
        try:
            names = sorted(os.listdir(root))
        except OSError:
            continue
        for entry in names:
            folder = os.path.join(root, entry)
            path = os.path.join(folder, "SKILL.md")
            if not NAME.match(entry) or not os.path.isfile(path):
                continue
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    fields, _ = _front_matter(f.read(8000))
            except OSError:
                continue
            found.setdefault(entry, {"name": entry, "folder": folder,
                                     "description": " ".join((fields.get("description") or "").split())})
    for extra in (settings if settings is not None else agent_tools.load_settings()).get("extra_skills") or []:
        if NAME.match(extra["name"]) and os.path.isfile(extra["file"]):
            found.setdefault(extra["name"], {
                "name": extra["name"], "folder": os.path.dirname(extra["file"]), "file": extra["file"],
                "single": True, "description": " ".join(extra["description"].split())})
    return found


def _short(text: str) -> str:
    return text if len(text) <= DESCRIPTION_CHARS else text[:DESCRIPTION_CHARS].rsplit(" ", 1)[0] + "..."


def enabled(settings: dict) -> list[dict]:
    """The skills the owner switched on that exist on this PC, in name order."""
    if not settings["access"].get("skills"):
        return []
    have = find_skills(settings)
    return [have[name] for name in sorted(set(settings.get("skills") or [])) if name in have]


def for_page(settings: dict) -> list[dict]:
    """Every skill with whether it is on, for the Access window."""
    on = set(settings.get("skills") or [])
    return [{"name": s["name"], "description": _short(s["description"]), "on": s["name"] in on}
            for s in find_skills(settings).values()]


def prompt_lines(settings: dict) -> list[str]:
    """What the model is always told about skills: that they exist, and one line each."""
    skills = enabled(settings)
    if not skills:
        return []
    lines = ["- Skills: playbooks for the user's recurring work. When a request matches one of these, call "
             "use_skill with its name before anything else, then follow it:"]
    lines += [f"    {s['name']}: {_short(s['description'])}" for s in skills]
    return lines


def _skill(args: dict, settings: dict) -> dict:
    name = str(args.get("name") or args.get("skill") or "").strip()
    on = {s["name"]: s for s in enabled(settings)}
    if name not in on:
        raise ToolError("There is no such skill switched on. Skills that can be used: " + (", ".join(on) or "none") + ".",
                        "That skill is not available")
    return on[name]


def _other_files(folder: str) -> tuple[list[str], int]:
    """(readable files of the skill besides SKILL.md, how many more files there are)."""
    listed, more = [], 0
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in ("node_modules", "__pycache__"))
        for fn in sorted(filenames):
            rel = os.path.relpath(os.path.join(dirpath, fn), folder)
            if rel == "SKILL.md":
                continue
            if os.path.splitext(fn)[1].lower() in READABLE and len(listed) < LISTED_FILES:
                listed.append(rel)
            else:
                more += 1
    return listed, more


def _start(args: dict) -> int:
    try:
        return max(0, int(args.get("start") or 0))
    except (TypeError, ValueError):
        return 0


def use_skill(args: dict, settings: dict, ctx: dict) -> dict:
    """Give the assistant a skill's playbook."""
    skill = _skill(args, settings)
    try:
        with open(skill.get("file") or os.path.join(skill["folder"], "SKILL.md"), encoding="utf-8", errors="replace") as f:
            _, body = _front_matter(f.read())
    except OSError as exc:
        raise ToolError(f"That skill could not be opened ({exc.strerror or exc}).", f"Could not open {skill['name']}") from None
    body = body.strip()
    start = _start(args)
    part = body[start:start + SKILL_CHARS]
    end = start + len(part)
    tools = ", ".join(d["function"]["name"] for d in agent_tools.tool_definitions(settings, ctx.get("messages")))
    lines = [
        f"Skill: {skill['name']}",
        f"Skill folder: {skill['folder']}",
        "",
        "This playbook was written for Claude. Here you have only these tools: " + tools + ".",
        "You have no web browser signed in to the user's accounts and no Google Sheets, Drive, Gmail, Slack or Jira. "
        "Do the steps you can do with your tools. For a step you cannot do, say which step it is and tell the user to "
        "do it in Claude. Do not pretend a step was done. Commands still need the user's approval.",
        "",
        "--- playbook ---",
        part,
    ]
    if end < len(body):
        lines.append(f"\n[The playbook continues. To read on, call use_skill again with start={end}.]")
    files, more = ([], 0) if skill.get("single") else _other_files(skill["folder"])
    if files:
        lines += ["", "Other files of this skill (read one with read_skill_file):"] + ["  " + f for f in files]
    if more:
        lines.append(f"  (and {more} more files such as pictures, sound and program parts)")
    return agent_tools.ok("\n".join(lines), f"Opened the skill {skill['name']}" + (" (next part)" if start else ""))


def read_skill_file(args: dict, settings: dict, ctx: dict) -> dict:
    """One of a skill's own files (a reference page, a script). Never anything outside the skill's folder."""
    skill = _skill(args, settings)
    wanted = str(args.get("path") or "").strip().strip('"')
    if not wanted:
        raise ToolError("Give the path of a file of this skill.", "No file was named")
    if skill.get("single"):
        raise ToolError("This skill is one file; it has no other files. Use use_skill to read it.",
                        "Refused: that skill has no other files")
    target = agent_tools.real(os.path.join(skill["folder"], wanted))
    if os.path.isabs(wanted) or not agent_tools.inside(target, skill["folder"]) or not os.path.isfile(target):
        raise ToolError("That is not a file of this skill. Use one of the names listed by use_skill.",
                        "Refused: not a file of that skill")
    name = os.path.basename(target)
    try:
        if os.path.getsize(target) > agent_tools.READ_BYTES:
            raise ToolError("That file is too large to read.", f"{name} is too large")
        with open(target, "rb") as f:
            text = agent_tools.text_from_bytes(name, f.read())
    except OSError as exc:
        raise ToolError(f"That file could not be opened ({exc.strerror or exc}).", f"Could not open {name}") from None
    start = _start(args)
    part = text[start:start + agent_tools.READ_CHARS]
    end = start + len(part)
    content = f"File {wanted} of the skill {skill['name']} ({target}). Characters {start + 1 if part else 0} to {end} of {len(text)}.\n\n{part}"
    if end < len(text):
        content += f"\n\n[The file continues. To read on, call read_skill_file again with start={end}.]"
    return agent_tools.ok(content, f"Read {name} of the skill {skill['name']}")
