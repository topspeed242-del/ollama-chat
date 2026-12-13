/* Ollama Chat - how full a chat's memory is, and what to take out of it when it is full (spec 021).

   The model reads a chat inside a fixed room (its context). A chat that does not fit loses its oldest
   messages inside the engine without a word, unless the request forbids that; the server does forbid it
   (server.py: WHOLE), and then the engine refuses the request. So the app keeps every request inside the room
   itself, and the refusal is the net under it. This file only counts and chooses: it has no page and no
   network, so node can test it (tests/budget_test.js). The page uses it as window.Budget. */
(function (root) {
  "use strict";

  const AFTER_REPLY = 0.70;   // a reply left the room this full: the chat is made smaller before the next one
  const BEFORE_SEND = 0.85;   // a request may fill the room this far; the rest is kept for the reply
  const TRIM_TO = 0.50;       // when results are taken out, the chat is brought down to this
  const KEEP = 0.35;          // how much of the room the newest messages keep through a summary
  const WORTH = 200;          // a result is only taken out if that frees at least this much
  const FRESH = 2;            // the newest results stay: the model may still be working with them
  // What the server sends the model of a result that was taken out (server.py: TRIM_KEEP, TRIM_NOTE; a test
  // holds the two files together): its first characters and a note. A result no longer than both goes whole.
  const TRIM_KEEP = 300;
  const TRIM_NOTE = 130;
  const NOTE_TOKENS = 45;     // that note, and the message's own frame
  const FRAME = 12;           // what a message costs besides its text: the model's turn markers
  const STAMP = 20;           // the line with the time that the server puts before a message of the user
  // Spec 029: when a result is taken out, the step that asked for it is made smaller too: each text in its
  // arguments longer than CUT_ARG characters keeps its start and CUT_MARK (server.py: cut_args, CUT_ARG,
  // CUT_MARK; a test holds the two files together). Measured 11 Dec 2026: in a 129-message Qwen4 chat the
  // steps' arguments (commands, mostly) were 33,000 characters, a quarter of the chat, and never got smaller.
  const CUT_ARG = 200;
  const CUT_MARK = " ...[cut]";
  function cutArgs(value) {
    if (typeof value === "string") return value.length > CUT_ARG + CUT_MARK.length ? value.slice(0, CUT_ARG) + CUT_MARK : value;
    if (Array.isArray(value)) return value.map(cutArgs);
    if (value && typeof value === "object") {
      const out = {};
      for (const k of Object.keys(value)) out[k] = cutArgs(value[k]);
      return out;
    }
    return value;
  }
  const callTokens = (c) => textTokens(JSON.stringify((c.cut ? cutArgs(c.arguments) : c.arguments) || {})) + 20;

  // Tokens in a text, worked out from the kinds of characters in it. A digit or a punctuation mark is a token
  // of its own, a word is one or two, so a table of numbers or JSON takes three to five times the room of
  // prose of the same length. The weights (tokens per 1,000 characters of a kind) were fitted on 10 Dec 2026
  // to what this PC's three models counted for fifteen kinds of text (prose, Markdown, code, JSON, CSV, logs,
  // tables, Arabic, Chinese): the result lay between 3% under and 29% over the real count, mostly within 10%
  // (dividing the length by 3.5, as before, was 71% under for numbers and 54% over for English).
  const WEIGHT = { letter: 170, digit: 1150, space: 300, line: 1350, other: 800, mid: 360, far: 620 };
  function textTokens(text) {
    const s = String(text || "");
    let letters = 0, digits = 0, spaces = 0, lines = 0, other = 0, mid = 0, far = 0;
    for (let i = 0; i < s.length; i++) {
      const c = s.charCodeAt(i);
      if (c >= 0x2E80) far++;                               // Chinese, Japanese, Korean, emoji
      else if (c > 0x24F) mid++;                            // Arabic, Greek, Cyrillic, Hebrew and the like
      else if (c >= 48 && c <= 57) digits++;
      else if (c === 10) lines++;
      else if (c === 32 || c === 9 || c === 13) spaces++;
      else if ((c >= 97 && c <= 122) || (c >= 65 && c <= 90) || (c >= 0xC0 && c !== 0xD7 && c !== 0xF7)) letters++;
      else other++;
    }
    return Math.ceil((letters * WEIGHT.letter + digits * WEIGHT.digit + spaces * WEIGHT.space + lines * WEIGHT.line
      + other * WEIGHT.other + mid * WEIGHT.mid + far * WEIGHT.far) / 1000);
  }

  // What a result costs once it was taken out of the model's memory.
  function trimmedTokens(m) {
    const s = String(m.content || "");
    return s.length > TRIM_KEEP + TRIM_NOTE ? textTokens(s.slice(0, TRIM_KEEP)) + NOTE_TOKENS : textTokens(s) + FRAME;
  }

  function messageTokens(m) {
    if (m.role === "tool" && m.trimmed) return trimmedTokens(m);
    let n = textTokens(m.content) + FRAME;
    if (m.role === "user" && m.at) n += STAMP;
    if (m.images) n += m.images.length * 800;
    for (const f of m.files || []) n += textTokens(f.text) + 20;
    if (m.recalled && m.recalled.text) n += textTokens(m.recalled.text) + 20;  // spec 039: sent with the message
    for (const c of m.tool_calls || []) n += callTokens(c);
    return n;
  }

  // Where the messages the model sees begin: after the summary, if the chat has a usable one.
  function summaryStart(chat) {
    const s = chat.summary;
    return s && typeof s.text === "string" && s.text && Number.isInteger(s.upto) && s.upto > 0 && s.upto < chat.messages.length
      ? s.upto : 0;
  }

  // Spec 040: chapters. A summary covers the chat from its start up to `upto`; a new one is made from it and the
  // messages after it, and replaced it. The one it replaces is kept as a chapter, with the messages it was the
  // first to cover (from the chapter before's end), so the chat's memory still finds what only it said.
  function keepChapter(chat) {
    const s = chat.summary;
    if (!s || typeof s.text !== "string" || !s.text || !Number.isInteger(s.upto)) return;
    const parts = Array.isArray(chat.chapters) ? chat.chapters : [];
    const from = parts.length ? parts[parts.length - 1].upto : 0;
    if (s.upto <= from) return;
    chat.chapters = parts.concat([{ text: s.text, from, upto: s.upto }]);
  }

  // Edit, Try again and Start over take out the messages from `limit` on. A chapter or summary that covered any of
  // them is gone; the newest chapter left becomes the summary again (it covers the chat up to its end).
  // True when the summary changed.
  function cutSummary(chat, limit) {
    const parts = (Array.isArray(chat.chapters) ? chat.chapters : []).filter((c) => c.upto <= limit);
    if (parts.length) chat.chapters = parts; else delete chat.chapters;
    if (!chat.summary || !(chat.summary.upto > limit)) return false;
    delete chat.summary;
    const newest = parts.pop();
    if (newest) chat.summary = { text: newest.text, upto: newest.upto };
    if (parts.length) chat.chapters = parts; else delete chat.chapters;
    return true;
  }

  // Tokens of everything the model sees, worked out from the text alone. `base`: the app's own instructions
  // and tool list (the server says how large they are).
  function rough(chat, base) {
    const from = summaryStart(chat);
    let n = base + (from ? textTokens(chat.summary.text) + 60 : 0);
    for (let i = from; i < chat.messages.length; i++) n += messageTokens(chat.messages[i]);
    return n;
  }

  const measured = (chat) => Number.isInteger(chat.used) && chat.used > 0;

  // How many of the chat's messages the engine's count (`chat.used`) covers.
  function counted(chat) {
    const n = chat.messages.length;
    return Number.isInteger(chat.counted) ? Math.min(Math.max(chat.counted, 0), n) : n;
  }

  // Tokens the next request will hold. `chat.used` is what the engine counted at the last reply (the request
  // and the reply together); what was added to the chat since is worked out and added to it.
  function estimate(chat, base) {
    if (!measured(chat)) return rough(chat, base);
    let n = chat.used;
    for (let i = counted(chat); i < chat.messages.length; i++) n += messageTokens(chat.messages[i]);
    return n;
  }

  // Where the messages that stay as they are begin: the newest ones that fit in about a third of the room,
  // starting at a message the user wrote. What lies between the summary and that point gets summarised.
  // -1: nothing is old enough.
  // `base`: the app's own instructions and tools. Bug summary-keeps-too-much (13 Dec 2026): with 8,322 of 16,384
  // tokens taken by them, a third of the room kept everything after the summary, so nothing was summarised and
  // the chat stayed over AFTER_REPLY. The kept messages get at most what is left of half the room after them.
  function pickKeep(chat, room, base = 0) {
    const msgs = chat.messages, from = summaryStart(chat);
    const most = Math.min(room * KEEP, Math.max(0, room * TRIM_TO - (base > 0 ? base : 0)));
    let keep = msgs.length, size = 0;
    while (keep > from && size + messageTokens(msgs[keep - 1]) < most) size += messageTokens(msgs[--keep]);
    while (keep < msgs.length && msgs[keep].role !== "user") keep++;
    if (keep >= msgs.length) {
      // the newest exchange alone is big: keep it whole, from the user's last message
      keep = msgs.map((m) => m.role).lastIndexOf("user");
    }
    return keep > from ? keep : -1;
  }

  // The step (tool call) a result answers: the n-th result after an answer that asked for steps answers its
  // n-th call. Returns {at, call} or null.
  function callOf(msgs, i) {
    let n = 0;
    for (let j = i - 1; j >= 0; j--) {
      if (msgs[j].role === "tool") { n++; continue; }
      if (msgs[j].role === "assistant" && Array.isArray(msgs[j].tool_calls)) {
        const call = msgs[j].tool_calls[n];
        return call ? { at: j, call } : null;
      }
      return null;
    }
    return null;
  }
  // What taking result i out frees: the result itself and the arguments of the step that asked for it.
  function trimGain(msgs, i) {
    let gain = messageTokens(msgs[i]) - trimmedTokens(msgs[i]);
    const owner = callOf(msgs, i);
    if (owner && !owner.call.cut) gain += callTokens(owner.call) - callTokens(Object.assign({}, owner.call, { cut: true }));
    return gain;
  }

  // Results of earlier steps that can leave the model's memory, oldest first, until `need` tokens are freed.
  // The newest `fresh` results stay, and so do small ones. Returns {indexes, freed}.
  function pickTrim(chat, need, fresh) {
    const msgs = chat.messages, tools = [];
    for (let i = summaryStart(chat); i < msgs.length; i++) if (msgs[i].role === "tool" && !msgs[i].trimmed) tools.push(i);
    const stay = Number.isInteger(fresh) && fresh >= 0 ? fresh : FRESH;
    const indexes = [];
    let freed = 0;
    // Spec 039: the model's newest notes (keep_notes) are its memory of the task: they never leave.
    let notes = -1;
    for (const i of tools) if (msgs[i].tool_name === "keep_notes") notes = i;
    for (const i of tools.slice(0, Math.max(0, tools.length - stay))) {
      if (freed >= need) break;
      if (i === notes) continue;
      const gain = trimGain(msgs, i);
      if (gain < WORTH) continue;
      indexes.push(i);
      freed += gain;
    }
    return { indexes, freed };
  }

  // Takes those results out: marks them (the server then sends the model only their first lines) and lowers
  // the engine's count by what they held. The chat on screen keeps every result. Returns how many were marked.
  function trim(chat, need, fresh) {
    if (!(need > 0)) return 0;
    const upto = counted(chat);
    const { indexes } = pickTrim(chat, need, fresh);
    for (const i of indexes) {
      const gain = trimGain(chat.messages, i);
      chat.messages[i].trimmed = true;
      const owner = callOf(chat.messages, i);
      if (owner) owner.call.cut = true;  // spec 029: its arguments go to the model shortened from now on
      if (measured(chat) && i < upto) chat.used = Math.max(1, chat.used - gain);
    }
    return indexes.length;
  }

  // What the chat holds after a reply. `used`: the engine's count of the request and the reply together;
  // `reply`: its count of the reply alone, which is the thinking and the answer. The next request carries the
  // answer only, so the thinking is worked out from its text and taken off again. Measured 11 Dec 2026 on
  // the three models: without this the count was 52 to 872 tokens too high after one reply, with it within 59.
  function kept(used, reply, thinking) {
    if (!thinking || !(reply > 0)) return used;
    return used - Math.min(textTokens(thinking), reply);
  }

  // The engine refused a request as larger than the model's room. `told`: its own count of that request, when
  // it gave one; that becomes the chat's fill (plus `extra`, the tool list a last round goes out without).
  // Without a count the chat is taken as just over the room. Either way the caller then makes room and asks
  // again. Returns true if the fill is the engine's count.
  function refused(chat, told, room, base, extra) {
    const exact = Number.isInteger(told) && told > 0;
    chat.used = exact ? told + (extra > 0 ? extra : 0) : Math.max(rough(chat, base), estimate(chat, base), room + 1);
    chat.counted = chat.messages.length;
    return exact;
  }

  // What fills the model's room, for the memory panel: [label, tokens] rows. `parts`: the app's own part, part by
  // part, as the server last said (X-Fixed-Parts); without it, the app's part is one line. A part of 0 is left out.
  const PART_NAMES = [["instructions", "Instructions"], ["pins", "Pinned facts"],  // spec 042
    ["handoff", "Handoff from the earlier chat"],  // spec 041
    ["skills", "Skills list"], ["rules", "Saved rules"],
    ["notes", "Model's notes"], ["memory", "Step list and earlier parts"], ["tools", "Tool list"]];
  function memoryParts(chat, base, parts) {
    const rows = [];
    if (parts && typeof parts === "object") {
      for (const [key, label] of PART_NAMES) {
        if (Number.isInteger(parts[key]) && parts[key] > 0) rows.push([label, parts[key]]);
      }
    }
    if (!rows.length) rows.push(["The app's instructions and tools", base]);
    const summary = summaryStart(chat) ? textTokens(chat.summary.text) + 60 : 0;  // as rough()
    if (summary) rows.push(["Summary of the older part", summary]);
    rows.push(["Messages", Math.max(0, estimate(chat, base) - base - summary)]);
    return rows;
  }

  const api = { AFTER_REPLY, BEFORE_SEND, TRIM_TO, KEEP, WORTH, FRESH, TRIM_KEEP, TRIM_NOTE, NOTE_TOKENS, FRAME, STAMP,
    CUT_ARG, CUT_MARK, cutArgs, callOf, trimGain, textTokens, trimmedTokens, messageTokens, summaryStart, keepChapter, cutSummary, rough, measured, counted, estimate, pickKeep, pickTrim, trim,
    kept, refused, memoryParts };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.Budget = api;
})(typeof window === "object" ? window : globalThis);
