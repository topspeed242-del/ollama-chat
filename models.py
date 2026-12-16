"""Ollama Chat - which model answers.

The owner gives models roles in settings.json ("model_roles"): everyday, coder, thinker. The page shows the
role names. In Auto, pick() chooses a model from the wording of the message alone: asking a model to decide
would itself need a model loaded, and the graphics card has room for one chat model at a time.

A fourth role, cloud, is one model on Ollama's servers (a name ending in "cloud"). It is never a default:
the owner picks it, or asks for "the best model" in Auto. Which chats may go there is decided in
agent_tools.cloud_block and server.chat_payload, not here.
"""
from __future__ import annotations

import re

ROLES = ("everyday", "coder", "thinker")  # the models on this PC
CLOUD = "cloud"
LABELS = {"everyday": "Everyday", "coder": "Coder", "thinker": "Big thinker", CLOUD: "Cloud"}
HINTS = {
    "everyday": "fast, for chat, Arabic and your documents",
    "coder": "for code and scripts",
    "thinker": "reasons first, for hard questions",  # bonsai-2:27b since 2 Dec 2026: on the card, about 60 tokens/s
    CLOUD: "strongest, on Ollama's servers, paid per answer",
}

DEFAULT_CTX = 16384               # the everyday model: measured, fully on the graphics card
BIG_MODEL_BYTES = 11 * 1024 ** 3  # models above this do not fit the 12 GB card
BIG_MODEL_CTX = 16384             # measured: the big models lose no speed at this size (76 and 12 tokens/s)
# Spec 029: how long a model stays loaded after its last use. Ollama's own default is 5 minutes, fine for the
# models that fit the card (they load again in seconds). A model larger than the card takes about 1.5 minutes
# to load and read a long chat again (measured 11 Dec 2026, Qwen4 with 40,000 tokens), so it stays 30 minutes;
# the Background section of the This chat panel has "Unload now" for when the card is wanted for something else.
KEEP_MINUTES = 5
BIG_KEEP_MINUTES = 30
FOLLOW_UP_WORDS = 25
# Measured per model, 3 Dec 2026, with the room 3/4 full and Ollama's memory-saving settings on for this user
# (OLLAMA_FLASH_ATTENTION=1, OLLAMA_KV_CACHE_TYPE=q8_0; set by ~/.claude/tool-setup/ollama-saving.cmd):
#   gemma4 32K: 7.5 GB, 100% GPU, 60 tokens/s.   mimo 64K: 6.9 GB, 100% GPU, 80 tokens/s.
#   bonsai 48K: 9.7 GB, 100% GPU, 46 tokens/s.
# WITHOUT those settings bonsai does not fit beside the desktop's own 2 GB of video memory: 12 tokens/s at 32K
# and 7 at 48K (15% on the CPU). If the settings are removed, put bonsai back to 32768 or less.
#
# Measured again 10 Dec 2026 on Ollama 0.40.21 (its engine is llama.cpp's server now), the room about 4/5 full,
# the desktop using about 2,300 of the card's 12,227 MiB (spec 021; numbers from nvidia-smi):
#   gemma4 64K: card at 10,540 MiB, 100% GPU, 58 tokens/s, reads 2,300 tokens/s. Its memory hardly grows with
#     the room (7,849 MiB at 32K, 8,226 at 64K; most of its layers look at the last 1,024 tokens only), so it
#     gets 64K.
#   mimo 64K:   card at 9,958 MiB, 100% GPU, 83 tokens/s, reads 4,000 tokens/s.
#   bonsai 48K: card at 11,670 MiB, 100% GPU, 47 tokens/s, reads 1,350 tokens/s. With 850 MiB more of the card
#     in use by something else it ran just as fast; it is the tightest of the three.
# All three found a number at the start, the middle and the end of a 37,000 to 52,000 token text.
#
# Spec 037 (12 Dec 2026, Ollama 0.40.22): the picture readers now run on the processor (LLAMA_ARG_MMPROJ_OFFLOAD=0
# for this user, with LLAMA_ARG_FIT_TARGET=256; set by ~/.claude/tool-setup/ollama-mmproj-cpu.cmd). That frees
# about 850 MiB of the card, so bonsai gets 72K:
#   bonsai 72K with 68,500 tokens in it: card at 11,268 MiB (960 free), 100% GPU, 40 tokens/s, reads 1,157/s.
#   (64K with 60,800 tokens: 11,223 MiB, 40 tokens/s. Writing is slower than at 48K because the room is fuller.)
# WITHOUT those two settings 72K does not fit: put bonsai back to 49152 (ollama-mmproj-cpu-undo.cmd says so too).
#
# 17 Dec 2026: bonsai is back at 48K. LLAMA_ARG_FIT_TARGET is 1536 since 16 Dec 2026 (256 overfilled the card and
# reading collapsed now and then), and with that margin 72K keeps only 85% of bonsai on the card. Alternating runs,
# nearly the same chat each time:
#   48K, 45,700 to 48,500 tokens: 100% GPU, writes 44 to 57 tokens/s, reads 1,250 to 1,289/s.
#   72K, 45,700 to 72,000 tokens: 85% GPU, writes 27 to 33 tokens/s, reads 1,054 to 1,171/s.
# One 72K run the evening before read at 287/s (251 s); it did not happen again, its cause is not proven.
#
# qwen4-uncensored:35b (30 GB, no role; measured 11 Dec 2026 on Ollama 0.40.21): larger than the card at any
# room, about 31% of it on the card and the rest on the processor. That split and its speed do not depend on
# the room: at 64K with 47,300 tokens in it, it read 1,500 tokens/s and wrote 43/s (48 to 52 at 16K), with the
# card at 11.6 GB and about 6 GB of the PC's 31 GB of memory left free. With 16K the app's own instructions
# (4,400 tokens for it) took a quarter of the room, so it gets 64K. Its own Modelfile sets the read batch (2048);
# the app asks for 4096 (BATCH_BY_MODEL below).
#
# qwen4-slim-160 (24.6 GB; the Coder since 13 Dec 2026): Qwen4 with only the 160 of its 256 experts per layer that
# the owner's own chats use most (built in E:\Ollama\slim, results in its report.md). At 64K and batch 4096, like
# the original: the card at 8.4 GB as before, 3.8 GB of the PC's memory held instead of 9.6, 69 tokens/s instead
# of 59; within 4% of the original's perplexity on chats, English and code, and as many right in the agent,
# memory and code checks. It has lost Arabic (Arabic questions: 1 of 10 right, the original 9). Ollama lists it
# as "qwen4-slim-160:latest", the name the page and settings use; both spellings are here.
CTX_BY_MODEL = {"gemma4:12b-it-qat": 65536, "mimo-v2.6:9b": 65536, "bonsai-2:27b": 49152,
                "qwen4-uncensored:35b": 65536, "qwen4-slim-160:latest": 65536, "qwen4-slim-160": 65536}
