"""Ollama Chat - what the Access window asks the app besides the settings themselves (spec 020).

- open_folder: show one of the owner's own folders in Explorer. PC only, and only a folder that is in
  settings right now; a path the page made up is never opened.
- activity: the steps the assistant took lately, read from the saved chats. It only reads.
- phone_code: the phone address as a QR code (rows of dark and light cells) for the iPhone's camera.

Nothing here gives the assistant a new ability: the model has no tool for any of it.
"""
from __future__ import annotations

import os

import agent_tools
from agent_tools import ToolError

MAX_CHATS = 40   # the newest chats that are read for the activity list
MAX_STEPS = 80   # steps that are sent to the page

# Which section of the Access window a step belongs to. A tool that is not here (ask_user) is not a use of access.
SECTION_OF = {
    "list_folder": "files", "find_files": "files", "read_file": "files", "look_at_file": "files", "write_file": "files", "edit_file": "files",
    "query_table": "files",  # spec 033
    "search_text": "files",  # spec 037
    "search_documents": "documents",
    "web_search": "web", "open_page": "web", "download_file": "web",
    "run_command": "commands", "pc_info": "commands",
    "search_mail": "mail", "read_mail": "mail",
    "use_skill": "skills", "read_skill_file": "skills",
    "ask_free_model": "phone",  # spec 032: free cloud help is in the Phone and cloud section
    # spec 031: a helper looks at files, documents, mail or the PC for the model; its step names what it read
    # (it was missing from the activity list until the code review of 12 Dec 2026)
    "ask_helper": "files",
}


# ---------------------------------------------------------------- open a folder in Explorer

def _plain(path: str) -> str:
    """One spelling per folder, from the text alone. The disk is not asked: the text may come from the page."""
    return os.path.normcase(os.path.normpath(path))


def known_folders(settings: dict) -> dict[str, str]:
    """Every folder the owner put in Access, by its plain spelling: the only folders Open may show."""
    listed = list(settings["folders"]) + list(settings["doc_folders"]) + [settings["work_folder"]]
    listed += list(settings["project_allow"])
    saves_in = [settings["work_folder"]]
    for dirs in settings["chat_folders"].values():
        listed += dirs
        saves_in += dirs[:1]
    listed += [os.path.join(folder, "Downloads") for folder in saves_in]  # where downloads are saved (spec 013)
    return {_plain(path): path for path in listed if isinstance(path, str) and path.strip()}


def _show(folder: str) -> None:
    """Open the folder in File Explorer, as a double click on it would."""
    os.startfile(folder)  # noqa: S606 - a folder from the owner's own settings, checked by open_folder


def open_folder(path) -> dict:
    """Show one of the owner's folders in Explorer. What is opened is the folder as settings has it."""
    folder = None
    if isinstance(path, str) and path.strip():
        folder = known_folders(agent_tools.load_settings()).get(_plain(path))
    if not folder:
        raise ToolError("That folder is not one of the folders in Access.")
    if not os.path.isdir(folder):
        raise ToolError("That folder does not exist on this PC right now.")
    try:
        _show(folder)
    except OSError:
        raise ToolError("Windows could not open that folder.") from None
    return {"ok": True}


# ---------------------------------------------------------------- what the assistant did lately

def activity(store) -> dict:
    """The assistant's steps in the newest chats, newest first, grouped by chat. `store` is the server's Store.

    A step is given as the chat shows it (its label and whether it worked), never with what it returned.
    `counts` is the number of steps per section in all the chats that were read.
    """
    listed = store.list()
    chats, counts, left = [], {}, MAX_STEPS
    for meta in listed[:MAX_CHATS]:
        chat = store.get(meta["id"])
        if not chat:
            continue  # damaged, or deleted a moment ago
        steps = []
        for m in chat["messages"]:
            section = SECTION_OF.get(m.get("tool_name")) if m["role"] == "tool" else None
            if section:
                counts[section] = counts.get(section, 0) + 1
                steps.append({"tool": m["tool_name"], "label": m.get("label") or m["tool_name"],
                              "ok": m.get("ok") is not False, "section": section})
        shown = steps[::-1][:left]
        if shown:
            chats.append({"id": chat["id"], "title": chat["title"], "updated": chat["updated"], "steps": shown})
            left -= len(shown)
    return {"chats": chats, "counts": counts, "steps": MAX_STEPS - left,
            "scanned": min(len(listed), MAX_CHATS), "total": len(listed)}


