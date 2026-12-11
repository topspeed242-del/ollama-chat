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

# Per program (processes of one program added up): processor use over one second and memory, plus totals.
SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
$a = @{}; Get-Process | ForEach-Object { $a[$_.Id] = $_.TotalProcessorTime.TotalMilliseconds }
Start-Sleep -Milliseconds 1000
$cores = [Environment]::ProcessorCount
$rows = Get-Process | Where-Object { $_.Id -ne 0 -and $_.Id -ne 4 } | ForEach-Object {
  $before = $a[$_.Id]; $now = $_.TotalProcessorTime.TotalMilliseconds
  $cpu = if ($before -ne $null) { [math]::Max(0, $now - $before) / 10 / $cores } else { 0 }
  [pscustomobject]@{ n = $_.ProcessName; d = $_.Description; c = $cpu; m = $_.WorkingSet64 }
}
$groups = $rows | Group-Object n | ForEach-Object {
  $first = $_.Group | Where-Object { $_.d } | Select-Object -First 1
  [pscustomobject]@{ name = $_.Name; title = if ($first) { $first.d } else { $_.Name };
    cpu = [math]::Round(($_.Group | Measure-Object c -Sum).Sum, 1);
    mem = [int64](($_.Group | Measure-Object m -Sum).Sum); count = $_.Count }
}
$os = Get-CimInstance Win32_OperatingSystem
[pscustomobject]@{
  cpu = [math]::Round(($rows | Measure-Object c -Sum).Sum, 0)
  mem_total = [int64]$os.TotalVisibleMemorySize * 1024
  mem_free = [int64]$os.FreePhysicalMemory * 1024
  programs = @($groups | Sort-Object { $_.cpu * 4e8 + $_.mem } -Descending | Select-Object -First 30)
} | ConvertTo-Json -Depth 4 -Compress
"""

# Programs that are part of Windows or of this app: not listed as "other programs".
QUIET = {"idle", "system", "registry", "memory compression", "secure system", "svchost", "csrss", "smss", "wininit",
         "services", "lsass", "fontdrvhost", "dwm", "winlogon", "conhost", "powershell", "runtimebroker", "audiodg",
         "msmpeng", "searchindexer", "spoolsv", "wudfhost", "dllhost", "sihost", "taskhostw", "ctfmon", "lsaiso",
         "smartscreen", "securityhealthservice", "nissrv", "wmiprvse"}
NAMES = {  # friendlier names where Windows has none, or a confusing one
    "llama-server": "Ollama (model engine)", "ollama": "Ollama", "ollama app": "Ollama",
    "pythonw": "Python program", "python": "Python program", "claude": "Claude", "chrome": "Google Chrome",
    "msedge": "Microsoft Edge", "msedgewebview2": "Edge WebView (used by other apps)",
    "mumunxdevice": "MuMu Player (Android emulator)", "mumuplayer": "MuMu Player", "cefviewwing": "MuMu Player window",
    "xboxpcapp": "Xbox app", "steamwebhelper": "Steam", "explorer": "Windows Explorer", "taskmgr": "Task Manager",
}

_lock = threading.Lock()
_kept: dict = {"at": 0.0, "data": None}


def _measure() -> dict | None:
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", SCRIPT],
                             capture_output=True, text=True, timeout=20, creationflags=NO_WINDOW)
        return json.loads(out.stdout.strip() or "null")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        log.warning("could not read what runs on this PC: %s", exc)
        return None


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
                         "count": int(p.get("count") or 1), "model": key in ("llama-server", "ollama")})
    programs.sort(key=lambda p: (p["cpu"] >= 5, p["cpu"] * 4e8 + p["mem"]), reverse=True)
    total, free = int(raw.get("mem_total") or 0), int(raw.get("mem_free") or 0)
    return {"ok": True, "cpu": int(raw.get("cpu") or 0), "mem_total": total, "mem_free": free,
            "programs": programs[:TOP]}


def pc() -> dict:
    with _lock:
        if _kept["data"] is not None and time.monotonic() - _kept["at"] < KEEP_SECONDS:
            return _kept["data"]
    data = shape(_measure())
    with _lock:
        _kept.update(at=time.monotonic(), data=data)
    return data
