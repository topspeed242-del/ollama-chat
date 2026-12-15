"""Spec 027: what runs in the background, for the Background section of the This chat panel.

Asked 11 Dec 2026, after Qwen slowed from about 50 to 6.5 words a second while other programs were busy:
"add an option to show background tasks if any". Two parts:

- the app's own work besides the reply on screen: the model kept loaded or being woken, the picture reader,
  the document search index (the page adds the reply itself and the model's share of the graphics card);
- this PC: how busy the processor is, how much memory is free, and the programs using the most of both.
  A model that does not fit on the graphics card runs partly on the processor, so these slow it down.

Only read, never closed: the owner decides what to close. Measured with one PowerShell call (about 1.5 s,
of which 1 s is the sample for processor use), kept 5 s so several open pages do not each start one.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import threading
import time

log = logging.getLogger("ollama-chat")

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
KEEP_SECONDS = 5
TOP = 6
CARD_TOP = 5
# Spec 029, what may slow the model (slow_reasons). Measured 11 Dec 2026 with Qwen4 (larger than the card):
# writing 54 tokens/s with the card 11.1 of 11.9 GB full, 3.4 GB of memory free and other programs at 4% of
# the processor; the card is full on purpose there (Ollama puts as much of the model on it as fits). It crawled
# (4.5 to 7 tokens/s) with 0.8 GB free. Other programs normally hold 1.0 to 1.7 GB of the card (the desktop 1.1).
GB = 1024 ** 3
OTHERS_ON_CARD = 2.5 * GB  # more than this on the card besides the model: a game or video took room from it
LOW_MEMORY = 1.5 * GB
BUSY_OTHERS = 25           # % of the processor used by programs other than the model

# Per program (processes of one program added up): processor use over one second and memory, plus totals.
SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
$a = @{}; Get-Process | ForEach-Object { $a[$_.Id] = $_.TotalProcessorTime.TotalMilliseconds }
$clock = [Diagnostics.Stopwatch]::StartNew()
# spec 029: the graphics card's memory by program, read while the processor use is sampled (about 1 s)
$card = @{}
(Get-Counter '\GPU Process Memory(*)\Dedicated Usage').CounterSamples | ForEach-Object {
  if ($_.InstanceName -match 'pid_(\d+)_') { $card[[int]$Matches[1]] += $_.CookedValue } }
$left = 1000 - $clock.ElapsedMilliseconds; if ($left -gt 0) { Start-Sleep -Milliseconds $left }
$ms = [math]::Max(1, $clock.ElapsedMilliseconds)
$cores = [Environment]::ProcessorCount
$rows = Get-Process | Where-Object { $_.Id -ne 0 -and $_.Id -ne 4 } | ForEach-Object {
  $before = $a[$_.Id]; $now = $_.TotalProcessorTime.TotalMilliseconds
  $cpu = if ($before -ne $null) { [math]::Max(0, $now - $before) * 100 / $ms / $cores } else { 0 }
  $vram = if ($card.ContainsKey($_.Id)) { $card[$_.Id] } else { 0 }
  [pscustomobject]@{ n = $_.ProcessName; d = $_.Description; c = $cpu; m = $_.WorkingSet64; g = $vram }
}
$groups = $rows | Group-Object n | ForEach-Object {
  $first = $_.Group | Where-Object { $_.d } | Select-Object -First 1
  [pscustomobject]@{ name = $_.Name; title = if ($first) { $first.d } else { $_.Name };
    cpu = [math]::Round(($_.Group | Measure-Object c -Sum).Sum, 1);
    mem = [int64](($_.Group | Measure-Object m -Sum).Sum); card = [int64](($_.Group | Measure-Object g -Sum).Sum);
    count = $_.Count }
}
$os = Get-CimInstance Win32_OperatingSystem
[pscustomobject]@{
  cpu = [math]::Round(($rows | Measure-Object c -Sum).Sum, 0)
  mem_total = [int64]$os.TotalVisibleMemorySize * 1024
  mem_free = [int64]$os.FreePhysicalMemory * 1024
  programs = @($groups | Sort-Object { $_.cpu * 4e8 + $_.mem + $_.card } -Descending | Select-Object -First 40)
} | ConvertTo-Json -Depth 4 -Compress
"""

# Programs that are part of Windows or of this app: not listed as "other programs".
QUIET = {"idle", "system", "registry", "memory compression", "secure system", "svchost", "csrss", "smss", "wininit",
         "services", "lsass", "fontdrvhost", "dwm", "winlogon", "conhost", "powershell", "runtimebroker", "audiodg",
         "msmpeng", "searchindexer", "spoolsv", "wudfhost", "dllhost", "sihost", "taskhostw", "ctfmon", "lsaiso",
         "smartscreen", "securityhealthservice", "nissrv", "wmiprvse"}