# ---------------------------------------------------------------- the phone address as a QR code
# A small QR writer: bytes, error-correction level M, the six smallest sizes (up to 106 characters, far more
# than an address needs). Made here so that nothing is downloaded and no other service sees the address.

_BLOCKS = {  # size number -> (error-correction bytes per block, data bytes in each block)
    1: (10, [16]), 2: (16, [28]), 3: (26, [44]), 4: (18, [32, 32]), 5: (24, [43, 43]), 6: (16, [27, 27, 27, 27]),
}


def _gf_mul(x: int, y: int) -> int:
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _rs_divisor(degree: int) -> list[int]:
    result = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            result[j] = _gf_mul(result[j], root)
            if j + 1 < degree:
                result[j] ^= result[j + 1]
        root = _gf_mul(root, 2)
    return result


def _rs_remainder(data: list[int], divisor: list[int]) -> list[int]:
    result = [0] * len(divisor)
    for byte in data:
        factor = byte ^ result.pop(0)
        result.append(0)
        result = [r ^ _gf_mul(d, factor) for r, d in zip(result, divisor)]
    return result


def _format_bits(mask: int) -> int:
    """The 15 bits that tell a reader the error-correction level (M) and which mask was used."""
    data = mask  # level M is 00, then the three bits of the mask
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    return ((data << 10) | rem) ^ 0x5412