# Spec 036, the read batch (how many tokens the engine reads in one go), measured 12 Dec 2026 on the idle PC with
# a 32,000-token chat, the model loaded fresh each time:
#   qwen4 2048 (its Modelfile): reads 1,142 and 1,148 tokens/s; 4096: 1,292 and 1,307 (13% faster, 3 s less
#     for this chat), writes 41 tokens/s either way, 31% vs 30% of it on the card, 192 MiB more of the card.
#   gemma4, mimo, bonsai at 512 (Ollama's default) vs 2048: no gain (2,559 vs 2,462; 4,112 vs 4,054; 1,306 vs
#     1,194 tokens/s) and bonsai no longer fit on the card (92%), so they keep the default.
# Every request of the app to a model sends the same batch: a different one makes Ollama load the model again.
BATCH_BY_MODEL = {"qwen4-uncensored:35b": 4096, "qwen4-slim-160:latest": 4096, "qwen4-slim-160": 4096}
CLOUD_CTX = 128000  # a cloud model's room when Ollama does not say (the page needs one to know when a chat is long)

_THINK = re.compile(
    r"\b(think (hard|deeply|carefully|it through)|reason (it )?(through|step by step)|step[- ]by[- ]step reasoning"
    r"|(deep|thorough|careful|detailed) (analysis|reasoning|review)|analy[sz]e (this |it )?(deeply|carefully|in depth)"
    r"|pros and cons|trade-?offs?|weigh (up )?the options|devise a strategy|strategic plan|prove that|root cause)\b"
    r"|فك[ّ]?ر (بعمق|جيدا|جيداً|ملي[اً]+)|حل[ّ]?ل (بعمق|بالتفصيل)|تحليل (عميق|مفصل|معمق)|خط[ةه] (مفصل[ةه]|استراتيجي[ةه])"
    r"|استراتيجي[ةه]|ايجابيات وسلبيات|إيجابيات وسلبيات|السبب الجذري|خطو[ةه] بخطو[ةه]",
    re.I)
_CODE = re.compile(
    r"```|\b(code|coding|script|function|method|class|variable|loop|array|regex|regexp|bug|debug|stack ?trace|exception"
    r"|compile|compiler|syntax error|unit tests?|refactor|api|endpoint|sql|query|database|json|yaml|xml|html|css"
    r"|python|javascript|typescript|node\.?js|java|kotlin|swift|c\+\+|c#|rust|golang|php|ruby|bash|powershell"
    r"|shell command|git|github|docker|vba|macro|apps script|excel formula|google sheets formula|formula)\b"
    r"|\b\w+\.(py|js|ts|tsx|jsx|java|cs|cpp|rs|go|php|rb|sh|ps1|sql|json|yml|yaml|html|css)\b"
    r"|\bdef \w+\(|=>|\(\);|</\w+>"
    r"|كود|برمج[ةه]|سكر[يب]+ت|دال[ةه] برمجي[ةه]|بايثون|جافا ?سكر[يب]+ت|خوارزمي[ةه]|معادل[ةه] (اكسل|إكسل)|قاعد[ةه] بيانات",
    re.I)