NAMES = {  # friendlier names where Windows has none, or a confusing one
    "llama-server": "Ollama (model engine)", "ollama": "Ollama", "ollama app": "Ollama",
    "basalt": "Basalt (model engine)",  # spec 043
    "pythonw": "Python program", "python": "Python program", "claude": "Claude", "chrome": "Google Chrome",
    "msedge": "Microsoft Edge", "msedgewebview2": "Edge WebView (used by other apps)",
    "mumunxdevice": "MuMu Player (Android emulator)", "mumuplayer": "MuMu Player", "cefviewwing": "MuMu Player window",
    "xboxpcapp": "Xbox app", "steamwebhelper": "Steam", "explorer": "Windows Explorer", "taskmgr": "Task Manager",
    "sunshine": "Sunshine (game streaming)", "radeonsoftware": "AMD Radeon Software", "steam": "Steam",
}

MODEL_PROGRAMS = ("llama-server", "ollama", "basalt")  # the engines: what they hold of the card is the model's

_lock = threading.Lock()
_kept: dict = {"at": 0.0, "data": None}


def _measure() -> dict | None:
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", SCRIPT],
                             capture_output=True, text=True, timeout=20, creationflags=NO_WINDOW)
        raw = json.loads(out.stdout.strip() or "null")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        log.warning("could not read what runs on this PC: %s", exc)
        return None
    if isinstance(raw, dict):
        raw["card_used"], raw["card_total"] = _card()
    return raw


def _card() -> tuple[int, int]:
    """The NVIDIA card's memory in use and in all, in bytes; (0, 0) if it cannot be read."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10, creationflags=NO_WINDOW)
        used, total = (int(x) for x in out.stdout.strip().splitlines()[0].split(","))
        return used * 1024 ** 2, total * 1024 ** 2
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return 0, 0


def shape(raw: dict | None) -> dict:
    """The PC part as the page shows it: totals and the programs using the most."""
    if not isinstance(raw, dict):
        return {"ok": False}
    programs = []
    for p in raw.get("programs") or []:
        if not isinstance(p, dict) or not isinstance(p.get("name"), str):
            continue
        key = p["name"].lower()
        if key in QUIET:
            continue
        title = NAMES.get(key) or (p.get("title") if isinstance(p.get("title"), str) and p.get("title") else p["name"])
        programs.append({"name": str(title)[:80], "cpu": float(p.get("cpu") or 0), "mem": int(p.get("mem") or 0),
                         "card": int(p.get("card") or 0), "count": int(p.get("count") or 1),
                         "model": key in MODEL_PROGRAMS})
    engine = [p for p in programs if p["model"]]
    # spec 029: the programs other than the model that use the graphics card most (the desktop itself included:
    # its memory is what the model cannot have)
    card_users = sorted((p for p in programs if not p["model"] and p["card"] >= 100 * 1024 ** 2),
                        key=lambda p: p["card"], reverse=True)[:CARD_TOP]
    desktop = sum(int(p.get("card") or 0) for p in raw.get("programs") or []
                  if isinstance(p, dict) and str(p.get("name", "")).lower() == "dwm")
    if desktop >= 100 * 1024 ** 2:
        card_users = sorted(card_users + [{"name": "Windows desktop", "card": desktop}], key=lambda p: p["card"],
                            reverse=True)[:CARD_TOP]
    programs.sort(key=lambda p: (p["cpu"] >= 5, p["cpu"] * 4e8 + p["mem"]), reverse=True)
    total, free = int(raw.get("mem_total") or 0), int(raw.get("mem_free") or 0)
    cpu = int(raw.get("cpu") or 0)
    return {"ok": True, "cpu": cpu, "cpu_others": max(0, cpu - int(sum(p["cpu"] for p in engine))),
            "mem_total": total, "mem_free": free, "programs": programs[:TOP],
            "card_used": int(raw.get("card_used") or 0), "card_total": int(raw.get("card_total") or 0),
            "card_engine": sum(p["card"] for p in engine),
            "card_users": [{"name": p["name"], "card": p["card"]} for p in card_users]}


def slow_reasons(pc: dict, loaded: bool, partly: bool) -> list[str]:
    """Plain reasons from one reading of this PC that may slow a loaded model down; [] when none (spec 029).
    `partly`: a loaded model runs partly on the processor."""
    if not loaded or not pc.get("ok"):
        return []
    out = []
    others = pc.get("card_used", 0) - pc.get("card_engine", 0)
    if pc.get("card_total") and pc.get("card_engine") and others > OTHERS_ON_CARD:
        out.append(f"Other programs hold {others / GB:.1f} GB of the graphics card, more than usual. The model may "
                   "have less room on it, which can make it several times slower. Closing a game or video helps.")
    free = pc.get("mem_free", 0)
    if pc.get("mem_total") and free < LOW_MEMORY:
        out.append(f"Only {free / GB:.1f} GB of memory is free. " + (
            "Part of the model runs from memory, so Windows may be moving it to the disk, which is very slow. "
            if partly else "") + "Closing programs you are not using helps.")
    if pc.get("cpu_others", 0) >= BUSY_OTHERS:
        out.append(f"Other programs use {pc['cpu_others']}% of the processor"
                   + (", which the model also needs." if partly else "."))
    return out


def pc() -> dict:
    with _lock:
        if _kept["data"] is not None and time.monotonic() - _kept["at"] < KEEP_SECONDS:
            return _kept["data"]
    data = shape(_measure())
    with _lock:
        _kept.update(at=time.monotonic(), data=data)
    return data
