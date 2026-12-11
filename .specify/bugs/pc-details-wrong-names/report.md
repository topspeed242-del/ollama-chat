# The model "could not read" free disk space and the page file

**Reported by the owner, 3 Dec 2026** (screenshot of a mimo reply: volume properties "came back empty",
CIM/WMI class names "were invalid").

## Cause

The PC answers these questions fine. The model wrote wrong PowerShell:

- `Get-PSDrive E | Select-Object FreeSpace, UsedSpace, Length`: those properties do not exist (they are
  `Free` and `Used`), so PowerShell printed empty values with exit code 0.
- `Get-CimInstance -Namespace root\wmi -ClassName Win32_...`: Win32_ classes live in the default namespace
  (`root\cimv2`), so every one was "Invalid class". It also misspelled `Win32_PageFileUsage`.

## Fix

- New tool `pc_info` (`agent_tools.py`): one fixed, read-only report (Windows, processor, RAM, graphics cards
  with their memory, free space per drive, page file). The model writes none of it, so it runs without a card.
  It needs the "Run commands" switch, is refused from the phone when phone commands are off, and is closed
  to the cloud model.
- `run_command`'s description now says Win32_ classes need no `-Namespace` and points to `pc_info`.

## Verdict: verified

Test `test_pc_info_reads_drives_and_memory_without_a_card`; live in the app, "How much free space is on my E
drive, and how big is my page file?" was answered in one step (1,258.1 GB free; page file 21.4 GB).

Not changed: reading inside `victory.exe`. That is a packed, unsigned program from the game copy; the app
does not take programs apart.

## Follow-up, same day

In the long chat the model kept copying its own old `-Namespace root\wmi` command from the history, so `pc_info` alone did not help there. Now `repair_command` drops that namespace from any command that names a Win32_ or CIM_ class, before the card is shown, and an "Invalid class" result carries a note from the app pointing to `pc_info`. Test: `CommandErrorTests`. 155 tests pass.

## Follow-up 2, same day: the app answers PC look-ups itself

**Reported again by the owner** ("again same issue", same chat). In that chat (139 messages) the model still
never called `pc_info`: it kept sending its own old commands, such as
`Get-PSDrive E | Select-Object FreeSpace, UsedSpace, Length | Format-List`, which print empty values.

### Fix (`agent_tools.py`)

1. **A command that only asks for what the PC report holds is answered with the report, without a card**
   (`asks_pc_facts`, used in `propose_command` after `repair_command` and `hard_refusal`). The result says the
   command was not run and that the report stands in its place; the step's label is "Read this PC's details
   instead of running the command". The "Run commands" switch, the phone rule and the cloud rule are checked
   before this, in `run_tool`, exactly as for any command. If the report cannot be read, the card shows as before.
   - Taken over: one or more statements, each `Get-PSDrive`, `Get-Volume`, or `Get-CimInstance` / `Get-WmiObject`
     of `Win32_LogicalDisk`, `Win32_VideoController`, `Win32_ComputerSystem`, `Win32_OperatingSystem`,
     `Win32_PageFile*` or `Win32_Processor`, piped at most into Select-Object, Sort-Object, Where-Object,
     Format-Table, Format-List, Measure-Object or Out-String, where every property named is a name or an amount
     the report holds (free, used, size, memory and the like, real or invented).
   - Keeps its card: any other property (`LastBootUpTime`, `NumberOfCores`, `DriverVersion`, `FileSystem`),
     `Win32_OperatingSystem`, `Win32_ComputerSystem` or `Win32_Processor` with no property named, `-Query`,
     `-ComputerName`, a chain with any other command, anything `looks_read_only` does not pass.
   - `systeminfo` is left out on purpose: it works as written and holds more than the report (start-up time,
     updates, network cards).
2. **A command that ran but gave no value gets a note from the app** (`_wrong_names_note`, in `run_powershell`):
   a table without a row, `Name :` lines with nothing after them, or `Property "X" cannot be found`. When the
   command is about this PC (or has an invalid class about disks, memory, graphics or the page file), the PC
   report itself is put under the output, so the answer is there even if the model never calls `pc_info`. The
   step's label then says "it gave no values; the app added this PC's details".

### Verdict: verified

- Tests: `PcReportTests` (5 new). `CommandErrorTests` now runs the namespace repair on `Win32_Battery`
  (`Win32_VideoController | Select-Object Name` is taken over now), and the purpose test in
  `test_chat_folders.py` uses `Get-ChildItem C:\` for the same reason. 170 tests pass.
- Live in the app, on the owner's chat cut back to the reply in the screenshot (139 messages), asked twice:
  the model sent its old `Get-PSDrive E | Select-Object FreeSpace, UsedSpace, Length | Format-List`, the step
  came back as "Read this PC's details instead of running the command", and both answers gave the real
  figures (E: 1,258.1 GB free of 1,907.7 GB; page file 21.4 GB, managed by Windows; RAM 31.1 GB).
- Of the 28 different commands in that chat, 10 are now answered with the report.

### Not covered

- A PC look-up piped into `ForEach-Object` keeps its card and runs as written. One such command in the chat
  prints `Win32_VideoController.AdapterRAM`, which cannot show more than 4 GB, so it gives the RTX 5070 as
  4 GB; the report says 11.9 GB.
- Commands joined with `&&` (PowerShell 5.1 cannot read them; the result already says so).
- What the model concludes from the figures.