_MASKS = [
    lambda r, c: (r + c) % 2 == 0, lambda r, c: r % 2 == 0, lambda r, c: c % 3 == 0, lambda r, c: (r + c) % 3 == 0,
    lambda r, c: (r // 2 + c // 3) % 2 == 0, lambda r, c: r * c % 2 + r * c % 3 == 0,
    lambda r, c: (r * c % 2 + r * c % 3) % 2 == 0, lambda r, c: ((r + c) % 2 + r * c % 3) % 2 == 0,
]


def _codewords(data: bytes, version: int) -> list[int]:
    """The text as the code's bytes: header, text, filler, then error correction, woven block by block."""
    ec_len, sizes = _BLOCKS[version]
    room = sum(sizes) * 8
    bits = [0, 1, 0, 0] + [(len(data) >> i) & 1 for i in range(7, -1, -1)]
    for byte in data:
        bits += [(byte >> i) & 1 for i in range(7, -1, -1)]
    bits += [0] * min(4, room - len(bits))
    bits += [0] * (-len(bits) % 8)
    words = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    for filler in (0xEC, 0x11) * sum(sizes):
        if len(words) == sum(sizes):
            break
        words.append(filler)
    blocks, at, divisor = [], 0, _rs_divisor(ec_len)
    for size in sizes:
        block = words[at:at + size]
        at += size
        blocks.append((block, _rs_remainder(block, divisor)))
    woven = [block[i] for i in range(max(sizes)) for block, _ in blocks if i < len(block)]
    woven += [ec[i] for i in range(ec_len) for _, ec in blocks]
    return woven


def _penalty(grid: list[list[int]]) -> int:
    """How hard the pattern is to read, by the standard's four rules. The mask with the lowest value is used."""
    side = len(grid)
    total = 0
    lines = [row for row in grid] + [[grid[r][c] for r in range(side)] for c in range(side)]
    for line in lines:
        run, last = 0, None
        for cell in line:
            run = run + 1 if cell == last else 1
            last = cell
            if run == 5:
                total += 3
            elif run > 5:
                total += 1
        text = "".join(map(str, line))
        total += 40 * (text.count("10111010000") + text.count("00001011101"))
    for r in range(side - 1):
        for c in range(side - 1):
            if grid[r][c] == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                total += 3
    dark = sum(map(sum, grid))
    total += 10 * (abs(dark * 20 - side * side * 10) // (side * side))
    return total


def qr_rows(text) -> list[str] | None:
    """The QR code of `text` as rows of "1" (dark) and "0" (light), or None when the text does not fit."""
    if not isinstance(text, str) or not text:
        return None
    data = text.encode("utf-8")
    version = next((v for v, (_, sizes) in _BLOCKS.items() if len(data) <= sum(sizes) - 2), None)
    if version is None:
        return None
    side = 17 + 4 * version
    grid = [[0] * side for _ in range(side)]
    fixed = [[False] * side for _ in range(side)]  # cells of the pattern itself, not of the text

    def put(r: int, c: int, dark: bool) -> None:
        if 0 <= r < side and 0 <= c < side:
            grid[r][c] = 1 if dark else 0
            fixed[r][c] = True

    for i in range(side):  # the two dotted lines
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for r0, c0 in ((3, 3), (3, side - 4), (side - 4, 3)):  # the three corner squares, with their light edge
        for dr in range(-4, 5):
            for dc in range(-4, 5):
                put(r0 + dr, c0 + dc, max(abs(dr), abs(dc)) not in (2, 4))
    if version > 1:  # the small square near the fourth corner
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                put(side - 7 + dr, side - 7 + dc, max(abs(dr), abs(dc)) != 1)

    def put_format(mask: int) -> None:
        bits = _format_bits(mask)
        bit = lambda i: (bits >> i) & 1 == 1  # noqa: E731
        for i in range(6):
            put(i, 8, bit(i))
        put(7, 8, bit(6))
        put(8, 8, bit(7))
        put(8, 7, bit(8))
        for i in range(9, 15):
            put(8, 14 - i, bit(i))
        for i in range(8):
            put(8, side - 1 - i, bit(i))
        for i in range(8, 15):
            put(side - 15 + i, 8, bit(i))
        put(side - 8, 8, True)

    put_format(0)  # keeps those cells free; the real bits are written once the mask is chosen
    words = _codewords(data, version)
    i = 0
    right = side - 1
    while right >= 1:  # the text runs up and down in pairs of columns, from the right
        if right == 6:
            right = 5
        for step in range(side):
            for c in (right, right - 1):
                r = side - 1 - step if (right + 1) & 2 == 0 else step
                if not fixed[r][c] and i < len(words) * 8:
                    grid[r][c] = (words[i >> 3] >> (7 - (i & 7))) & 1
                    i += 1
        right -= 2

    best = None
    for mask, rule in enumerate(_MASKS):
        tried = [[cell ^ (1 if not fixed[r][c] and rule(r, c) else 0) for c, cell in enumerate(row)]
                 for r, row in enumerate(grid)]
        keep, grid = grid, tried
        put_format(mask)
        score = _penalty(grid)
        if best is None or score < best[0]:
            best = (score, grid)
        grid = keep
    return ["".join(map(str, row)) for row in best[1]]


def phone_code(remote: bool) -> dict:
    """The address to open on the phone, as text and as a QR code. Empty on the phone itself, or while phone
    access is off or not set up: the page cannot ask for a code of anything else."""
    phone = agent_tools.load_settings()["phone"]
    text = "https://" + phone["host"] if phone["on"] and phone["host"] and not remote else ""
    rows = qr_rows(text) if text else None
    return {"text": text if rows else "", "rows": rows or []}


def answer_get(path: str, remote: bool, store) -> dict | None:
    """The answer to one of this module's GET addresses, or None for any other address."""
    if path == "/api/access/activity":
        return activity(store)
    if path == "/api/access/phone-code":
        return phone_code(remote)
    return None