# Asking for the best or the cloud model, as an instruction ("use the best model"). A question about models
# ("which is the best model for translation?") must not match: Cloud costs money per answer.
_BEST = re.compile(
    r"\b(use|ask|try|switch to|answer with) (the |a |your )?"
    r"(best|strongest|smartest|most powerful|most capable|biggest|cloud) (ai )?model\b"
    r"|\b(use|ask|try|switch to) (the )?cloud\b"
    r"|(استخدم|استعمل|اسأل|اسال|جر[ّ]?ب|شغ[ّ]?ل) (أفضل|افضل|أقوى|اقوى|أذكى|اذكى|أكبر|اكبر) (نموذج|موديل)"
    r"|ب(أفضل|افضل|أقوى|اقوى) (نموذج|موديل)"
    r"|(استخدم|استعمل|اسأل|اسال|جر[ّ]?ب|شغ[ّ]?ل) (النموذج السحابي|السحاب[ةه]|الكلاود)",
    re.I)
_CLOUD_NAME = re.compile(r"(^|[:\-])cloud$", re.I)


def is_cloud_name(name: str) -> bool:
    """Ollama's names for models that run on its servers end in "cloud": gemma4:cloud, gpt-oss:120b-cloud."""
    return bool(_CLOUD_NAME.search(name or ""))


def role_of(name: str, roles: dict) -> str:
    for role in ROLES + (CLOUD,):
        if roles.get(role) == name:
            return role
    return ""


def label_of(name: str, roles: dict) -> str:
    return LABELS.get(role_of(name, roles), "")


def available(roles: dict, installed: list[str]) -> dict:
    """The roles whose model is installed."""
    return {role: roles[role] for role in ROLES if roles.get(role) in installed}


def pick(text: str, current: str, roles: dict, installed: list[str], cloud_ok: bool = False) -> tuple[str, str]:
    """(model, role) for one message in Auto. `current` is the model that answered last in this chat.

    `cloud_ok`: the caller has checked that the cloud model may take this chat (switched on, signed in, and
    nothing private in the chat). Without it the answer is always a model on this PC.
    """
    have = available(roles, installed)
    fallback = have.get("everyday") or (installed[0] if installed else "")
    text = text or ""
    cloud = roles.get(CLOUD, "") if cloud_ok else ""
    if _BEST.search(text):
        if cloud:
            return cloud, CLOUD
        if "thinker" in have:
            return have["thinker"], "thinker"  # the best one this PC has
    if cloud and current == cloud and len(text.split()) <= FOLLOW_UP_WORDS:
        return cloud, CLOUD  # a short follow-up in a chat the owner sent to the cloud: they asked for the best
    if "thinker" in have and _THINK.search(text):
        return have["thinker"], "thinker"
    if "coder" in have and _CODE.search(text):
        return have["coder"], "coder"
    stays = role_of(current, have)
    if stays in ("coder", "thinker") and len(text.split()) <= FOLLOW_UP_WORDS:
        return current, stays  # a short follow-up: keep talking to the model that answered
    return fallback, "everyday" if "everyday" in have else ""


def think_value(wanted: bool, values) -> bool | str:
    """The value to send as `think` for the page's on/off switch.

    `values` is what the model accepts (Ollama's `thinking.values`), when it says so. Some cloud models take
    levels instead of on/off, and some cannot switch thinking off: those get their lowest level.
    """
    if not isinstance(values, list) or not values:
        return wanted
    levels = [v for v in values if isinstance(v, str)]
    if wanted:
        if any(v is True for v in values):
            return True
        return next((v for v in ("high", "medium", "low") if v in levels), levels[-1] if levels else True)
    if any(v is False for v in values):
        return False
    return next((v for v in ("low", "medium", "high") if v in levels), levels[0] if levels else False)


def keep_minutes(size_bytes: int | None) -> int:
    """Minutes a model on this PC stays loaded after its last use (spec 029)."""
    return BIG_KEEP_MINUTES if size_bytes and size_bytes > BIG_MODEL_BYTES else KEEP_MINUTES


def context_for(size_bytes: int | None, name: str = "") -> int:
    """Context size to ask for. Big models get less, so more of them stays on the graphics card."""
    if name in CTX_BY_MODEL:
        return CTX_BY_MODEL[name]
    return BIG_MODEL_CTX if size_bytes and size_bytes > BIG_MODEL_BYTES else DEFAULT_CTX


def batch_for(name: str) -> int | None:
    """Spec 036: the read batch to ask for, or None for the model's own (BATCH_BY_MODEL)."""
    return BATCH_BY_MODEL.get(name)
