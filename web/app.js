"use strict";
/* Ollama Chat - the page. It talks only to the local server that serves it.
   The server decides what the assistant may do (see agent_tools.py); this page shows it and asks the owner. */
(() => {
  // Spec 038: this page's version. It must match APP_VERSION in server.py; when the app on the PC is newer (it was
  // restarted with changes while this page stayed open), Settings says so and asks once to reload.
  const PAGE_VERSION = "46.2";

  // ------------------------------------------------------------ helpers
  const $ = (id) => document.getElementById(id);

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  const SVG_NS = "http://www.w3.org/2000/svg";
  const ICONS = {
    trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5",
    copy: "M9 9h11v11H9zM5 15V4h11",
    retry: "M20 11a8 8 0 0 0-14.3-4.3L4 9M4 4v5h5M4 13a8 8 0 0 0 14.3 4.3L20 15M20 20v-5h-5",
    branch: "M6 3v12M6 15a3 3 0 1 0 0 6 3 3 0 0 0 0-6M18 3a3 3 0 1 0 0 6 3 3 0 0 0 0-6M18 9a9 9 0 0 1-9 9",
    side: "M4 5h16v10H10l-4 4v-4H4zM8 10h8",
    close: "M6 6l12 12M18 6L6 18",
    folder: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
    file: "M7 3h7l5 5v13H7zM14 3v5h5",
    search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4",
    globe: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c2.5 2.5 3.8 5.5 3.8 9s-1.3 6.5-3.8 9c-2.5-2.5-3.8-5.5-3.8-9s1.3-6.5 3.8-9z",
    save: "M5 4h11l3 3v13H5zM8 4v5h7V4M8 20v-6h8v6",
    terminal: "M4 5h16v14H4zM7 9l3 3-3 3M12 15h5",
    ask: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM9.6 9.4a2.5 2.5 0 1 1 3.6 2.3c-.8.5-1.2 1-1.2 1.9M12 17h.01",
    shield: "M12 3l7 3v6c0 4.5-3 7.6-7 9-4-1.4-7-4.5-7-9V6zM9.5 12l1.8 1.8 3.4-3.6",
    mail: "M4 6h16v12H4zM4 7l8 6 8-6",
    phone: "M8 3h8a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zM11 18h2",
    plus: "M12 5v14M5 12h14",
    check: "M5 12.5l4.5 4.5L19 7.5",
    steps: "M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01",
    // spec 022
    pin: "M9 4h6l-1 6 3 3v2H7v-2l3-3zM12 15v5",
    pencil: "M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4",
    download: "M12 4v11M7 11l5 5 5-5M5 20h14",
    panel: "M4 5h16v14H4zM9.5 5v14",
    panelR: "M4 5h16v14H4zM14.5 5v14",
    sliders: "M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4",
    chat: "M5 5h14v10H10l-5 4z",
    speak: "M5 9h3l5-4v14l-5-4H5zM16.5 8.5a5 5 0 0 1 0 7",
    up: "M6 15l6-6 6 6",  // spec 023
    down: "M6 9l6 6 6-6",
    spark: "M12 4c.6 4.6 3.4 7.4 8 8-4.6.6-7.4 3.4-8 8-.6-4.6-3.4-7.4-8-8 4.6-.6 7.4-3.4 8-8z",
  };
  const TOOL_ICON = {
    list_folder: "folder", find_files: "search", read_file: "file", web_search: "globe",
    open_page: "globe", write_file: "save", edit_file: "save", download_file: "save", run_command: "terminal", pc_info: "terminal", search_documents: "search", search_mail: "search", read_mail: "file", ask_user: "ask", update_plan: "steps", use_skill: "file", read_skill_file: "file",
    ask_helper: "spark",  // spec 031: a helper model does a side task
    ask_free_model: "cloud",  // spec 032: one question to a free cloud model
    calculate: "calc", query_table: "grid",  // spec 033: exact sums, and questions to a spreadsheet
    save_lesson: "pen", find_examples: "book",  // spec 034: a rule for every chat, and solved examples
    search_text: "search",  // spec 037: text inside files
    recall: "book", keep_notes: "pen",  // spec 039: the chat's saved memory, and the model's own notes
  };
  function icon(name, size = 16) {
    const svg = document.createElementNS(SVG_NS, "svg");
    const attrs = {
      viewBox: "0 0 24 24", width: size, height: size, fill: "none", stroke: "currentColor",
      "stroke-width": "1.9", "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true",
    };
    for (const [k, v] of Object.entries(attrs)) svg.setAttribute(k, v);
    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute("d", ICONS[name] || ICONS.file);
    svg.append(path);
    return svg;
  }

  const prefs = {
    get(key, fallback) { try { return localStorage.getItem(key) ?? fallback; } catch { return fallback; } },
    set(key, value) { try { localStorage.setItem(key, value); } catch { /* private window: not kept */ } },
  };

  const newId = () =>
    Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => b.toString(16).padStart(2, "0")).join("");
  const baseName = (p) => String(p || "").split(/[\\/]/).filter(Boolean).pop() || "";
  const clip = (text, n) => (text.length > n ? text.slice(0, n) + "\n[...]" : text);

  async function api(path, opts = {}) {
    const init = { method: opts.method || "GET", headers: {} };
    if (opts.body !== undefined) {
      init.body = JSON.stringify(opts.body);
      init.headers["Content-Type"] = "application/json";
    }
    if (opts.signal) init.signal = opts.signal;
    const res = await fetch(path, init);
    if (!res.ok) {
      let message = res.statusText;
      try { message = (await res.json()).error || message; } catch { /* not JSON */ }
      const err = new Error(message);
      err.status = res.status;
      throw err;
    }
    return res.json();
  }

  // First letter with a direction decides: Arabic and Hebrew read right to left.
  const RE_DIR = /[A-Za-zÀ-ʯͰ-ԯ]|([֐-ࣿיִ-﷿ﹰ-﻿])/;
  function setDir(node, text) {
    const m = RE_DIR.exec(text);
    if (m) node.dir = m[1] ? "rtl" : "ltr";
    if (m && m[1]) node.lang = "ar";  // so a screen reader uses an Arabic voice (spec 014)
    else if (m) node.removeAttribute("lang");
  }

  // ------------------------------------------------------------ state
  const MAX_ROUNDS = 8;   // tool rounds in one reply; after that the model must answer
  // Spec 029: a task with a plan (update_plan) may take more steps before the model must answer. Measured 11 Dec
  // 2026: a 12-step task with Qwen4 stopped at step 8, wrote a wrap-up (163 s) and waited for "go ahead".
  const PLAN_ROUNDS = 25;
  const CHANGES_FILES = new Set(["write_file", "edit_file", "download_file"]);  // after these, a step may run again
  const settling = new WeakMap();  // chat -> room being made after its last reply (spec 021)
  const workedOut = new WeakSet(); // chats whose fill the app changed since the engine last counted it (spec 021)
  const fixedParts = new WeakMap(); // chat -> the app's own part, part by part, from the newest answer (memory panel)
  const realRoom = new Map();      // model -> its room as the engine said it, when smaller than the app asked for (spec 021)

  const state = {
    chats: [],        // sidebar entries: {id, title, model, updated}
    chat: null,       // the open chat: {id, title, model, created, updated, messages}
    models: [],       // installed chat models: {name, vision, thinking, size}
    loaded: {},       // model name -> context length, for models in memory right now
    onCard: {},       // model name -> percent of it on the graphics card (under 100: its answers are slow)
    tooBig: [],       // loaded models that need more memory than the graphics card has
    card: "",         // "lost": Ollama started without the graphics card
    // spec 043: the engine that answers the chats on this PC, and what the server says about it
    kind: "ollama",   // "ollama" | "basalt"
    engineName: "Ollama",
    aliases: {},      // a model's name in the other engine -> the model with the same part in this one
    titles: {},       // a mode of Basalt's one model -> its name for the owner ("Qwen4 \u00b7 Coder")
    engineState: "",  // Basalt only: stopped | starting | ready
    free: null,       // 43.3, Basalt only: the PC's free memory { gb, at: "now" | "start", low }, or null
    // spec 044: what llmfit says fits this PC, read when Settings opens
    fits: null,       // { found, error, pc, lists: { everyday, coder, thinker } }, or null before the first look
    fitsUse: "everyday",
    fitsBusy: false,
    engineNote: "",   // Basalt only: why it cannot start
    engine: "unknown",// up | starting | down | offline (this app's own server is gone)
    settings: { access: {}, folders: [], work_folder: "", pdf: false },
    pick: "",         // the cloud model, when it was picked by hand for the chat on screen (never remembered)
    busy: false,
    phase: "",        // while busy: replying | working | waiting (for the owner's answer)
    abort: null,
    gen: null,        // promise of the reply being written
    pending: [],      // pictures waiting to be sent, as base64 JPEG
    pendingFiles: [], // documents waiting to be sent: {name, text, cut}
    think: false,
  };

  const els = {
    app: $("app"), list: $("chatList"), sideFoot: $("sideFoot"), sideMem: $("sideMem"), scrim: $("scrim"),
    title: $("chatTitle"), model: $("modelPick"), status: $("status"), statusText: $("statusText"),
    thread: $("thread"), messages: $("messages"), notice: $("notice"), planCard: $("planCard"), workingBar: $("workingBar"),
    form: $("composer"), input: $("input"), send: $("sendBtn"), sendNow: $("sendNowBtn"), attach: $("attachBtn"), file: $("fileInput"),
    folderBtn: $("folderBtn"), chatFolders: $("chatFolders"),
    pending: $("attachments"), thinkWrap: $("thinkWrap"), think: $("thinkToggle"), effort: $("effortPick"), toast: $("toast"),
    accessBtn: $("accessBtn"), accessChip: $("accessChip"), dialog: $("accessDialog"),
    accessList: $("accessList"), accessNote: $("accessNote"),
    mic: $("micBtn"), speak: $("speakBtn"), hint: document.querySelector(".composer .hint"),
    moreBtn: $("moreBtn"), more: $("composerMore"), accessLead: $("accessLead"),
    // spec 014: the model menu drives the hidden <select>, which stays the single source of the choice
    modelMenu: $("modelMenu"), modelBtn: $("modelBtn"), modelBtnText: $("modelBtnText"), modelList: $("modelList"),
    modeWrap: $("modeWrap"), modeBtn: $("modeBtn"), modeText: $("modeText"), modeMenu: $("modeMenu"),
    sendText: $("sendText"), ctxMeter: $("ctxMeter"), ctxFill: $("ctxFill"), ctxText: $("ctxText"),
  };

  const STARTERS = [
    ["Explain something", "In simple words, with an example", "Explain in simple words, with one example: "],
    ["Improve my writing", "Clearer, same meaning", "Improve this text. Keep my meaning and my tone:\n\n"],
    ["Translate", "English to Arabic, or Arabic to English",
      "Translate this. If it is in English, translate it to Arabic; if it is in Arabic, translate it to English:\n\n"],
    ["Summarize a text", "The main points, short", "Summarize this in 5 short points:\n\n"],
  ];

  // ------------------------------------------------------------ Markdown to DOM
  // Built with DOM calls only (never innerHTML), so a reply cannot inject markup.
  const RE_FENCE = /^(\s*)(`{3,}|~{3,})\s*([^\s`]*)[^`]*$/;
  const RE_HEAD = /^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/;
  const RE_HR = /^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/;
  const RE_ITEM = /^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$/;
  const RE_QUOTE = /^\s{0,3}>\s?(.*)$/;
  const RE_TABLE_SEP = /^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$/;

  // One pattern for all inline marks. Groups, in the joined pattern:
  // 1 escaped character, 2 code ticks, 3 code, 4 and 5 bold, 6 strike, 7 and 8 italic, 9 link text, 10 link URL.
  // (The "\2" in the code part points at group 2 of the joined pattern.)
  const RE_INLINE = new RegExp([
    /\\([\\`*_{}[\]()#+\-.!|~>])/,
    /(`+)(?!`)([\s\S]*?[^`])\2(?!`)/,
    /\*\*(?=\S)([\s\S]+?)(?<=\S)\*\*(?!\*)/,
    /(?<![\w\\])__(?=\S)([\s\S]+?)(?<=\S)__(?!\w)/,
    /~~(?=\S)([\s\S]+?)(?<=\S)~~/,
    /(?<![\w*\\])\*(?=[^\s*])([^*]*?[^\s*])\*(?![\w*])/,
    /(?<![\w_\\])_(?=[^\s_])([^_]*?[^\s_])_(?![\w_])/,
    /\[([^\]\n]+)\]\(\s*<?(https?:\/\/[^\s)>]+)>?(?:\s+"[^"]*")?\s*\)/,
    /\bhttps?:\/\/[^\s<>"'`]+/,
  ].map((r) => r.source).join("|"), "g");

  function plain(text, parent) {
    text.split("\n").forEach((part, i) => {
      if (i) parent.append(el("br"));
      if (part) parent.append(document.createTextNode(part));
    });
  }

  function anchor(url, label) {
    const a = el("a");
    a.href = url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    if (label === url) a.textContent = url; else inline(label, a);
    return a;
  }

  function inline(text, parent) {
    let last = 0;
    for (const m of text.matchAll(RE_INLINE)) {
      if (m.index > last) plain(text.slice(last, m.index), parent);
      last = m.index + m[0].length;
      if (m[1] !== undefined) {
        plain(m[1], parent);
      } else if (m[3] !== undefined) {
        parent.append(el("code", null, m[3].replace(/^ ([\s\S]*\S[\s\S]*) $/, "$1")));
      } else if (m[4] !== undefined || m[5] !== undefined) {
        const b = el("strong"); inline(m[4] ?? m[5], b); parent.append(b);
      } else if (m[6] !== undefined) {
        const s = el("del"); inline(m[6], s); parent.append(s);
      } else if (m[7] !== undefined || m[8] !== undefined) {
        const i = el("em"); inline(m[7] ?? m[8], i); parent.append(i);
      } else if (m[10] !== undefined) {
        parent.append(anchor(m[10], m[9]));
      } else {
        // a bare web address: leave the sentence punctuation after it outside the link
        let url = m[0], tail = "";
        for (;;) {
          const c = url.slice(-1);
          if (".,;:!?".includes(c) || (c === ")" && !url.includes("("))) { tail = c + tail; url = url.slice(0, -1); } else break;
        }
        parent.append(anchor(url, url));
        if (tail) plain(tail, parent);
      }
    }
    if (last < text.length) plain(text.slice(last), parent);
  }

  function codeBlock(code, lang) {
    const box = el("div", "code");
    const head = el("div", "code-head");
    const btn = el("button", "ghost", "Copy");
    btn.type = "button";
    btn.addEventListener("click", () => copyText(code, btn));
    head.append(el("span", null, lang || ""), btn);
    const pre = el("pre");
    pre.dir = "ltr";
    pre.append(el("code", null, code));
    box.append(head, pre);
    return box;
  }

  function splitRow(line) {
    let s = line.trim();
    if (s.startsWith("|")) s = s.slice(1);
    if (s.endsWith("|") && !s.endsWith("\\|")) s = s.slice(0, -1);
    return s.split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, "|"));
  }

  const isTableStart = (lines, i) =>
    lines[i].includes("|") && i + 1 < lines.length && lines[i + 1].includes("|") && RE_TABLE_SEP.test(lines[i + 1]);
  const isItem = (line) => RE_ITEM.test(line) && !RE_HR.test(line);
  const startsBlock = (lines, i) =>
    RE_FENCE.test(lines[i]) || RE_HEAD.test(lines[i]) || RE_HR.test(lines[i]) || RE_QUOTE.test(lines[i]) ||
    isItem(lines[i]) || isTableStart(lines, i);

  // Reads one list (with nested lists) starting at line i; returns the next line to read.
  function list(lines, i, parent) {
    const stack = [];  // open lists, outermost first: {indent, node, li}
    let cur = null;    // the item being read: {li, text[]}
    const flush = () => { if (cur) { inline(cur.text.join("\n"), cur.li); cur = null; } };
    while (i < lines.length) {
      const line = lines[i];
      const m = isItem(line) ? RE_ITEM.exec(line) : null;
      if (m) {
        flush();
        const indent = m[1].replace(/\t/g, "    ").length;
        const ordered = /\d/.test(m[2]);
        while (stack.length > 1 && indent < stack[stack.length - 1].indent) stack.pop();
        let top = stack[stack.length - 1];
        if (!top || indent >= top.indent + 2) {
          const node = el(ordered ? "ol" : "ul");
          if (ordered) { const n = parseInt(m[2], 10); if (n !== 1) node.start = n; }
          if (!top) setDir(node, m[3]);
          (top && top.li ? top.li : parent).append(node);
          top = { indent, node, li: null };
          stack.push(top);
        }
        const li = el("li");
        top.node.append(li);
        top.li = li;
        cur = { li, text: [m[3]] };
        i++;
        continue;
      }
      if (!line.trim()) {
        // a blank line ends the list unless the list goes on after it
        const next = lines[i + 1];
        if (next !== undefined && (isItem(next) || (/^\s{2,}\S/.test(next) && !RE_FENCE.test(next)))) { i++; continue; }
        break;
      }
      if (RE_FENCE.test(line) || RE_HEAD.test(line) || RE_HR.test(line) || isTableStart(lines, i)) break;
      if (cur) cur.text.push(line.trim());
      i++;
    }
    flush();
    return i;
  }

  function blocks(lines, parent) {
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (!line.trim()) { i++; continue; }
      let m;

      if ((m = RE_FENCE.exec(line))) {
        const indent = m[1].length, mark = m[2][0], len = m[2].length, lang = m[3];
        const body = [];
        i++;
        while (i < lines.length) {
          const t = lines[i].trim();
          if (t.length >= len && [...t].every((c) => c === mark)) { i++; break; }
          const lead = lines[i].length - lines[i].trimStart().length;
          body.push(lines[i].slice(Math.min(indent, lead)));
          i++;
        }
        parent.append(codeBlock(body.join("\n"), lang));
        continue;
      }

      if ((m = RE_HEAD.exec(line))) {
        const h = el("h" + Math.min(m[1].length + 1, 4));
        setDir(h, m[2]);
        inline(m[2], h);
        parent.append(h);
        i++;
        continue;
      }

      if (RE_HR.test(line)) { parent.append(el("hr")); i++; continue; }

      if (RE_QUOTE.test(line)) {
        const inner = [];
        while (i < lines.length && RE_QUOTE.test(lines[i])) { inner.push(RE_QUOTE.exec(lines[i])[1]); i++; }
        const q = el("blockquote");
        setDir(q, inner.join(" "));
        blocks(inner, q);
        parent.append(q);
        continue;
      }

      if (isTableStart(lines, i)) {
        const head = splitRow(line);
        const aligns = splitRow(lines[i + 1]).map((c) =>
          c.startsWith(":") && c.endsWith(":") ? "al-center" : c.endsWith(":") ? "al-end" : "");
        i += 2;
        const table = el("table"), thead = el("thead"), tbody = el("tbody"), tr = el("tr");
        setDir(table, head.join(" "));
        head.forEach((cell, k) => { const th = el("th", aligns[k]); inline(cell, th); tr.append(th); });
        thead.append(tr);
        table.append(thead, tbody);
        while (i < lines.length && lines[i].trim() && lines[i].includes("|")) {
          const cells = splitRow(lines[i]);
          const row = el("tr");
          head.forEach((_, k) => { const td = el("td", aligns[k]); inline(cells[k] || "", td); row.append(td); });
          tbody.append(row);
          i++;
        }
        const wrap = el("div", "table-wrap");
        wrap.append(table);
        parent.append(wrap);
        continue;
      }

      if (isItem(line)) { i = list(lines, i, parent); continue; }

      const para = [line.trim()];
      i++;
      while (i < lines.length && lines[i].trim() && !startsBlock(lines, i)) { para.push(lines[i].trim()); i++; }
      const p = el("p");
      const text = para.join("\n");
      setDir(p, text);
      inline(text, p);
      parent.append(p);
    }
  }

  // Share of Arabic letters among all letters, leaving out code and links (spec 015). A reply that is mostly
  // Arabic reads right to left as a whole, even where a line starts with an English name such as Skyscanner.
  const RE_AR = /[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]/g;
  const RE_LATIN = /[A-Za-zÀ-ɏ]/g;
  function arabicShare(text) {
    const t = String(text || "").replace(/```[\s\S]*?(```|$)/g, "").replace(/`[^`\n]*`/g, "").replace(/https?:\/\/\S+/g, "");
    const ar = (t.match(RE_AR) || []).length, latin = (t.match(RE_LATIN) || []).length;
    return ar + latin ? ar / (ar + latin) : 0;
  }
  const mostlyArabic = (text) => arabicShare(text) > 0.3;

  function markdown(source) {
    const box = el("div", "md");
    blocks(source.replace(/\r\n?/g, "\n").split("\n"), box);
    if (mostlyArabic(source)) {
      // one direction for the whole reply; code blocks keep their own left-to-right direction
      box.dir = "rtl";
      box.lang = "ar";
      for (const node of box.querySelectorAll("[dir]")) {
        if (!node.closest(".code")) { node.removeAttribute("dir"); node.removeAttribute("lang"); }
      }
    }
    return box;
  }

  // ------------------------------------------------------------ small UI pieces
  let toastTimer = 0;
  function hideToast() { clearTimeout(toastTimer); els.toast.hidden = true; }
  function toast(text, action) {
    clearTimeout(toastTimer);
    els.toast.replaceChildren(el("span", null, text));
    if (action) {
      const btn = el("button", "ghost", action.label);
      btn.type = "button";
      btn.addEventListener("click", async () => {
        hideToast();
        try { await action.run(); } catch (e) { toast("That did not work: " + e.message); }
      });
      els.toast.append(btn);
    }
    els.toast.hidden = false;
    toastTimer = setTimeout(hideToast, action ? 9000 : 5000);
  }

  // `action`: {label, run, kind} adds one button; `kind` names the note so its owner can take it away again.
  function showNotice(text, action) {
    const close = el("button", "icon-btn");
    close.type = "button";
    close.setAttribute("aria-label", "Hide this note");
    close.append(icon("close", 16));
    close.addEventListener("click", hideNotice);
    const parts = [el("span", null, text)];
    if (action) {
      const btn = el("button", "btn", action.label);
      btn.type = "button";
      btn.addEventListener("click", async () => {
        btn.disabled = true;
        try { await action.run(); } catch (e) { toast("That did not work: " + e.message); }
        btn.disabled = false;
      });
      parts.push(btn);
    }
    els.notice.replaceChildren(...parts, close);
    els.notice.dataset.kind = (action && action.kind) || "";
    els.notice.hidden = false;
  }
  function hideNotice() { els.notice.hidden = true; }

  async function copyText(text, btn) {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = el("textarea");
      ta.value = text;
      document.body.append(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    const label = btn.querySelector("span") || btn;
    const before = label.textContent;
    label.textContent = "Copied";
    setTimeout(() => { label.textContent = before; }, 1500);
  }

  function toolButton(iconName, label) {
    const btn = el("button", "ghost");
    btn.type = "button";
    btn.append(icon(iconName, 15), el("span", null, label));
    return btn;
  }

  function dots() {
    const box = el("span", "dots");
    box.append(el("i"), el("i"), el("i"));
    return box;
  }

  // 43.1: reading has its own mark, three lines of text that light up one after another, so it does not look
  // like thinking (the dots). The owner asked for the two to differ (15 Dec 2026).
  function readingMark() {
    const box = el("span", "lines");
    box.append(el("i"), el("i"), el("i"));
    return box;
  }

  // The moving mark beside a stage or a step, chosen by what its words say is going on.
  function stageMark(text) {
    return /^Reading\b/.test(text || "") ? readingMark() : dots();
  }

  // The chat follows a reply as it is written only while the owner stays at the bottom. Scrolling up, even a little,
  // stops that; scrolling back down to the end starts it again (bug thinking-autoscroll: a 120 px "near the end"
  // test undid every small trackpad or wheel step).
  const atEnd = (box) => box.scrollHeight - box.scrollTop - box.clientHeight < 8;
  let following = true, lastTop = 0;
  els.thread.addEventListener("scroll", () => {
    const top = els.thread.scrollTop;
    if (atEnd(els.thread)) following = true;     // also when the page got shorter and the browser moved it up
    else if (top < lastTop - 1) following = false;
    lastTop = top;
    if (state.busy) renderWorking();
  }, { passive: true });
  const nearEnd = () => following;

  // While the assistant works and the owner has scrolled up, the live line at the bottom is out of view: a bar
  // above the message box says it is still working, for how long, and takes the owner down on a click.
  let busySince = 0, busyTick = 0;
  function renderWorking() {
    const bar = els.workingBar;
    if (!bar) return;
    const show = state.busy && !atEnd(els.thread);
    if (!show) { bar.hidden = true; return; }
    const secs = Math.round((Date.now() - busySince) / 1000);
    const what = state.phase === "waiting" ? "Waiting for you below" : (state.liveStage || "Working on it");
    bar.replaceChildren(stageMark(what), el("span", null, what + (secs >= 2 ? " · " + secs + " s" : "")), el("b", null, "Show"));
    bar.hidden = false;
  }
  const scrollToEnd = () => { following = true; els.thread.scrollTop = els.thread.scrollHeight; lastTop = els.thread.scrollTop; };

  function autoGrow() {
    els.input.style.height = "auto";
    els.input.style.height = Math.min(els.input.scrollHeight, 220) + "px";
  }

  function updateSend() {
    els.sendNow.hidden = true;  // spec 045: only while it works and the box holds something, see below
    // The words sit in their own span: on a wide window the button shows an arrow (or a square for Stop).
    const say = (text) => { els.sendText.textContent = text; els.send.setAttribute("aria-label", text); els.send.title = text; };
    if (recorder.active) {  // while listening, Send means: stop listening and send what was said
      say("Send");
      els.send.classList.remove("stop");
      els.send.disabled = false;
      return;
    }
    const answering = !!state.pendingAnswer && !!els.input.value.trim();
    // Spec 024: while it works, words in the box make the button "Send": the message joins at the next step.
    const adding = state.busy && !answering && (!!els.input.value.trim() || !!state.pending.length || !!state.pendingFiles.length);
    say(answering ? "Answer" : adding ? "Send" : state.busy ? "Stop" : "Send");
    els.sendNow.hidden = !adding;
    els.send.classList.toggle("stop", state.busy && !answering && !adding);
    els.send.disabled = !state.busy && !els.input.value.trim() && !state.pending.length && !state.pendingFiles.length;
  }

  // A question from the assistant is open: what the owner types in the message box is the answer.
  function answerFromBox() {
    const text = els.input.value.trim();
    if (!state.pendingAnswer || !text) return false;
    els.input.value = "";
    autoGrow();
    state.pendingAnswer(text);
    return true;
  }

  function setBusy(on) {
    state.busy = on;
    clearInterval(busyTick);
    if (on) { busySince = Date.now(); busyTick = setInterval(renderWorking, 1000); }
    renderWorking();
    if (!on) state.phase = "";
    updateSend();
    renderStatus();
    renderPanel();
    renderPlan();  // spec 023: open while it works, folded when it is done
  }

  function setPhase(phase) {
    state.phase = phase;
    renderStatus();
    renderPanel();  // spec 022: Working now
  }

  const openSide = () => { els.app.classList.add("side-open"); els.scrim.hidden = false; };
  const closeSide = () => { els.app.classList.remove("side-open"); els.scrim.hidden = true; };

  // ------------------------------------------------------------ models and status
  const modelInfo = (name) => state.models.find((m) => m.name === name);
  // The one model that runs on Ollama's servers. What is written in a chat it answers is sent there.
  const isCloud = (name) => { const m = modelInfo(name); return !!(m && m.cloud); };
  // Spec 043: the app has two engines. A chat written with the other one goes on with the model that has the
  // same part here (`aliases`). A mode of Basalt's one model is named with the model ("Qwen4 \u00b7 Coder",
  // `titles`), also on an answer read later with Ollama.
  const aliasOf = (name) => (state.aliases && state.aliases[name]) || name;
  const modeTitle = (name) => (state.titles && state.titles[name]) || "";

  function currentModel() {
    const names = state.models.map((m) => m.name);
    const inChat = state.chat ? aliasOf(state.chat.model) : "";
    if (inChat && names.includes(inChat)) return inChat;
    if (state.pick && names.includes(state.pick)) return state.pick;  // Cloud, picked for the chat about to start
    const saved = aliasOf(prefs.get("model", ""));
    if (names.includes(saved) && !isCloud(saved)) return saved;
    if (names.includes(state.defaultModel)) return state.defaultModel;
    return names[0] || "";
  }

  // What to say when this page cannot reach the app: on the phone the PC is the likely reason.
  const unreachableText = () => (state.settings.remote
    ? "Your PC cannot be reached. It may be off, asleep or not connected to Tailscale."
    : "The chat app is not running. Close this window and open Ollama Chat from the Desktop again.");

  function renderStatus() {
    let cls = "", text = "Checking", tip = "";
    let model = currentModel();
    // Auto: when the Everyday model is not loaded but another of the app's models is (Auto woke or used it), the
    // status speaks about that one, so it does not say "Resting" while a model is ready (11 Dec 2026).
    if (isAuto() && !(model in state.loaded)) {
      const up = Object.keys(state.loaded).find((m) => { const i = modelInfo(m); return i && i.role && !i.cloud; });
      if (up) model = up;
    }
    if (state.busy && state.phase === "waiting") {
      cls = "warn"; text = "Waiting for your answer";
    } else if (state.busy) {
      cls = "busy"; text = (state.phase === "working" ? "Working" : state.phase === "summarising" ? "Summarising the older part"
        : "Replying") + (isCloud(model) ? " · Cloud" : "");
    } else if (state.engine === "offline") {
      cls = "bad"; text = state.settings.remote ? "PC not reachable" : "Not connected";
      tip = unreachableText();
    } else if (state.engine === "starting") {
      cls = "warn"; text = "Starting " + state.engineName;
    } else if (state.engine === "down") {
      cls = "bad"; text = state.engineName + " is not running";
      tip = state.kind === "basalt" ? state.engineNote || "Basalt could not be started."  // spec 043: the server says why
        : "Ollama could not be started. Open Ollama from the Start menu, then come back.";
    } else if (state.engine === "up" && !model) {
      cls = "warn"; text = "No model installed";
    } else if (state.engine === "up" && isCloud(model)) {
      const ready = modelInfo(model).ready;
      cls = ready ? "ok" : "warn"; text = ready ? "Cloud" : "Cloud: sign in first";
      tip = ready
        ? "This chat is answered on Ollama's servers. What you write in this chat is sent there."
        : "This PC is not signed in to Ollama. Open Access to sign in, or pick a model that runs on this PC.";
    } else if (state.engine === "up" && state.engineState === "starting") {
      // spec 043: the app starts Basalt itself when a message or a wake-up needs it
      cls = "busy"; text = "Starting the model";
      tip = "The model is loading. That takes about 15 seconds. Your message is sent when it is ready.";
    } else if (state.engine === "up" && state.card === "lost") {
      cls = "warn"; text = "Slow: no graphics card";
      tip = "Ollama started without the graphics card, so every answer is many times slower. Restarting Ollama fixes it.";
    } else if (state.engine === "up" && state.waking && (state.waking === model || isAuto())) {  // Auto: whichever it picked
      cls = "busy"; text = "Waking up";
      tip = "The model is loading and reading this chat, so your answer starts at once.";
    } else if (state.engine === "up" && model in state.loaded && state.onCard[model] < 100 && state.tooBig.includes(model)) {
      // A model that needs more memory than the card has: this is how it always runs, not a fault, and nothing
      // the owner could close would change it. How fast it answers depends on the model (the one measured on
      // 11 Dec 2026 wrote 49 tokens a second with 31% of it on the card), so the status does not call it slow.
      // The reason is in the tip only: a longer status pushed the chat's title off the phone's top row.
      cls = "ok"; text = "Ready";
      tip = "This model needs more memory than the graphics card has, so " + state.onCard[model] + "% of it runs on the card "
        + "and the rest on the processor. That is how it always runs. It takes longer to start than a smaller model.";
    } else if (state.engine === "up" && model in state.loaded && state.onCard[model] < 100) {
      cls = "warn"; text = "Ready, but slow";
      tip = "Only " + state.onCard[model] + "% of this model fits on the graphics card right now, because other programs are using the card's memory. "
        + "The rest runs on the processor, which is slower. Closing a game or a video frees the card.";
    } else if (state.engine === "up" && model in state.loaded) {
      cls = "ok"; text = "Ready";
      if (isAuto()) tip = "Auto: the " + modelLabel(model) + " model is loaded. Auto picks the model for each message.";
    } else if (state.engine === "up") {
      text = "Resting";
      const info = modelInfo(model);
      tip = "The model is put away after " + ((info && info.keep) || 5) + " minutes without use. It wakes up when you open a chat "
        + "or start to write (while a game or video holds the graphics card: when you start to write).";
    }
    els.status.className = "status " + cls;
    els.status.title = (tip ? tip + "\n" : "") + "Click to see what runs in the background";
    els.statusText.textContent = text;
  }

  function renderModelControls() {
    renderMeter();
    const model = currentModel();
    const info = modelInfo(model);
    els.model.hidden = state.models.length < 2;
    const auto = isAuto();
    const options = [];
    if (state.autoOffered) {
      const opt = el("option", null, "Auto - picks the model for each message");
      opt.value = "auto";
      opt.selected = auto;
      options.push(opt);
    }
    const order = { everyday: 0, coder: 1, thinker: 2, cloud: 10 };
    const sorted = state.models.slice().sort((a, b) => (order[a.role] ?? 9) - (order[b.role] ?? 9));
    for (const m of sorted) {
      const opt = el("option", null, m.cloud && !m.ready ? m.label + " - sign in to Ollama first (see Access)"
        : m.label ? m.label + " - " + m.hint : m.name + (m.gb ? " (" + m.gb + " GB)" : ""));
      opt.value = m.name;
      opt.title = (m.title || m.name) + (m.gb ? ", " + m.gb + " GB" : "");
      opt.disabled = !!m.cloud && !m.ready && m.name !== model;
      opt.selected = !auto && m.name === model;
      options.push(opt);
    }
    els.model.replaceChildren(...options);
    renderModelMenu(sorted, model, auto);
    els.thinkWrap.hidden = !(info && info.thinking);
    els.think.checked = thinkOn(info);
    renderEffort(info);
    // the friendly name and the model's own name, as the owner likes it: "Big thinker (bonsai-2:27b)";
    // a mode of Basalt's model by its title: "Qwen4 \u00b7 Coder" (spec 043)
    const shown = info && info.title ? info.title : info && info.label ? info.label + " (" + model + ")" : model;
    els.sideFoot.textContent = !model ? "Runs on this PC"
      : shown + (info && info.cloud ? " · runs on Ollama's servers" : " · runs on this PC");
    els.sideFoot.removeAttribute("title");
    renderMemoryLine(info);
  }

  // 43.3 (spec 043 FR-18): the PC's free memory under the model's name, so that a slow start is seen before a
  // message is sent. While the model rests it is what is free now; once it starts, what was free at its start.
  function freeOf(s) {
    const f = s && s.free;
    if (!f || typeof f.gb !== "number" || !(f.gb > 0)) return null;
    return { gb: f.gb, at: f.at === "start" ? "start" : "now", low: f.low === true };
  }

  function memoryWords(free) {
    if (!free) return "";
    return (free.at === "start" ? "Memory at start: " : "Memory: ") + free.gb + " GB free"
      + (free.low ? ", slower answers" : "");
  }

  function renderMemoryLine(info) {
    const words = state.kind === "basalt" && info && !info.cloud ? memoryWords(state.free) : "";
    els.sideMem.textContent = words;
    els.sideMem.hidden = !words;
    els.sideMem.title = words && state.free.low
      ? "With little memory free, more of the model is read from the disk while it writes. Close programs you do not need."
      : "";
  }

  // ---- the model menu (spec 014): a short name on the button; each model with what it is for
  function renderModelMenu(sorted, model, auto) {
    els.modelMenu.hidden = els.model.hidden;
    const items = [];
    const item = (value, name, hint, opts = {}) => {
      const row = el("button", "model-item" + (opts.selected ? " selected" : ""));
      row.type = "button";
      row.setAttribute("role", "option");
      row.setAttribute("aria-selected", opts.selected ? "true" : "false");
      row.dataset.value = value;
      row.disabled = !!opts.disabled;
      const words = el("span", "model-words");
      words.append(el("b", null, name));
      if (hint) words.append(el("span", null, hint));
      const mark = el("span", "model-check");
      if (opts.selected) mark.append(icon("check", 16));
      row.append(words, mark);
      row.addEventListener("click", () => chooseModel(value));
      items.push(row);
    };
    let current = "";
    if (state.autoOffered) {
      item("auto", "Auto", "picks the model for each message", { selected: auto });
      if (auto) current = "Auto";
    }
    const others = [];
    for (const m of sorted) {
      if (!m.label) { others.push(m); continue; }
      const waiting = m.cloud && !m.ready;
      item(m.name, m.label, waiting ? "sign in to Ollama first (see Access)" : m.hint,
        { selected: !auto && m.name === model, disabled: waiting && m.name !== model });
      if (!auto && m.name === model) current = m.label;
    }
    if (others.length) {
      items.push(el("div", "model-group", "Other models"));
      for (const m of others) {
        item(m.name, m.name, "Not one of your main models", { selected: !auto && m.name === model });
        if (!auto && m.name === model) current = m.name;
      }
    }
    els.modelList.replaceChildren(...items);
    els.modelBtnText.textContent = current || modelLabel(model) || "Model";
    els.modelBtn.title = "Model: " + (current || model);
  }

  function setModelMenu(open) {
    els.modelList.hidden = !open;
    els.modelBtn.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) (els.modelList.querySelector(".model-item.selected") || els.modelList.querySelector(".model-item:not(:disabled)"))?.focus();
  }

  function chooseModel(value) {
    setModelMenu(false);
    els.modelBtn.focus();
    if (els.model.value === value) return;
    els.model.value = value;
    els.model.dispatchEvent(new Event("change"));
  }

  // ---- spec 029: how long a model thinks, for one that offers levels (Qwen4: low to max; its default is high)
  const EFFORT_WORDS = { low: "Think: short", medium: "Think: medium", high: "Think: long", xhigh: "Think: longer", max: "Think: longest" };
  function effortOf(info) {
    if (!info || !Array.isArray(info.levels) || !info.levels.length) return "";
    const saved = prefs.get("effort:" + info.name, "");
    return info.levels.includes(saved) ? saved : info.level || "";
  }
  // Spec 043: whether a reply thinks first. A model that says how it starts (`think`: Basalt's modes, Everyday
  // without thinking, Coder and Big thinker with) keeps the owner's switch for itself; the other models share
  // the one switch as before.
  function thinkOn(info) {
    if (!info || typeof info.think !== "boolean") return state.think;
    const saved = prefs.get("think:" + info.name, "");
    return saved ? saved === "1" : info.think;
  }
  function renderEffort(info) {
    const levels = info && !info.cloud && Array.isArray(info.levels) ? info.levels : [];
    els.effort.hidden = !levels.length || !thinkOn(info) || !info.thinking;
    if (els.effort.hidden) return;
    const now = effortOf(info);
    els.effort.replaceChildren(...levels.map((v) => {
      const o = el("option", null, (EFFORT_WORDS[v] || "Think: " + v) + (v === info.level ? " (its default)" : ""));
      o.value = v;
      o.selected = v === now;
      return o;
    }));
  }

  // Auto: the server picks the model for each message from its wording.
  const isAuto = () => !!state.autoOffered && prefs.get("model", "") === "auto" && !state.pick && !pickedByHand(state.chat);
  const modelLabel = (name) => { const m = modelInfo(name); return m && m.label ? m.label : name; };

  let statusTimer = 0;
  async function refreshStatus() {
    clearTimeout(statusTimer);
    const was = state.engine;
    try {
      const s = await api("/api/status");
      state.engine = s.engine;
      state.models = s.models || [];
      state.loaded = s.loaded || {};
      state.onCard = s.on_card || {};
      state.tooBig = Array.isArray(s.too_big) ? s.too_big : [];
      state.waking = typeof s.waking === "string" ? s.waking : "";  // the model being woken while the owner types
      state.card = s.card || "";
      state.kind = s.kind === "basalt" ? "basalt" : "ollama";  // spec 043
      state.engineName = typeof s.engine_name === "string" && s.engine_name ? s.engine_name : "Ollama";
      state.aliases = s.aliases && typeof s.aliases === "object" ? s.aliases : {};
      state.titles = s.titles && typeof s.titles === "object" ? s.titles : {};
      state.engineState = typeof s.engine_state === "string" ? s.engine_state : "";
      state.engineNote = typeof s.engine_note === "string" ? s.engine_note : "";
      state.free = freeOf(s);
      state.defaultModel = s.default || "";
      state.autoOffered = !!s.auto;
      if (typeof s.app === "string") showVersion(s.app, s.app_date);
    } catch {
      state.engine = "offline";
    }
    renderStatus();
    renderModelControls();
    cardNote();
    engineNotice();
    statusTimer = setTimeout(refreshStatus, state.engine !== "up" ? 3000
      : state.waking || state.engineState === "starting" ? 1500 : 15000);
    // spec 036: the page opened (or Ollama came back) with the message box focused: the model gets ready
    if (was !== "up" && state.engine === "up" && document.activeElement === els.input) readySoon();
  }

  // Spec 038: the version line in Settings. A page left open while the app was updated runs the old page: it says
  // so in Settings and, once, in a toast.
  let newerTold = false;
  function showVersion(app, date) {
    const line = $("versionLine");
    const newer = app !== PAGE_VERSION;
    if (line) {
      line.textContent = newer
        ? "This page is version " + PAGE_VERSION + ". The app on this PC is version " + app + ": reload the page to update."
        : "Version " + app + (date ? " · " + date : "");
    }
    if (newer && !newerTold) {
      newerTold = true;
      toast("A newer version of Ollama Chat is ready (version " + app + "). Reload the page to use it.");
    }
  }

  // Ollama started without the graphics card (it did after updating itself on 10 Dec 2026): every model then
  // runs on the processor. Said once, with the fix; the note goes away by itself when the card is back.
  function cardNote() {
    const lost = state.engine === "up" && state.card === "lost";
    if (lost && !state.cardTold) {
      state.cardTold = true;
      const phone = !!state.settings.remote;
      showNotice("Ollama is running without the graphics card, so answers are many times slower. "
        + (phone ? "Restart Ollama at the PC to fix it." : "Restarting Ollama fixes it."),
        phone ? { kind: "card" } : { kind: "card", label: "Restart Ollama", run: restartOllama });
    } else if (!lost && state.cardTold) {
      state.cardTold = false;
      if (els.notice.dataset.kind === "card") hideNotice();
    }
  }

  // ---- spec 043: Basalt, the engine the app starts itself
  // FR-12: Basalt cannot start (its folder or its model file is missing): said once, with the way on. The note
  // goes away by itself when the engine can start again or Ollama took over.
  function engineNotice() {
    const down = state.kind === "basalt" && state.engine === "down";
    if (down && !state.engineTold) {
      state.engineTold = true;
      const phone = !!state.settings.remote;
      showNotice((state.engineNote || "Basalt could not be started.")
        + (phone ? " The engine is changed at the PC." : " Ollama can answer meanwhile."),
        phone ? { kind: "engine" } : { kind: "engine", label: "Use Ollama for now", run: useOllama });
    } else if (!down && state.engineTold) {
      state.engineTold = false;
      if (els.notice.dataset.kind === "engine") hideNotice();
    }
  }
  // Which engine answers the chats: saved on the PC, and the models offered change with it.
  async function changeEngine(value) {
    if (state.busy) { toast("Wait until the answer is finished, then change the engine."); return false; }
    if (!(await changeAppSetting({ engine: value }))) return false;
    state.pick = "";
    await refreshStatus();
    return true;
  }
  async function useOllama() {
    if (!(await changeEngine("ollama"))) return;
    hideNotice();
    toast("Ollama answers from now on. Settings switches back to Basalt.");
  }
  // FR-7: the model did not start because little of the PC's memory is free. The owner may start it all the same.
  function lowMemoryText(failed) {
    const most = ((failed.told && failed.told.programs) || []).filter((p) => p && p.name && p.mem > 0)
      .map((p) => p.name + " (" + (p.mem / 1024 ** 3).toFixed(1) + " GB)");
    return failed.message + (most.length ? " Using the most: " + most.join(", ") + "." : "");
  }
  async function startAnyway() {
    await api("/api/engine/start", { method: "POST", body: { force: true } });
    hideNotice();
    await regenerate();  // the message is asked again; it waits while the model loads
  }
  // A reply Basalt could not begin: what the owner can do about it. The buttons work at the PC only.
  function engineTrouble(failed) {
    if (state.kind !== "basalt" || !failed) return;
    const phone = !!state.settings.remote;
    if (failed.code === "low_memory") {
      showNotice(lowMemoryText(failed) + (phone ? " Close a program at the PC, then try again."
        : " Close one, or start the model anyway."),
        phone ? undefined : { kind: "engine", label: "Start anyway", run: startAnyway });
    } else if (failed.code === "engine_down") {
      showNotice(failed.message + (phone ? " The engine is changed at the PC." : " Ollama can answer meanwhile."),
        phone ? undefined : { kind: "engine", label: "Use Ollama for now", run: useOllama });
    }
  }

  async function restartOllama() {
    if (state.busy) { toast("Wait until the answer is finished, then restart Ollama."); return; }
    await api("/api/engine/restart", { method: "POST", body: {} });
    state.engine = "starting";
    state.loaded = {};
    renderStatus();
    toast("Ollama is restarting. It is ready again in about 15 seconds.");
    statusTimer = (clearTimeout(statusTimer), setTimeout(refreshStatus, 3000));
  }

  // ------------------------------------------------------------ access: what the assistant may do
  // Spec 020: the Access window is a list of sections on the left and the open section on the right.
  // Icons only this window uses (same stroke as the rest).
  Object.assign(ICONS, {
    grid: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
    clock: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7.5V12l3 2",
    cloud: "M7.5 19a4.5 4.5 0 0 1-.6-8.96A6 6 0 0 1 18.3 9.6 4.7 4.7 0 0 1 17.5 19z",
    book: "M6 4h11a1 1 0 0 1 1 1v15H7.5A2.5 2.5 0 0 1 5 17.5V5a1 1 0 0 1 1-1zM5 17.5A2.5 2.5 0 0 1 7.5 15H18",
    open: "M14 4h6v6M20 4l-8.5 8.5M18 13.5V19a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5.5",
    chevron: "M9 6l6 6-6 6",
    qr: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2.5v2.5H14zM17.5 17.5H20V20h-2.5zM14.5 19.5h.01M19.5 14.5h.01",
    pen: "M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4",
    out: "M5 12h14M13 6l6 6-6 6",
    chat: "M5 5h14a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-7l-4.5 3.5V16H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z",
    alert: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7.5V13M12 16.5h.01",
    calc: "M6 3h12a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zM8 6.5h8v3.5H8zM8.5 13.5h.01M12 13.5h.01M15.5 13.5h.01M8.5 17h.01M12 17h.01M15.5 17h.01",
  });

  // The seven kinds of access. `facts` are what the owner reads before the switch: what it does (does),
  // where its limit is (limit), what goes out of this PC (out), what to take care with (care).
  // `off`: what its section says while it is off, when it has settings of its own.
  const ACCESS = [
    { key: "read", word: "files", title: "Read my files", icon: "folder", tab: "files",
      short: "Reads files in folders you choose. It cannot change them.",
      off: "Turn it on to choose the folders it may read.",
      facts: [["does", "The assistant can look inside the folders listed here, in every chat, and in the folders you give one chat with the folder button."],
        ["does", "It reads Word, Excel, PowerPoint and text files."],
        ["limit", "It cannot change anything there."]] },
    { key: "web", word: "web", title: "Search the web", icon: "globe", tab: "web",
      short: "Searches online and reads web pages.",
      facts: [["out", "Your search words go to a search service (Firecrawl, or DuckDuckGo if that fails)."],
        ["out", "The pages it opens are fetched from their sites."],
        ["limit", "Nothing else leaves this PC."]] },
    { key: "write", word: "saving", title: "Create and edit files", icon: "pen", tab: "files",
      short: "Saves text files in the work folder, or in a chat's own folder.",
      off: "Turn it on to choose where it saves.",
      facts: [["limit", "It keeps a copy of anything it replaces, and it cannot delete."],
        ["limit", "It only saves text files, never programs or Office files."]] },
    { key: "commands", word: "commands", title: "Run commands", icon: "terminal", tab: "commands",
      short: "Runs a command on this PC after you click Allow on it.",
      facts: [["does", "Each command is shown to you first, with a sentence about what it does."],
        ["care", "Commands run with your own Windows rights."],
        ["care", "A small local model makes mistakes: allow only what you understand."]] },
    { key: "documents", word: "documents", title: "Search my documents", icon: "book", tab: "documents",
      short: "Looks things up in a library of your documents, on this PC.",
      off: "Turn it on to build the library from your folders.",
      facts: [["does", "The library is built from folders you choose, and searched on this PC only."],
        ["does", "Answers name the files they come from."]] },
    { key: "mail", word: "mail", title: "Read my Gmail", icon: "mail", tab: "mail",
      short: "Searches and reads your Gmail. It cannot send, reply or delete.",
      off: "Turn it on to connect your Google account.",
      facts: [["does", "You sign in with your own Google account, and Google is asked for one permission only: read your mail."],
        ["limit", "The sign-in is kept on this PC, locked to your Windows user."],
        ["limit", "Mail is read by the model on this PC; a chat that has read mail is kept away from the web and the cloud, like your files."]] },
    { key: "skills", word: "skills", title: "Skills", icon: "steps", tab: "skills",
      short: "Follows the playbooks you built in Claude for your recurring work.",
      off: "Turn it on to choose the skills it may open.",
      facts: [["does", "A skill is a step-by-step playbook. The assistant opens the one that fits and does the steps it can with files, documents and commands."],
        ["limit", "Steps that need your browser, Google, Slack or Jira it cannot do here: it tells you to do those in Claude."]] },
  ];

  // The sections of the window. `group` is the caption above a section in the list.
  const ACCESS_TABS = [
    { id: "overview", name: "Overview", icon: "grid" },
    { id: "files", name: "Files", icon: "folder", keys: ["read", "write"], group: "What it may do" },
    { id: "documents", name: "Documents", icon: "book", keys: ["documents"] },
    { id: "web", name: "Web", icon: "globe", keys: ["web"] },
    { id: "commands", name: "Commands", icon: "terminal", keys: ["commands"] },
    { id: "mail", name: "Gmail", icon: "mail", keys: ["mail"] },
    { id: "skills", name: "Skills", icon: "steps", keys: ["skills"] },
    { id: "privacy", name: "Privacy", icon: "shield", group: "Protection and reach" },
    { id: "phone", name: "Phone and cloud", icon: "phone" },
    { id: "activity", name: "Activity", icon: "clock", group: "What it did" },
    { id: "learned", name: "What it learned", icon: "pen" },  // spec 034
  ];

  // The tiles of the Overview follow the list of sections, not the order of the words on the chip.
  const TILES = ["read", "write", "documents", "web", "commands", "mail", "skills"];

  // Quick set: several switches at once. It never touches the protection, the phone or the cloud model.
  const QUICK = [
    { name: "Chat only", text: "Everything off: the assistant only talks.", on: [] },
    { name: "Read only", text: "Files, documents, web, Gmail and skills on. Saving and commands off.",
      on: ["read", "documents", "web", "mail", "skills"] },
    { name: "Everything", text: "All seven kinds on. Each keeps its own limits.",
      on: ["read", "web", "write", "commands", "documents", "mail", "skills"] },
  ];

  // What the find box knows: the name, its section, the part of the section to point at, other words for it,
  // and the part to point at when the first one is not shown (its switch is off).
  const FIND = [
    ["Quick set: Chat only, Read only, Everything", "overview", "quick", "all off on at once switches preset"],
    ["Read my files", "files", "read", "word excel powerpoint text"],
    ["Folders it may read", "files", "folders", "add folder remove open explorer pdf", "read"],
    ["Folders given to one chat", "files", "chatfolders", "project chat folder", "read"],
    ["Create and edit files", "files", "write", "save saving write copy"],
    ["Work folder", "files", "work", "save change open downloads", "write"],
    ["Search my documents", "documents", "documents", "library passages"],
    ["Folders in the library", "documents", "library", "add folder update now left out pdf", "documents"],
    ["Try a search in your documents", "documents", "try", "test", "documents"],
    ["Search the web", "web", "web", "internet online pages firecrawl duckduckgo"],
    ["Try a web search", "web", "try", "test", "web"],
    ["Run commands", "commands", "commands", "powershell allow terminal windows"],
    ["Projects that run without asking", "commands", "projects", "allow for this project stop allowing"],
    ["Chats that run without asking", "commands", "chats", "allow in this chat ask first mode"],
    ["This PC's details", "commands", "try", "disk drive memory graphics card test", "commands"],
    ["Read my Gmail", "mail", "mail", "google email connect disconnect sign in account"],
    ["Skills it may open", "skills", "skilllist", "playbooks claude notes all on off filter", "skills"],
    ["Keep my files away from the web and the cloud", "privacy", "private", "protection private"],
    ["What goes out of this PC", "privacy", "out", "leaves internet sent"],
    ["Use from my phone", "phone", "phone", "iphone tailscale address qr code copy"],
    ["Allow commands from my phone", "phone", "phonecommands", "iphone", "phone"],
    ["Use a cloud model", "phone", "cloud", "ollama sign in paid credits"],
    ["What the assistant did", "activity", "", "history steps log lately"],
    ["Rules it follows", "learned", "rules", "lessons mistakes corrections remember journal"],
    ["Solved examples", "learned", "examples", "playbook kept free cloud answers"],
  ];

  // What the window shows besides the settings; kept while the app is open, so a redraw loses nothing.
  const view = {
    find: "",        // the text in the find box
    skillFind: "",   // the filter above the skills
    kind: "all",     // which section's steps Activity shows
    tries: {},       // Try it, by name: { q, busy, ok, text, label }
    activity: null,  // the answer of /api/access/activity; null until it was read
    facts: {},       // what the app said last about the library and the Gmail account
    qr: null,        // the phone address as a QR code, while it is shown
    lastTab: "",     // the section drawn last, to keep its scroll place
    top: null,       // the name and switch of a section's only part, shown at the top of the window
    learned: null,   // spec 034: the answer of /api/learned; null until it was read
    editing: "",     // spec 034: the rule being changed
    ruleDraft: "",   // spec 034: a new rule being written
  };

  const byKey = (key) => ACCESS.find((a) => a.key === key);
  const plural = (n, word) => n.toLocaleString() + " " + word + (n === 1 ? "" : "s");
  const currentTab = () => ACCESS_TABS.find((t) => t.id === state.accessTab) || ACCESS_TABS[0];
  const cloudName = (s) => (s.model_roles || {}).cloud || "";
  const chatTitle = (id) => (state.chats.find((c) => c.id === id) || {}).title || "";

  // What a section's line in the list says: On, Off, or how many of its switches are on.
  function tabState(tab, s) {
    if (tab.keys) {
      const on = tab.keys.filter((k) => s.access[k]).length;
      return on === tab.keys.length ? "On" : on ? on + " of " + tab.keys.length : "Off";
    }
    if (tab.id === "privacy") return s.keep_private !== false ? "On" : "Off";
    if (tab.id === "phone") {
      // two switches of two different things: it names the one that is on, never "On" for half of them
      const phone = !!(s.phone || {}).on;
      if (!cloudName(s)) return phone ? "On" : "Off";
      const cloud = s.cloud_on !== false;
      return phone && cloud ? "On" : phone ? "Phone" : cloud ? "Cloud" : "Off";
    }
    return "";
  }

  const anyAccess = () => ACCESS.some((a) => state.settings.access[a.key]);
  // Spec 032: free cloud help is on in this chat (the server turns it off after a few questions or hours).
  const poolOn = (chat = state.chat) => !!chat && !!(((state.settings.pool || {}).chats || {})[chat.id]);

  function accessNote(text, bad) {
    els.accessNote.textContent = text || "";
    els.accessNote.hidden = !text;
    els.accessNote.classList.toggle("bad", !!bad);
  }

  // Which side of "keep my files away from the web" the open chat is on, from its own steps (as the server judges it).
  const FILE_TOOLS = new Set(["list_folder", "find_files", "read_file", "look_at_file", "search_documents", "use_skill",
    "read_skill_file", "search_mail", "read_mail", "ask_helper", "query_table", "search_text"]);
  const WEB_TOOLS = new Set(["web_search", "open_page"]);
  function chatSide() {
    let files = false, web = false;
    for (const m of state.chat ? state.chat.messages : []) {
      if (m.role === "tool" && m.ok !== false) {
        files = files || FILE_TOOLS.has(m.tool_name) || (m.tool_name === "find_examples" && m.private === true);
        web = web || (WEB_TOOLS.has(m.tool_name) && m.allowed !== true);  // allowed on its card: files stay open
      } else if (m.role === "user" && m.files && m.files.length) {
        files = true;
      }
    }
    return { files, web };
  }

  // ---- spec 018: the chat's permission mode, picked next to the message box
  const MODES = [
    { on: false, name: "Ask first", text: "Each command, download and web step waits for your Allow." },
    { on: true, name: "Allow in this chat", text: "They run without asking, in this chat only. Dangerous commands are still refused." },
  ];
  const chatAllowed = (chat = state.chat) => !!chat && (state.settings.chat_allow || []).includes(chat.id);

  function setModeMenu(open) {
    els.modeMenu.hidden = !open;
    els.modeBtn.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) (els.modeMenu.querySelector(".selected") || els.modeMenu.querySelector(".model-item"))?.focus();
  }

  function renderMode() {
    const s = state.settings, a = s.access || {};
    // the phone always asks, and with nothing switched on there is nothing to allow
    els.modeWrap.hidden = !!s.remote || !(a.commands || a.web);
    if (els.modeWrap.hidden) { setModeMenu(false); return; }
    const on = chatAllowed();
    els.modeText.textContent = on ? "Allow in this chat" : "Ask first";
    els.modeBtn.classList.toggle("on", on);
    els.modeBtn.title = "Permissions in this chat: " + MODES[on ? 1 : 0].name + ". " + MODES[on ? 1 : 0].text;
    els.modeMenu.replaceChildren(el("div", "mode-head", "Permissions in this chat"), ...MODES.map((m) => {
      const b = el("button", "model-item" + (m.on === on ? " selected" : ""));
      b.type = "button";
      b.setAttribute("role", "menuitemradio");
      b.setAttribute("aria-checked", m.on === on ? "true" : "false");
      const words = el("span", "model-words");
      words.append(el("b", null, m.name), el("span", null, m.text));
      b.append(words, el("span", "model-check", m.on === on ? "\u2713" : ""));
      b.addEventListener("click", () => chooseMode(m.on));
      return b;
    }));
  }

  async function chooseMode(on) {
    setModeMenu(false);
    els.modeBtn.focus();
    if (!state.chat && on) {  // a new chat gets its id now, as when it is given a folder
      state.chat = { id: newId(), title: "", model: currentModel(), created: Date.now(), updated: Date.now(), messages: [] };
    }
    const chat = state.chat;
    if (!chat || chatAllowed(chat) === on) return;
    await changeSettings({ chat_allow: { chat: chat.id, on } });
    renderMode();
    if (chatAllowed(chat) === on) toast(on ? "This chat now runs commands, downloads and web steps without asking."
      : "This chat asks before each step again.");
  }

  function renderChip() {
    renderMode();
    const s = state.settings, a = s.access || {};
    const on = ACCESS.filter((x) => a[x.key]).map((x) => x.word);
    els.accessChip.hidden = !on.length;
    const side = chatSide();
    let text = "Can use: " + on.join(", ");
    let tip = "What the assistant may do. Click to change.";
    if (s.keep_private !== false && side.files && a.web) {
      text = "This chat: your files · web asks first";
      tip = "This chat has read your files, so each web step shows you exactly what it would send and waits for you to allow it.";
    } else if (s.keep_private !== false && side.web && (a.read || a.write || a.documents)) {
      text = "This chat: web · your files off";
      tip = "This chat has used the web, so it cannot read your files. For your files, start a new chat.";
    }
    els.accessChip.textContent = text;
    els.accessChip.title = tip;
    renderChatFolders();
  }

  // ------------------------------------------------------------ this chat's own folders
  // Like a project folder: the chat reads files there, saves there, and its commands start there.
  // The app keeps which folders belong to which chat; only the Windows folder window adds one.
  const chatDirs = () => ((state.settings.chat_folders || {})[state.chat && state.chat.id] || []);

  function renderChatFolders() {
    const dirs = chatDirs();
    renderPanel();     // spec 022: the panel's Folder part
    refreshWelcome();  // and the start screen's recent folders
    const remote = !!state.settings.remote;
    els.folderBtn.hidden = remote;
    els.chatFolders.replaceChildren();
    els.chatFolders.hidden = !dirs.length;
    if (!dirs.length) return;
    const off = !state.settings.access.read;
    dirs.forEach((path, i) => {
      const chip = el("span", "file-chip folder-chip" + (off ? " off" : ""));
      const allowedHere = i === 0 ? Object.entries(state.settings.project_allow || {})
        .find(([p]) => p.toLowerCase() === path.toLowerCase()) : null;
      chip.title = path + (i === 0 ? "\nSaved files go here, and commands start here." : "")
        + (allowedHere ? "\nAllowed for this project without asking: " + allowedHere[1].join(", ") + " (change in Access)." : "")
        + (off ? "\nNot in use: Read my files is off in Access." : "");
      const saves = i === 0 && !off && state.settings.access.write;
      chip.append(icon("folder", 14), el("span", null, baseName(path) + (off ? " (off)" : saves ? " · saves here" : "")));
      if (!remote) {
        const rm = el("button");
        rm.type = "button";
        rm.setAttribute("aria-label", "Take " + baseName(path) + " off this chat");
        rm.append(icon("close", 12));
        rm.addEventListener("click", () => changeSettings({ remove_chat_folder: { chat: state.chat.id, path } }));
        chip.append(rm);
      }
      els.chatFolders.append(chip);
    });
  }

  async function pickChatFolder() {
    if (state.busy) return;
    if (!state.settings.access.read) {
      toast("Turn on Read my files in Access first. Then a chat can have its own folders.");
      return;
    }
    if (!state.chat) {  // a new chat gets its id now, so the folder can belong to it
      state.chat = { id: newId(), title: "", model: currentModel(), created: Date.now(), updated: Date.now(), messages: [] };
    }
    const id = state.chat.id;
    els.folderBtn.disabled = true;
    toast("A Windows folder window has opened. Pick a folder there. It may be behind this window.");
    try {
      const res = await api("/api/pick-folder", { method: "POST", body: { purpose: "chat", chat: id } });
      if (!res.cancelled) state.settings = res;
    } catch (e) {
      toast(e.message);
    }
    els.folderBtn.disabled = false;
    renderChip();
  }

  async function loadSettings() {
    try { state.settings = await api("/api/settings"); } catch { /* keep the last known settings */ }
    renderChip();
  }

  // True if the server took the change; if not, its reason is shown.
  async function changeSettings(change) {
    accessNote("");
    let ok = true;
    try {
      state.settings = await api("/api/settings", { method: "PUT", body: change });
    } catch (e) {
      accessNote("That could not be saved: " + e.message, true);
      ok = false;
    }
    renderAccess();
    renderChip();
    return ok;
  }

  // Opens the normal Windows folder window (the server shows it), so only a person can choose.
  async function pickFolder(purpose, button) {
    button.disabled = true;
    accessNote("A Windows folder window has opened. Pick a folder there. It may be behind this window.");
    try {
      const res = await api("/api/pick-folder", { method: "POST", body: { purpose } });
      if (!res.cancelled) state.settings = res;
      accessNote("");
    } catch (e) {
      accessNote(e.message, true);
    }
    renderAccess();
    renderChip();
  }

  // ---- the parts every section is built from (spec 020)

  // A quiet button with words (and a small icon). `key` lets it get the focus back after a redraw.
  function ghostBtn(text, run, iconName, key) {
    const b = el("button", "ghost ac-act");
    b.type = "button";
    b.dataset.k = key || text;
    if (iconName) b.append(icon(iconName, 14));
    b.append(el("span", null, text));
    b.addEventListener("click", () => run(b));
    return b;
  }

  function smallBtn(text, run) {
    const b = el("button", "btn small", text);
    b.type = "button";
    b.dataset.k = text;
    b.addEventListener("click", () => run(b));
    return b;
  }

  // Copy from inside this window. The page's own copyText falls back to a text box on the page, and a
  // window like this one keeps the page behind it out of reach: here the text box is in the window,
  // and the button says so when nothing was copied.
  async function copyHere(text, btn) {
    let done = false;
    try {
      await navigator.clipboard.writeText(text);
      done = true;
    } catch {
      const ta = el("textarea", "ac-copy");
      ta.value = text;
      ta.tabIndex = -1;
      ta.setAttribute("aria-hidden", "true");
      els.dialog.append(ta);
      ta.select();
      try { done = document.execCommand("copy"); } catch { done = false; }
      ta.remove();
      btn.focus();
    }
    const label = btn.querySelector("span") || btn;
    if (!btn.dataset.says) btn.dataset.says = label.textContent;
    label.textContent = done ? "Copied" : "Could not copy";
    clearTimeout(btn.saysTimer);
    btn.saysTimer = setTimeout(() => { label.textContent = btn.dataset.says; }, 1600);
  }

  // A button for something the page cannot take back (a folder is only added again in the Windows folder
  // window, a project only on a card): the first click asks, the second one does it. Moving on, Escape or
  // a few seconds leave it undone.
  function sureBtn(text, run, iconName, key) {
    let timer = 0;
    const b = ghostBtn(text, () => {
      if (b.classList.contains("sure")) { calm(); run(b); return; }
      b.classList.add("sure");
      label.textContent = text + "?";
      timer = setTimeout(calm, 6000);
    }, iconName, key);
    const label = b.querySelector("span");
    const calm = () => {
      clearTimeout(timer);
      b.classList.remove("sure");
      label.textContent = text;
    };
    b.addEventListener("blur", calm);
    b.addEventListener("keydown", (e) => {
      if (e.key !== "Escape" || !b.classList.contains("sure")) return;
      e.preventDefault();  // this Escape is for the question, not for the window
      calm();
    });
    return b;
  }

  // The chat that a folder belongs to, as the way into that chat.
  function chatLink(id, title, more) {
    const b = ghostBtn(title, () => { els.dialog.close(); openChat(id); }, "chat", "chat:" + id + ":" + (more || ""));
    b.classList.add("ac-chatlink");
    b.title = "Open the chat: " + title;
    return b;
  }

  // Runs the work of a button once at a time. The button stays as it is meanwhile, so it keeps the focus.
  async function once(btn, work) {
    if (btn.getAttribute("aria-disabled") === "true") return;
    btn.setAttribute("aria-disabled", "true");
    try { await work(); } finally { btn.removeAttribute("aria-disabled"); }
  }

  const pill = (text, kind) => el("span", "ac-pill" + (kind ? " " + kind : ""), text);
  const emptyRow = (text) => el("p", "ac-empty", text);

  const FACT_ICON = { does: "check", limit: "shield", out: "out", care: "alert" };
  function factList(facts) {
    const list = el("ul", "ac-facts");
    for (const [kind, text] of facts) {
      const li = el("li", kind);
      li.append(icon(FACT_ICON[kind] || "check", 15), el("span", null, text));
      list.append(li);
    }
    return list;
  }

  // On the phone nothing can be changed here, so a switch is shown as the word it stands for.
  function stateWord(on) {
    const word = pill(on ? "On" : "Off", on ? "on" : "");
    word.classList.add("ac-state");
    return word;
  }

  // One part of a section: an icon, a title, one line, its state and its switch; under them the facts.
  // A click on the title is a click on the switch. `top`: it is the only part of its section, so its
  // name and its switch are the section's own, at the top of the window, and are not said twice.
  function block(o) {
    const remote = state.settings.remote;
    const box = el("section", "ac-block" + (o.on ? " on" : "") + (o.top ? " solo" : ""));
    if (o.find) box.dataset.find = o.find;
    const ends = [o.pill, o.sw && remote ? stateWord(o.on) : o.sw].filter(Boolean);
    if (o.top) {
      view.top = { title: o.title, ends };
      box.append(el("p", "ac-short", o.short));
    } else {
      const head = el(o.sw && !remote ? "label" : "div", "ac-head");
      const mark = el("span", "ac-icon");
      mark.append(icon(o.icon, 20));
      const words = el("span", "ac-words");
      const title = el("span", "ac-title", o.title);
      title.setAttribute("role", "heading");
      title.setAttribute("aria-level", "4");
      words.append(title, el("span", "ac-short", o.short));
      head.append(mark, words, ...ends);
      box.append(head);
    }
    if (o.facts && o.facts.length) box.append(factList(o.facts));
    if (!o.on && o.off) box.append(el("p", "ac-off", o.off));
    return box;
  }

  // A titled set of rows. The rows share one toned ground and are divided by hairlines.
  function group(title, o = {}) {
    const box = el("div", "ac-group");
    if (o.find) box.dataset.find = o.find;
    const head = el("div", "ac-group-head");
    head.append(el(o.h || "h5", "ac-group-title", title));
    if (o.count != null) head.append(el("span", "ac-count", String(o.count)));
    if (o.sub) head.append(el("span", "ac-group-sub", o.sub));
    if (o.actions && o.actions.length) {
      const acts = el("div", "ac-group-acts");
      acts.append(...o.actions);
      head.append(acts);
    }
    box.append(head);
    if (o.note) box.append(el("p", "ac-group-note", o.note));
    const list = el("div", "ac-list");
    box.append(list);
    return [box, list];
  }

  // One line of a group. `go`: the whole line is a button that opens a section.
  function row(o) {
    const line = el(o.go ? "button" : "div", "ac-row" + (o.go ? " ac-go" : "") + (o.cls ? " " + o.cls : ""));
    if (o.go) {
      line.type = "button";
      line.dataset.k = "go-" + o.name;
      line.addEventListener("click", o.go);
    }
    if (o.icon) line.append(icon(o.icon, 16));
    const words = el("span", "ac-row-words");
    const name = el("b", null, o.name);
    if (o.title) name.title = o.title;
    words.append(name);
    if (o.sub) words.append(el("span", o.ltr ? "ltr" : null, o.sub));
    line.append(words);
    if (o.tag) line.append(o.tag);
    if (o.actions && o.actions.length) {
      const acts = el("span", "ac-row-acts");
      acts.append(...o.actions);
      line.append(acts);
    }
    if (o.go) line.append(icon("chevron", 15));
    return line;
  }

  // One folder: its name, where it is, and what can be done with it. On the phone it is only shown.
  function folderRow(path, o = {}) {
    const acts = state.settings.remote ? [] : [
      ghostBtn("Open", (b) => openFolder(path, b), "open", "Open:" + path),
      ...(o.acts || []).map(([word, run, sure]) => (sure ? sureBtn : ghostBtn)(word, (b) => run(path, b), null, word + ":" + path)),
    ];
    return row({ icon: "folder", name: o.name || baseName(path) || path, sub: path, ltr: true, title: path,
      tag: o.tag, actions: acts, cls: o.chat ? "ac-linked" : "" });
  }

  // Shows the folder in Windows Explorer. The app opens only a folder that is in these settings.
  function openFolder(path, btn) {
    return once(btn, async () => {
      try {
        await api("/api/access/open-folder", { method: "POST", body: { path } });
        accessNote("");
      } catch (e) {
        accessNote(e.message, true);
      }
    });
  }

  // "12 steps in your last 9 chats": the way from a section to what the assistant did with it.
  function usedLine(section) {
    const a = view.activity, n = a && a.counts ? a.counts[section] || 0 : 0;
    if (!n) return null;
    const line = el("p", "ac-used");
    const b = el("button", "ac-link", plural(n, "step") + " in your last " + plural(a.scanned, "chat"));
    b.type = "button";
    b.dataset.k = "used-" + section;
    b.addEventListener("click", () => { view.kind = section; showTab("activity", true); });
    line.append(icon("clock", 14), b);
    return line;
  }

  // Try it: one real step, asked for by the owner here instead of by the model in a chat. It goes through
  // the same door as the model's steps (/api/tool), so every switch and limit applies. At the PC only.
  function tryBox(id, o) {
    if (state.settings.remote) return null;
    const t = view.tries[id] || (view.tries[id] = { q: "" });
    const [box, list] = group(o.title, { find: "try", note: o.note });
    const form = el("form", "ac-try-form");
    const go = el("button", "btn small", t.busy ? o.busy : o.button);
    go.type = "submit";
    go.dataset.k = "try-" + id;
    if (t.busy) go.setAttribute("aria-disabled", "true");
    if (o.placeholder) {
      const input = el("input", "ac-input");
      input.id = "tryText-" + id;
      input.type = "text";
      input.autocomplete = "off";
      input.maxLength = 200;
      input.placeholder = o.placeholder;
      input.setAttribute("aria-label", o.placeholder);
      input.value = t.q;
      input.addEventListener("input", () => { t.q = input.value; go.disabled = !t.q.trim(); });
      go.disabled = !t.q.trim();
      form.append(input);
    }
    form.append(go);
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      if (!t.busy && !go.disabled) runTry(id, o);
    });
    const failed = !t.busy && t.text != null && !t.ok;
    const said = el("p", "ac-try-said" + (failed ? " bad" : ""),
      t.busy ? o.busy : t.text == null ? "" : t.ok ? o.got : t.label || "It did not work.");
    said.setAttribute("role", "status");
    said.hidden = !said.textContent;
    const out = el("div", "ac-try-out");
    out.append(said);
    if (!t.busy && t.ok && t.text) {
      const pre = el("pre", "step-pre", clip(t.text, 6000));
      pre.tabIndex = 0;  // it scrolls, so the keyboard must reach it
      pre.setAttribute("aria-label", "The result");
      const acts = el("div", "ac-try-acts");
      acts.append(ghostBtn("Copy", (b) => copyHere(t.text, b), "copy", "copy-" + id),
        ghostBtn("Clear", () => { delete view.tries[id]; renderAccess(); }, "close", "clear-" + id));
      out.append(pre, acts);
    }
    list.replaceWith(form, out);
    return box;
  }

  async function runTry(id, o) {
    const t = view.tries[id];
    Object.assign(t, { busy: true, text: null });
    renderAccess();
    let res;
    try {
      res = await api("/api/tool", { method: "POST", body: { name: o.tool, arguments: o.args(t.q.trim()), messages: [] } });
    } catch (e) {
      res = { ok: false, content: e.message, label: "The app did not answer. Try again." };
    }
    Object.assign(t, { busy: false, ok: res.ok !== false, text: String(res.content || ""), label: String(res.label || "") });
    renderAccess();
  }

  // One step the assistant took, as its chat shows it. `sub`: the chat it was in.
  function didRow(st, sub) {
    const refused = !st.ok && /^Refused/.test(st.label);
    return row({
      icon: refused ? "shield" : st.section === "skills" ? "steps" : TOOL_ICON[st.tool] || "file",
      name: st.label, sub, cls: "ac-step" + (refused ? " refused" : ""),
      tag: st.ok || refused ? null : pill("Didn't work", "bad"),
    });
  }

  // ---- the sections

  // What a tile of the Overview says while its kind is on: [the words, whether it needs the owner's eye].
  // `brief`: the few words next to the switch in its own section, or null when the switch says it all.
  function libraryFact(st) {
    if (!st) return ["Checking", false];
    if (st.state === "working") return ["Reading your documents", false];
    if (st.state === "error") return ["The library could not be updated", true];
    return st.passages ? [st.passages.toLocaleString() + " passages from " + plural(st.files, "document"), false]
      : ["The library is empty", true];
  }
  function gmailFact(st) {
    if (!st) return ["Checking", false];
    return st.connected ? [st.email || "Connected", false] : ["Not connected yet", true];
  }
  function tileFact(key, s, brief) {
    if (key === "read") return s.folders.length ? [plural(s.folders.length, "folder"), false] : ["No folder yet", true];
    if (key === "skills") {
      const list = s.skill_list || [];
      return list.length ? [list.filter((x) => x.on).length + " of " + list.length + (brief ? " on" : " skills on"), false]
        : ["No skills on this PC", true];
    }
    if (brief) return key === "commands" ? ["Asks first", false] : null;  // the switch itself says on or off
    if (key === "write") return ["Saves in " + (baseName(s.work_folder) || s.work_folder), false];
    if (key === "web") return [s.access.write ? "Search, pages and downloads" : "Search and pages", false];
    if (key === "commands") {
      const n = Object.keys(s.project_allow || {}).length, m = (s.chat_allow || []).length;
      const free = [n ? plural(n, "project") : "", m ? plural(m, "chat") : ""].filter(Boolean).join(" and ");
      return [free ? "Asks first, except in " + free : "Asks before each command", false];
    }
    return key === "documents" ? libraryFact(view.facts.library) : gmailFact(view.facts.gmail);
  }

  // The head of one kind of access: its switch and its facts.
  function accessBlock(key) {
    const item = byKey(key), s = state.settings, on = !!s.access[key];
    const facts = key === "read" && !s.pdf ? [...item.facts, ["care", "PDF files cannot be read yet."]] : item.facts;
    const fact = on ? tileFact(key, s, true) : null;
    return block({
      icon: item.icon, title: item.title, short: item.short, facts, on, off: item.off, find: key,
      top: ACCESS_TABS.find((t) => t.id === item.tab).keys.length === 1,
      pill: fact ? pill(fact[0], fact[1] ? "warn" : "on") : null,
      sw: makeSwitch(on, item.title, (value) => changeSettings({ access: { [key]: value } })),
    });
  }

  function filesPanel(panel, s) {
    const read = accessBlock("read");
    if (s.access.read) {
      const [box, list] = group("Folders it may read", {
        find: "folders", count: s.folders.length,
        actions: s.remote ? [] : [smallBtn("Add folder", (b) => pickFolder("read", b))],
      });
      for (const path of s.folders) {
        list.append(folderRow(path, { acts: [["Remove", (p) => changeSettings({ remove_folder: p }), true]] }));
      }
      if (!s.folders.length) list.append(emptyRow("No folder yet. Add one so the assistant has something to read."));
      read.append(box);
      // each chat's own folders, in one place: nowhere else shows them all
      const given = Object.entries(s.chat_folders || {}).flatMap(([chat, dirs]) => dirs.map((path) => [chat, path]));
      if (given.length) {
        const [more, rows] = group("Folders given to one chat", {
          find: "chatfolders", count: given.length,
          note: "Given with the folder button next to the message box. Only that chat uses them.",
        });
        for (const [chat, path] of given) {
          const title = chatTitle(chat);
          rows.append(folderRow(path, {
            chat: true, tag: title ? chatLink(chat, title, path) : el("span", "ac-gone", "A chat that is gone"),
            acts: [["Remove", (p) => changeSettings({ remove_chat_folder: { chat, path: p } }), true]],
          }));
        }
        read.append(more);
      }
    }
    const write = accessBlock("write");
    if (s.access.write) {
      const [box, list] = group("Work folder", { find: "work" });
      list.append(folderRow(s.work_folder, { acts: [["Change", (_, b) => pickFolder("work", b)]] }));
      // downloads need the web as well (spec 013); they land in Downloads inside the folder it saves in
      if (s.access.web) list.append(folderRow(s.work_folder.replace(/[\\/]+$/, "") + "\\Downloads", { name: "Downloads" }));
      write.append(box);
    }
    panel.append(read, write);
  }

  function documentsPanel(panel, s) {
    const b = accessBlock("documents");
    if (s.access.documents) {
      b.append(libraryBox(s));
      const t = tryBox("documents", {
        title: "Try a search", placeholder: "Words to look for in your documents", button: "Search", busy: "Searching",
        tool: "search_documents", args: (q) => ({ query: q }), got: "What the assistant gets back:",
        note: "The search runs on this PC. Nothing is sent anywhere.",
      });
      if (t) b.append(t);
    }
    panel.append(b);
  }

  function webPanel(panel, s) {
    const b = accessBlock("web");
    if (s.access.web) {
      const t = tryBox("web", {
        title: "Try a search", placeholder: "Words to search the web for", button: "Search", busy: "Searching",
        tool: "web_search", args: (q) => ({ query: q }), got: "What the assistant gets back:",
        note: "Your words go to the search service when you click Search, not before.",
      });
      if (t) b.append(t);
    }
    panel.append(b);
  }

  function commandsPanel(panel, s) {
    const b = accessBlock("commands");
    // Spec 016: project folders where some steps run without a card, each with a way to stop it.
    const kinds = { commands: "commands", downloads: "downloads", web: "web steps" };
    const allowed = Object.entries(s.project_allow || {});
    const [projects, rows] = group("Projects that run without asking", {
      find: "projects", count: allowed.length,
      note: "Set with Allow for this project on a card. Dangerous commands are still refused, and the phone always asks.",
    });
    for (const [path, list] of allowed) {
      rows.append(folderRow(path, {
        tag: pill(list.map((k) => kinds[k] || k).join(", ")),
        acts: [["Stop allowing", (p) => changeSettings({ remove_project_allow: p }), true]],
      }));
    }
    if (!allowed.length) rows.append(emptyRow("None yet."));
    // Spec 018: chats whose mode, next to the message box, is "Allow in this chat".
    const free = s.chat_allow || [];
    const [chats, chatRows] = group("Chats that run without asking", {
      find: "chats", count: free.length,
      note: "Set with Allow in this chat, next to the message box. Dangerous commands are still refused.",
    });
    for (const id of free) {
      const title = chatTitle(id);
      chatRows.append(row({
        icon: "chat", name: title || "A chat that is gone",
        sub: "Its commands, downloads and web steps run without asking.",
        actions: s.remote ? [] : [
          ...(title ? [ghostBtn("Open chat", () => { els.dialog.close(); openChat(id); }, null, "openchat:" + id)] : []),
          ghostBtn("Ask first again", () => changeSettings({ chat_allow: { chat: id, on: false } }), null, "ask:" + id),
        ],
      }));
    }
    if (!free.length) chatRows.append(emptyRow("None. Every chat asks first."));
    b.append(projects, chats);
    if (s.access.commands) {
      const t = tryBox("pc", {
        title: "This PC's details", button: "Show this PC's details", busy: "Reading this PC",
        tool: "pc_info", args: () => ({}), got: "What the assistant gets when it asks about this PC:",
        note: "Windows, processor, memory, graphics cards and free space. Read by the app itself, so no command card is needed.",
      });
      if (t) b.append(t);
    }
    panel.append(b);
  }

  function mailPanel(panel, s) {
    const b = accessBlock("mail");
    if (s.access.mail) b.append(gmailBox());
    panel.append(b);
  }

  function skillsPanel(panel, s) {
    const b = accessBlock("skills");
    if (s.access.skills) b.append(skillsBox(s));
    panel.append(b);
  }

  function privacyPanel(panel, s) {
    // Not a kind of access but a protection: files and the web never meet in one chat.
    const title = "Keep my files away from the web and the cloud";
    const on = s.keep_private !== false;
    const sw = makeSwitch(on, title, (value) => {
      if (value) { changeSettings({ keep_private: true }); return; }
      // Turning a protection off is asked once more, in words, before it happens.
      sw.checked = true;
      if (b.querySelector(".confirm")) return;
      const box = el("div", "confirm");
      box.setAttribute("role", "alert");
      const off = el("button", "btn small risky", "Turn it off");
      off.type = "button";
      const keep = el("button", "btn small", "Keep it on");
      keep.type = "button";
      off.addEventListener("click", () => changeSettings({ keep_private: false }));
      keep.addEventListener("click", () => { box.remove(); sw.focus(); });
      const actions = el("div", "approval-actions");
      actions.append(keep, off);
      box.append(el("p", null, "Turn it off? Then one chat can read your documents and use the web, and a web page could talk the assistant into sending them out."), actions);
      b.prepend(box);
      keep.focus();
    });
    const b = block({
      icon: "shield", title, on, sw, find: "private", top: true, pill: on ? null : pill("Protection off", "warn"),
      short: "A chat that read your files asks you before each web step. A chat that used the web cannot read your files.",
      facts: [["limit", "This stops a web page from talking the assistant into sending your documents out."],
        ["limit", "The cloud model never gets a chat that holds your files, an attachment or the result of a command."],
        ["does", "For both, use two chats."]],
    });

    // which side the open chat is on, in the words of the line next to the message box
    const side = chatSide(), has = !!(state.chat && state.chat.messages.length);
    const where = !on ? "The protection is off, so one chat can read your documents and use the web."
      : !has ? "It is still empty, so it can go either way."
      : side.files ? "This chat has read your files, so each web step shows you exactly what it would send and waits for you to allow it."
      : side.web ? "This chat has used the web, so it cannot read your files. For your files, start a new chat."
      : "It has not used your files or the web yet, so it can go either way.";
    const [chatBox, chatRows] = group("The open chat", { find: "thischat" });
    chatRows.append(row({ icon: "chat", name: has ? state.chat.title || "New chat" : "A new chat", sub: where }));
    b.append(chatBox);

    // what goes out of this PC, and where to: only what the sections themselves say
    const outs = [
      ["globe", "Web search", "Your search words go to a search service (Firecrawl, or DuckDuckGo if that fails).", s.access.web, "web", "web"],
      ["file", "Web pages", "The pages it opens are fetched from their sites.", s.access.web, "web", "web"],
      ["mail", "Gmail", "Your mail is read from Google with your own sign-in, by the model on this PC.", s.access.mail, "mail", "mail"],
      ["phone", "Phone", "It goes through your private Tailscale network. The app is never on the public internet.", (s.phone || {}).on, "phone", "phone"],
    ];
    if (cloudName(s)) {
      outs.splice(2, 0, ["cloud", "Cloud model", "A chat you give to Cloud is answered on Ollama's servers.", s.cloud_on !== false, "phone", "cloud"]);
    }
    outs.splice(cloudName(s) ? 3 : 2, 0, ["cloud", "Free cloud help", "A question you send from its card goes to a free "
      + "cloud service. Only in the chats where you turn it on.", poolOn(), "phone", "pool"]);  // spec 032
    const [outBox, outRows] = group("What goes out of this PC", { find: "out" });
    for (const [mark, name, text, live, tab, part] of outs) {
      outRows.append(row({ icon: mark, name, sub: text, tag: pill(live ? "On" : "Off", live ? "on" : ""),
        go: () => showTab(tab, true, part) }));
    }
    b.append(outBox);
    panel.append(b);
  }

  function phonePanel(panel, s) {
    if (s.remote) panel.append(el("p", "ac-plain", "The phone settings are changed at the PC."));
    else panel.append(phoneRow(s));
    const cloud = cloudRow(s);
    if (cloud) panel.append(cloud);
    panel.append(poolRow(s));  // spec 032
  }

  // ---- spec 034: what the assistant learned on this PC (learned.py): rules from corrections, and solved examples
  let learnedAsk = 0;
  async function loadLearned() {
    const mine = ++learnedAsk;
    let got = null;
    try { got = await api("/api/learned"); } catch { /* said in the section */ }
    if (mine !== learnedAsk) return;
    view.learned = got && Array.isArray(got.lessons) ? got : { failed: true, lessons: [], examples: [], most: {} };
    renderAccess();
  }

  async function changeLearned(body, said, after) {
    accessNote("");
    try {
      view.learned = await api("/api/learned", { method: "POST", body });
    } catch (e) {
      accessNote(e.message, true);
      return;
    }
    if (after) after();
    renderAccess();
    accessNote(said);
  }

  function ruleField(r) {
    const most = (view.learned.most || {}).rule || 300;
    const line = el("div", "ac-row ac-rule-edit");
    const field = el("input", "rule-field");
    field.type = "text";
    field.maxLength = most;
    field.value = r ? r.text : view.ruleDraft;
    field.placeholder = r ? "" : "A new rule, e.g. Answer shop owners in Arabic";
    field.setAttribute("aria-label", r ? "Change the rule" : "A new rule");
    field.dataset.k = r ? "rule:" + r.id : "rule:new";
    field.dir = "auto";
    if (!r) field.addEventListener("input", () => { view.ruleDraft = field.value; });
    const save = ghostBtn(r ? "Save" : "Add", (b) => once(b, async () => {
      const text = field.value.trim();
      if (!text) { field.focus(); return; }
      await changeLearned(r ? { do: "edit_lesson", id: r.id, text } : { do: "add_lesson", text },
        r ? "Rule changed." : "Rule added. It is read from the next message on.",
        () => { if (r) view.editing = ""; else view.ruleDraft = ""; });
    }), r ? "check" : "plus", r ? "saveRule:" + r.id : "addRule");
    const acts = el("span", "ac-row-acts");
    acts.append(save);
    if (r) acts.append(ghostBtn("Cancel", () => { view.editing = ""; renderAccess(); }, null, "cancelRule:" + r.id));
    field.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); save.click(); }
      else if (e.key === "Escape" && r) { e.preventDefault(); view.editing = ""; renderAccess(); }
    });
    line.append(field, acts);
    return line;
  }

  function learnedPanel(panel, s) {
    const got = view.learned;
    if (!got) {
      panel.append(el("p", "ac-plain", "Reading what it learned."));
      loadLearned();
      return;
    }
    if (got.failed) panel.append(el("p", "ac-plain", "What it learned could not be read just now."));
    const remote = !!s.remote, most = got.most || {};
    const rules = got.lessons || [], examples = got.examples || [];
    const b = block({
      icon: "pen", title: "Rules it follows", on: rules.length > 0, find: "rules",
      short: rules.length ? plural(rules.length, "rule") + ", read before every answer in every chat." : "No rules yet.",
      facts: [["does", "When you correct the assistant, it can offer to save a rule. You see the exact words and decide."],
        ["limit", "Only the models on this PC read them. The cloud model and free cloud help never get them."],
        ["does", "At most " + (most.lessons || 40) + " rules of " + (most.rule || 300) + " characters each."]],
    });
    const [box, list] = group("Saved rules", { find: "rulelist", count: rules.length,
      note: remote ? "Rules are added and changed at the PC." : "" });
    for (const r of rules) {
      if (!remote && view.editing === r.id) { list.append(ruleField(r)); continue; }
      list.append(row({ icon: "check", name: r.text, cls: "ac-rule", actions: remote ? [] : [
        ghostBtn("Change", () => { view.editing = r.id; renderAccess(); $("accessPanel")?.querySelector('[data-k="rule:' + r.id + '"]')?.focus(); }, null, "edit:" + r.id),
        sureBtn("Remove", () => changeLearned({ do: "remove_lesson", id: r.id }, "Rule removed."), null, "remove:" + r.id)] }));
    }
    if (!rules.length && remote) list.append(emptyRow("No rules yet."));
    if (!remote) list.append(ruleField(null));
    b.append(box);
    panel.append(b);

    const e = block({
      icon: "book", title: "Solved examples", on: examples.length > 0, find: "examples",
      short: examples.length ? plural(examples.length, "example") + " the models on this PC can look up before a hard task."
        : "None yet.",
      facts: [["does", "Kept here: answers from free cloud help to questions you sent, and answers you keep with Keep as example."],
        ["does", "Before a hard task, a model on this PC can look up the closest ones and follow their method."],
        ["limit", "An example from a chat that read your files is never given to a chat that used the web."]],
    });
    const [ebox, elist] = group("Kept examples", { find: "examplelist", count: examples.length });
    for (const x of examples.slice(0, 50)) {
      const who = x.source === "free" ? "Free cloud help" + (x.who ? ": " + x.who : "") : "You kept it" + (x.who ? " · " + x.who : "");
      elist.append(row({ icon: x.source === "free" ? "cloud" : "check", name: x.question,
        sub: who + (x.created ? " · " + whenShort(x.created) : ""), tag: x.private ? pill("From your files") : null,
        actions: remote ? [] : [sureBtn("Remove", () => changeLearned({ do: "remove_example", id: x.id }, "Example removed."), null, "rmx:" + x.id)] }));
    }
    if (examples.length > 50) elist.append(emptyRow("The newest 50 are shown."));
    if (!examples.length) elist.append(emptyRow("None yet. Use Keep as example under an answer you liked."));
    e.append(ebox);
    panel.append(e);
  }

  // ---- Activity: the steps the assistant took, from the saved chats (access_center.activity)
  let activityAsk = 0;
  async function loadActivity() {
    const mine = ++activityAsk;
    let got = null;
    try { got = await api("/api/access/activity"); } catch { /* said in the section */ }
    if (mine !== activityAsk) return;
    view.activity = got && Array.isArray(got.chats) ? got : { failed: true, chats: [], counts: {} };
    renderAccess();
  }

  function activityPanel(panel) {
    const a = view.activity;
    const top = el("div", "ac-lead");
    top.append(el("p", null, "The steps the assistant took with its access, read from your saved chats."),
      ghostBtn("Refresh", (b) => once(b, loadActivity), "retry"));
    panel.append(top);
    if (!a) { panel.append(emptyRow("Reading your chats")); return; }
    if (a.failed) { panel.append(emptyRow("The steps could not be read. Press Refresh to try again.")); return; }
    const all = a.chats.flatMap((c) => c.steps);
    if (!all.length) {
      panel.append(emptyRow("Nothing yet. When the assistant uses its access in a chat, each step shows here."));
      return;
    }
    const kinds = ACCESS_TABS.filter((t) => t.keys && (t.id === view.kind || all.some((st) => st.section === t.id)));
    if (view.kind !== "all" && !kinds.some((t) => t.id === view.kind)) view.kind = "all";
    const chips = el("div", "ac-chips");
    chips.setAttribute("role", "group");
    chips.setAttribute("aria-label", "Which steps to show");
    const chip = (id, name, n) => {
      const b = el("button", "ac-chip", name);
      b.type = "button";
      b.dataset.k = "kind-" + id;
      b.setAttribute("aria-pressed", view.kind === id ? "true" : "false");
      b.append(el("span", null, n.toLocaleString()));
      b.addEventListener("click", () => { view.kind = id; renderAccess(); });
      chips.append(b);
    };
    chip("all", "All", all.length);
    for (const t of kinds) chip(t.id, t.name, all.filter((st) => st.section === t.id).length);
    panel.append(chips);

    let shown = 0;
    for (const c of a.chats) {
      const steps = c.steps.filter((st) => view.kind === "all" || st.section === view.kind);
      if (!steps.length) continue;
      shown += steps.length;
      const [box, list] = group(c.title || "New chat", {
        h: "h4", sub: new Date(c.updated).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }),
        actions: [ghostBtn("Open chat", () => { els.dialog.close(); openChat(c.id); }, "chat", "openchat:" + c.id)],
      });
      box.classList.add("ac-chat");
      for (const st of steps) list.append(didRow(st));
      panel.append(box);
    }
    const total = view.kind === "all" ? Object.values(a.counts).reduce((x, y) => x + y, 0) : a.counts[view.kind] || 0;
    if (!shown) panel.append(emptyRow("These steps are older than the newest " + a.steps + ". They are in their chats."));
    panel.append(el("p", "ac-foot", shown && total > shown
      ? "The newest " + shown + " of " + plural(total, "step") + " in your last " + plural(a.scanned, "chat") + ". Older ones are in their chats."
      : plural(total, "step") + " in your last " + plural(a.scanned, "chat") + "."));
  }

  // ---- Overview: every kind of access as a tile, and several switches at once
  function tile(o) {
    const box = el("div", "ac-tile" + (o.on ? " on" : "") + (o.warn ? " warn" : ""));
    const go = el("button", "ac-tile-open");
    go.type = "button";
    go.dataset.k = "tile-" + o.name;
    const mark = el("span", "ac-icon");
    mark.append(icon(o.icon, 18));
    const words = el("span", "ac-tile-words");
    const fact = el("span", "ac-tile-fact", o.fact);
    if (o.factId) fact.id = o.factId;
    words.append(el("b", null, o.name), fact);
    go.append(mark, words);
    go.addEventListener("click", () => showTab(o.tab, true, o.mark));
    box.append(go);
    box.append(state.settings.remote ? stateWord(o.on) : o.sw);
    return box;
  }

  function quickBox(s) {
    const now = QUICK.find((q) => ACCESS.every((a) => !!s.access[a.key] === q.on.includes(a.key)));
    const box = el("div", "ac-quick");
    box.dataset.find = "quick";
    const seg = el("div", "ac-seg");
    seg.setAttribute("role", "group");
    seg.setAttribute("aria-label", "Quick set");
    for (const q of QUICK) {
      const b = el("button", null, q.name);
      b.type = "button";
      b.dataset.k = "quick-" + q.name;
      b.setAttribute("aria-pressed", q === now ? "true" : "false");
      b.title = q.text;
      b.addEventListener("click", () => quickSet(q));
      seg.append(b);
    }
    const count = ACCESS.filter((a) => s.access[a.key]).length;
    const words = el("div", "ac-quick-words");
    words.append(el("b", null, "Quick set"),
      el("span", null, now ? now.text : "Your own mix: " + count + " of " + ACCESS.length + " kinds on."));
    box.append(words, seg);
    return box;
  }

  async function quickSet(q) {
    // only the switches that change are sent: the app looks through the library again each time it is
    // told about the documents switch
    const before = {}, access = {};
    for (const a of ACCESS) {
      const was = !!state.settings.access[a.key], on = q.on.includes(a.key);
      if (was !== on) { before[a.key] = was; access[a.key] = on; }
    }
    const keys = Object.keys(access);
    if (!keys.length) return;
    await changeSettings({ access });
    if (keys.every((k) => !!state.settings.access[k] === access[k])) {
      snack("Set to " + q.name + ".", "Undo", () => changeSettings({ access: before }));
    }
  }

  function overviewPanel(panel, s) {
    if (!ACCESS.some((a) => s.access[a.key])) {
      panel.append(el("p", "ac-intro", "What the assistant may do on this PC. Everything is off until you turn it on."));
    }
    if (!s.remote) panel.append(quickBox(s));
    const tiles = el("div", "ac-tiles");
    for (const item of TILES.map(byKey)) {
      const on = !!s.access[item.key];
      const [fact, warn] = on ? tileFact(item.key, s) : ["Off", false];
      tiles.append(tile({
        icon: item.icon, name: item.title, fact, warn, on, tab: item.tab, factId: "fact-" + item.key,
        sw: makeSwitch(on, item.title, (value) => changeSettings({ access: { [item.key]: value } })),
      }));
    }
    panel.append(tiles);

    // these open a section; they are lines with a state, not tiles with a switch
    const [reach, list] = group("Protection and reach", { h: "h4" });
    const kept = s.keep_private !== false, phone = s.phone || {}, cloud = s.cloud_on !== false;
    list.append(row({
      icon: "shield", name: "Privacy", tag: pill(kept ? "On" : "Off", kept ? "on" : "warn"),
      sub: kept ? "Files are kept away from the web and the cloud." : "Files and the web can mix in one chat.",
      go: () => showTab("privacy", true),
    }));
    list.append(row({
      icon: "phone", name: "Phone", tag: pill(phone.on ? "On" : "Off", phone.on ? "on" : ""),
      sub: !phone.on ? "Open this app on your iPhone. This PC must be on."
        : phone.host ? "https://" + phone.host : "Not set up on this PC yet.",
      ltr: !!(phone.on && phone.host), go: () => showTab("phone", true, "phone"),
    }));
    if (cloudName(s)) {
      list.append(row({
        icon: "cloud", name: "Cloud model", tag: pill(cloud ? "On" : "Off", cloud ? "on" : ""),
        sub: cloud ? cloudName(s) : "Adds Cloud to the model list for hard questions. Paid per answer.",
        go: () => showTab("phone", true, "cloud"),
      }));
    }
    panel.append(reach);

    const a = view.activity;
    const last = a ? a.chats.flatMap((c) => c.steps.map((st) => [st, c.title])).slice(0, 4) : [];
    if (last.length) {
      const [lately, rows] = group("Lately", {
        h: "h4", find: "lately",
        actions: [ghostBtn("All activity", () => { view.kind = "all"; showTab("activity", true); }, "clock")],
      });
      for (const [st, title] of last) rows.append(didRow(st, title || "New chat"));
      panel.append(lately);
    }
  }

  // The live facts on the Overview tiles (the library, the Gmail account) are filled in after it is drawn.
  let factsAsk = 0, factsTimer = 0;
  async function refreshFacts() {
    clearTimeout(factsTimer);
    const s = state.settings;
    const library = s.access.documents && !!$("fact-documents"), gmail = s.access.mail && !!$("fact-mail");
    if (!els.dialog.open || !(library || gmail)) return;
    const mine = ++factsAsk, got = {};
    await Promise.all([
      library ? api("/api/documents/status").then((r) => { got.library = r; }, () => {}) : null,
      gmail ? api("/api/gmail/status").then((r) => { got.gmail = r; }, () => {}) : null,
    ]);
    if (mine !== factsAsk) return;
    Object.assign(view.facts, got);
    const put = (id, fact) => {
      const node = $(id);
      if (!node) return;
      node.textContent = fact[0];
      node.closest(".ac-tile").classList.toggle("warn", fact[1]);
    };
    if (got.library) put("fact-documents", libraryFact(got.library));
    if (got.gmail) put("fact-mail", gmailFact(got.gmail));
    if (got.library && got.library.state === "working") factsTimer = setTimeout(refreshFacts, 2500);
  }

  // ---- the window itself
  const PANELS = {
    overview: overviewPanel, files: filesPanel, documents: documentsPanel, web: webPanel, commands: commandsPanel,
    mail: mailPanel, skills: skillsPanel, privacy: privacyPanel, phone: phonePanel, activity: activityPanel,
    learned: learnedPanel,
  };

  // A bar at the foot of the window that says what was just done and offers to take it back.
  // (The page's own toast is drawn under a window like this one.)
  let snackTimer = 0;
  function hideSnack() {
    clearTimeout(snackTimer);
    const bar = $("accessSnack");
    if (bar) bar.hidden = true;
  }
  function snack(text, label, run) {
    const bar = $("accessSnack");
    if (!bar || !els.dialog.open) return;
    clearTimeout(snackTimer);
    const b = el("button", "ghost", label);
    b.type = "button";
    b.addEventListener("click", async () => { hideSnack(); await run(); });
    bar.replaceChildren(el("span", null, text), b);
    bar.hidden = false;
    snackTimer = setTimeout(hideSnack, 9000);
  }
  els.dialog.addEventListener("close", hideSnack);

  // Points at the part of the open section that the find box led to (`alt`: when that part is not shown).
  function flash(mark, alt) {
    const part = (m) => (m ? els.accessList.querySelector('[data-find="' + m + '"]') : null);
    const node = part(mark) || part(alt);
    if (!node) return;
    node.scrollIntoView({ block: "nearest" });
    node.classList.remove("found");
    void node.offsetWidth;  // so the mark starts again when the same part is found twice
    node.classList.add("found");
    setTimeout(() => node.classList.remove("found"), 1700);
  }

  function showTab(id, focus, mark, alt) {
    state.accessTab = id;
    renderAccess();
    if (focus) $("accessTab-" + id)?.focus();
    flash(mark, alt);
  }

  // The list of sections, or what the find box found.
  function drawNavList() {
    const list = $("accessTabs");
    const s = state.settings, tab = currentTab();
    const words = view.find.trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (words.length) {
      const hits = FIND.filter(([name, id, mark, more]) => {
        if (mark === "cloud" && !cloudName(s)) return false;
        const hay = (name + " " + more + " " + ACCESS_TABS.find((t) => t.id === id).name).toLowerCase();
        return words.every((w) => hay.includes(w));
      });
      list.removeAttribute("role");
      list.removeAttribute("aria-orientation");
      list.setAttribute("aria-label", "Settings found");
      list.replaceChildren(...hits.map(([name, id, mark, , alt]) => {
        const b = el("button", "access-hit");
        b.type = "button";
        b.append(el("b", null, name), el("span", null, "In " + ACCESS_TABS.find((t) => t.id === id).name));
        b.addEventListener("click", () => {
          view.find = $("accessFind").value = "";
          showTab(id, true, mark, alt);
        });
        return b;
      }));
      if (!hits.length) list.append(el("p", "access-nohit", "Nothing by that name. Try another word."));
      return;
    }
    const place = [list.scrollLeft, list.scrollTop];
    list.setAttribute("role", "tablist");
    list.setAttribute("aria-orientation", "vertical");
    list.setAttribute("aria-label", "Sections");
    list.replaceChildren();
    ACCESS_TABS.forEach((t, i) => {
      if (t.group) {
        const cap = el("div", "access-group", t.group);
        cap.setAttribute("role", "presentation");
        list.append(cap);
      }
      const b = el("button", "access-tab");
      b.type = "button";
      b.id = "accessTab-" + t.id;
      b.setAttribute("role", "tab");
      b.setAttribute("aria-selected", t === tab ? "true" : "false");
      b.setAttribute("aria-controls", "accessPanel");
      b.tabIndex = t === tab ? 0 : -1;
      const st = tabState(t, s);
      b.append(icon(t.icon, 17), el("b", null, t.name));
      if (st) b.append(el("span", "access-tab-state" + (st === "Off" ? "" : " on"), st));
      b.addEventListener("click", () => showTab(t.id, true));
      b.addEventListener("keydown", (e) => {
        const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
        const to = e.key === "Home" ? 0 : e.key === "End" ? ACCESS_TABS.length - 1
          : step ? (i + step + ACCESS_TABS.length) % ACCESS_TABS.length : -1;
        if (to < 0) return;
        e.preventDefault();
        showTab(ACCESS_TABS[to].id, true);
      });
      list.append(b);
    });
    [list.scrollLeft, list.scrollTop] = place;
    $("accessTab-" + tab.id).scrollIntoView({ block: "nearest", inline: "nearest" });  // on a phone they are a row
  }

  function drawNav() {
    const nav = $("accessNav");
    if (!$("accessFind")) {
      const find = el("div", "access-find");
      const input = el("input");
      input.id = "accessFind";
      input.type = "text";
      input.autocomplete = "off";
      input.spellcheck = false;
      input.placeholder = "Find a setting";
      input.setAttribute("aria-label", "Find a setting");
      input.addEventListener("input", () => { view.find = input.value; drawNavList(); });
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          nav.querySelector(".access-hit")?.click();
        } else if (e.key === "ArrowDown") {
          e.preventDefault();
          nav.querySelector('.access-hit, .access-tab[tabindex="0"]')?.focus();
        } else if (e.key === "Escape" && input.value) {  // the first Escape empties the box; the next closes the window
          e.preventDefault();
          view.find = input.value = "";
          drawNavList();
        }
      });
      find.append(icon("search", 15), input);
      const list = el("div", "access-tabs");
      list.id = "accessTabs";
      // in what the find box found, the arrow keys move from one line to the next
      list.addEventListener("keydown", (e) => {
        if (!e.target.classList.contains("access-hit") || (e.key !== "ArrowDown" && e.key !== "ArrowUp")) return;
        e.preventDefault();
        const next = e.key === "ArrowDown" ? e.target.nextElementSibling : e.target.previousElementSibling;
        (next || input).focus();
      });
      nav.replaceChildren(find, list);
    }
    if ($("accessFind").value !== view.find) $("accessFind").value = view.find;
    drawNavList();
  }

  // What can take the focus back after the window is drawn again.
  function focusKey(node) {
    if (!node || node === els.dialog || !els.dialog.contains(node)) return "";
    if (node.id) return "#" + CSS.escape(node.id);
    if (node.dataset.k) return '[data-k="' + CSS.escape(node.dataset.k) + '"]';
    const label = node.getAttribute("aria-label");
    return label ? '[aria-label="' + CSS.escape(label) + '"]' : "";
  }

  function renderAccess() {
    if (!els.dialog.open) return;  // it is drawn when it opens (openAccess)
    const s = state.settings, tab = currentTab();
    const active = document.activeElement;
    const inside = active !== els.dialog && els.dialog.contains(active), had = focusKey(active);
    const old = $("accessPanel"), same = view.lastTab === tab.id;
    const scroll = old && same ? old.scrollTop : 0;
    const count = ACCESS.filter((a) => s.access[a.key]).length;
    els.accessLead.textContent = count ? count + " of " + ACCESS.length + " kinds on" : "Everything is off";
    drawNav();

    const panel = el("div", "access-panel" + (same ? "" : " enter"));  // it arrives softly, a redraw does not
    panel.id = "accessPanel";
    panel.setAttribute("role", "tabpanel");
    panel.setAttribute("aria-label", tab.name);
    view.top = null;
    PANELS[tab.id](panel, s);
    const where = $("accessWhere"), top = view.top;
    where.textContent = top ? top.title : tab.name;
    while (where.nextSibling) where.nextSibling.remove();
    where.parentElement.classList.toggle("solo", !!top);
    if (top) where.parentElement.append(...top.ends);
    panel.classList.toggle("solo", !!top);
    if (tab.keys) {
      const used = usedLine(tab.id);
      if (used) panel.append(used);
    }
    els.accessList.replaceChildren(panel);
    panel.scrollTop = scroll;
    view.lastTab = tab.id;
    if (s.remote) accessNote("You are on your phone. What the assistant may do can only be changed at the PC.");
    if (inside && !els.dialog.contains(document.activeElement)) {
      // the control that had the focus was drawn again: give it back, or keep the focus in the window
      ((had && els.dialog.querySelector(had)) || $("accessTab-" + tab.id) || $("accessClose")).focus();
    }
    refreshLibrary();
    refreshCloud();
    refreshGmail();
    refreshFacts();
  }

  // ---- spec 019: Gmail, read only. The owner signs in at Google in their own browser tab.
  function gmailBox() {
    const [box, list] = group("Your Google account");
    const wrap = el("div", "ac-status");
    const line = el("p", "library-status", "Checking Gmail");
    line.id = "gmailStatus";
    line.setAttribute("role", "status");
    const actions = el("div", "library-actions");
    actions.id = "gmailActions";
    wrap.append(line, actions);
    list.replaceWith(wrap);
    return box;
  }

  let gmailTimer = 0;
  async function refreshGmail() {
    clearTimeout(gmailTimer);
    const line = $("gmailStatus"), actions = $("gmailActions");
    if (!line || !actions || !els.dialog.open) return;
    let st = null;
    try { st = await api("/api/gmail/status"); } catch { /* shown below */ }
    if (!$("gmailStatus")) return;  // the window was redrawn meanwhile
    actions.replaceChildren();
    const button = (text, cls, run) => {
      const b = el("button", cls, text);
      b.type = "button";
      b.addEventListener("click", run);
      actions.append(b);
      return b;
    };
    if (!st) { line.textContent = "The app did not answer. Close this window and open it again."; return; }
    if (st.connected) {
      line.textContent = "Connected, read only" + (st.email ? ": " + st.email : "") + ".";
      if (!state.settings.remote) button("Disconnect", "ghost", async () => {
        await api("/api/gmail/disconnect", { method: "POST", body: {} });
        refreshGmail();
      });
      return;
    }
    if (state.settings.remote) { line.textContent = "Gmail is not connected. That is done at the PC."; return; }
    if (!st.client) {
      line.textContent = "One-time setup is still needed: the app registration file from Google is not here yet. It goes in: " + st.client_file;
      button("Check again", "btn small", refreshGmail);
      return;
    }
    line.textContent = st.waiting ? "Waiting for you to finish the sign-in in the Google tab."
      : st.error ? "Not connected: " + st.error : "Not connected yet. Sign in with your own Google account.";
    button(st.waiting ? "Open the sign-in again" : "Connect Gmail", "btn small", async () => {
      const tab = window.open("about:blank", "_blank");  // opened in the click itself, so it is not blocked
      let res = null;
      try { res = await api("/api/gmail/connect", { method: "POST", body: {} }); } catch { /* shown below */ }
      if (res && typeof res.url === "string" && res.url.startsWith("https://accounts.google.com/")) {
        if (tab) { tab.opener = null; tab.location.href = res.url; } else window.open(res.url, "_blank", "noopener");
      } else {
        if (tab) tab.close();
        accessNote((res && res.error) || "The sign-in could not be started.", true);
      }
      refreshGmail();
    });
    if (st.waiting) gmailTimer = setTimeout(refreshGmail, 2000);
  }

  // The cloud model: a large model on Ollama's servers, paid per answer, for chats without the owner's files.
  function cloudRow(s) {
    const name = cloudName(s);
    if (!name) return null;
    const on = s.cloud_on !== false;
    const b = block({
      icon: "cloud", title: "Use a cloud model", on, find: "cloud",
      short: "Adds Cloud to the model list for hard questions. Paid per answer.",
      sw: makeSwitch(on, "Use a cloud model", (value) => changeSettings({ cloud_on: value }).then(refreshStatus)),
      facts: [["out", "A chat you give to Cloud is answered on Ollama's servers."],
        ["care", "Each answer is paid from your Ollama credits, usually a few US cents."],
        ["limit", "A chat that has read your files or documents, holds an attachment or a picture, or ran a command is never sent there."],
        ["does", "New chats start on this PC as before."]],
    });
    if (!on) return b;
    const [box, list] = group("Your Ollama account", { sub: "Cloud model: " + name });
    const wrap = el("div", "ac-status");
    const line = el("p", "library-status", "Checking the sign-in");
    line.id = "cloudStatus";
    line.setAttribute("role", "status");
    const actions = el("div", "library-actions cloud-actions");
    actions.id = "cloudActions";
    wrap.append(line, actions);
    list.replaceWith(wrap);
    b.append(box);
    return b;
  }

  // Asks the app whether this PC is signed in to Ollama right now, and shows the way to sign in if not.
  let cloudAsk = 0;
  async function refreshCloud() {
    if (!$("cloudStatus")) return;
    const mine = ++cloudAsk;
    let info = null;
    try { info = await api("/api/cloud/check", { method: "POST", body: {} }); } catch { /* shown below */ }
    const line = $("cloudStatus"), actions = $("cloudActions");
    if (!line || !actions || mine !== cloudAsk) return;  // the window was redrawn meanwhile
    actions.replaceChildren();
    if (!info || typeof info.signed_in !== "boolean") {
      line.textContent = "Ollama's cloud could not be reached. Check the internet connection.";
    } else if (info.signed_in) {
      line.textContent = "This PC is signed in to Ollama. Cloud is in the model list.";
    } else if (state.settings.remote) {
      line.textContent = "This PC is not signed in to Ollama. That is done at the PC.";
    } else {
      line.textContent = "This PC is not signed in to Ollama yet. Sign in with your own Ollama account, then press Check again.";
      if (typeof info.signin_url === "string" && info.signin_url.startsWith("https://ollama.com/")) {
        const link = el("a", "btn small", "Sign in to Ollama");
        link.href = info.signin_url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        actions.append(link);
      }
    }
    const again = el("button", "btn small", "Check again");
    again.type = "button";
    again.addEventListener("click", () => { line.textContent = "Checking the sign-in"; again.disabled = true; refreshCloud(); });
    actions.append(again);
    refreshStatus();  // the model list follows the sign-in
  }

  // ---- spec 032: free cloud help. A hard question goes to a larger model on a free service, one question at a
  // time and only after the owner presses Send on its card. The keys are the owner's own: the page only ever
  // learns whether one is saved, and adds or removes them at the PC.
  const poolLeft = (live) => "On: " + plural(live.left, "question") + " left, until "
    + new Date(live.until).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) + ".";

  function poolRow(s) {
    const pool = s.pool || { services: [], chats: {}, questions: 5, hours: 3 };
    const remote = !!s.remote, live = state.chat ? (pool.chats || {})[state.chat.id] : null;
    const keyed = pool.services.some((x) => x.key);
    const b = block({
      icon: "cloud", title: "Free cloud help in this chat", on: !!live, find: "pool",
      short: live ? poolLeft(live) : "A larger free model for a hard question. Each question waits for your Send.",
      sw: keyed || live ? makeSwitch(!!live, "Free cloud help in this chat", switchPool) : null,
      facts: [["out", "Only the question shown on its card leaves this PC, and only after you press Send."],
        ["care", "Free services may keep what they receive. Google uses free-tier requests to improve its products."],
        ["limit", "It turns itself off after " + pool.questions + " questions or " + pool.hours
          + " hours. A question that copies from your files is refused."],
        ["does", "Groq is asked first, then Cerebras, OpenRouter and Google Gemini, when one is busy or used up."]],
      off: keyed ? "" : remote ? "No key is saved yet. Keys are added at the PC."
        : "Add a key below first. Each service gives one free with your own account.",
    });
    const [box, list] = group("Your free service keys", { find: "poolkeys", note: remote
      ? "Keys are added and removed at the PC."
      : "Make a free account at a service yourself, copy its key and paste it here. Keys stay locked on this PC, "
        + "and the app never shows them again." });
    for (const x of pool.services) {
      const sub = !x.key ? "No key yet" : x.refused ? "Key saved, but " + x.refused + "."
        : "Key saved" + (x.model ? " · asks " + x.model : "");
      list.append(row({ icon: x.key ? "check" : "cloud", name: x.name, sub, actions: remote ? [] : keyActs(x) }));
    }
    b.append(box);
    return b;
  }

  function keyActs(x) {
    if (x.key) {
      return [ghostBtn("Check", (b) => checkKey(x, b), null, "check:" + x.id),
        sureBtn("Remove", () => saveKey(x, ""), null, "remove:" + x.id)];
    }
    const acts = [];
    if (typeof x.keys_url === "string" && x.keys_url.startsWith("https://")) {
      const get = el("a", "ghost ac-act", "Get a key");
      get.href = x.keys_url;
      get.target = "_blank";
      get.rel = "noopener noreferrer";
      acts.push(get);
    }
    const field = el("input", "pool-key");
    field.type = "password";
    field.autocomplete = "off";
    field.spellcheck = false;
    field.placeholder = "Paste the key";
    field.setAttribute("aria-label", x.name + " key");
    field.dataset.k = "key:" + x.id;
    const save = ghostBtn("Save", () => {
      const value = field.value;
      field.value = "";  // the key does not stay in the page
      if (value.trim()) saveKey(x, value);
    }, null, "save:" + x.id);
    field.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); save.click(); } });
    return [...acts, field, save];
  }

  async function saveKey(x, key) {
    accessNote("");
    let note = "", bad = false;
    try {
      state.settings = await api("/api/pool/key", { method: "POST", body: { service: x.id, key } });
      note = key ? x.name + " key saved. Press Check to try it: no question is sent." : x.name + " key removed.";
    } catch (e) {
      note = e.message;
      bad = true;
    }
    renderAccess();
    renderChip();
    accessNote(note, bad);
  }

  async function checkKey(x, button) {
    button.disabled = true;
    accessNote("Checking " + x.name + ". No question is sent.");
    let res;
    try { res = await api("/api/pool/check", { method: "POST", body: { service: x.id } }); } catch (e) { res = { ok: false, error: e.message }; }
    try { state.settings = await api("/api/settings"); } catch { /* keep the last known settings */ }
    renderAccess();
    accessNote(res.ok ? x.name + " works. It would ask " + res.model + "." : res.error, !res.ok);
  }

  async function switchPool(on) {
    if (!state.chat && on) {  // a new chat gets its id now, as when it is given a folder
      state.chat = { id: newId(), title: "", model: currentModel(), created: Date.now(), updated: Date.now(), messages: [] };
    }
    if (!state.chat) return;
    const id = state.chat.id;
    // Refused (the server was not reached, or the page is on the phone): its own reason stays, not "no key"
    // (code review, 12 Dec 2026).
    if (!(await changeSettings({ pool_chat: { chat: id, on } }))) return;
    const now = poolOn(state.chat);
    if (on && !now) accessNote("Free cloud help could not be turned on: no key is saved.", true);
    else if (now === on) toast(on ? "Free cloud help is on in this chat. Each question waits for your Send." : "Free cloud help is off in this chat.");
  }

  function makeSwitch(checked, label, onChange) {
    const sw = el("input", "switch");
    sw.type = "checkbox";
    sw.setAttribute("role", "switch");
    sw.setAttribute("aria-label", label);
    sw.checked = !!checked;
    sw.addEventListener("change", () => onChange(sw.checked));
    return sw;
  }

  // Shown only at the PC: reaching the app from the owner's phone through their private Tailscale network.
  function phoneRow(s) {
    const phone = s.phone || {};
    const b = block({
      icon: "phone", title: "Use from my phone", on: !!phone.on, find: "phone",
      short: "Open this app on your iPhone. This PC must be on.",
      sw: makeSwitch(phone.on, "Use from my phone", (on) => changeSettings({ phone: { on } })),
      facts: [["out", "It goes through your private Tailscale network."],
        ["limit", "Only your own Tailscale sign-in is accepted, and the app is never on the public internet."]],
    });
    if (!phone.on) { view.qr = null; return b; }
    const [box, list] = group("Address to open on the phone");
    if (phone.host) {
      const address = "https://" + phone.host;
      list.append(row({
        icon: "globe", name: address, cls: "ac-address",
        actions: [ghostBtn("Copy", (btn) => copyHere(address, btn), "copy", "copy-address"),
          ghostBtn(view.qr ? "Hide QR code" : "Show QR code", toggleQr, "qr", "qr")],
      }));
      if (view.qr) list.append(qrBox(view.qr));
    } else {
      list.append(emptyRow("Not set up on this PC yet."));
    }
    const [more, rows] = group("Commands on the phone", { find: "phonecommands" });
    const line = el("label", "ac-row");
    const words = el("span", "ac-row-words");
    words.append(el("b", null, "Allow commands from my phone"), el("span", null,
      "Off: the assistant cannot run commands in chats on the phone. On: each command still needs a tap on its card there."));
    line.append(icon("terminal", 16), words,
      makeSwitch(phone.commands, "Allow commands from my phone", (commands) => changeSettings({ phone: { commands } })));
    rows.append(line);
    b.append(box, more);
    return b;
  }

  // The phone's address as a QR code, to scan with the phone's camera. The app draws it (access_center.py);
  // nothing is asked from the internet for it.
  function toggleQr(btn) {
    if (view.qr) { view.qr = null; renderAccess(); return null; }
    return once(btn, async () => {
      let got = null;
      try { got = await api("/api/access/phone-code"); } catch { /* said below */ }
      if (got && Array.isArray(got.rows) && got.rows.length) view.qr = got;
      else accessNote("The QR code could not be made. Copy the address instead.", true);
      renderAccess();
      els.accessList.querySelector(".ac-qr")?.scrollIntoView({ block: "nearest" });
    });
  }

  function qrBox(code) {
    const edge = 4, size = code.rows.length + edge * 2;  // a code needs four quiet squares around it
    const svg = document.createElementNS(SVG_NS, "svg");
    for (const [k, v] of Object.entries({ viewBox: "0 0 " + size + " " + size, role: "img",
      "aria-label": "QR code for " + code.text, "shape-rendering": "crispEdges" })) svg.setAttribute(k, v);
    const ground = document.createElementNS(SVG_NS, "rect");
    for (const [k, v] of Object.entries({ width: size, height: size, fill: "#fff" })) ground.setAttribute(k, v);
    let d = "";
    code.rows.forEach((line, y) => {
      for (let x = 0; x < line.length; x++) if (line[x] === "1") d += "M" + (x + edge) + " " + (y + edge) + "h1v1h-1z";
    });
    const dark = document.createElementNS(SVG_NS, "path");
    dark.setAttribute("d", d);
    dark.setAttribute("fill", "#000");
    svg.append(ground, dark);
    const box = el("div", "ac-qr");
    box.append(svg, el("p", null, "Point the phone's camera at the code. It opens the address above."));
    return box;
  }

  // ---- the document library inside the Access window
  let libraryTimer = 0;

  // The skills the assistant may open: a tick list, saved as it is changed.
  function skillsBox(s) {
    const list = s.skill_list || [];
    const notes = new Set((s.extra_skills || []).map((x) => x.name));
    // All on, All off: one save, and a way back to the ticks as they were.
    const setAll = async (on) => {
      const before = list.filter((x) => x.on).map((x) => x.name);
      if (before.length === (on ? list.length : 0)) return;
      await changeSettings({ skills: on ? list.map((x) => x.name) : [] });
      const now = (state.settings.skill_list || []).filter((x) => x.on).length;
      if (now === (on ? list.length : 0)) {
        snack(on ? "All skills are on." : "All skills are off.", "Undo", () => changeSettings({ skills: before }));
      }
    };
    const [box, rows] = group("Skills it may open", {
      find: "skilllist", sub: list.length ? list.filter((x) => x.on).length + " of " + list.length + " on" : "",
      actions: s.remote || !list.length ? []
        : [ghostBtn("All on", () => setAll(true)), ghostBtn("All off", () => setAll(false))],
    });
    if (!list.length) {
      rows.append(emptyRow("No skills were found on this PC."));
      return box;
    }
    const find = el("div", "ac-filter");
    const input = el("input");
    input.id = "skillFind";
    input.type = "text";
    input.autocomplete = "off";
    input.spellcheck = false;
    input.placeholder = "Filter skills";
    input.setAttribute("aria-label", "Filter skills");
    input.value = view.skillFind;
    find.append(icon("search", 15), input);
    const lines = [];
    // Spec 015: each skill shows a readable title (its file name on hover).
    for (const skill of list) {
      const line = el("label", "ac-row skill");
      const tick = el("input");
      tick.type = "checkbox";
      tick.dataset.k = "skill:" + skill.name;
      tick.checked = !!skill.on;
      tick.disabled = !!s.remote;
      tick.addEventListener("change", () => {
        changeSettings({ skills: list.filter((x) => (x.name === skill.name ? tick.checked : x.on)).map((x) => x.name) });
      });
      const words = el("span", "ac-row-words");
      const title = skill.name.replace(/[-_]+/g, " ").replace(/^\w/, (c) => c.toUpperCase());
      const name = el("b", null, title);
      name.title = skill.name;
      const about = el("span", null, skill.description || "");
      about.title = skill.description || "";  // shown in full on hover; two lines in the list
      words.append(name, about);
      line.append(tick, words);
      if (notes.has(skill.name)) line.append(pill("Your notes"));  // a file of the owner's, offered as a skill
      rows.append(line);
      lines.push([line, (title + " " + skill.name + " " + (skill.description || "")).toLowerCase()]);
    }
    const none = emptyRow("No skill by that name.");
    rows.append(none);
    const filter = () => {
      const words = view.skillFind.trim().toLowerCase().split(/\s+/).filter(Boolean);
      let shown = 0;
      for (const [line, hay] of lines) {
        line.hidden = !words.every((w) => hay.includes(w));
        if (!line.hidden) shown++;
      }
      none.hidden = shown > 0;
    };
    input.addEventListener("input", () => { view.skillFind = input.value; filter(); });
    filter();
    rows.before(find);
    return box;
  }

  function libraryBox(s) {
    const folders = s.doc_folders || [];
    const update = smallBtn("Update now", (b) => once(b, async () => {
      try { await api("/api/documents/update", { method: "POST", body: {} }); } catch (e) { accessNote(e.message, true); }
      await refreshLibrary();
    }));
    const [box, list] = group("Folders in the library", {
      find: "library", count: folders.length,
      actions: s.remote ? [] : [smallBtn("Add folder", (b) => pickFolder("documents", b)), update],
    });
    for (const path of folders) {
      list.append(folderRow(path, { acts: [["Remove", (p) => changeSettings({ remove_doc_folder: p }), true]] }));
    }
    if (!folders.length) list.append(emptyRow("No folder yet. Add the folders that hold your documents."));
    const wrap = el("div", "ac-status");
    const line = el("p", "library-status", "Checking your library");
    line.id = "libraryStatus";
    line.setAttribute("role", "status");
    const skipped = el("details", "library-skipped");
    skipped.id = "librarySkipped";
    skipped.hidden = true;
    wrap.append(line, skipped);
    box.append(wrap);
    return box;
  }

  // Shows what the library holds; keeps looking while it is being built.
  async function refreshLibrary() {
    clearTimeout(libraryTimer);
    const line = $("libraryStatus"), skipped = $("librarySkipped");
    if (!line || !els.dialog.open) return;
    let st;
    try { st = await api("/api/documents/status"); } catch { return; }
    if (st.state === "working") {
      line.textContent = st.total
        ? "Reading your documents: " + st.done + " of " + st.total + " files. " + (st.file || "")
        : "Looking through your folders";
      libraryTimer = setTimeout(refreshLibrary, 1500);
    } else if (st.state === "error") {
      line.textContent = st.error || "The library could not be updated.";
    } else {
      const when = st.updated ? new Date(st.updated).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "";
      line.textContent = st.passages
        ? st.passages.toLocaleString() + " passages from " + st.files + " documents. Updated " + when + "."
        : "The library is empty.";
    }
    const list = st.skipped || [];
    skipped.hidden = !list.length || st.state === "working";
    if (!skipped.hidden) {
      const items = el("ul");
      for (const item of list) items.append(el("li", null, item.file + ": " + item.why));
      skipped.replaceChildren(el("summary", null, list.length + " files were left out"), items);
    }
  }

  async function openAccess() {
    closeSide();
    accessNote("");
    await loadSettings();
    if (!els.dialog.open) {
      // it opens on the Overview, with the find box empty; the sections are one click away
      state.accessTab = view.lastTab = "overview";
      view.find = "";
      view.qr = null;
      els.accessList.replaceChildren();
      els.dialog.showModal();
    }
    renderAccess();
    $("accessTab-" + currentTab().id)?.focus();
    loadActivity();
  }

  // ------------------------------------------------------------ chat list
  function dayGroup(ts) {
    const today = new Date().setHours(0, 0, 0, 0);
    const days = Math.round((today - new Date(ts || 0).setHours(0, 0, 0, 0)) / 86400000);
    return days <= 0 ? "Today" : days === 1 ? "Yesterday" : days < 7 ? "This week" : "Earlier";
  }

  function renderChatList() {
    els.list.replaceChildren();
    if (!state.chats.length) {
      els.list.append(el("p", "empty-list", "Your chats are saved here."));
      return;
    }
    // spec 022: the search field keeps the chats whose name has the words; pinned chats come first
    const q = listFilter.trim().toLowerCase();
    const shown = q ? state.chats.filter((c) => String(c.title || "").toLowerCase().includes(q)) : state.chats;
    if (!shown.length) {
      els.list.append(el("p", "list-empty", "No chat has that in its name."));
      return;
    }
    const label = (text, iconName) => {
      const g = el("div", "group-label");
      if (iconName) g.append(icon(iconName, 12));
      g.append(el("span", null, text));
      return g;
    };
    const pinned = shown.filter((c) => c.pinned);
    if (pinned.length) {
      els.list.append(label("Pinned", "pin"));
      for (const c of pinned) els.list.append(chatRow(c));
    }
    let group = "";
    for (const c of shown) {
      if (c.pinned) continue;
      const g = dayGroup(c.updated);
      if (g !== group) { group = g; els.list.append(label(g)); }
      els.list.append(chatRow(c));
    }
  }

  async function loadChats() {
    try { state.chats = (await api("/api/chats")).chats || []; } catch { state.chats = []; }
    renderChatList();
    refreshWelcome();  // spec 022: recent chats on the start screen
  }

  async function saveChat(chat) {
    try {
      const res = await api("/api/chats/" + chat.id, { method: "PUT", body: chat });
      if (takeSaved(chat, res) && state.chat === chat) renderPanel();  // spec 042
    } catch (e) {
      toast("This chat could not be saved: " + e.message);
      return;
    }
    const meta = { id: chat.id, title: chat.title, model: chat.model, updated: chat.updated };
    if (chat.pinned) meta.pinned = true;  // spec 022
    state.chats = [meta, ...state.chats.filter((c) => c.id !== chat.id)].sort((a, b) => (b.updated || 0) - (a.updated || 0));
    renderChatList();
  }

  // Spec 037: a model picked in the menu is saved with the chat at once, so a page that opens this chat later (after
  // a reload, or on the phone) wakes this model and not the one the chat had before. Only the model is sent, never
  // the whole chat: another page may hold newer messages. A chat not saved yet has no file: nothing to do.
  function saveModelPick(chat) {
    if (!chat.id || !chat.messages.length || !chat.model) return;
    const meta = state.chats.find((c) => c.id === chat.id);
    if (meta && meta.model === chat.model) return;
    api("/api/chats/" + chat.id + "/model", { method: "PUT", body: { model: chat.model } })
      .then(() => { if (meta) meta.model = chat.model; })
      .catch(() => { /* the next message saves it anyway */ });
  }

  // ------------------------------------------------------------ spec 022: find, organise and act
  // The whole app, redone (11 Dec 2026, the owner's choice "This chat, in view"): search, pin and rename in the
  // list; rename, pin, save and the This chat panel in the top bar; Settings; the command box (Ctrl+K).
  const ui = {
    search: $("chatSearch"), hideSide: $("hideSideBtn"), showSide: $("showSideBtn"), settingsBtn: $("settingsBtn"),
    titleEdit: $("titleEdit"), renameBtn: $("renameBtn"), pinBtn: $("pinBtn"), exportBtn: $("exportBtn"), sideBtn: $("sideBtn"),
    panelBtn: $("panelBtn"), cmdBtn: $("cmdBtn"), panel: $("chatPanel"), panelBody: $("chatPanelBody"),
    panelClose: $("panelClose"), settings: $("settingsDialog"), settingsClose: $("settingsClose"),
    cmd: $("cmdDialog"), cmdInput: $("cmdInput"), cmdList: $("cmdList"),
    fits: { pc: $("fitsPc"), seg: $("fitsSeg"), list: $("fitsList"), note: $("fitsNote"), again: $("fitsAgain") },
    cardLine: $("cardLine"),  // 46.2
  };
  const docRoot = document.documentElement;
  const isNarrow = () => window.matchMedia("(max-width: 820px)").matches;
  const panelBeside = () => window.matchMedia("(min-width: 1181px)").matches;  // a column, not over the chat
  const hasChat = () => !!(state.chat && state.chat.messages.length);
  const whenShort = (ts) => {
    const d = new Date(ts || 0);
    return dayGroup(ts) === "Today" ? d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
      : d.toLocaleDateString([], { day: "numeric", month: "short" });
  };

  // ---- the chat list: search by name, Pinned first, then by day; pin, rename and delete on each row
  let listFilter = "", renaming = "", renameDraft = "";

  function chatRow(c) {
    const open = !!state.chat && state.chat.id === c.id;
    const row = el("div", "chat-item" + (open ? " active" : ""));
    row.dataset.id = c.id;
    if (renaming === c.id) {
      const input = el("input", "chat-rename");
      input.type = "text";
      input.dir = "auto";
      input.maxLength = 200;
      input.value = renameDraft;
      input.setAttribute("aria-label", "New name for this chat");
      let done = false;
      const finish = (save) => {
        if (done) return;
        done = true;
        const name = input.value.replace(/\s+/g, " ").trim().slice(0, 200);
        renaming = "";
        if (save && name && name !== c.title) updateChat(c.id, { title: name }); else renderChatList();
        requestAnimationFrame(() => { const b = els.list.querySelector('[data-id="' + c.id + '"] .chat-open'); if (b) b.focus(); });
      };
      input.addEventListener("input", () => { renameDraft = input.value; });
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); finish(true); }
        else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); finish(false); }
      });
      input.addEventListener("blur", () => finish(true));
      row.append(input);
      return row;
    }
    const btn = el("button", "chat-open");
    btn.type = "button";
    btn.title = c.title;
    if (open) btn.setAttribute("aria-current", "page");
    const name = el("span", "chat-name", c.title);
    name.dir = "auto";
    if (c.kind) btn.append(icon(c.kind === "side" ? "side" : "branch", 13));  // spec 028
    btn.append(name);
    btn.addEventListener("click", () => openChat(c.id));
    const acts = el("div", "chat-acts");
    const act = (iconName, label, run) => {
      const b = el("button", "icon-btn");
      b.type = "button";
      b.title = label;
      b.setAttribute("aria-label", label + ": " + c.title);
      b.append(icon(iconName, 15));
      b.addEventListener("click", run);
      return b;
    };
    acts.append(act("pin", c.pinned ? "Unpin" : "Pin", () => togglePin(c.id)),
      act("pencil", "Rename", () => startListRename(c)), act("trash", "Delete", () => deleteChat(c)));
    row.append(btn, acts);
    return row;
  }

  function startListRename(c) {
    renaming = c.id;
    renameDraft = c.title || "";
    renderChatList();
    const input = els.list.querySelector(".chat-rename");
    if (input) { input.focus(); input.select(); }
  }

  // Rename or pin a chat. One that is not open is read from the server first: a chat is saved whole.
  // `updated` stays as it was, so the chat keeps its place in the list.
  async function updateChat(id, change) {
    let chat = state.chat && state.chat.id === id ? state.chat : null;
    if (!chat) {
      try { chat = await api("/api/chats/" + id); } catch { toast("That chat could not be changed."); renderChatList(); return; }
    }
    Object.assign(chat, change);
    if (!chat.pinned) delete chat.pinned;
    await saveChat(chat);
    if (state.chat === chat) { els.title.textContent = chat.title || "New chat"; renderTop(); renderPanel(); }
  }

  function togglePin(id) {
    const now = state.chat && state.chat.id === id ? state.chat : state.chats.find((c) => c.id === id);
    if (now) updateChat(id, { pinned: !now.pinned });
  }

  // ---- the top bar: the chat's name (renamed in place), Pin, Save as a file
  function renderTop() {
    const has = hasChat(), pinned = has && !!state.chat.pinned;
    ui.renameBtn.hidden = !has || !ui.titleEdit.hidden;
    ui.pinBtn.hidden = !has;
    ui.exportBtn.hidden = !has;
    ui.sideBtn.hidden = !has;  // spec 028
    const word = pinned ? "Unpin this chat" : "Pin this chat";
    ui.pinBtn.setAttribute("aria-pressed", pinned ? "true" : "false");
    ui.pinBtn.setAttribute("aria-label", word);
    ui.pinBtn.title = word;
    if (!has) endRename(false);
  }

  function startRename() {
    if (!hasChat()) return;
    if (!panelBeside() && !ui.panel.hidden) setPanel(false);
    ui.titleEdit.value = state.chat.title || "";
    els.title.hidden = true;
    ui.renameBtn.hidden = true;
    ui.titleEdit.hidden = false;
    ui.titleEdit.focus();
    ui.titleEdit.select();
  }

  function endRename(save) {
    if (ui.titleEdit.hidden) return;
    const name = ui.titleEdit.value.replace(/\s+/g, " ").trim().slice(0, 200);
    ui.titleEdit.hidden = true;
    els.title.hidden = false;
    ui.renameBtn.hidden = !hasChat();
    if (save && name && state.chat && name !== state.chat.title) {
      els.title.textContent = name;
      updateChat(state.chat.id, { title: name });
    }
  }

  // Save as a file: the chat as Markdown, made in this page. Nothing leaves the PC.
  function exportChat() {
    const chat = state.chat;
    if (!chat || !chat.messages.length) return;
    const lines = ["# " + (chat.title || "Chat"), "", "Saved from Ollama Chat, " + new Date().toLocaleString() + "."];
    for (const m of chat.messages) {
      if (m.role === "user") {
        lines.push("", "## You" + (m.at ? " (" + new Date(m.at).toLocaleString() + ")" : ""), "");
        for (const f of m.files || []) lines.push("[Attached: " + f.name + "]", "");
        if (m.images && m.images.length) lines.push("[" + m.images.length + (m.images.length === 1 ? " picture]" : " pictures]"), "");
        lines.push(m.content);
      } else if (m.role === "tool") {
        lines.push("", "- Step: " + (m.label || describeCall({ name: m.tool_name, arguments: {} })));
      } else if (m.content) {
        lines.push("", "## " + (m.model ? modeTitle(m.model) || modelLabel(m.model) : "Assistant"), "", m.content);
      }
    }
    const name = (String(chat.title || "").replace(/[\\/:*?"<>|\u0000-\u001f]+/g, " ").replace(/\s+/g, " ").trim().slice(0, 80) || "Chat") + ".md";
    const link = el("a");
    link.href = URL.createObjectURL(new Blob([lines.join("\n") + "\n"], { type: "text/markdown;charset=utf-8" }));
    link.download = name;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
    toast("Saved as " + name + ", in your Downloads folder.");
  }

  // ---- spec 028: forks and side chats
  // A fork is a new chat with this chat up to one message, to try another way without losing this one. A side
  // chat is a new chat with all of this chat, for a question on the side: the main chat stays as it was. Both
  // keep this chat's folders and open with a line that leads back to it.
  async function forkChat(upto, kind, draft) {
    const chat = state.chat;
    if (!chat || !chat.messages.length) return;
    if (state.busy) { toast("Wait until the answer is finished, or press Stop first."); return; }
    try {
      await saveChat(chat);
      const made = await api("/api/fork", { method: "POST", body: { chat: chat.id, upto, kind } });
      await loadChats();
      await openChat(made.id);
      if (draft) { els.input.value = draft; els.input.dispatchEvent(new Event("input")); els.input.focus(); }
      toast(kind === "side" ? "Side chat started. The main chat stays as it was." : "Forked. The original chat stays as it was.");
    } catch (e) {
      toast(kind === "side" ? "The side chat could not be started." : "The chat could not be forked.");
    }
  }
  const sideChat = () => forkChat(null, "side");

  // ---- spec 041: continue in a new chat, with a handoff
  // A model on this PC writes a handoff of this chat (goal, decisions, what is done, where it stopped, the next
  // step) and a new chat starts from it. It goes on by itself when this chat stopped in the middle of a task.
  // The old chat is not changed. Cancel stops the writing; nothing is made then.
  const CARRY_ON_NOTE = "[This chat continues an earlier one. Carry on with the task from the handoff: do not repeat "
    + "steps that are already done.]";
  let handing = null;  // the chat whose handoff is being written, and how to stop it
  const GO_ON = { label: "Continue in a new chat", run: () => continueChat() };
  async function continueChat() {
    const chat = state.chat;
    if (!chat || !chat.messages.length) { toast("Nothing to hand over yet."); return; }
    if (state.busy) { toast("Wait until the answer is finished, or press Stop first."); return; }
    if (handing) { toast("A handoff is already being written."); return; }
    const ctrl = new AbortController();
    const n = chat.messages.length;
    handing = { id: chat.id, ctrl };
    showNotice("Writing the handoff for a new chat. It takes a minute or so.", { label: "Cancel", run: () => ctrl.abort() });
    let made;
    try {
      await saveChat(chat);  // the server writes the handoff from the saved chat
      made = await api("/api/continue", { method: "POST", body: { chat: chat.id }, signal: ctrl.signal });
    } catch (e) {
      if (state.chat === chat) hideNotice();
      if (e.name !== "AbortError") toast("This chat could not be continued: " + e.message);
      return;
    } finally {
      handing = null;
    }
    await loadChats();
    // The owner went to another chat meanwhile, or went on in this one: the app does not switch by itself (a
    // reply being written would be cut off, and the handoff has not got the newer messages).
    if (state.chat !== chat || state.busy || chat.messages.length !== n) {
      toast("The continued chat is ready.", { label: "Open", run: () => openChat(made.chat.id) });
      return;
    }
    const draft = els.input.value;
    await openChat(made.chat.id);
    if (draft) { els.input.value = draft; autoGrow(); updateSend(); }
    if (made.carry_on) carryOn(state.chat);
  }
  // ---- spec 042 FR-7: continue with another chat. A new chat starts from the handoffs of both.
  function mergeChoices(currentId, query) {
    const q = String(query || "").trim().toLowerCase();
    return state.chats.filter((c) => c.id !== currentId && (!q || String(c.title || "").toLowerCase().includes(q)))
      .sort((a, b) => (b.updated || 0) - (a.updated || 0));
  }
  function drawMerge() {
    const chat = state.chat;
    const rows = mergeChoices(chat && chat.id, $("mergeInput").value).slice(0, 50).map((c) => {
      const row = el("button", "cmd-item");
      row.type = "button";
      const name = el("span", null, c.title || "New chat");
      name.dir = "auto";
      row.append(icon("chat", 15), name);
      row.addEventListener("click", () => { $("mergeDialog").close(); mergeWith(c.id); });
      return row;
    });
    $("mergeList").replaceChildren(...(rows.length ? rows : [el("p", "cmd-group", "No other chat matches.")]));
  }
  function openMerge() {
    const chat = state.chat;
    if (!chat || !chat.messages.length) { toast("Nothing to hand over yet."); return; }
    $("mergeInput").value = "";
    drawMerge();
    $("mergeDialog").showModal();
    $("mergeInput").focus();
  }
  function wireMerge() {
    const input = $("mergeInput");
    input.addEventListener("input", drawMerge);
    input.addEventListener("keydown", (e) => {
      const first = $("mergeList").querySelector(".cmd-item");
      if (e.key === "Enter" && first) { e.preventDefault(); first.click(); }
      else if (e.key === "ArrowDown" && first) { e.preventDefault(); first.focus(); }
    });
    $("mergeList").addEventListener("keydown", (e) => {
      const rows = [...$("mergeList").querySelectorAll(".cmd-item")], at = rows.indexOf(document.activeElement);
      if (e.key === "ArrowDown" && at >= 0 && at < rows.length - 1) { e.preventDefault(); rows[at + 1].focus(); }
      else if (e.key === "ArrowUp" && at >= 0) { e.preventDefault(); (at ? rows[at - 1] : input).focus(); }
    });
    $("mergeDialog").addEventListener("click", (e) => { if (e.target === $("mergeDialog")) $("mergeDialog").close(); });
  }
  async function mergeWith(otherId) {
    const chat = state.chat;
    if (!chat || !chat.messages.length) { toast("Nothing to hand over yet."); return; }
    if (state.busy) { toast("Wait until the answer is finished, or press Stop first."); return; }
    if (handing || briefing) { toast("A handoff is already being written."); return; }
    const ctrl = new AbortController();
    const n = chat.messages.length;
    handing = { id: chat.id, ctrl };
    showNotice("Writing the handoffs of both chats for a new chat. It takes a minute or two.", { label: "Cancel", run: () => ctrl.abort() });
    let made;
    try {
      await saveChat(chat);  // the server writes the handoff from the saved chat
      made = await api("/api/merge", { method: "POST", body: { chat: chat.id, with: otherId }, signal: ctrl.signal });
    } catch (e) {
      if (state.chat === chat) hideNotice();
      if (e.name !== "AbortError") toast("These chats could not be continued: " + e.message);
      return;
    } finally {
      handing = null;
    }
    await loadChats();
    if (state.chat !== chat || state.busy || chat.messages.length !== n) {
      toast("The new chat is ready.", { label: "Open", run: () => openChat(made.chat.id) });
      return;
    }
    const draft = els.input.value;
    await openChat(made.chat.id);
    if (draft) { els.input.value = draft; autoGrow(); updateSend(); }
  }
  // The new chat goes on with the task, from the handoff (the hidden note of spec 025, in other words).
  function carryOn(chat) {
    if (!chat || state.busy || state.chat !== chat) return;
    if (!modelInfo(chat.model)) chat.model = currentModel();
    chat.messages.push({ role: "user", mid: true, resume: true, at: Date.now(), content: CARRY_ON_NOTE });
    saveChat(chat);
    startReply(chat);
  }
  // ---- spec 042 FR-1: what the handoff note left out (lines that name something it does not have). Add puts a
  // line into the note, on the server; `changed(handoff)` lets the card show the new note.
  function leftOutList(chat, changed) {
    const h = chat && chat.handoff;
    if (!h || !Array.isArray(h.left_out) || !h.left_out.length) return null;
    const box = el("details", "left-out");
    const add = async (lines) => {
      let res;
      try {
        res = await api("/api/handoff/add", { method: "POST", body: { chat: chat.id, lines } });
      } catch (e) {
        toast("That could not be added: " + e.message);
        return;
      }
      chat.handoff = res.handoff;
      changed(res.handoff);
      draw();
    };
    const draw = () => {
      const left = (chat.handoff && chat.handoff.left_out) || [];
      const list = el("ul", "left-out-list");
      for (const line of left) {
        const li = el("li");
        const t = el("code", null, line);
        t.dir = "auto";
        const b = el("button", "cp-link", "Add");
        b.type = "button";
        b.title = "Put this line into the note";
        b.addEventListener("click", () => add([line]));
        li.append(t, b);
        list.append(li);
      }
      const all = el("button", "ghost strong", "Add all");
      all.type = "button";
      all.addEventListener("click", () => add(left.slice()));
      box.replaceChildren(el("summary", null, "Left out of the note (" + left.length + ")"),
        ...(left.length ? [list, all] : [el("p", "cp-empty", "Every line is in the note now.")]));
    };
    draw();
    return box;
  }
  // ---- spec 042 FR-5: Copy as brief. The note is the ready note when it is fresh; else it is written first.
  let briefing = null;
  async function toClipboard(text) {
    try { await navigator.clipboard.writeText(text); return true; } catch { return false; }
  }
  async function copyBrief() {
    const chat = state.chat;
    if (!chat || !chat.messages.length) { toast("Nothing to hand over yet."); return; }
    if (state.busy) { toast("Wait until the answer is finished, or press Stop first."); return; }
    if (briefing || handing) { toast("A handoff is already being written."); return; }
    const ctrl = new AbortController();
    const fresh = !!(chat.ready && chat.ready.upto === chat.messages.length);
    briefing = ctrl;
    if (!fresh) showNotice("Writing the handoff for the brief. It takes a minute or so.", { label: "Cancel", run: () => ctrl.abort() });
    let made;
    try {
      await saveChat(chat);  // the server writes the note from the saved chat
      made = await api("/api/brief", { method: "POST", body: { chat: chat.id }, signal: ctrl.signal });
    } catch (e) {
      if (!fresh && state.chat === chat) hideNotice();
      if (e.name !== "AbortError") toast("The brief could not be made: " + e.message);
      return;
    } finally {
      briefing = null;
    }
    if (!fresh && state.chat === chat) hideNotice();
    if (made.ready) chat.ready = made.ready;
    renderPanel();
    // The clipboard may refuse a page that lost the focus while the note was written: then a click copies it.
    if (await toClipboard(made.text)) toast("Copied the brief");
    else toast("The brief is ready.", { label: "Copy", run: () => copyText(made.text, el("span")).then(() => toast("Copied the brief")) });
  }
  // ---- spec 042 FR-2: "Handoff ready" when the ready note covers the newest message. The server writes ready notes
  // in the background, so the panel asks for the chat's one now and then.
  function readyLine(chat) {
    if (!chat || !chat.ready || chat.ready.upto !== chat.messages.length) return null;
    const line = el("p", "cp-sub", "Handoff ready: Continue in a new chat and Copy as brief need no wait.");
    const by = noteBy(chat.ready);  // FR-9 (42.1)
    if (!by) return line;
    const box = el("div", "cp-ready");
    box.append(line, el("p", "cp-sub", by));
    return box;
  }
  // ---- spec 042 FR-9 (42.1): which model wrote a note and how long it took, e.g. "Note by qwen4-slim-160 \u00b7 25 s".
  function noteBy(n) {
    if (!n || typeof n.model !== "string" || !n.model.trim()) return "";
    const model = n.model.trim();
    const name = "Note by " + (modeTitle(model) || model.replace(/:latest\b/g, ""));  // spec 043: "Qwen4 \u00b7 Coder"
    if (!Number.isFinite(n.secs) || n.secs < 0) return name;
    return name + " \u00b7 " + (n.secs < 60 ? n.secs + " s" : Math.round(n.secs / 60) + " min");
  }
  const readyAsked = new Map();
  const sameSummary = (a, b) => !!(a && b && a.text === b.text && a.upto === b.upto);
  function refreshReady(chat) {
    if (!chat || !chat.id || !chat.summary || Date.now() - (readyAsked.get(chat.id) || 0) < 15000) return;
    readyAsked.set(chat.id, Date.now());
    api("/api/chats/" + chat.id + "/ready").then((r) => {
      const was = JSON.stringify([chat.ready || null, chat.night || null, chat.summary]);
      if (r && r.ready) chat.ready = r.ready; else delete chat.ready;
      if (r && r.night) {
        chat.night = r.night;  // FR-6: a page open through the night takes the night's summary
        if (!r.night.undone && sameSummary(chat.summary, r.night.old)) chat.summary = r.night.new;
      } else delete chat.night;
      if (JSON.stringify([chat.ready || null, chat.night || null, chat.summary]) !== was && state.chat === chat) renderPanel();
    }).catch(() => { /* asked again later */ });
  }
  // ---- spec 042 FR-6: the night tidy-up. A save answered with a summary means the server kept the night's (or,
  // after Undo, the old) one instead of the page's: the page takes it.
  function takeSaved(chat, answer) {
    if (!answer || !answer.summary || typeof answer.summary.text !== "string") return false;
    chat.summary = answer.summary;
    return true;
  }
  // "Tidied up last night" with Undo, for a day after the tidy-up gave the chat a fuller summary.
  function nightLine(chat) {
    const n = chat && chat.night;
    if (!n || n.undone || Date.now() / 1000 - (n.at || 0) > 24 * 3600) return null;
    const box = el("div", "cp-night");
    const said = el("p", "cp-sub", "Tidied up last night");
    said.title = "While the PC was idle, the app wrote a fuller summary of the earlier part of this chat.";
    const undo = el("button", "cp-link", "Undo last night's summary");
    undo.type = "button";
    undo.addEventListener("click", async () => {
      let res;
      try {
        res = await api("/api/night/undo", { method: "POST", body: { chat: chat.id } });
      } catch (e) {
        toast("That could not be undone: " + e.message);
        return;
      }
      chat.summary = res.summary;
      chat.night.undone = true;
      renderPanel();
      toast("The old summary is back.");
    });
    box.append(said, undo);
    return box;
  }
  // At the top of a continued chat: what was carried over, folded once the chat has messages of its own.
  function handoffCard(chat) {
    const parent = parentOf(chat), h = chat.handoff;
    const other = h.with && state.chats.find((c) => c.id === h.with.id);  // spec 042 FR-7: a merged chat
    const card = el("details", "handoff-card");
    if (!chat.messages.length) card.open = true;
    const sum = el("summary");
    const from = "\u201c" + (h.title || (parent && parent.title) || "an earlier chat") + "\u201d";
    sum.append(icon("branch", 15), el("span", null, "Carried over from " + from
      + (h.with ? " and \u201c" + (h.with.title || (other && other.title) || "another chat") + "\u201d" : "")));
    const body = el("div", "handoff-body");
    const text = el("p", "handoff-text", h.text);
    body.append(text);
    const by = noteBy(h);  // FR-9 (42.1)
    if (by) body.append(el("p", "handoff-by", by));
    const left = leftOutList(chat, (now) => { text.textContent = now.text; });  // spec 042 FR-1
    if (left) body.append(left);
    if (Array.isArray(h.plan) && h.plan.length) body.append(planList(h.plan, false));
    const acts = el("div", "handoff-acts");
    if (parent) {
      const back = el("button", "cp-link", h.with ? "Open " + from : "Open the original");
      back.type = "button";
      back.addEventListener("click", () => openChat(parent.id));
      acts.append(back);
    } else {
      acts.append(el("span", "handoff-gone", "The original chat was deleted."));
    }
    if (h.with && other) {
      const second = el("button", "cp-link", "Open \u201c" + (other.title || "the other chat") + "\u201d");
      second.type = "button";
      second.addEventListener("click", () => openChat(other.id));
      acts.append(second);
    } else if (h.with) {
      acts.append(el("span", "handoff-gone", "The other chat was deleted."));
    }
    const go = el("button", "ghost strong", "Carry on");
    go.type = "button";
    go.title = "The assistant goes on with the task from this handoff";
    go.addEventListener("click", () => carryOn(chat));
    const brief = el("button", "ghost", "Copy as brief");  // spec 042 FR-5
    brief.type = "button";
    brief.title = "The handoff, plan, pins and notes as one text, to carry on elsewhere";
    brief.addEventListener("click", copyBrief);
    acts.append(go, brief);
    body.append(acts);
    card.append(sum, body);
    return card;
  }
  // At the end of a chat that was continued: where it goes on.
  function continuedLine(c) {
    const line = el("div", "fork-line continued-line");
    line.title = c.title;
    line.append(icon("branch", 15), el("span", null, "Continued in a new chat \u00b7 " + whenShort(c.updated)));
    const open = el("button", "cp-link", "Open");
    open.type = "button";
    open.addEventListener("click", () => openChat(c.id));
    line.append(open);
    return line;
  }
  // ---- spec 042 FR-3: facts the owner pinned. Every request of the chat carries them word for word; a chat made
  // from this one (continued, merged, forked, side chat) gets them too. Limits as the server's clean_pins.
  const PIN_CHARS = 500, PIN_MOST = 30, PINS_CHARS = 4000;
  const pinClean = (text) => String(text || "").split(/\r?\n/).map((l) => l.split(/\s+/).filter(Boolean).join(" "))
    .filter(Boolean).join("\n").trim();
  function pinText(chat, text) {
    const pin = pinClean(text), pins = (chat && chat.pins) || [];
    if (!chat || !pin) return false;
    if (pins.includes(pin)) { toast("That is pinned already."); return false; }
    if (pin.length > PIN_CHARS) { toast("A pin holds up to 500 characters. Select less."); return false; }
    if (pins.length >= PIN_MOST) { toast("This chat has 30 pins, the most it keeps. Remove one in the This chat panel first."); return false; }
    if (pins.reduce((n, p) => n + p.length, 0) + pin.length > PINS_CHARS) {
      toast("The pins of this chat would pass 4,000 characters. Remove one in the This chat panel first.");
      return false;
    }
    chat.pins = pins.concat([pin]);
    saveChat(chat);
    renderPanel();
    toast("Pinned. Every answer in this chat keeps to it.");
    return true;
  }
  function unpin(chat, i) {
    if (!chat || !Array.isArray(chat.pins)) return;
    chat.pins = chat.pins.filter((_, j) => j !== i);
    if (!chat.pins.length) delete chat.pins;
    saveChat(chat);
    renderPanel();
  }
  // The This chat panel's "Pinned" section: each pin with Remove. None when the chat has no pins.
  function pinsSection(sec, chat) {
    const pins = (chat && chat.pins) || [];
    if (!pins.length) return null;
    const s = sec("Pinned");
    pins.forEach((pin, i) => {
      const row = el("div", "cp-pin");
      const t = el("span", null, pin);
      t.dir = "auto";
      const remove = el("button", "cp-link", "Remove");
      remove.type = "button";
      remove.setAttribute("aria-label", "Remove this pin");
      remove.addEventListener("click", () => unpin(chat, i));
      row.append(t, remove);
      s.append(row);
    });
    return s;
  }
  // "Keep this": a small button next to text selected in one message (theirs, a reply or a step's result).
  const keepBtn = document.createElement("button");
  let keepText = "";
  function hideKeep() { keepBtn.hidden = true; keepText = ""; }
  function showKeep() {
    const sel = window.getSelection();
    const text = sel && !sel.isCollapsed ? sel.toString() : "";
    const at = (node) => node && (node.nodeType === 1 ? node : node.parentElement);
    const box = text.trim() && at(sel.anchorNode) && at(sel.anchorNode).closest("article.msg");
    if (!box || !state.chat || at(sel.focusNode).closest("article.msg") !== box || box.closest("textarea, input")) {
      hideKeep();
      return;
    }
    const rect = sel.getRangeAt(0).getBoundingClientRect();
    keepText = text;
    keepBtn.hidden = false;
    const w = keepBtn.offsetWidth || 110, h = keepBtn.offsetHeight || 32;
    keepBtn.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, rect.left)) + "px";
    keepBtn.style.top = (rect.bottom + h + 12 < window.innerHeight ? rect.bottom + 6 : Math.max(8, rect.top - h - 6)) + "px";
  }
  // What a moved selection does to the button: on a phone the selection handles fire no touch or mouse events on the
  // page, so the button follows selectionchange (final review of spec 042). While the mouse is still selecting, mouseup
  // shows it.
  function selectionMoved(sel, mouseHeld) {
    if (!sel || sel.isCollapsed || !sel.toString().trim()) return "hide";
    return mouseHeld ? "wait" : "show";
  }
  function wireKeep() {
    keepBtn.type = "button";
    keepBtn.className = "keep-btn";
    keepBtn.hidden = true;
    keepBtn.append(icon("pin", 14), el("span", null, "Keep this"));
    keepBtn.title = "Pin it: every answer in this chat keeps to it word for word";
    keepBtn.addEventListener("pointerdown", (e) => e.preventDefault());  // the selection stays
    keepBtn.addEventListener("click", () => {
      const text = keepText;
      hideKeep();
      if (pinText(state.chat, text)) { const sel = window.getSelection(); if (sel) sel.removeAllRanges(); }
    });
    document.body.append(keepBtn);
    const later = () => setTimeout(showKeep, 0);  // after the browser has finished the selection
    els.messages.addEventListener("mouseup", later);
    els.messages.addEventListener("touchend", later);
    els.messages.addEventListener("keyup", (e) => { if (e.shiftKey) later(); });
    let mouseHeld = false, keepTimer = 0;
    document.addEventListener("mousedown", () => { mouseHeld = true; });
    document.addEventListener("mouseup", () => { mouseHeld = false; });
    document.addEventListener("selectionchange", () => {
      const what = selectionMoved(window.getSelection(), mouseHeld);
      clearTimeout(keepTimer);
      if (what === "hide") hideKeep();
      else if (what === "show") keepTimer = setTimeout(showKeep, 250);  // once the handles rest
    });
    els.thread.addEventListener("scroll", hideKeep, { passive: true });
  }
  const parentOf = (chat) => chat && chat.parent && state.chats.find((c) => c.id === chat.parent);
  function forkBanner(chat) {
    const parent = parentOf(chat);
    const line = el("div", "fork-line");
    line.append(icon(chat.kind === "side" ? "side" : "branch", 15),
      el("span", null, (chat.kind === "side" ? "Side chat of " : "Forked from ") + (parent ? parent.title : "a chat that was deleted")));
    if (parent) {
      const back = el("button", "cp-link", chat.kind === "side" ? "Back to the main chat" : "Open the original");
      back.type = "button";
      back.addEventListener("click", () => openChat(parent.id));
      line.append(back);
    }
    return line;
  }
  function branchesSection(sec, chat) {
    const kids = state.chats.filter((c) => c.parent === chat.id);
    const parent = parentOf(chat);
    const s = sec("Side chats and forks");
    if (parent) {
      const up = el("button", "cp-branch");
      up.type = "button";
      up.append(icon("up", 14), el("span", null, (chat.kind === "side" ? "Main chat: " : "Original: ") + parent.title));
      up.addEventListener("click", () => openChat(parent.id));
      s.append(up);
    }
    for (const c of kids) {
      const b = el("button", "cp-branch");
      b.type = "button";
      b.title = c.title;
      b.append(icon(c.kind === "side" ? "side" : "branch", 14), el("span", null, c.title));
      b.addEventListener("click", () => openChat(c.id));
      s.append(b);
    }
    if (!parent && !kids.length) s.append(el("p", "cp-empty", "None yet. Fork from any message, or start a side chat for a question on the side."));
    const add = toolButton("side", "Start a side chat");
    add.classList.add("cp-add");
    add.addEventListener("click", sideChat);
    s.append(add);
    return s;
  }

  // ---- a sent message: Edit (send it again) and Copy; an answer: read aloud, model and speed
  function userTools(m, art) {
    const bar = el("div", "user-tools");
    const edit = toolButton("pencil", "Edit");
    edit.addEventListener("click", () => editMessage(m, art));
    const copy = toolButton("copy", "Copy");
    copy.addEventListener("click", () => copyText(m.content, copy));
    const fork = toolButton("branch", "Fork");  // spec 028
    fork.title = "A new chat up to here, with this message to change and send there";
    fork.addEventListener("click", () => { const i = state.chat ? state.chat.messages.indexOf(m) : -1; if (i >= 0) forkChat(i, "fork", m.content); });
    bar.append(edit, copy, fork);
    return bar;
  }

  function editMessage(m, art) {
    const chat = state.chat;
    if (state.busy) { toast("Wait until the answer is finished, or press Stop first."); return; }
    const at = chat ? chat.messages.indexOf(m) : -1;
    if (at < 0) return;
    const box = el("div", "edit-box");
    const ta = el("textarea");
    ta.value = m.content;
    ta.dir = "auto";
    ta.setAttribute("aria-label", "Your message, to change");
    const cancel = el("button", "btn", "Cancel");
    cancel.type = "button";
    const go = el("button", "btn primary", "Send again");
    go.type = "button";
    const acts = el("div", "edit-acts");
    acts.append(cancel, go);
    box.append(ta);
    if (at < chat.messages.length - 1) box.append(el("p", "edit-note", "The answer after it is replaced by a new one."));
    box.append(acts);
    const back = () => renderThread({ keepScroll: true });
    const resend = () => {
      const text = ta.value.trim();
      if (!text || state.busy) return;
      if (state.chat !== chat || chat.messages[at] !== m) { back(); return; }
      chat.messages.splice(at);
      Budget.cutSummary(chat, at);  // spec 040: the chapter before the cut, if any, is the summary again
      const edited = Object.assign({}, m, { content: text, at: Date.now() });
      delete edited.recalled;  // spec 039: the chat's memory is asked again, for the new text
      chat.messages.push(edited);
      // the engine's last count covered messages that are gone now: worked out again from the text
      chat.used = Budget.rough(chat, fixedCost(chat));
      chat.counted = chat.messages.length;
      workedOut.add(chat);
      chat.updated = Date.now();
      hideNotice();
      saveChat(chat);
      startReply(chat);
    };
    cancel.addEventListener("click", back);
    go.addEventListener("click", resend);
    ta.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); resend(); }
      else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); back(); }
    });
    art.replaceChildren(box);
    ta.focus();
    ta.setSelectionRange(ta.value.length, ta.value.length);
  }

  // One answer read aloud, also when "Read replies aloud" is off.
  function readAloud(text) {
    if (!voice.speak) return;
    speaker.stop();
    const was = voice.reading;
    voice.reading = true;
    unlockSound();
    speaker.begin();
    speaker.feed(text, true);
    voice.reading = was;
  }

  // The models in memory, for the background panel. Spec 043: Basalt's one model once, not once a mode.
  function loadedRows() {
    const names = Object.keys(state.loaded || {});
    if (state.kind === "basalt" && names.length) {
      return [["model", (modeTitle(names[0]).split(" \u00b7 ")[0] || "The model") + " is loaded. Every mode uses it."]];
    }
    return names.map((name) => {
      const pct = (state.onCard || {})[name];
      return ["model", modelLabel(name) + " is loaded" + (typeof pct === "number"
        ? (pct >= 100 ? ", all on the graphics card" : ", " + pct + "% on the graphics card, the rest on the processor") : "")];
    });
  }

  function answerMeta(m) {
    const parts = [];
    if (m.model) parts.push(modeTitle(m.model) || modelLabel(m.model));  // spec 043 FR-13: "Qwen4 \u00b7 Coder"
    if (m.speed) parts.push(m.speed + " tokens a second");
    return parts.join(" · ");
  }

  // ---- This chat: the panel on the right (a column on a wide window, over the chat on a narrower one)
  function setPanel(open, remember = true) {
    ui.panel.hidden = !open;
    ui.panelBtn.setAttribute("aria-pressed", open ? "true" : "false");
    if (remember && panelBeside()) prefs.set("panel", open ? "1" : "0");
    if (open) { renderPanel(); pollBackground(); } else clearTimeout(bgTimer);
  }

  function togglePanel() {
    setPanel(ui.panel.hidden);
    if (!ui.panel.hidden && !panelBeside()) ui.panelClose.focus();
  }

  // ---- spec 027: what runs in the background (the Background section of the This chat panel)
  // Read from the server every 20 s while the panel is open; never while it is closed (one reading takes the
  // server about 2 s of PowerShell, which itself uses the processor the model may need; spec 029, was 6 s).
  let bgTimer = 0, bgBusy = false;
  async function pollBackground() {
    clearTimeout(bgTimer);
    if (ui.panel.hidden || document.hidden) return;
    if (!bgBusy) {
      bgBusy = true;
      try { state.bg = await api("/api/background"); } catch { state.bg = state.bg || null; }
      bgBusy = false;
      renderPanel();
    }
    bgTimer = setTimeout(pollBackground, 20000);
  }
  function showBackground() {
    if (ui.panel.hidden) setPanel(true);
    pollBackground();
    const s = ui.panelBody.querySelector(".cp-bg");
    if (s) s.scrollIntoView({ block: "start", behavior: "smooth" });
  }
  const gb = (bytes) => (bytes / 1024 ** 3).toFixed(1) + " GB";

  function backgroundSection(sec) {
    const s = sec("Background");
    s.classList.add("cp-bg");
    const bg = state.bg;
    // this app: the reply, the models kept loaded, and the app's own work
    const rows = [];
    if (state.busy && state.chat) rows.push(["run", "Writing a reply in " + (state.chat.title || "this chat")]);
    rows.push(...loadedRows());
    const app = (bg && bg.app) || {};
    if (state.waking || app.waking) rows.push(["run", "Waking " + modelLabel(state.waking || app.waking) + " while you type"]);
    if (app.pictures) rows.push(["run", modelLabel(app.pictures) + " is looking at a picture for the chat"]);
    const docs = app.documents || {};
    if (docs.state === "working") {
      rows.push(["run", "Updating document search" + (docs.total ? " (" + docs.done + " of " + docs.total + " files)" : "")
        + (docs.file ? ": " + docs.file : "")]);
    }
    s.append(el("h4", "cp-h4", "This app"));
    const loadedNames = Object.keys(state.loaded || {});
    if (loadedNames.length && !state.busy) {
      // spec 029: a model larger than the card stays 30 minutes; this frees the card and memory now
      const b = el("button", "ghost chip cp-unload", "Unload now");
      b.type = "button";
      b.title = "Take the loaded model off the graphics card and out of memory now, for a game or another program. It loads again when you write.";
      b.addEventListener("click", async () => {
        b.disabled = true;
        try {
          const r = await api("/api/unload", { method: "POST", body: {} });
          toast(r.unloaded && r.unloaded.length ? "Unloaded " + r.unloaded.map(modelLabel).join(", ") : "No model was loaded");
        } catch (e) { toast(e.message || "Could not unload the model"); }
        await refreshStatus();
        renderPanel();
      });
      s.append(b);
    }
    if (!rows.length) s.append(el("p", "cp-empty", "Nothing is running. No model is loaded."));
    else {
      const list = el("ul", "cp-steps");
      for (const [kind, text] of rows) {
        const li = el("li", kind === "run" ? "run" : "done");
        li.append(kind === "run" ? dots() : icon("spark", 14));
        const t = el("span", null, text);
        t.title = text;
        li.append(t);
        list.append(li);
      }
      s.append(list);
    }
    // this PC
    s.append(el("h4", "cp-h4", "This PC"));
    const pc = bg && bg.pc;
    if (!pc) { s.append(el("p", "cp-empty", "Checking...")); return s; }
    if (!pc.ok) { s.append(el("p", "cp-empty", "Could not read what runs on this PC.")); return s; }
    const lowMem = pc.mem_total && pc.mem_free < 1.5 * 1024 ** 3;  // background.LOW_MEMORY (spec 029)
    s.append(el("p", "cp-sub cp-pc" + ((pc.cpu_others || 0) >= 25 || lowMem ? " warn" : ""),
      "Processor " + pc.cpu + "% busy · " + gb(pc.mem_free) + " of " + gb(pc.mem_total) + " memory free"));
    if (pc.card_total) {
      // (a full card is normal for a model larger than it: Ollama fills it on purpose; spec 029)
      s.append(el("p", "cp-sub cp-pc",
        "Graphics card " + gb(pc.card_used) + " of " + gb(pc.card_total) + " in use"
        + (pc.card_engine > 100 * 1024 ** 2 ? " · the model " + gb(pc.card_engine) : "")));
    }
    const dl = el("dl", "cp-rows cp-progs");
    for (const p of pc.programs || []) {
      const d = el("div", p.model ? "model" : "");
      const dt = el("dt", null, p.name + (p.count > 1 ? " (" + p.count + ")" : ""));
      dt.title = p.name;
      d.append(dt, el("dd", null, (p.cpu >= 1 ? Math.round(p.cpu) + "% · " : "") + gb(p.mem)));
      dl.append(d);
    }
    s.append(dl);
    const why = Array.isArray(pc.slow) ? pc.slow : [];  // the server's reasons (background.slow_reasons)
    if (why.length) {
      // spec 029: what slows the model down right now, from this reading (measured 11 Dec 2026: Qwen4 fell from
      // 47 to 4.5 tokens/s in steps with the card nearly full and little memory free)
      s.append(el("h4", "cp-h4", "What may slow the model"));
      const ul = el("ul", "cp-why");
      for (const w of why) ul.append(el("li", null, w));
      s.append(ul);
    }
    const users = pc.card_users || [];
    if (users.length && loadedNames.length) {
      const cd = el("dl", "cp-rows cp-progs");
      for (const p of users) {
        const d = el("div");
        const dt = el("dt", null, p.name);
        dt.title = p.name;
        d.append(dt, el("dd", null, gb(p.card) + " of the card"));
        cd.append(d);
      }
      s.append(el("p", "cp-sub", "Other programs using the graphics card:"), cd);
    }
    s.append(el("p", "cp-sub", "Nothing here is closed by the app."));
    return s;
  }


  // ---- spec 023: the assistant's plan as a checklist (the update_plan tool)
  // The newest plan of the newest task: after the owner's last message, so a new message clears it.
  function newestPlan(chat) {
    for (let i = chat.messages.length - 1; i >= 0; i--) {
      const m = chat.messages[i];
      if (m.role === "user" && !m.mid) return null;
      if (m.role === "tool" && Array.isArray(m.plan) && m.plan.length) return m.plan;
    }
    // spec 041: a continued chat goes on with the plan of the chat before it, until the owner asks something new
    return chat.handoff && Array.isArray(chat.handoff.plan) && chat.handoff.plan.length ? chat.handoff.plan : null;
  }
  // the steps taken since the owner's last message
  function stepsThisTask(chat) {
    let n = 0;
    for (let i = chat.messages.length - 1; i >= 0 && !(chat.messages[i].role === "user" && !chat.messages[i].mid); i--) {
      if (chat.messages[i].role === "tool") n++;
    }
    return n;
  }
  const planCount = (plan) => plan.filter((s) => s.status === "done").length + " of " + plan.length + " done";
  // done: a tick; now: moving dots while it works (else a ring); to do: an empty ring
  function planList(plan, live) {
    const list = el("ul", "cp-steps plan-list");
    for (const s of plan) {
      const kind = s.status === "done" ? "done" : s.status === "now" ? (live ? "run" : "now") : "next";
      const li = el("li", kind);
      if (kind === "done") li.append(icon("check", 14));
      else if (kind === "run") li.append(dots());
      else li.append(el("i", "cp-ring"));
      const t = el("span", null, s.step);
      t.dir = "auto";
      t.title = s.step;
      li.append(t);
      list.append(li);
    }
    return list;
  }
  // Pinned above the message box. Open while the assistant works, folded once it is done; the owner's own
  // click wins until the next task.
  let planOpen = null, planTask = null;
  function renderPlan() {
    const card = els.planCard;
    if (!card) return;
    const chat = state.chat, plan = chat && hasChat() ? newestPlan(chat) : null;
    // a task is the owner's last message: a click to fold or open holds until the next one
    const task = chat ? chat.id + ":" + chat.messages.filter((m) => m.role === "user" && !m.mid).length : null;
    if (task !== planTask) { planTask = task; planOpen = null; }
    if (!plan) { card.hidden = true; return; }
    const live = state.busy && state.chat === chat;
    const open = planOpen === null ? live : planOpen;
    const head = el("button", "plan-head");
    head.type = "button";
    head.setAttribute("aria-expanded", open ? "true" : "false");
    head.append(icon("steps", 15), el("b", null, "Plan"), el("span", "plan-count", planCount(plan)));
    const now = plan.find((s) => s.status === "now");
    const t = el("span", "plan-now", !open && now && live ? now.step : "");
    t.dir = "auto";
    head.append(t, icon(open ? "down" : "up", 14));
    head.addEventListener("click", () => { planOpen = !open; renderPlan(); });
    card.replaceChildren(head);
    if (open) card.append(planList(plan, live));
    card.hidden = false;
  }

  // The steps of the newest answer (after the owner's last message): done, refused, failed, running, waiting.
  function newestRun(chat) {
    let start = chat.messages.length - 1;
    while (start >= 0 && !(chat.messages[start].role === "user" && !chat.messages[start].mid)) start--;
    const rows = [];
    let pending = [];
    for (let i = start + 1; i < chat.messages.length; i++) {
      const m = chat.messages[i];
      if (m.role === "assistant") pending = (m.tool_calls || []).slice();
      else if (m.role === "tool") {
        pending.shift();
        const blocked = m.ok === false && /^Refused/.test(m.label || "");
        rows.push({ text: m.label || describeCall({ name: m.tool_name, arguments: {} }),
          kind: blocked ? "blocked" : m.ok === false ? "failed" : "done" });
      }
    }
    if (state.busy && state.chat === chat) {
      pending.forEach((call, i) => rows.push({ text: describeCall(call),
        kind: i > 0 ? "next" : state.phase === "waiting" ? "wait" : "run" }));
      if (!pending.length) {
        rows.push({ text: state.phase === "summarising" ? "Summarising the older part" : state.liveStage || "Writing the answer", kind: "run" });
      }
    }
    return rows;
  }

  const USED = [
    ["Files read", ["read_file", "read_skill_file"]], ["Folders looked in", ["list_folder"]],
    ["Searches of your files", ["find_files", "search_text", "search_documents"]], ["Web searches and pages", ["web_search", "open_page"]],
    ["Files saved or changed", ["write_file", "edit_file", "download_file"]], ["Commands run", ["run_command"]],
    ["Mail looked at", ["search_mail", "read_mail"]],
  ];
  function usedCounts(chat) {
    const ran = chat.messages.filter((m) => m.role === "tool" && m.ok !== false);
    return USED.map(([label, names]) => [label, ran.filter((m) => names.includes(m.tool_name)).length])
      .filter(([, n], i) => n > 0 || i < 4);  // the first four always, the others once used
  }

  function renderPanel() {
    if (ui.panel.hidden) return;
    const chat = state.chat, has = hasChat(), remote = !!state.settings.remote;
    const sec = (title) => { const s = el("section", "cp-sec"); s.append(el("h3", null, title)); return s; };
    const parts = [];
    const plan = has ? newestPlan(chat) : null;
    if (plan) {  // spec 023
      const s = sec("Plan · " + planCount(plan));
      s.append(planList(plan, state.busy && state.chat === chat));
      parts.push(s);
    }
    const pinned = pinsSection(sec, chat);  // spec 042 FR-3
    if (pinned) parts.push(pinned);
    // what the assistant is doing, or did for the newest answer
    if (!has) {
      const s = sec("Working now");
      s.append(el("p", "cp-empty", "Nothing yet. Each step shows here as the assistant takes it."));
      parts.push(s);
    } else {
      const rows = newestRun(chat), live = state.busy && state.chat === chat;
      const s = sec(live ? "Working now" : "Newest answer");
      if (!rows.length) s.append(el("p", "cp-empty", "No steps: it answered straight away."));
      const shown = rows.slice(-7);
      if (shown.length) {
        const list = el("ul", "cp-steps");
        for (const r of shown) {
          const li = el("li", r.kind);
          if (r.kind === "run") li.append(stageMark(r.text));
          else if (r.kind === "wait" || r.kind === "next") li.append(el("i", "cp-ring"));
          else li.append(icon(r.kind === "failed" ? "close" : r.kind === "blocked" ? "shield" : "check", 14));
          const t = el("span", null, r.text);
          t.dir = "auto";
          t.title = r.text;
          li.append(t);
          if (r.kind === "wait") li.append(el("em", null, "Waiting for you"));
          list.append(li);
        }
        s.append(list);
      }
      if (rows.length > shown.length) s.append(el("p", "cp-more", (rows.length - shown.length) + " earlier steps are in the chat."));
      parts.push(s);
    }
    // the chat's own folders
    const dirs = chatDirs(), off = !state.settings.access.read;
    const fold = sec(dirs.length > 1 ? "Folders" : "Folder");
    if (!dirs.length) fold.append(el("p", "cp-empty", "None. With a folder, this chat reads, saves and runs commands there."));
    dirs.forEach((path, i) => {
      const row = el("div", "cp-folder" + (off ? " off" : ""));
      row.title = path;
      const words = el("div");
      words.append(el("b", null, baseName(path) || path),
        el("small", null, off ? "Not in use: Read my files is off" : path + (i === 0 && state.settings.access.write ? " · saves here" : "")));
      row.append(icon("folder", 18), words);
      if (!remote) {
        const open = el("button", "cp-link", "Open");
        open.type = "button";
        open.setAttribute("aria-label", "Open " + (baseName(path) || path) + " in Explorer");
        open.addEventListener("click", async () => {
          try { await api("/api/access/open-folder", { method: "POST", body: { path } }); } catch (e) { toast(e.message); }
        });
        row.append(open);
      }
      fold.append(row);
    });
    if (!remote) {
      const add = toolButton("plus", dirs.length ? "Add another folder" : "Give this chat a folder");
      add.classList.add("cp-add");
      add.addEventListener("click", pickChatFolder);
      fold.append(add);
    }
    parts.push(fold);
    if (has) parts.push(branchesSection(sec, chat));  // spec 028
    parts.push(backgroundSection(sec));  // spec 027
    if (has) {
      // what it used, and how full its memory is
      const used = sec("Used so far");
      const dl = el("dl", "cp-rows");
      for (const [label, n] of usedCounts(chat)) {
        const d = el("div");
        d.append(el("dt", null, label), el("dd", null, String(n)));
        dl.append(d);
      }
      used.append(dl);
      parts.push(used);
      const model = chat.model || currentModel(), info = modelInfo(model), room = model ? roomFor(model) : 0;
      const mem = sec("Memory");
      if (info && info.cloud) mem.append(el("p", "cp-empty", "Answered on Ollama's servers, so there is no memory bar."));
      else if (room) {
        const pct = Math.max(1, Math.min(100, Math.round(Budget.estimate(chat, fixedCost(chat)) / room * 100)));
        const line = el("div", "cp-mem" + (pct >= 90 ? " full" : pct >= 70 ? " warn" : ""));
        const bar = el("span", "ctx-bar"), fill = el("span", "ctx-fill");
        fill.style.width = pct + "%";
        bar.append(fill);
        line.append(bar, el("span", null, pct + "% of " + room.toLocaleString()));
        // what fills it, in tokens: the app's own part (part by part after an answer), the summary, the messages
        const rows = el("dl", "cp-rows");
        for (const [label, n] of Budget.memoryParts(chat, fixedCost(chat), fixedParts.get(chat))) {
          const d = el("div");
          d.append(el("dt", null, label), el("dd", null, n.toLocaleString()));
          rows.append(d);
        }
        mem.append(line, rows,
          el("p", "cp-sub", "In tokens. At 70%, older step results and the older part of the chat are made smaller."));
        if (pct >= 70) {  // spec 041
          const go = el("button", "btn cp-continue");
          go.type = "button";
          go.append(icon("branch", 15), el("span", null, "Continue in a new chat"));
          go.addEventListener("click", continueChat);
          mem.append(el("p", "cp-sub", "A new chat that starts from a handoff of this one has room again."), go);
        }
      }
      const ready = readyLine(chat);  // spec 042 FR-2
      if (ready) mem.append(ready);
      const night = nightLine(chat);  // spec 042 FR-6
      if (night) mem.append(night);
      refreshReady(chat);
      const last = chat.messages.slice().reverse().find((m) => m.role === "assistant" && m.content && m.model);
      if (last) mem.append(el("p", "cp-sub", "Newest answer: " + answerMeta(last) + "."));
      if (mem.childNodes.length > 1) parts.push(mem);
      const acts = el("div", "cp-acts");
      const b = (iconName, text, run, pressed) => {
        const x = el("button", "btn");
        x.type = "button";
        x.append(icon(iconName, 15), el("span", null, text));
        if (pressed != null) x.setAttribute("aria-pressed", pressed ? "true" : "false");
        x.addEventListener("click", run);
        return x;
      };
      acts.append(b("pencil", "Rename", startRename), b("pin", chat.pinned ? "Pinned" : "Pin", () => togglePin(chat.id), !!chat.pinned),
        b("download", "Save", exportChat), b("branch", "Continue in new chat", continueChat),  // spec 041
        b("side", "Continue with another chat\u2026", openMerge), b("copy", "Copy as brief", copyBrief));  // spec 042
      parts.push(acts);
    }
    ui.panelBody.replaceChildren(...parts);
  }

  // ---- the start screen: recent chats and the folders the owner's chats work in
  // A folder opens the newest chat that has it: folders are only ever added through the Windows folder window.
  function recentFolders() {
    const byChat = state.settings.chat_folders || {};
    const seen = new Map();
    for (const c of state.chats) {  // newest first
      for (const path of byChat[c.id] || []) {
        const key = path.toLowerCase();
        if (!seen.has(key)) seen.set(key, { path, chat: c.id, updated: c.updated });
      }
    }
    return [...seen.values()];
  }

  function startMore() {
    if (!state.chats.length) return null;
    const wrap = el("div", "start-more");
    const row = (iconName, text, small, run, tip) => {
      const b = el("button", "start-row");
      b.type = "button";
      if (tip) b.title = tip;
      const t = el("span", null, text);
      t.dir = "auto";
      b.append(icon(iconName, 16), t, el("small", null, small));
      b.addEventListener("click", run);
      return b;
    };
    const chats = el("section", "start-sec");
    chats.append(el("h3", null, "Recent chats"));
    for (const c of state.chats.slice(0, 4)) chats.append(row("chat", c.title, whenShort(c.updated), () => openChat(c.id)));
    const folders = el("section", "start-sec");
    folders.append(el("h3", null, "Recent folders"));
    const list = recentFolders().slice(0, 4);
    for (const f of list) {
      folders.append(row("folder", baseName(f.path) || f.path, whenShort(f.updated), () => openChat(f.chat),
        f.path + "\nOpens the newest chat that works in this folder."));
    }
    if (!list.length) {
      folders.append(el("p", "cp-empty", state.settings.remote ? "Folders are given to a chat at the PC."
        : "None yet. Give a chat a folder with the folder button in the message box."));
    }
    wrap.append(chats, folders);
    return wrap;
  }

  function refreshWelcome() {
    if (state.chat && state.chat.messages.length) return;
    const now = els.messages.querySelector(".welcome");
    if (now) now.replaceWith(welcome());
  }

  // ---- Settings: light or dark, text size, accent. Kept in this browser; theme.js puts them on <html> early.
  const LOOK = { theme: ["system", "light", "dark"], textSize: ["small", "normal", "large"], accent: ["teal", "blue", "olive", "graphite"] };
  const LOOK_KEY = { theme: "theme", textSize: "size", accent: "accent" };

  // ---- spec 042: the two settings kept on the PC (FR-4 the note model, FR-6 the night tidy-up)
  const noteChoices = (models) => [{ value: "", label: "The chat's own model" }]
    .concat(models.filter((m) => !m.cloud).map((m) => ({ value: m.name, label: m.label || m.name })));
  async function changeAppSetting(change) {
    try {
      state.settings = await api("/api/settings", { method: "PUT", body: change });
      return true;
    } catch (e) {
      toast("That could not be saved: " + e.message);
      return false;
    }
  }
  function fillAppSettings() {
    const pick = $("noteModel"), night = $("nightTidy"), s = state.settings || {};
    const remote = !!s.remote;
    const choices = noteChoices(state.models || []);
    pick.replaceChildren(...choices.map((c) => { const o = el("option", null, c.label); o.value = c.value; return o; }));
    pick.value = choices.some((c) => c.value === s.note_model) ? s.note_model : "";
    night.checked = s.night_tidy !== false;
    pick.disabled = night.disabled = remote;
    const enginePick = $("enginePick");  // spec 043 FR-12
    enginePick.value = s.engine === "basalt" ? "basalt" : "ollama";
    enginePick.disabled = remote;
    $("noteRow").hidden = s.engine === "basalt";  // Basalt's one model writes the notes itself, in the chat's mode
    $("pcSetNote").textContent = remote ? "Changed at the PC." : "Kept on the PC.";
  }
  function wireAppSettings() {
    const pick = $("noteModel"), night = $("nightTidy");
    pick.addEventListener("change", async () => {
      if (!(await changeAppSetting({ note_model: pick.value }))) fillAppSettings();
    });
    night.addEventListener("change", async () => {
      if (!(await changeAppSetting({ night_tidy: night.checked }))) fillAppSettings();
    });
    $("enginePick").addEventListener("change", async () => {  // spec 043
      await changeEngine($("enginePick").value);
      fillAppSettings();  // as saved: the old engine if it could not be changed
      renderFits();  // spec 044: its note names the engine
    });
    for (const r of ui.fits.seg.querySelectorAll('input[name="fitsUse"]')) {  // spec 044
      r.addEventListener("change", () => { if (r.checked) { state.fitsUse = r.value; renderFits(); } });
    }
    ui.fits.again.addEventListener("click", () => loadFits(true));
  }

  // ---- spec 044: what llmfit says fits this PC. The list is the server's (fits.py); here it is only drawn.
  const FIT_USES = ["everyday", "coder", "thinker"];
  const FITS_UNREAD = { found: true, error: "The list could not be read", pc: null, lists: { everyday: [], coder: [], thinker: [] } };
  // Only what the page draws, from the server's answer; null when it is not an answer.
  function fitsOf(data) {
    if (!data || typeof data !== "object" || Array.isArray(data)) return null;
    const text = (v) => (typeof v === "string" ? v : "");
    const num = (v) => (typeof v === "number" && isFinite(v) && v > 0 ? v : null);
    const row = (r) => (r && typeof r === "object" && text(r.name)
      ? { name: text(r.name), by: text(r.by), size: text(r.size), kind: text(r.kind), needs: num(r.needs_gb),
          context: num(r.context), speed: num(r.speed), here: r.here === true }
      : null);
    const lists = {};
    for (const use of FIT_USES) {
      const rows = data.found === true && data.lists ? data.lists[use] : [];
      // null: the call for this list failed, which is not the same as "nothing fits"
      lists[use] = rows === null ? null : (Array.isArray(rows) ? rows : []).map(row).filter(Boolean).slice(0, 5);
    }
    if (data.found !== true) return { found: false, error: "", pc: null, lists };
    const pc = data.pc && typeof data.pc === "object"
      ? { cpu: text(data.pc.cpu), ram: num(data.pc.ram_gb), gpu: text(data.pc.gpu), vram: num(data.pc.vram_gb) }
      : null;
    return { found: true, error: text(data.error), pc, lists };
  }
  function pcWords(pc) {
    if (!pc) return "";
    const gb = (n) => Math.round(n) + " GB";
    const card = pc.gpu ? pc.gpu + (pc.vram ? ", " + gb(pc.vram) : "") : (pc.cpu ? "no graphics card found" : "");
    return [pc.cpu, pc.ram ? gb(pc.ram) + " memory" : "", card].filter(Boolean).join(" · ");
  }
  function fitWords(row) {
    return [row.size, row.kind, row.needs ? "needs " + row.needs + " GB" : "",
      row.speed ? "about " + row.speed + " tokens a second" : "",
      row.context ? "for chats up to " + row.context.toLocaleString("en-US") + " tokens" : ""].filter(Boolean).join(" · ");
  }
  function fitRow(row) {
    const node = el("div", "fit-row"), head = el("div", "fit-name");
    head.append(el("span", "fit-model", row.name));  // llmfit's words stay plain text
    if (row.by) head.append(el("span", "fit-by", "by " + row.by));
    if (row.here) head.append(el("span", "fit-here", "on this PC"));
    node.append(head, el("div", "fit-facts", fitWords(row)));
    return node;
  }
  function fitsNote() {
    return "Picked by llmfit from its own list of open models, many of them little-known uploads. The speeds are its "
      + "estimates, not measured on this PC." + (state.kind === "basalt" ? " The model this app runs on Basalt is not in that list." : "");
  }
  function renderFits() {
    const f = state.fits, busy = state.fitsBusy, at = ui.fits;
    const ok = !!(f && f.found && !f.error);
    at.pc.textContent = ok ? pcWords(f.pc) : "";
    at.pc.hidden = !at.pc.textContent;
    at.seg.hidden = !ok;
    for (const r of at.seg.querySelectorAll('input[name="fitsUse"]')) r.checked = r.value === state.fitsUse;
    const list = ok ? f.lists[state.fitsUse] : [];
    const rows = (list || []).map(fitRow);
    let none = "";
    if (!f) none = busy ? "Asking llmfit. This takes about five seconds." : "";
    else if (!f.found) none = "llmfit is not on this PC. It is a free program that says which open models a PC can run: github.com/AlexsJones/llmfit";
    else if (f.error) none = f.error + ".";
    else if (list === null) none = "llmfit did not answer.";  // this list only: the others stay
    else if (!rows.length) none = "Nothing in llmfit's list fits.";
    at.list.replaceChildren(...(none ? [el("div", "fit-none", none)] : rows));
    at.note.textContent = ok ? fitsNote() : "";
    at.note.hidden = !ok;
    at.again.hidden = !f || !!(state.settings && state.settings.remote);  // from the phone the list is read only
    at.again.disabled = busy;
    at.again.textContent = busy ? "Asking llmfit…" : "Check again";
  }
  async function loadFits(fresh) {
    if (state.fitsBusy) return;  // one look at a time
    state.fitsBusy = true;
    renderFits();
    try {
      state.fits = fitsOf(await api("/api/fits", fresh ? { method: "POST", body: {} } : {})) || FITS_UNREAD;
    } catch {
      state.fits = FITS_UNREAD;
    }
    state.fitsBusy = false;
    renderFits();
  }

  // 46.2: what is using the graphics card now, one line under the engine in Settings (asked 19 Dec 2026: "what is
  // using my gpu now ?"). Read when Settings opens; hidden when the card cannot be read.
  async function loadCardLine() {
    let line = "";
    try {
      const r = await api("/api/background");
      line = r && r.pc && typeof r.pc.card_line === "string" ? r.pc.card_line : "";
    } catch { line = ""; }
    ui.cardLine.textContent = line;
    ui.cardLine.hidden = !line;
  }

  function openSettings() {
    closeSide();
    fillAppSettings();  // spec 042
    loadFits(false);  // spec 044: the kept list comes at once; a first look takes about five seconds
    loadCardLine();  // 46.2: what works on the graphics card now (about 1.5 s)
    for (const [name, allowed] of Object.entries(LOOK)) {
      const now = docRoot.dataset[LOOK_KEY[name]];
      const value = allowed.includes(now) ? now : allowed[name === "textSize" ? 1 : 0];
      for (const r of ui.settings.querySelectorAll('input[name="' + name + '"]')) r.checked = r.value === value;
    }
    ui.settings.showModal();
  }

  // ---- the command box (Ctrl+K): chats, actions and folders in one list
  let cmdItems = [], cmdAt = 0;

  function cmdActions() {
    const has = hasChat(), chat = state.chat, remote = !!state.settings.remote;
    return [
      { label: "New chat", icon: "plus", keys: ["Ctrl", "Shift", "O"], run: newChat },
      !els.modelMenu.hidden && { label: "Change the model", icon: "spark", hint: els.modelBtnText.textContent, run: () => setModelMenu(true) },
      has && { label: "Rename this chat", icon: "pencil", run: startRename },
      has && { label: chat.pinned ? "Unpin this chat" : "Pin this chat", icon: "pin", run: () => togglePin(chat.id) },
      has && { label: "Save this chat as a file", icon: "download", run: exportChat },
      !remote && { label: "Give this chat a folder", icon: "folder", run: pickChatFolder },
      { label: ui.panel.hidden ? "Show the This chat panel" : "Hide the This chat panel", icon: "panelR", keys: ["Ctrl", "Shift", "L"], run: togglePanel },
      has && { label: "Start a side chat", icon: "side", hint: "A question on the side; this chat stays as it is", run: sideChat },
      has && { label: "Continue in a new chat", icon: "branch", hint: "A fresh chat that starts from a handoff of this one", run: continueChat },
      has && { label: "Continue with another chat\u2026", icon: "side", hint: "A new chat from the handoffs of this chat and another", run: openMerge },
      has && { label: "Copy as brief", icon: "copy", hint: "The handoff, plan, pins and notes as Markdown", run: copyBrief },  // spec 042
      { label: "Show background tasks", icon: "spark", hint: "What the app and this PC are running", run: showBackground },
      !isNarrow() && { label: docRoot.dataset.side === "hidden" ? "Show the chat list" : "Hide the chat list", icon: "panel",
        keys: ["Ctrl", "Shift", "S"], run: toggleSide },
      { label: "Open Access", icon: "shield", hint: "What the assistant may do", run: openAccess },
      { label: "Open Settings", icon: "sliders", hint: "Light or dark, text size, accent", run: openSettings },
      has && { label: "Delete this chat", icon: "trash", hint: "You can undo it", run: () => deleteChat(chat) },
    ].filter(Boolean);
  }

  function buildCmd() {
    const q = ui.cmdInput.value.trim().toLowerCase();
    const fits = (text) => !q || String(text || "").toLowerCase().includes(q);
    const openId = state.chat ? state.chat.id : "";
    const chats = state.chats.filter((c) => fits(c.title))
      .sort((a, b) => (b.pinned ? 1 : 0) - (a.pinned ? 1 : 0)).slice(0, q ? 8 : 5)
      .map((c) => ({ label: c.title, icon: c.pinned ? "pin" : "chat", hint: c.id === openId ? "open now" : whenShort(c.updated), run: () => openChat(c.id) }));
    const folders = recentFolders().filter((f) => fits(baseName(f.path)) || fits(f.path)).slice(0, 4)
      .map((f) => ({ label: baseName(f.path) || f.path, icon: "folder", hint: "its newest chat", run: () => openChat(f.chat) }));
    const groups = [["Chats", chats], ["Actions", cmdActions().filter((a) => fits(a.label))], ["Folders", folders]];
    cmdItems = [];
    const nodes = [];
    for (const [title, items] of groups) {
      if (!items.length) continue;
      const head = el("div", "cmd-group", title);
      head.setAttribute("role", "presentation");
      nodes.push(head);
      for (const it of items) {
        const i = cmdItems.length;
        cmdItems.push(it);
        const row = el("div", "cmd-item");
        row.id = "cmd-" + i;
        row.setAttribute("role", "option");
        const t = el("span", null, it.label);
        t.dir = "auto";
        row.append(icon(it.icon, 16), t);
        if (it.keys) { const k = el("small"); for (const key of it.keys) k.append(el("kbd", null, key)); row.append(k); }
        else if (it.hint) row.append(el("small", null, it.hint));
        row.addEventListener("click", () => runCmd(i));
        row.addEventListener("mousemove", () => { if (cmdAt !== i) moveCmd(i); });
        nodes.push(row);
      }
    }
    if (!cmdItems.length) nodes.push(el("p", "cmd-none", "Nothing found. Try other words."));
    ui.cmdList.replaceChildren(...nodes);
    moveCmd(0);
  }

  function moveCmd(i) {
    if (!cmdItems.length) { ui.cmdInput.removeAttribute("aria-activedescendant"); return; }
    cmdAt = (i + cmdItems.length) % cmdItems.length;
    for (const row of ui.cmdList.querySelectorAll(".cmd-item")) row.setAttribute("aria-selected", row.id === "cmd-" + cmdAt ? "true" : "false");
    ui.cmdInput.setAttribute("aria-activedescendant", "cmd-" + cmdAt);
    const now = $("cmd-" + cmdAt);
    if (now) now.scrollIntoView({ block: "nearest" });
  }

  function runCmd(i) {
    const it = cmdItems[i];
    if (!it) return;
    ui.cmd.close();
    it.run();
  }

  function openCmd() {
    if (ui.cmd.open) { ui.cmdInput.select(); return; }
    if (els.dialog.open || ui.settings.open) return;
    closeSide();
    setModelMenu(false);
    ui.cmdInput.value = "";
    buildCmd();
    ui.cmd.showModal();
    ui.cmdInput.focus();
  }

  // ---- hide the chat list on a wide window (on a narrow one it is a drawer already)
  function toggleSide() {
    if (isNarrow()) { if (els.app.classList.contains("side-open")) closeSide(); else openSide(); return; }
    const hide = docRoot.dataset.side !== "hidden";
    if (hide) docRoot.dataset.side = "hidden"; else delete docRoot.dataset.side;
    prefs.set("sideHidden", hide ? "1" : "0");
    (hide ? ui.showSide : ui.hideSide).focus();
  }

  function wire022() {
    // The end of a chat stays in view while it is followed, also when the message box grows (a folder chip) or an
    // answer's footer is added after the scroll (finish review, 11 Dec 2026).
    const keepEnd = () => { if (following) { els.thread.scrollTop = els.thread.scrollHeight; lastTop = els.thread.scrollTop; } };
    const sizes = new ResizeObserver(keepEnd);
    sizes.observe(els.thread);
    sizes.observe(els.messages);
    ui.search.addEventListener("input", () => { listFilter = ui.search.value; renderChatList(); });
    ui.search.addEventListener("keydown", (e) => {
      const first = els.list.querySelector(".chat-open");
      if (e.key === "Escape" && ui.search.value) { e.preventDefault(); e.stopPropagation(); ui.search.value = ""; listFilter = ""; renderChatList(); }
      else if (e.key === "Enter" && first) { e.preventDefault(); first.click(); }
      else if (e.key === "ArrowDown" && first) { e.preventDefault(); first.focus(); }
    });
    ui.hideSide.addEventListener("click", toggleSide);
    ui.showSide.addEventListener("click", toggleSide);
    ui.settingsBtn.addEventListener("click", openSettings);
    ui.settingsClose.addEventListener("click", () => ui.settings.close());
    ui.settings.addEventListener("click", (e) => { if (e.target === ui.settings) ui.settings.close(); });
    ui.settings.addEventListener("change", (e) => {
      const t = e.target;
      if (!Object.hasOwn(LOOK, t.name) || !LOOK[t.name].includes(t.value)) return;
      prefs.set(t.name, t.value);
      docRoot.dataset[LOOK_KEY[t.name]] = t.value;
    });
    ui.renameBtn.addEventListener("click", startRename);
    els.title.addEventListener("dblclick", startRename);
    ui.titleEdit.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); endRename(true); ui.renameBtn.focus(); }
      else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); endRename(false); ui.renameBtn.focus(); }
    });
    ui.titleEdit.addEventListener("blur", () => endRename(true));
    ui.pinBtn.addEventListener("click", () => { if (state.chat) togglePin(state.chat.id); });
    ui.exportBtn.addEventListener("click", exportChat);
    ui.sideBtn.addEventListener("click", sideChat);
    ui.panelBtn.addEventListener("click", togglePanel);
    // the memory bar opens the panel, whose Memory section says what fills it (also on the phone: no hover there)
    const openMemory = () => { if (ui.panel.hidden) togglePanel(); };
    els.ctxMeter.addEventListener("click", openMemory);
    els.ctxMeter.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openMemory(); }
    });
    ui.panelClose.addEventListener("click", () => { setPanel(false); ui.panelBtn.focus(); });
    ui.cmdBtn.addEventListener("click", openCmd);
    ui.cmdInput.addEventListener("input", buildCmd);
    ui.cmdInput.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); moveCmd(cmdAt + 1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); moveCmd(cmdAt - 1); }
      else if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); runCmd(cmdAt); }
    });
    ui.cmd.addEventListener("click", (e) => { if (e.target === ui.cmd) ui.cmd.close(); });
    // Shortcuts. Caught before the page's other key handlers, so Escape closes the panel and not the reply.
    window.addEventListener("keydown", (e) => {
      const mod = e.ctrlKey || e.metaKey, key = e.key.toLowerCase();
      if (mod && !e.shiftKey && !e.altKey && key === "k") { e.preventDefault(); if (ui.cmd.open) ui.cmd.close(); else openCmd(); return; }
      if (els.dialog.open || ui.settings.open || ui.cmd.open) return;
      if (mod && e.shiftKey && !e.altKey && key === "o") { e.preventDefault(); newChat(); }
      else if (mod && e.shiftKey && !e.altKey && key === "s") { e.preventDefault(); toggleSide(); }
      else if (mod && e.shiftKey && !e.altKey && key === "l") { e.preventDefault(); togglePanel(); }
      else if (mod && !e.shiftKey && e.key === "/") { e.preventDefault(); els.input.focus(); }
      else if (e.key === "Escape" && !ui.panel.hidden && !panelBeside()
        && (ui.panel.contains(document.activeElement) || document.activeElement === document.body)) {
        e.stopPropagation();
        setPanel(false);
        ui.panelBtn.focus();
      }
    }, true);
    const wide = window.matchMedia("(min-width: 1181px)");
    setPanel(wide.matches && prefs.get("panel", "1") !== "0", false);
    wide.addEventListener("change", () => setPanel(wide.matches && prefs.get("panel", "1") !== "0", false));
  }

  // ------------------------------------------------------------ the conversation
  const views = new WeakMap();  // message -> { thinkingOpen }, view state that is not saved

  function welcome() {
    const box = el("div", "welcome");
    box.append(el("h2", null, "What can I help with?"), el("p", null, "Ask in English or Arabic. Your chats stay on this PC."));
    const grid = el("div", "starters");
    for (const [label, sub, prompt] of STARTERS) {
      const btn = el("button", "starter");
      btn.type = "button";
      btn.append(el("b", null, label), el("span", null, sub));
      btn.addEventListener("click", () => {
        els.input.value = prompt;
        autoGrow();
        updateSend();
        els.input.focus();
        els.input.setSelectionRange(prompt.length, prompt.length);
      });
      grid.append(btn);
    }
    box.append(grid);
    const more = startMore();  // spec 022
    if (more) box.append(more);
    return box;
  }

  function fileChip(name, onRemove) {
    const chip = el("span", "file-chip");
    chip.append(icon("file", 14), el("span", null, name));
    if (onRemove) {
      const rm = el("button");
      rm.type = "button";
      rm.setAttribute("aria-label", "Remove " + name);
      rm.append(icon("close", 12));
      rm.addEventListener("click", onRemove);
      chip.append(rm);
    }
    return chip;
  }

  function userNode(m) {
    const art = el("article", "msg user");
    const bubble = el("div", "bubble");
    if (m.images && m.images.length) {
      const pics = el("div", "pics");
      for (const b64 of m.images) {
        const img = el("img");
        img.alt = "Picture you sent";
        img.src = "data:image/jpeg;base64," + b64;
        pics.append(img);
      }
      bubble.append(pics);
    }
    if (m.files && m.files.length) {
      const chips = el("div", "file-chips");
      for (const f of m.files) chips.append(fileChip(f.name + (f.cut ? " (first part)" : "")));
      bubble.append(chips);
    }
    if (m.content) {
      const text = el("div", "bubble-text", m.content);
      text.dir = "auto";
      bubble.append(text);
    }
    art.append(bubble);
    if (m.content && state.chat && state.chat.messages.includes(m)) art.append(userTools(m, art));  // spec 022
    return art;
  }

  const thinkSpots = new WeakMap();  // message -> { follow, top }: where the owner left its live thinking box

  // The "Thinking" box of one reply. Where the owner scrolled to in it is kept per message, so a full redraw of
  // the chat keeps their place (bug thinking-autoscroll).
  function thinkingBox(m) {
    const box = el("details");
    const summary = el("summary");
    summary.addEventListener("click", () => views.set(m, { thinkingOpen: !box.open }));
    const text = el("div", "thinking-text");
    text.dir = "auto";
    const words = document.createTextNode("");
    text.append(words);
    box.append(summary, text);
    let spot = thinkSpots.get(m);
    if (!spot) thinkSpots.set(m, (spot = { follow: true, top: 0 }));
    text.addEventListener("scroll", () => {
      if (!text.isConnected || !box.classList.contains("live")) return;  // only the live box scrolls on its own
      spot.follow = atEnd(text);
      spot.top = text.scrollTop;
    }, { passive: true });
    if (!spot.follow) requestAnimationFrame(() => { text.scrollTop = spot.top; });
    return { box, summary, text, words, spot };
  }

  // 43.4 (spec 043 FR-19): what the model thought in a try that stopped before its answer (the engine was
  // restarted, or the reply ended without an answer). Closed until the owner opens it; never sent to the model.
  function earlierBox(text) {
    const box = el("details", "thinking earlier");
    const words = el("div", "thinking-text formatted");
    words.dir = "auto";
    words.append(markdown(text));
    box.append(el("summary", null, "How it reasoned before it stopped"), words);
    return box;
  }

  // The same boxes for a reply that ended without an answer: they stand above the line that says so.
  function lostNode(texts) {
    const art = el("article", "msg bot inner");
    const body = el("div", "body");
    for (const text of texts) body.append(earlierBox(text));
    art.append(body);
    return art;
  }

  // The thinking of tries that stopped, oldest first: only text, the newest six.
  function thoughts(list, more) {
    const out = (Array.isArray(list) ? list : []).filter((t) => typeof t === "string" && t.trim());
    if (typeof more === "string" && more.trim()) out.push(more);
    return out.slice(-6);
  }

  // The engine was restarted in the middle of a reply: what it had thought moves to the reply's earlier tries.
  function keepThinking(msg) {
    const all = thoughts(msg.earlier, msg.thinking);
    if (all.length) msg.earlier = all; else delete msg.earlier;
    delete msg.thinking;
  }

  // A reply ended without an answer (the engine stopped twice, or it was stopped while thinking): what it
  // thought stays with the chat, for as long as that request is the newest.
  function keepLost(chat, msg) {
    const texts = thoughts(msg.earlier, msg.thinking);
    if (texts.length) chat.lost = { n: chat.messages.length, texts };
  }

  // The next try of the same request (Try again, Start over, or Continue with its note for the model) takes
  // that thinking along; after a new message it is dropped.
  function takeLost(chat) {
    const lost = chat.lost;
    delete chat.lost;
    if (!lost || typeof lost.n !== "number") return null;
    const n = chat.messages.length, last = chat.messages[n - 1];
    const texts = thoughts(lost.texts);
    const same = n <= lost.n || (n === lost.n + 1 && !!last && last.resume === true)
      || chat.messages.slice(lost.n).every((m) => m.mid === true);  // spec 045: Send now, the task goes on
    return texts.length && same ? texts : null;
  }

  // One piece of the assistant's reply. `live` while it is being written; `last` adds "Try again";
  // `inner` is text said before a tool step (no buttons under it).
  function botView(m, opts) {
    const art = el("article", "msg bot" + (opts.inner ? " inner" : ""));  // inner: a remark between steps
    const body = el("div", "body");
    const tools = el("div", "msg-tools");
    art.append(body);
    if (!opts.inner) art.append(tools);
    const view = { node: art, live: !!opts.live, waitText: opts.waitText || "", started: Date.now(), render };
    let think = null;  // the thinking box, kept between renders so scrolling and selecting in it survive new words
    let past = null;   // 43.4: the boxes of tries that stopped, kept between renders so an opened one stays open
    function render() {
      // Everything after the thinking box is drawn again; the box itself stays (bug thinking-autoscroll).
      while (body.lastChild && !(think && body.lastChild === think.box) && body.lastChild !== past) body.lastChild.remove();
      const earlier = Array.isArray(m.earlier) ? m.earlier : [];
      if (earlier.length) {
        if (!past) { past = el("div", "earlier"); body.prepend(past); }
        while (past.children.length < earlier.length) past.append(earlierBox(earlier[past.children.length]));
      } else if (past) {
        past.remove();
        past = null;
      }
      const waited = Math.round((Date.now() - view.started) / 1000);
      const clock = view.live && waited >= 2 ? " · " + waited + " s" : "";
      const thinkingNow = view.live && !m.content;
      if (m.thinking) {
        // Shown as it thinks, folded away once the answer starts, unless the owner chose otherwise.
        if (!think) think = thinkingBox(m);
        const { box, summary, text, words, spot } = think;
        box.className = "thinking" + (thinkingNow ? " live" : "");
        const chosen = views.get(m);
        box.open = chosen ? chosen.thinkingOpen : thinkingNow;
        summary.textContent = thinkingNow ? "Thinking" + clock : "How it reasoned";
        if (!view.live && !think.formatted) {
          // finished: shown formatted (lists, code, bold) instead of raw marks (spec 015)
          text.replaceChildren(markdown(m.thinking));
          text.classList.add("formatted");
          think.formatted = true;
        } else if (!think.formatted) {
          if (m.thinking.startsWith(words.data)) words.appendData(m.thinking.slice(words.data.length));  // only the new words
          else words.data = m.thinking;
        }
        if (box.parentNode !== body) { if (past) past.after(box); else body.prepend(box); }
        // The live box follows the newest thought only while the owner has not scrolled up in it; otherwise it is
        // left alone, so a scroll the owner is making is not cut short.
        if (thinkingNow && spot.follow && text.isConnected) text.scrollTop = text.scrollHeight;
      } else if (think) {
        think.box.remove();
        think = null;
      }
      if (view.live) {
        // spec 022: the This chat panel names the same stage as this line in the chat
        const stage = m.content ? "Writing the answer" : m.thinking ? "Thinking" : (view.waitText || "Working on it");
        if (stage !== state.liveStage) { state.liveStage = stage; renderPanel(); }
      }
      if (m.content) {
        body.append(markdown(m.content));
      } else if (view.live && !m.thinking) {
        const wait = el("div", "waiting");
        wait.append(stageMark(view.waitText), el("span", null, (view.waitText || "Working on it") + clock));
        body.append(wait);
      }
      if (m.stopped && !view.live) body.append(el("div", "note", "Stopped before the end."));
      if (m.spare && !opts.inner) body.append(el("div", "note", "Basalt stopped twice. Ollama answered this one."));  // spec 046
      if (m.restarted) body.append(el("div", "note", "The engine restarted. Asked again."));  // spec 043 FR-6
      if (m.lowFree) {  // 43.2, spec 043 FR-16
        body.append(el("div", "note", "Memory is low (" + m.lowFree + " GB free): answers are slower. "
          + "Close programs you do not need."));
      }
      tools.replaceChildren();
      tools.removeAttribute("dir");
      if (mostlyArabic(m.content)) tools.dir = "rtl";  // under an Arabic reply, Copy and Try again sit on its side
      if (!view.live && !opts.inner) {
        const copy = toolButton("copy", "Copy");
        copy.addEventListener("click", () => copyText(m.content, copy));
        tools.append(copy);
        if (voice.speak && m.content) {  // spec 022: this one answer, read aloud
          const read = toolButton("speak", "Read aloud");
          read.addEventListener("click", () => readAloud(m.content));
          tools.append(read);
        }
        if (!state.settings.remote && m.content && !m.content.startsWith("Answer from a free cloud model")) {
          // spec 034: the question before this answer and the answer itself, kept for the models on this PC
          const keep = toolButton("book", "Keep as example");
          keep.title = "Keep your question and this answer, so the models on this PC can follow it for similar tasks";
          keep.addEventListener("click", () => keepExample(m, keep));
          tools.append(keep);
        }
        const fork = toolButton("branch", "Fork");  // spec 028
        fork.title = "A new chat with everything up to this answer";
        fork.addEventListener("click", () => { const i = state.chat ? state.chat.messages.indexOf(m) : -1; if (i >= 0) forkChat(i + 1, "fork"); });
        tools.append(fork);
        if (opts.last) {
          const again = toolButton("retry", "New answer");
          again.title = "Write a new answer to your last message";
          again.addEventListener("click", regenerate);
          tools.append(again);
        }
        const meta = answerMeta(m);  // spec 022: which model wrote it, and how fast
        if (meta) tools.append(el("span", "msg-meta", meta));
      }
    }
    render();
    return view;
  }

  async function keepExample(m, btn) {
    const chat = state.chat;
    const i = chat ? chat.messages.indexOf(m) : -1;
    if (i < 0) return;
    const asked = chat.messages.slice(0, i).reverse().find((x) => x.role === "user" && !x.resume);
    if (!asked) { toast("There is no question before this answer to keep with it."); return; }
    btn.disabled = true;
    try {
      await api("/api/learned", { method: "POST", body: { do: "keep_example", question: asked.content, answer: m.content,
        model: m.model ? modeTitle(m.model) || modelLabel(m.model) : "", chat: chat.id,
        messages: handoffOutline(chat).concat(chat.messages.slice(0, i + 1).map(outline)) } });
      view.learned = null;
      toast("Kept as an example. The models on this PC can look it up for similar tasks.");
    } catch (e) {
      toast(e.message);
    } finally {
      btn.disabled = false;
    }
  }

  // ---- steps: one row for each thing the assistant did with a tool
  function describeCall(call) {
    const a = call.arguments || {};
    switch (call.name) {
      case "list_folder": return a.path ? "Looking in " + baseName(a.path) : "Looking at your allowed folders";
      case "find_files": return 'Searching your files for "' + (a.name || "") + '"';
      case "search_text": return 'Searching inside ' + (a.folder ? baseName(a.folder) : "your files") + ' for "' + (a.text || "") + '"';
      case "read_file": return "Reading " + baseName(a.path);
      case "web_search": return 'Searching the web: "' + (a.query || "") + '"';
      case "open_page": {
        let host = "";
        try { host = new URL(a.url).hostname; } catch { /* not an address */ }
        return "Opening " + (host || "a page");
      }
      case "write_file": return "Saving " + baseName(a.path);
      case "edit_file": return "Changing " + baseName(a.path);
      case "pc_info": return "Reading this PC's details";
      case "run_command": return a.purpose ? "Command: " + String(a.purpose).replace(/\s+/g, " ").trim().replace(/\.$/, "") : "Wants to run a command";
      case "download_file": return "Wants to download " + (a.name || baseName(String(a.url || "").split("?")[0]) || "a file");
      case "search_documents": return 'Searching your documents: "' + (a.query || "") + '"';
      case "search_mail": return a.query ? 'Searching your mail: "' + a.query + '"' : "Looking at your newest mail";
      case "read_mail": return "Reading a mail";
      case "ask_user": return "Has a question for you";
      case "update_plan": return "Writing the plan";
      case "recall": {  // spec 039
        const q = String(a.query || "").replace(/\s+/g, " ").trim();
        return a.step ? "Looking back at step " + a.step : 'Looking back in this chat: "' + (q.length > 70 ? q.slice(0, 67) + "..." : q) + '"';
      }
      case "keep_notes": return "Writing its notes";
      case "use_skill": return "Opening the skill " + (a.name || "");
      case "read_skill_file": return "Reading " + baseName(a.path) + " of the skill " + (a.name || "");
      case "ask_helper": {  // spec 031
        const task = String(a.task || "").replace(/\s+/g, " ").trim();
        return "Helper: " + (task.length > 90 ? task.slice(0, 87) + "..." : task || "a side task");
      }
      case "ask_free_model": {  // spec 032
        const question = String(a.question || "").replace(/\s+/g, " ").trim();
        return "Free cloud model: " + (question.length > 90 ? question.slice(0, 87) + "..." : question || "a question");
      }
      case "calculate": {  // spec 033
        const sum = String(a.expression || "").replace(/\s+/g, " ").trim();
        return "Calculating " + (sum.length > 70 ? sum.slice(0, 67) + "..." : sum);
      }
      case "query_table": return (a.sql ? "Querying " : "Looking at the tables in ") + baseName(a.path);
      case "save_lesson": {  // spec 034
        const rule = String(a.rule || "").replace(/\s+/g, " ").trim();
        return "Rule to save: " + (rule.length > 90 ? rule.slice(0, 87) + "..." : rule);
      }
      case "find_examples": return 'Looking for past examples: "' + (a.task || "") + '"';
      default: return "Using " + call.name;
    }
  }

  function preBlock(text, ltr) {
    const pre = el("pre", "step-pre", text);
    pre.dir = ltr ? "ltr" : "auto";
    return pre;
  }

  function stepRow(call) {
    const box = el("details", "step");
    box.dataset.tool = call.name;  // for the one-line summary when finished steps are folded (spec 014)
    const head = el("summary");
    const label = el("span", "step-label", describeCall(call));
    label.dir = "auto";
    const flag = el("span", "step-flag");
    head.append(icon(TOOL_ICON[call.name], 15), label, flag);
    let action = null;  // "Ask in a new chat", under a step that the files/web rule refused
    const body = el("div", "step-body");
    box.append(head, body);
    const args = call.arguments || {};
    // The command is shown from the start, not only when it has finished: with "Allow in this chat" no card
    // shows it, and the owner wants to see what runs while it runs. setResult replaces this with the result.
    const shown = call.name === "run_command" && args.command;
    if (shown) body.append(el("div", "step-cap", "Command"), preBlock(String(args.command), true));
    let timer = 0;
    return {
      node: box, body,
      // In progress: dots and, after two seconds, how long it has been running.
      working(text) {
        box.classList.add("working");
        if (shown) box.open = true;
        if (text) label.textContent = text + (shown && args.purpose ? ": " + String(args.purpose).replace(/\.$/, "") : "");
        const started = Date.now();
        const clock = el("span", "step-clock");
        flag.replaceChildren(stageMark(label.textContent), clock);
        clearInterval(timer);
        timer = setInterval(() => {
          const seconds = Math.round((Date.now() - started) / 1000);
          if (seconds >= 2) clock.textContent = seconds + " s";
        }, 1000);
      },
      // Waiting for the owner: nothing is running.
      pause() {
        clearInterval(timer);
        box.classList.remove("working");
        flag.replaceChildren();
      },
      setResult(m) {
        clearInterval(timer);
        box.classList.remove("working", "asking");
        box.classList.add("done");
        if (shown) box.open = false;  // opened while it ran; finished steps stay folded as before
        // A refusal is the app protecting the owner, not something broken: shown calm, with a shield.
        const blocked = m.ok === false && /^Refused/.test(m.label || "");
        box.classList.toggle("failed", m.ok === false && !blocked);
        box.classList.toggle("blocked", blocked);
        if (blocked) head.firstChild.replaceWith(icon("shield", 15));
        label.textContent = m.label || describeCall(call);
        label.title = label.textContent;
        // A step that did not work says so in words, not only in red.
        flag.replaceChildren(...(m.ok === false && !blocked ? [el("span", "step-tag", "Didn't work")] : []));
        if (action) { action.remove(); action = null; }
        if (blocked && /this chat has (read your files|used the web)/.test(m.label || "")) {
          action = el("div", "step-action");
          const btn = toolButton("plus", "Ask this in a new chat");
          btn.addEventListener("click", askInNewChat);
          action.append(btn);
          requestAnimationFrame(() => { if (action && box.isConnected) box.after(action); });
        }
        body.replaceChildren();
        if (Array.isArray(m.plan)) {  // spec 023: the plan as it was at this step
          body.append(planList(m.plan, false));
          return;
        }
        if (call.name === "run_command" && args.command) {
          body.append(el("div", "step-cap", "Command"), preBlock(String(args.command), true));
        } else if (call.name === "write_file" && typeof args.content === "string") {
          body.append(el("div", "step-cap", "Text saved to " + (args.path || "")), preBlock(clip(args.content, 3000)));
        } else {
          const what = args.path || args.url || args.query || args.name || args.question;
          if (what) body.append(el("div", "step-cap", String(what)));
        }
        body.append(el("div", "step-cap", m.ok === false ? "What happened" : "Result"), preBlock(clip(m.content || "", 4000)));
        if (m.trimmed) {  // spec 021: said here, so the owner knows why the model may look at the step again
          body.append(el("div", "step-cap", "To make room in this long chat, the model now keeps only the first lines of this result. The app keeps the rest and gives it back when it is needed."));
        }
      },
    };
  }

  function appendStep(node) {
    let group = els.messages.lastElementChild;
    if (!group || !group.classList.contains("steps")) {
      group = el("div", "steps");
      els.messages.append(group);
    }
    group.append(node);
  }

  // ---- finished steps fold into one line (spec 014), so the answer is not buried under them
  const STEP_WORDS = {
    read_file: ["read 1 file", "read # files"], list_folder: ["looked in 1 folder", "looked in # folders"],
    find_files: ["searched for files once", "searched for files # times"],
    search_text: ["searched inside files once", "searched inside files # times"],
    web_search: ["searched the web once", "searched the web # times"], open_page: ["opened 1 page", "opened # pages"],
    search_documents: ["searched your documents once", "searched your documents # times"],
    search_mail: ["searched your mail once", "searched your mail # times"], read_mail: ["read 1 mail", "read # mails"],
    pc_info: ["read this PC's details", "read this PC's details # times"],
    run_command: ["ran 1 command", "ran # commands"], write_file: ["saved 1 file", "saved # files"],
    edit_file: ["changed a file once", "changed files # times"],
    download_file: ["downloaded 1 file", "downloaded # files"], use_skill: ["opened 1 skill", "opened # skills"],
    read_skill_file: ["read 1 skill file", "read # skill files"], ask_user: ["asked you 1 question", "asked you # questions"],
    update_plan: ["updated the plan once", "updated the plan # times"],
    recall: ["looked back in this chat once", "looked back in this chat # times"],  // spec 039
    keep_notes: ["wrote its notes", "wrote its notes # times"],
    ask_helper: ["asked a helper once", "asked helpers # times"],  // spec 031
    ask_free_model: ["asked a free cloud model once", "asked a free cloud model # times"],  // spec 032
    calculate: ["calculated once", "calculated # times"], query_table: ["queried a table once", "queried tables # times"],
    save_lesson: ["offered a rule", "offered # rules"], find_examples: ["looked at past examples", "looked at past examples # times"],
  };

  function stepsSummary(rows) {
    const counts = new Map();
    for (const r of rows) counts.set(r.dataset.tool, (counts.get(r.dataset.tool) || 0) + 1);
    const parts = [...counts].map(([tool, n]) => {
      const words = STEP_WORDS[tool];
      return words ? (n === 1 ? words[0] : words[1].replace("#", n)) : n + (n === 1 ? " step" : " steps");
    });
    let text = parts.join(", ");
    text = text.charAt(0).toUpperCase() + text.slice(1);
    const failed = rows.filter((r) => r.classList.contains("failed")).length;
    const refused = rows.filter((r) => r.classList.contains("blocked")).length;
    if (failed) text += " · " + failed + " didn't work";
    if (refused) text += " · " + refused + " refused";
    return text;
  }

  // A run is everything between the owner's message and the answer: the step groups and the assistant's
  // short remarks between them ("Let me also check..."). Three or more finished steps fold into one line.
  function foldSteps() {
    let run = [];
    const flush = () => {
      const rows = run.flatMap((n) => (n.classList.contains("steps") ? [...n.querySelectorAll(":scope > .step")] : []));
      if (rows.length >= 3 && rows.every((r) => r.classList.contains("done"))) {  // none running or waiting
        const wrap = el("div", "steps-run");
        const toggle = el("button", "steps-toggle");
        toggle.type = "button";
        toggle.setAttribute("aria-expanded", "false");
        toggle.append(icon("steps", 15), el("span", "steps-text", stepsSummary(rows)));
        toggle.addEventListener("click", () => {
          const open = wrap.classList.toggle("open");
          toggle.setAttribute("aria-expanded", open ? "true" : "false");
        });
        run[0].before(wrap);
        wrap.append(toggle, ...run);
      }
      run = [];
    };
    for (const node of [...els.messages.children]) {
      if (node.classList.contains("steps") || node.classList.contains("inner")) run.push(node);
      else flush();
    }
    flush();
  }

  // Spec 016: the third button on a card in a chat with its own folder. Its answer is "project": allow this
  // step, and from now on steps of this kind in that folder run without a card (undone in Access).
  function projectButton(offer, what) {
    if (!offer.project || state.settings.remote) return null;
    const btn = el("button", "btn", "Allow for this project");
    btn.type = "button";
    btn.title = "Allow this, and from now on " + what + " in " + baseName(offer.project)
      + " without asking. You can undo it in Access.";
    return btn;
  }

  // Shows the exact command and waits for the owner's click. Rejects if Stop is pressed.
  // Resolves true (Allow), "project" (Allow for this project) or false.
  function askApproval(row, offer, signal) {
    return new Promise((resolve, reject) => {
      const card = el("div", "approval");
      const allow = el("button", "btn" + (offer.risk === "changes" ? " risky" : ""), "Allow");
      allow.type = "button";
      const deny = el("button", "btn", "Don't allow");
      deny.type = "button";
      const actions = el("div", "approval-actions");
      const proj = projectButton(offer, "commands run");
      actions.append(allow, ...(proj ? [proj] : []), deny);
      const lead = el("p", "approval-lead", offer.purpose || "The assistant wants to run a command on your PC.");
      lead.dir = "auto";
      const risk = el("p", "risk " + offer.risk);
      risk.append(icon(offer.risk === "changes" ? "terminal" : "shield", 15), el("span", null, offer.note));
      const exact = el("details", "exact");
      exact.append(el("summary", null, "Show the exact command"), preBlock(offer.command, true));
      card.append(lead, risk, exact, actions);
      row.pause();
      row.node.classList.add("asking");
      row.node.open = true;
      row.body.replaceChildren(card);
      setPhase("waiting");
      card.scrollIntoView({ block: "nearest" });
      deny.focus();  // the safe answer has the keyboard focus
      const done = (settle, value) => {
        signal.removeEventListener("abort", onAbort);
        actions.remove();
        settle(value);
      };
      const onAbort = () => done(reject, Object.assign(new Error("stopped"), { name: "AbortError" }));
      signal.addEventListener("abort", onAbort);
      allow.addEventListener("click", () => done(resolve, true));
      deny.addEventListener("click", () => done(resolve, false));
      if (proj) proj.addEventListener("click", () => done(resolve, "project"));
    });
  }

  // The assistant is not sure and asks. Shows its question with the likely answers as buttons and a box
  // for another answer; what is typed in the message box counts too. Rejects if Stop is pressed.
  function askQuestion(row, offer, signal) {
    return new Promise((resolve, reject) => {
      const card = el("div", "approval");
      const question = el("p", "question-text", offer.question);
      question.dir = "auto";
      const options = el("div", "approval-actions");
      const form = el("form", "question-form");
      const input = el("input");
      input.type = "text";
      input.dir = "auto";
      input.placeholder = "Or write your own answer";
      input.setAttribute("aria-label", "Your answer");
      const send = el("button", "btn small", "Answer");
      send.type = "submit";
      form.append(input, send);
      card.append(question);
      if (offer.why) card.append(el("p", "question-why", "Recommended because: " + offer.why));
      card.append(options, form);
      const done = (settle, value) => {
        signal.removeEventListener("abort", onAbort);
        state.pendingAnswer = null;
        updateSend();
        settle(value);
      };
      const onAbort = () => done(reject, Object.assign(new Error("stopped"), { name: "AbortError" }));
      signal.addEventListener("abort", onAbort);
      for (const text of offer.options || []) {
        const pick = !!offer.recommended && text === offer.recommended;  // the assistant's own choice
        const btn = el("button", pick ? "btn primary" : "btn", text);
        btn.type = "button";
        btn.dir = "auto";
        if (pick) btn.append(el("span", "pick-tag", "Recommended"));
        btn.addEventListener("click", () => done(resolve, text));
        options.append(btn);
      }
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        if (input.value.trim()) done(resolve, input.value.trim());
      });
      state.pendingAnswer = (text) => done(resolve, text);
      row.pause();
      row.node.classList.add("asking");
      row.node.open = true;
      row.body.replaceChildren(card);
      setPhase("waiting");
      updateSend();
      card.scrollIntoView({ block: "nearest" });
      if (document.activeElement !== els.input && options.firstChild) options.firstChild.focus();
    });
  }

  // Spec 010: a chat that read the owner's files wants the web for one step. Shows exactly what would leave
  // the PC and waits for Allow once / Don't allow (the safe answer has the focus). Rejects if Stop is pressed.
  function askWeb(row, offer, signal) {
    return new Promise((resolve, reject) => {
      const card = el("div", "approval");
      const allow = el("button", "btn", "Allow once");
      allow.type = "button";
      const deny = el("button", "btn", "Don't allow");
      deny.type = "button";
      const actions = el("div", "approval-actions");
      const proj = projectButton(offer, "web steps run");
      actions.append(allow, ...(proj ? [proj] : []), deny);
      const lead = el("p", "approval-lead", "This chat has read your files. Let it use the web for this one step?");
      const what = el("p", "approval-lead", offer.kind === "search" ? "Search the web for:" : "Open this page:");
      const risk = el("p", "risk reads");
      risk.append(icon("shield", 15), el("span", null, "Only this text leaves your PC. Your files stay here."));
      card.append(lead, what, preBlock(offer.sends, true), risk, actions);
      row.pause();
      row.node.classList.add("asking");
      row.node.open = true;
      row.body.replaceChildren(card);
      setPhase("waiting");
      card.scrollIntoView({ block: "nearest" });
      deny.focus();
      const done = (settle, value) => {
        signal.removeEventListener("abort", onAbort);
        actions.remove();
        settle(value);
      };
      const onAbort = () => done(reject, Object.assign(new Error("stopped"), { name: "AbortError" }));
      signal.addEventListener("abort", onAbort);
      allow.addEventListener("click", () => done(resolve, true));
      deny.addEventListener("click", () => done(resolve, false));
      if (proj) proj.addEventListener("click", () => done(resolve, "project"));
    });
  }

  // Spec 032: the assistant wants to ask a free cloud model. Shows the exact question and where it goes, and waits
  // for Send / Don't send (the safe answer has the focus). The chat's permission mode never skips this card.
  function askPool(row, offer, signal) {
    return new Promise((resolve, reject) => {
      const card = el("div", "approval");
      const send = el("button", "btn", "Send");
      send.type = "button";
      const deny = el("button", "btn", "Don't send");
      deny.type = "button";
      const actions = el("div", "approval-actions");
      actions.append(send, deny);
      const to = (offer.to || []).join(", then ") || "a free cloud service";
      const left = Number.isInteger(offer.left) ? " " + plural(offer.left, "question") + " left in this chat." : "";
      const lead = el("p", "approval-lead", "The assistant wants to ask a free cloud model this question:");
      const risk = el("p", "risk reads");
      risk.append(icon("cloud", 15), el("span", null, "Only this text leaves your PC. It goes to " + to
        + " (the first that answers). Free services may keep what they receive." + left));
      card.append(lead, preBlock(offer.sends), risk, actions);
      row.pause();
      row.node.classList.add("asking");
      row.node.open = true;
      row.body.replaceChildren(card);
      setPhase("waiting");
      card.scrollIntoView({ block: "nearest" });
      deny.focus();
      const done = (settle, value) => {
        signal.removeEventListener("abort", onAbort);
        actions.remove();
        settle(value);
      };
      const onAbort = () => done(reject, Object.assign(new Error("stopped"), { name: "AbortError" }));
      signal.addEventListener("abort", onAbort);
      send.addEventListener("click", () => done(resolve, true));
      deny.addEventListener("click", () => done(resolve, false));
    });
  }

  // Spec 034: the model wants to save a rule for every chat. Shows the exact rule; Save or Don't save, and
  // nothing is saved without the click.
  function askLesson(row, offer, signal) {
    return new Promise((resolve, reject) => {
      const card = el("div", "approval");
      const save = el("button", "btn", "Save the rule");
      save.type = "button";
      const deny = el("button", "btn", "Don't save");
      deny.type = "button";
      const actions = el("div", "approval-actions");
      actions.append(save, deny);
      const lead = el("p", "approval-lead", "The assistant wants to save this rule for all your chats:");
      const note = el("p", "risk reads");
      note.append(icon("pen", 15), el("span", null, "It is read before every answer by the models on this PC. "
        + "You can change or remove it in Access, What it learned."));
      card.append(lead, preBlock(offer.rule), note, actions);
      row.pause();
      row.node.classList.add("asking");
      row.node.open = true;
      row.body.replaceChildren(card);
      setPhase("waiting");
      card.scrollIntoView({ block: "nearest" });
      deny.focus();
      const done = (settle, value) => {
        signal.removeEventListener("abort", onAbort);
        actions.remove();
        settle(value);
      };
      const onAbort = () => done(reject, Object.assign(new Error("stopped"), { name: "AbortError" }));
      signal.addEventListener("abort", onAbort);
      save.addEventListener("click", () => done(resolve, true));
      deny.addEventListener("click", () => done(resolve, false));
    });
  }

  // Spec 013: the assistant wants to download a file. Shows the exact address, the name and the folder, warns
  // for programs and archives, and waits for Allow / Don't allow (the safe answer has the focus).
  function askDownload(row, offer, signal) {
    return new Promise((resolve, reject) => {
      const card = el("div", "approval");
      const allow = el("button", "btn" + (offer.program ? " risky" : ""), "Download");
      allow.type = "button";
      const deny = el("button", "btn", "Don't allow");
      deny.type = "button";
      const actions = el("div", "approval-actions");
      const proj = projectButton(offer, "downloads are saved");
      actions.append(allow, ...(proj ? [proj] : []), deny);
      const lead = el("p", "approval-lead", "The assistant wants to download a file from the web.");
      const where = el("p", "approval-lead", "Save as " + offer.name + " in " + offer.folder);
      where.dir = "auto";
      const risk = el("p", "risk " + (offer.program ? "changes" : "reads"));
      risk.append(icon(offer.program ? "terminal" : "shield", 15), el("span", null, offer.note));
      card.append(lead, el("p", "approval-lead", "From:"), preBlock(offer.url, true), where, risk, actions);
      row.pause();
      row.node.classList.add("asking");
      row.node.open = true;
      row.body.replaceChildren(card);
      setPhase("waiting");
      card.scrollIntoView({ block: "nearest" });
      deny.focus();
      const done = (settle, value) => {
        signal.removeEventListener("abort", onAbort);
        actions.remove();
        settle(value);
      };
      const onAbort = () => done(reject, Object.assign(new Error("stopped"), { name: "AbortError" }));
      signal.addEventListener("abort", onAbort);
      allow.addEventListener("click", () => done(resolve, true));
      deny.addEventListener("click", () => done(resolve, false));
      if (proj) proj.addEventListener("click", () => done(resolve, "project"));
    });
  }

  // The files/web rule refused a step: carry the owner's last question to a fresh chat.
  async function askInNewChat() {
    // the owner's own last message: a note to carry on (spec 025) is the app's (code review, 12 Dec 2026)
    const asked = state.chat && state.chat.messages.slice().reverse().find((m) => m.role === "user" && !m.resume);
    await newChat();
    if (asked) {
      els.input.value = asked.content;
      autoGrow();
      updateSend();
    }
    els.input.focus();
  }

  // What the server needs to judge a step: which steps this chat already took (files and the web are kept
  // apart), what the owner wrote and what web searches returned (only those page links may be opened).
  // `all` (spec 032, a free cloud question): also every step's result and the attached files' text, so the
  // server can refuse a question that copies from them. It is sent to this PC's app only.
  // Spec 041: a continued chat starts with the outline of the chats before it (what they read, the links their
  // searches found), and with `all` its handoff counts as read here: a free cloud question may not copy from it.
  const linkContext = (chat, all) => (chat.handoff && Array.isArray(chat.handoff.outline) ? chat.handoff.outline : [])
    .concat(all && chat.handoff && chat.handoff.text
      ? [{ role: "tool", tool_name: "handoff", ok: true, allowed: false, content: chat.handoff.text }] : [])
    .concat(chat.messages
    .filter((m) => m.role === "user" || m.role === "tool")
    .map((m) => (m.role === "tool"
      ? { role: "tool", tool_name: m.tool_name, ok: m.ok !== false, allowed: m.allowed === true,
        content: m.tool_name === "web_search" || all ? m.content : "", ...(m.private === true ? { private: true } : {}) }
      : { role: "user", content: m.content, attached: !!(m.files && m.files.length),
        images: !!(m.images && m.images.length),  // a picture keeps the chat private too (review, 12 Dec 2026)
        // A message written while the model worked (spec 024) and the note to carry on (spec 025) belong to the
        // task before them: the server counts the free cloud questions of one message across them (code review,
        // 12 Dec 2026).
        ...(m.mid === true ? { mid: true } : {}), ...(m.resume === true ? { resume: true } : {}),
        // spec 041: what the chat's memory found for the message (perhaps in an earlier chat) counts as read too
        ...(all && ((m.files && m.files.length) || (m.recalled && m.recalled.text))
          ? { read: (m.files || []).map((f) => f.text || "").concat(m.recalled && m.recalled.text ? [m.recalled.text] : []) }
          : {}) })));

  async function runTool(chat, call, row, signal) {
    row.working();
    setPhase("working");
    try {
      let res = await api("/api/tool", {
        method: "POST", signal,
        body: { name: call.name, arguments: call.arguments, messages: linkContext(chat, call.name === "ask_free_model"),
          model: chat.model, chat: chat.id },
      });
      if (res.ask) {
        const answer = await askQuestion(row, res, signal);
        return { ok: true, content: "The user answered: " + answer, label: "You answered: " + answer };
      }
      if (res.lesson_ask) {  // spec 034: always a card; a rule changes every chat
        let allow = false;
        try {
          allow = await askLesson(row, res, signal);
        } catch (e) {
          api("/api/lesson/" + res.lesson_ask, { method: "POST", body: { allow: false } }).catch(() => {});
          throw e;
        }
        row.working(allow ? "Saving the rule" : "Not saving it");
        setPhase("working");
        const out = await api("/api/lesson/" + res.lesson_ask, { method: "POST", body: { allow }, signal });
        if (out.ok) view.learned = null;  // Access reads the rules again
        return out;
      }
      if (res.pool_ask) {  // spec 032: always a card, also in "Allow in this chat"
        let allow = false;
        try {
          allow = await askPool(row, res, signal);
        } catch (e) {
          api("/api/pool/" + res.pool_ask, { method: "POST", body: { allow: false } }).catch(() => {});
          throw e;
        }
        row.working(allow ? "Asking a free cloud model" : "Not sending it");
        setPhase("working");
        const out = await api("/api/pool/" + res.pool_ask, { method: "POST", body: { allow }, signal });
        if (allow) loadSettings();  // the questions left in this chat
        return out;
      }
      // Spec 016: `auto` means this kind of step is allowed for the chat's project, so no card is shown.
      const auto = res.auto === true, where = res.project ? baseName(res.project) : "";
      const allowedBy = chatAllowed(chat) ? "Allowed in this chat" : "Allowed for " + where;  // spec 018, else 016
      const byProject = (r) => {  // the history says it ran because of the project, not a click
        if (auto && r && typeof r.label === "string") r.label = r.label.replace(/^You allowed/, allowedBy);
        return r;
      };
      const granted = (answer) => { if (answer === "project") loadSettings(); };  // Access and the chip show it
      if (res.download_ask) {
        let answer = true;
        try {
          if (!auto) answer = await askDownload(row, res, signal);
        } catch (e) {
          api("/api/download/" + res.download_ask, { method: "POST", body: { allow: false } }).catch(() => {});
          throw e;
        }
        const allow = answer !== false, project = answer === "project";
        row.working(allow ? "Downloading " + res.name : "Not downloading it");
        setPhase("working");
        const id = res.download_ask;
        const stopIt = () => { api("/api/download/" + id + "/stop", { method: "POST", body: {} }).catch(() => {}); };
        signal.addEventListener("abort", stopIt);
        try {
          const out = byProject(await api("/api/download/" + id, { method: "POST", body: { allow, project } }));
          granted(answer);
          return out;
        } finally {
          signal.removeEventListener("abort", stopIt);
        }
      }
      if (res.web_ask) {
        let answer = true;
        try {
          if (!auto) answer = await askWeb(row, res, signal);
        } catch (e) {
          api("/api/web/" + res.web_ask, { method: "POST", body: { allow: false } }).catch(() => {});
          throw e;
        }
        const allow = answer !== false, project = answer === "project";
        row.working(allow ? (res.kind === "search" ? "Searching the web" : "Opening the page") : "Not using the web");
        setPhase("working");
        const out = byProject(await api("/api/web/" + res.web_ask, { method: "POST", body: { allow, project }, signal }));
        granted(answer);
        return out;
      }
      if (res.approval) {
        let answer = true;
        try {
          if (!auto) answer = await askApproval(row, res, signal);
        } catch (e) {
          api("/api/command/" + res.approval, { method: "POST", body: { allow: false } }).catch(() => {});
          throw e;
        }
        const allow = answer !== false, project = answer === "project";
        row.working(allow ? "Running the command" : "Not running it");
        setPhase("working");
        // Stop while the command runs: ask the server to end it; its answer then says it was stopped.
        const id = res.approval;
        const stopRun = () => { api("/api/command/" + id + "/stop", { method: "POST", body: {} }).catch(() => {}); };
        signal.addEventListener("abort", stopRun);
        try {
          res = await api("/api/command/" + id, { method: "POST", body: { allow, project } });
        } finally {
          signal.removeEventListener("abort", stopRun);
        }
        granted(answer);
        // The history keeps who decided, and what the command was for.
        const purpose = res.purpose || (call.arguments && call.arguments.purpose) || "";
        if (allow && res.label) {
          const who = auto ? allowedBy : "You allowed";
          res.label = purpose ? who + ": " + purpose.replace(/\.$/, "") + (res.ok ? "" : " (it reported an error)")
            : who + " · " + res.label;
        } else if (!allow && purpose) {
          res.label = "You did not allow: " + purpose.replace(/\.$/, "");
        }
      }
      return res;
    } catch (e) {
      if (e.name === "AbortError") return { ok: false, content: "The user stopped this step.", label: "Stopped", cancelled: true };
      return { ok: false, content: "This step failed: " + e.message, label: "This step did not work" };
    }
  }

  function retryRow(text, isError, resumable) {
    const row = el("div", "retry-row" + (isError ? " error" : ""));
    if (isError) row.setAttribute("role", "alert");
    row.append(el("span", null, text));
    const full = text === TOO_FULL;
    if (full) {  // spec 041: the way on from a chat too full to answer
      const go = el("button", "ghost strong", "Continue in a new chat");
      go.type = "button";
      go.title = "A new chat that starts from a handoff of this one, with room again";
      go.addEventListener("click", continueChat);
      row.append(go);
    }
    if (resumable) {  // spec 025: go on from where it stopped, keeping the steps already taken
      const go = el("button", full ? "ghost" : "ghost strong", "Continue");
      go.type = "button";
      go.title = "Go on from where it stopped. The steps already taken are kept.";
      go.addEventListener("click", resume);
      row.append(go);
    }
    const btn = el("button", resumable || full ? "ghost" : "ghost strong", resumable ? "Start over" : "Try again");
    btn.type = "button";
    btn.title = "Answer your last message again from the start";
    btn.addEventListener("click", regenerate);
    row.append(btn);
    return row;
  }

  // Spec 025: a reply that was stopped, or cut off when the window closed or the app restarted, goes on from
  // where it was. Steps whose results never came are dropped (they run again if still needed); a short note
  // for the model, not shown in the chat, asks it to carry on without repeating what is done.
  // Spec 025: the window is closing (or reloading) while it writes: what is written so far is kept, marked as
  // stopped, so Continue can go on from it. Sent with keepalive, which carries at most 64 KB.
  let live = null;
  window.addEventListener("pagehide", () => {
    if (!state.busy || !live) return;
    const { chat, msg } = live;
    if (!chat.messages.includes(msg) && (msg.content || "").trim()) {
      const kept = { role: "assistant", content: msg.content, model: msg.model, stopped: true };
      if (msg.thinking) kept.thinking = msg.thinking;
      chat.messages.push(kept);
    }
    chat.updated = Date.now();
    const body = JSON.stringify(chat);
    if (body.length > 60000) return;  // too large for a closing page; the steps were saved as they ran
    try {
      fetch("/api/chats/" + chat.id, { method: "PUT", body, keepalive: true, headers: { "Content-Type": "application/json" } });
    } catch { /* closing anyway */ }
  });

  function resume() {
    const chat = state.chat;
    if (state.busy || !chat || !chat.messages.length) return;
    const last = chat.messages[chat.messages.length - 1];
    if (last.role === "assistant" && last.tool_calls && last.tool_calls.length) {
      delete last.tool_calls;
      if (!last.content) chat.messages.pop();
    }
    const tail = chat.messages[chat.messages.length - 1];
    if (!tail || tail.role === "user") { regenerate(); return; }
    if (!modelInfo(chat.model)) chat.model = currentModel();
    if (!chat.model) { toast((state.engineName || "Ollama") + " is not ready yet. Try again in a few seconds."); renderThread(); return; }
    chat.messages.push({ role: "user", mid: true, resume: true, at: Date.now(),
      content: "[The reply above was interrupted. Continue the task from where it stopped: do not repeat steps that are "
        + "already done, and if the answer was cut off, go on from there.]" });
    saveChat(chat);
    startReply(chat);
  }

  // Draws the open chat. Returns the step rows that have no result yet (the last message's tool calls).
  // Spec 024: the messages that wait, at the end of the chat. Drawn on their own (spec 045): drawing the whole
  // chat again took the answer being written, and the card of a running step, off the screen.
  function drawQueued() {
    const stick = nearEnd();
    for (const old of [...els.messages.querySelectorAll(".msg.queued")]) old.remove();
    if (!state.chat) return;
    for (const q of queued.filter((x) => x.chat === state.chat.id)) {
      const node = userNode(q.msg);
      node.classList.add("queued");
      const note = el("div", "queued-note");
      const cancel = el("button", "cp-link", "Cancel");
      cancel.type = "button";
      cancel.addEventListener("click", () => cancelQueued(q));
      if (q.now) {  // spec 045: the reply is being stopped for it
        note.append(el("span", null, "Sending now"), cancel);
      } else {
        const now = el("button", "cp-link", "Send now");
        now.type = "button";
        now.title = "Stops the reply and sends this now";
        now.addEventListener("click", interruptForQueued);
        note.append(el("span", null, "Sends at the next step"), now, cancel);
      }
      node.append(note);
      els.messages.append(node);
    }
    if (stick) scrollToEnd();
  }

  function renderThread(opts = {}) {
    renderMeter();
    renderMode();
    const chat = state.chat;
    const top = els.thread.scrollTop, stick = nearEnd();
    let pending = [];
    els.title.textContent = (chat && chat.title) || "New chat";
    renderTop();    // spec 022
    renderPanel();
    els.messages.replaceChildren();
    if (chat && chat.kind === "continued" && chat.handoff) els.messages.append(handoffCard(chat));  // spec 041
    else if (chat && chat.parent) els.messages.append(forkBanner(chat));  // spec 028
    if (!chat || !chat.messages.length) {
      if (!(chat && chat.handoff)) els.messages.append(welcome());
      return pending;
    }
    const n = chat.messages.length;
    const showModel = new Set(chat.messages.filter((m) => m.role === "assistant" && m.model).map((m) => m.model)).size > 1;
    const upto = summaryStart(chat);
    chat.messages.forEach((m, i) => {
      if (upto && i === upto) els.messages.append(summaryDivider(chat.summary, chat.chapters));
      if (m.role === "user") {
        if (!m.resume) els.messages.append(userNode(m));  // spec 025: the note to carry on is for the model only
        if (m.recalled && m.recalled.text) els.messages.append(recalledLine(m.recalled));  // spec 039
      } else if (m.role === "tool") {
        let row = pending.shift();
        if (!row) {
          row = stepRow({ name: m.tool_name, arguments: {} });
          appendStep(row.node);
        }
        row.setResult(m);
      } else {
        const calls = m.tool_calls || [];
        if (m.content || m.thinking || !calls.length) {
          els.messages.append(botView(m, { last: i === n - 1 && !state.busy, inner: calls.length > 0, showModel }).node);
        }
        pending = calls.map((call) => {
          const row = stepRow(call);
          appendStep(row.node);
          return row;
        });
      }
    });
    drawQueued();
    const last = chat.messages[n - 1];
    const unfinished = last.role !== "assistant" || (last.tool_calls && last.tool_calls.length) || last.stopped;
    // 43.4 (FR-19): the reply ended without an answer: what the model thought stays above the line that says so.
    if (!state.busy && chat.lost && chat.lost.n === n) els.messages.append(lostNode(chat.lost.texts));
    if (!state.busy && unfinished) {
      const resumable = !(last.role === "user" && !last.mid);  // there is something to go on from
      els.messages.append(retryRow(opts.error || (last.role === "user" && !last.mid ? "No reply yet." : "This reply was not finished."),
        !!opts.error, resumable));
    }
    if (!state.busy && chat.stuck && chat.stuck.n === n && stuckOptions(chat).length) els.messages.append(stuckCard(chat));
    for (const c of state.chats.filter((x) => x.parent === chat.id && x.kind === "continued")) {
      els.messages.append(continuedLine(c));  // spec 041
    }
    foldSteps();
    renderPlan();
    els.thread.scrollTop = opts.keepScroll && !stick ? top : els.thread.scrollHeight;
    return pending;
  }

  // ---- spec 035: a reply that looks stuck. Signs: two steps or more failed, it used all its steps, or it said it
  // was not sure. The card offers the Big thinker (on this PC), then free cloud help with the exact text, which the
  // owner can change before pressing Send. Nothing happens by itself.
  const UNSURE = /\b(?:i[’']?m not (?:sure|certain)|i am not (?:sure|certain)|i (?:don[’']?t|do not) know|i (?:couldn[’']?t|could not|can[’']?t|cannot|was unable to|am unable to) (?:find|determine|work out|figure out|solve|answer|tell|be sure)|i[’']?m unable to)\b|لست متأكد|لا أعرف|لم أتمكن/i;
  const STUCK_WORDS = { steps: "several of its steps failed", limit: "it used all its steps", unsure: "it said it was not sure" };
  const bigThinker = () => state.models.find((m) => m.role === "thinker" && !m.cloud);
  const poolKeyed = () => ((state.settings.pool || {}).services || []).filter((x) => x.key && !x.refused);

  function stuckOptions(chat) {
    const opts = [];
    const thinker = bigThinker();
    if (thinker && thinker.name !== chat.model) opts.push("thinker");
    if (poolKeyed().length) opts.push("cloud");
    return opts;
  }

  function stuckCard(chat) {
    const opts = stuckOptions(chat);
    const box = el("section", "stuck");
    box.setAttribute("aria-label", "This answer may need help");
    const lead = el("p", "stuck-lead");
    lead.append(icon("alert", 16), el("span", null, "This answer may not be right: "
      + chat.stuck.why.map((w) => STUCK_WORDS[w]).filter(Boolean).join(", and ") + "."));
    const acts = el("div", "stuck-acts");
    if (opts.includes("thinker")) {
      const thinker = bigThinker();
      const b = el("button", "btn", "Try with " + modelLabel(thinker.name));
      b.type = "button";
      b.title = "Answer your last message again with " + thinker.name + ", on this PC";
      b.addEventListener("click", () => { delete chat.stuck; chat.once = thinker.name; regenerate(); });
      acts.append(b);
    }
    if (opts.includes("cloud")) {
      const b = el("button", "btn", "Ask free cloud help");
      b.type = "button";
      b.title = "See the exact text first; it is sent only when you press Send";
      b.addEventListener("click", () => { acts.remove(); box.append(stuckAsk(chat)); });
      acts.append(b);
    }
    const no = el("button", "ghost", "Not now");
    no.type = "button";
    no.addEventListener("click", () => { delete chat.stuck; saveChat(chat); renderThread({ keepScroll: true }); });
    acts.append(no);
    box.append(lead, acts);
    return box;
  }

  function stuckAsk(chat) {
    const part = el("div", "stuck-ask");
    const asked = chat.messages.slice().reverse().find((m) => m.role === "user" && !m.resume);
    const field = el("textarea", "stuck-text");
    field.value = asked ? asked.content : "";
    field.rows = 4;
    field.dir = "auto";
    field.setAttribute("aria-label", "The text to send to a free cloud model");
    const to = poolKeyed().map((x) => x.name).join(", then ");
    const note = el("p", "risk reads");
    note.append(icon("cloud", 15), el("span", null, "Only this text leaves your PC, and only when you press Send. "
      + "Take out anything private first. It goes to " + to + " (the first that answers). Free services may keep what they receive."));
    const send = el("button", "btn", "Send");
    send.type = "button";
    const cancel = el("button", "btn", "Don't send");
    cancel.type = "button";
    const actions = el("div", "approval-actions");
    actions.append(send, cancel);
    const said = el("p", "stuck-said");
    said.setAttribute("role", "status");
    said.hidden = true;
    const lock = (on) => { send.disabled = cancel.disabled = field.disabled = on; };
    const stuck = chat.stuck;
    send.addEventListener("click", async () => {
      const question = field.value.trim();
      if (!question) { field.focus(); return; }
      if (state.busy || state.chat !== chat) return;  // a reply has started: it draws the chat again
      lock(true);
      said.hidden = false;
      said.classList.remove("bad");
      said.textContent = "Asking a free cloud model. This can take up to two minutes.";
      // The card goes now, so that a redraw while it asks cannot show it again for a second Send (code review,
      // 12 Dec 2026).
      const n = chat.messages.length;
      delete chat.stuck;
      saveChat(chat);
      let res;
      try {
        res = await api("/api/pool/direct", { method: "POST", body: { chat: chat.id, question, messages: linkContext(chat, true) } });
      } catch (e) {
        res = { ok: false, content: e.message };
      }
      // The message box stays usable while it asks (up to two minutes). The answer joins the chat only if that
      // chat is still the one on screen, no reply is being written and nothing was added: otherwise it would land
      // in the middle of a reply, or an older copy of the chat would be saved over a newer one (code review,
      // 12 Dec 2026).
      const fresh = state.chat === chat && !state.busy && chat.messages.length === n;
      if (!res.ok) {
        const why = res.content || res.label || "No free service answered.";
        if (fresh && !chat.stuck) { chat.stuck = stuck; saveChat(chat); }  // the card stays, to try again
        if (!part.isConnected) {  // drawn again meanwhile: said here instead
          toast(why);
          if (fresh) renderThread({ keepScroll: true });
          return;
        }
        said.textContent = why;
        said.classList.add("bad");
        lock(false);
        return;
      }
      view.learned = null;  // the answer is kept as an example (spec 034)
      if (!fresh) {
        // The chat is left as it is; the server kept the answer as an example (spec 034), so it is not lost.
        toast("The free cloud model answered, but this chat changed meanwhile, so the answer was not added to it. "
          + "It is kept in Access, What it learned.", { label: "Show", run: async () => { await openAccess(); showTab("learned", true, "examples"); } });
        return;
      }
      chat.messages.push({ role: "assistant", content: res.content, model: res.service + " · " + res.model });
      chat.updated = Date.now();
      renderThread();  // at once, while the chat is still as checked above
      await saveChat(chat);
    });
    cancel.addEventListener("click", () => renderThread({ keepScroll: true }));
    part.append(note, field, actions, said);
    setTimeout(() => field.focus());
    return part;
  }

  // Spec 041: the chat itself is too full to answer; its error line offers Continue in a new chat.
  const TOO_FULL = "This chat no longer fits in this model's memory, even after room was made. Continue in a new "
    + "chat, or pick a model with more room.";

  function friendlyError(e) {
    // spec 043: Basalt's failures come with a sentence of their own
    if (["engine_down", "engine_froze", "engine_stopped", "low_memory"].includes(e.code)) return e.message;
    if (e.status === 502 || e.message === "ollama_unreachable") {
      return "Ollama is not running. It is being started now. Try again in a few seconds.";
    }
    if (e instanceof TypeError) return unreachableText();
    if (e.code === "too_long") {
      return e.alone
        ? "Your last message is larger than this model's whole memory. Send it in smaller parts, or pick a model with more room."
        : TOO_FULL;
    }
    if (e.status === 409) return e.message;  // the app kept this chat on this PC, and says why
    return "The model could not answer: " + e.message;
  }

  // Spec 041: the outline a continued chat's handoff carries (what the chats before it read), for every privacy
  // decision; the server reads the saved one too.
  const handoffOutline = (chat) => (chat && chat.handoff && Array.isArray(chat.handoff.outline) ? chat.handoff.outline : []);

  // A chat's outline for Auto: which kinds of steps and attachments it holds, without what they say.
  // The server decides from it whether the chat may go to the cloud model.
  function outline(m) {
    if (m.role === "tool") {
      return { role: "tool", tool_name: m.tool_name, ok: m.ok !== false, allowed: m.allowed === true,
        content: m.ok === false ? String(m.content || "").slice(0, 200) : "", ...(m.private === true ? { private: true } : {}),
        label: String(m.label || "").slice(0, 80) };  // spec 039: for the list of earlier steps the model gets
    }
    return { role: m.role, attached: !!(m.files && m.files.length), images: !!(m.images && m.images.length) };
  }

  // Spec 039: the model's own notes (the keep_notes tool): the newest list it wrote, and where. { at, notes } or null.
  // `before`: only steps before that index count (spec 039: the newest list written before the summary's end).
  function newestNotes(chat, before) {
    for (let i = (before === undefined ? chat.messages.length : Math.min(before, chat.messages.length)) - 1; i >= 0; i--) {
      const m = chat.messages[i];
      if (m.role === "tool" && m.tool_name === "keep_notes" && Array.isArray(m.notes)) return { at: i, notes: m.notes };
    }
    return null;
  }
  // The older part of a long chat as the server gets it: the summary, an outline of its messages, and the
  // model's notes if the step that wrote them lies in that part (later ones it still reads in the chat).
  function earlierPart(chat, upto) {
    const out = { text: chat.summary.text, outline: chat.messages.slice(0, upto).map(outline) };
    // Spec 039: the newest list written BEFORE the summary's end, whatever the model wrote after it. Looking at
    // the newest list overall dropped the notes block from the instructions as soon as newer notes came, and
    // the engine read the whole chat again.
    const kept = newestNotes(chat, upto);
    if (kept && kept.notes.length) out.notes = kept.notes;
    return out;
  }

  // A saved message in the form the server passes to the model. Attached documents travel inside the text.
  function wire(m) {
    if (m.role === "tool") {
      const out = { role: "tool", tool_name: m.tool_name, content: m.content, ok: m.ok !== false, allowed: m.allowed === true };
      if (m.trimmed === true) out.trimmed = true;  // spec 021: the server gives the model only its first lines
      if (m.private === true) out.private = true;  // spec 034: the privacy rules count it as your material
      return out;
    }
    if (m.role === "assistant") {
      return m.tool_calls && m.tool_calls.length
        ? { role: "assistant", content: m.content, tool_calls: m.tool_calls }
        : { role: "assistant", content: m.content };
    }
    let content = m.content;
    for (const f of m.files || []) {
      content += "\n\n[Attached document: " + f.name + (f.cut ? " (only its first part)" : "") + "]\n" + f.text + "\n[End of " + f.name + "]";
    }
    if (m.mid && !m.resume) {
      // Spec 024: written while the model worked. Without this, a small model answered only this and dropped
      // the task it was on (measured 11 Dec 2026, gemma4).
      content = "[Written while you were working. Take it into account, and still finish everything asked above.]\n" + content;
    }
    if (m.recalled && m.recalled.text) {
      // Spec 039: kept with the message, so the model gets the same text every time and the engine keeps its place.
      content = m.recalled.text + "\n[End of what the app found. The user's message:]\n" + content;
    }
    const out = { role: "user", content };
    if (m.at) out.at = m.at;  // when it was sent: the server puts the time before it for the model (spec 021)
    if (m.images && m.images.length) out.images = m.images;
    if (m.files && m.files.length) out.attached = true;  // tells the server this chat holds the owner's files
    return out;
  }

  // Spec 039: the messages for a request. For a cloud model each goes without what the chat's memory found (a
  // copy without `recalled`; the stored message is not changed), so that text stays on this PC.
  function wireAll(messages, cloud) {
    return messages.map((m) => wire(cloud && m.recalled ? Object.assign({}, m, { recalled: undefined }) : m));
  }

  // What a reply request carries. Spec 012: in a long chat the model gets the summary of the older part and the
  // messages after it; the server still sees an outline of every earlier step for the privacy rules. Spec 041: a
  // continued chat also sends its handoff.
  function replyBody(chat, tools) {
    const upto = summaryStart(chat);
    const body = { model: chat.model, messages: wireAll(chat.messages.slice(upto), isCloud(chat.model)), tools, chat: chat.id };
    if (upto) body.summary = earlierPart(chat, upto);
    const handoff = handoffPart(chat);
    if (handoff) body.handoff = handoff;
    if (chat.pins && chat.pins.length) body.pins = chat.pins;  // spec 042 FR-3
    if (body.pins && chat.pins_private) body.pins_private = true;  // the server knows it too, for a saved chat
    return body;
  }

  // Spec 041: the handoff of the chat a chat was continued from, as the server reads it with each reply.
  function handoffPart(chat) {
    const h = chat && chat.handoff;
    if (!h || typeof h.text !== "string") return null;
    const out = { text: h.text, title: h.title || "", outline: Array.isArray(h.outline) ? h.outline : [] };
    if (Array.isArray(h.notes) && h.notes.length) out.notes = h.notes;
    if (Array.isArray(h.plan) && h.plan.length) out.plan = h.plan;
    return out;
  }

  // One request to the model, written into `msg` as it arrives. tools: false | true | "finish" | "final".
  // `spare` (spec 046): Basalt froze twice on this message, so the server asks Ollama's model with the same part.
  async function streamReply(chat, msg, view, signal, tools, spare) {
    const out = { failed: null, aborted: false, used: 0, reply: 0, fixed: 0, cut: false };
    let queued = false;
    const paint = () => { queued = false; const stick = nearEnd(); view.render(); if (stick) scrollToEnd(); };
    const queue = () => { if (!queued) { queued = true; requestAnimationFrame(paint); } };
    const tick = setInterval(() => { if (!msg.content) queue(); }, 1000);  // keeps the seconds counting
    try {
      const body = replyBody(chat, tools);
      if (spare) body.spare = true;
      const info = modelInfo(chat.model);
      if (info && info.thinking) { body.think = thinkOn(info); if (effortOf(info)) body.effort = effortOf(info); }
      const res = await fetch("/api/chat", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal,
      });
      if (!res.ok) {
        let message = "error " + res.status, code = "", told = {};
        try { told = (await res.json()) || {}; message = told.error || message; code = told.code || ""; } catch { /* not JSON */ }
        const err = new Error(message);
        err.status = res.status;
        err.code = code;  // "too_long": the chat did not fit in the model's room
        err.told = told;  // spec 043: with "low_memory", the programs that hold the memory
        // With that: the engine's own count of the request and its room when it said them (0 if not), and
        // the app's own part of the request.
        for (const key of ["tokens", "room", "fixed"]) err[key] = Number.isInteger(told[key]) && told[key] > 0 ? told[key] : 0;
        throw err;
      }
      out.fixed = parseInt(res.headers.get("X-Fixed-Tokens"), 10) || 0;  // the app's own part of this request
      try { out.parts = JSON.parse(res.headers.get("X-Fixed-Parts") || "null"); } catch { out.parts = null; }  // part by part
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let nl;
        while ((nl = buffer.indexOf("\n")) >= 0) {
          const line = buffer.slice(0, nl).trim();
          buffer = buffer.slice(nl + 1);
          if (!line) continue;
          let part;
          try { part = JSON.parse(line); } catch { continue; }
          if (part.restart) {
            // Spec 043 FR-6: the engine stopped in the middle and the app started it again. What came so far
            // is void (also a step it asked for); the answer begins anew, and says so under it.
            // 43.4 (FR-19): what it had thought is kept with the reply, in a closed box above the new try.
            msg.content = "";
            keepThinking(msg);
            delete msg.tool_calls;
            msg.restarted = true;
            delete msg.lowFree;  // 43.2: that was the start that failed; the new one says what it found itself
            speaker.stop();
            speaker.begin();
            queue();
            continue;
          }
          if (part.error) {
            const err = new Error(part.error);
            if (part.code) err.code = part.code;  // spec 043: engine_froze, engine_down, engine_stopped
            const said = String(part.error);  // Ollama's own words; the server reads the same two (too_long)
            if (said.includes("longer than the context") || said.includes("exceeds the available context size")) {
              err.code = "too_long";
              const size = /request \((\d+) tokens\) exceeds the available context size \((\d+) tokens\)/.exec(said);
              err.tokens = size ? parseInt(size[1], 10) : 0;
              err.room = size ? parseInt(size[2], 10) : 0;
            }
            throw err;
          }
          // 43.2: the engine was started with little of the PC's memory free (GB). The answer says so under it.
          // Not saved with the chat: it is about the PC at this moment.
          if (typeof part.low_free === "number" && part.low_free > 0) msg.lowFree = part.low_free;
          if (spare && typeof part.model === "string" && part.model) msg.model = part.model;  // who wrote it
          const m = part.message || {};
          if (m.thinking) msg.thinking = (msg.thinking || "") + m.thinking;
          if (m.content) { msg.content += m.content; speaker.feed(msg.content, false); }
          for (const c of Array.isArray(m.tool_calls) ? m.tool_calls : []) {
            if (!c.function || typeof c.function.name !== "string") continue;
            let args = c.function.arguments;
            if (typeof args === "string") { try { args = JSON.parse(args); } catch { args = {}; } }
            if (!args || typeof args !== "object" || Array.isArray(args)) args = {};
            (msg.tool_calls = msg.tool_calls || []).push({ name: c.function.name, arguments: args });
          }
          if (part.done) {
            out.used = (part.prompt_eval_count || 0) + (part.eval_count || 0);
            out.reply = part.eval_count || 0;         // thinking and answer together
            out.cut = part.done_reason === "length";  // the reply reached the end of the model's room
            // spec 022: how fast it wrote (the engine says the time in nanoseconds)
            if (part.eval_count > 0 && part.eval_duration > 0) msg.speed = Math.round(part.eval_count / part.eval_duration * 1e9);
          }
          queue();
        }
      }
    } catch (e) {
      if (e.name === "AbortError") out.aborted = true; else out.failed = e;
    }
    clearInterval(tick);
    return out;
  }

  // Answers the chat so far. With access on, this is a loop: reply, tool steps, reply again.
  async function generate(chat) {
    const ctrl = new AbortController();
    state.abort = ctrl;
    const leave = chatWork.signal;  // the owner leaves this chat: the summary after the reply is given up
    setBusy(true);
    setPhase("replying");
    await Promise.all([loadSettings(), refreshStatus()]);  // the switches and the loaded model as they are right now
    const once = chat.once;  // spec 035: "Try with Big thinker" picks the model for this one reply
    delete chat.once;
    delete chat.stuck;       // spec 035: a new reply; the old offer is gone
    if (once && modelInfo(once)) {
      chat.model = once;
      renderModelControls();
    } else if (isAuto()) {
      // The owner's own last message decides. The note to carry on (spec 025) is the app's: with its 31 words
      // it sent every Continue of a Coder or Thinker task to the Everyday model (code review, 12 Dec 2026).
      const asked = chat.messages.slice().reverse().find((m) => m.role === "user" && !m.resume);
      try {
        const route = await api("/api/route", { method: "POST", body: {
          text: asked ? asked.content : "", current: chat.model, vision: !!(asked && asked.images && asked.images.length),
          chat: chat.id, messages: handoffOutline(chat).concat(chat.messages.map(outline)),
        } });
        if (route.model) chat.model = route.model;
      } catch { /* keep the model this chat already uses */ }
      renderModelControls();
    }
    const model = chat.model;
    const cloud = isCloud(model);
    if (cloud && !chat.cloudTold) {
      chat.cloudTold = true;  // said once each time the chat is opened
      showNotice("Cloud is answering this chat: what you write in it is sent to Ollama's servers. Your files, documents and commands stay closed to it.");
    }
    const tools = anyAccess() || poolOn(chat);
    let room = roomFor(model);
    if (settling.has(chat) && !ctrl.signal.aborted) {
      // Room is still being made after the last reply (its older part is being summarised): wait for that,
      // or the same part would be summarised twice. Stop ends the wait; the summary goes on (code review,
      // 12 Dec 2026: Stop did nothing until the summary was done).
      setPhase("summarising");
      await new Promise((go) => {
        settling.get(chat).then(go, go);
        ctrl.signal.addEventListener("abort", go, { once: true });
      });
      setPhase("replying");
    }
    let failed = null, answered = false, retried = 0, squeezed = 0, cut = false, recut = false, hard = false, reread = false;
    let carried = takeLost(chat);  // 43.4: the thinking of the tries before this one, when this is the same request
    let failedSteps = 0, ranOut = false, escalated = false;  // spec 035: signs that the model is stuck
    // Spec 046: Basalt froze twice on this message. `spare`: Ollama writes from here on, for this reply only.
    let spare = false, spareSteps = 0, froze = null;
    const done = new Set();  // steps already taken in this reply (name + arguments)
    const stepKey = (call) => call.name + " " + JSON.stringify(call.arguments || {});

    for (let round = 0; ; round++) {
      if (ctrl.signal.aborted) break;  // stopped while it waited for the summary
      setPhase("replying");
      // The first round shows the new message; later rounds (after tool steps) keep the owner's place if they
      // scrolled up to read (bug thinking-autoscroll).
      renderThread(round > 0 ? { keepScroll: true } : {});
      if (alone(chat, room, true)) {
        // The owner's message is surely larger than the model's whole room by itself: making room cannot help, so
        // nothing is taken out or summarised (code review, 12 Dec 2026: the whole older chat was summarised for
        // nothing) and nothing is sent. The error says why. A message that might fit is tried as before.
        failed = { code: "too_long", alone: true };
        break;
      }
      // Spec 021: the request has to fit in the model's room, or the engine refuses it. If the chat is still
      // too large after room was made, this is the last round: no more steps, an answer with what there is.
      const whole = chat.messages.filter((m) => m.role === "tool" && !m.trimmed);
      let full = await makeRoom(chat, model, room, ctrl.signal);
      // Spec 039: after room was made (so what just left the model's memory counts too), and room again for
      // what was found.
      if (!cloud && !ctrl.signal.aborted && await remember(chat, ctrl.signal) && !ctrl.signal.aborted) full = await makeRoom(chat, model, room, ctrl.signal);
      // A result taken out to make room tells the model to take its step again if it needs it: that step is no
      // longer "the same step again" (code review, 12 Dec 2026: it was refused, so it could not be read again).
      for (const m of whole) {
        const owner = m.trimmed && Budget.callOf(chat.messages, chat.messages.indexOf(m));
        if (owner) done.delete(stepKey(owner.call));
      }
      if (ctrl.signal.aborted) break;
      // The last round ("finish") asks for the answer with the same request plus a closing line, so the engine
      // reads nothing again (spec 029); a step the model asks for anyway is not run, and it is asked once more
      // without the tool list ("final"). A chat too full for more steps goes "final" straight away.
      const limit = newestPlan(chat) ? PLAN_ROUNDS : MAX_ROUNDS;
      const mode = !tools ? false : full || hard ? "final" : round < limit ? true : "finish";
      if (mode === "finish") ranOut = true;
      const msg = { role: "assistant", content: "", model };
      if (carried) msg.earlier = carried.slice();
      if (spare) msg.spare = true;
      live = { chat, msg };  // spec 025: saved if the window closes while it writes
      const view = botView(msg, {
        live: true,
        waitText: spare && !spareSteps ? "Basalt stopped twice. Asking Ollama instead. This takes about a minute."
          : cloud ? (round === 0 ? "Sending to the cloud model" : "Reading what it found")
          : round === 0 && !(model in state.loaded)
          ? (state.kind === "basalt" ? "Starting the model. This takes about 15 seconds."
            : "Loading " + (modelLabel(model) === model ? "the model" : "the " + modelLabel(model) + " model") + ". This takes about half a minute.")
          : round === 0 ? "Reading your message" : "Reading what it found",
      });
      els.messages.append(view.node);
      if (round === 0 || nearEnd()) scrollToEnd();
      speaker.begin();
      const r = await streamReply(chat, msg, view, ctrl.signal, mode, spare);
      if (r.aborted) speaker.stop(); else speaker.feed(msg.content, true);  // read the last sentence too
      failed = r.failed;
      if (failed && failed.code === "engine_froze" && state.kind === "basalt" && !froze) {
        // Spec 046: the second freeze on this message: Ollama is asked, with what Basalt had thought kept above.
        froze = failed;
        spare = true;
        carried = thoughts(msg.earlier, msg.thinking);
        failed = null;
        speaker.stop();
        round--;
        continue;
      }
      if (failed && spare) {
        spare = false;
        const long = failed.code === "too_long";
        if (long && spareSteps) {  // it fitted until now: Basalt, with the larger room, takes the next step
          failed = null;
          round--;
          continue;
        }
        // The chat is not made smaller for Ollama's smaller room (FR-5): the reply ends as it did without Ollama.
        const why = long ? "This chat is too long for Ollama's model." : failed.message === "ollama_unreachable"
          ? "Ollama is not running." : failed.message;
        failed = Object.assign(new Error("The engine stopped twice on this request. Ollama could not answer it either: " + why),
          { code: "engine_froze" });
      }
      if (failed && failed.code === "too_long" && room && squeezed < 2) {
        // The engine counted more than the app had worked out, and refused. Its count is the true one. For a
        // whole chat it says the number (a last round goes out without the tool list, so that is added back,
        // as below); without a number the chat is taken as full. If its room is smaller than the one the app
        // asked for, that is the room from here on. Room is made at the top of the loop, and the model is
        // asked again.
        squeezed++;
        if (failed.room > 0 && failed.room < room) { realRoom.set(model, failed.room); room = failed.room; }
        const sent = failed.fixed || r.fixed;
        const exact = Budget.refused(chat, failed.tokens, room, fixedCost(chat),
          mode === "final" && sent && chat.fixed > sent ? chat.fixed - sent : 0);
        if (exact) workedOut.delete(chat); else workedOut.add(chat);
        failed = null;
        round--;
        continue;
      }
      if (failed && failed.code !== "too_long" && !reread && !cloud
          && (failed.status === 500 || /tool call|XML syntax|unexpected EOF/i.test(failed.message || ""))) {
        // Spec 038: the engine could not read what the model wrote (a broken step: "qwen tool call parsing
        // failed: XML syntax error", 1 request in about 150 of the Coder model, 12 Dec 2026). Asked once more,
        // the model writes it afresh; the request starts with what the engine has already read.
        reread = true;
        failed = null;
        round--;
        continue;
      }
      if (failed && failed.code === "too_long") {
        // Given up. If the owner's last message is larger than the room by itself, the error says that:
        // a new chat would not help. Worked out from the text, so only the wording depends on it.
        failed.alone = alone(chat, room);
      }
      const lastRound = mode === "finish" || mode === "final";
      const calls = !lastRound && !r.aborted && !r.failed && msg.tool_calls && msg.tool_calls.length ? msg.tool_calls : null;
      if (r.used) {
        // What the engine counted: this request and this reply. The reply's thinking is taken off again, since
        // the next request does not carry it (Budget.kept), unless the reply ran into the end of the room:
        // then the room counts as full, so that room is made. A last round goes out without the tool list,
        // so that is added back: the number stands for the next ordinary request.
        chat.used = (r.cut ? r.used : Budget.kept(r.used, r.reply, msg.thinking))
          + (mode === "final" && r.fixed && chat.fixed > r.fixed ? chat.fixed - r.fixed : 0);
        workedOut.delete(chat);
        chat.counted = chat.messages.length + (calls || msg.content ? 1 : 0);  // the reply is added to the chat below
        if (r.fixed && mode !== "final") chat.fixed = r.fixed;
        if (r.parts && mode !== "final") fixedParts.set(chat, r.parts);
        if (state.chat === chat) renderMeter();
      }
      cut = r.cut;
      const silent = !calls && !msg.content && !r.aborted && !r.failed;
      if (silent && mode === "finish" && msg.tool_calls && msg.tool_calls.length) {
        hard = true;  // spec 029: it asked for a step instead of answering: once more, without the tool list
        delete msg.tool_calls;
        round--;
        continue;
      }
      if (silent && r.cut && room && !recut) {
        // The room was full before the model had written a word of its answer: it was still thinking
        // (measured 11 Dec 2026: the engine stops exactly at the end of the room, also in the middle of
        // thinking). Asking again as it is would end the same way. The engine's count above says the room is
        // full, so room is made at the top of the loop, and the model is asked once more.
        recut = true;
        round--;
        continue;
      }
      if (silent && !r.cut && retried < 1) {
        retried++;  // the model said nothing at all: ask it once more
        round--;
        continue;
      }
      if (!calls) {
        delete msg.tool_calls;
        if (r.aborted || r.failed) msg.stopped = true;
        if (msg.content) { chat.messages.push(msg); answered = true; }
        else keepLost(chat, msg);  // 43.4: no answer came; what it thought is not thrown away
        break;
      }
      chat.messages.push(msg);
      carried = null;  // 43.4: this step holds the earlier thinking from here on
      if (spare) spareSteps++;
      const rows = renderThread();
      let cancelled = false;
      for (let i = 0; i < calls.length; i++) {
        const key = stepKey(calls[i]);
        const res = cancelled
          ? { ok: false, content: "The user stopped this step.", label: "Stopped" }
          : done.has(key)
            ? { ok: false, label: "Skipped: the same step again",
              content: "Not run: you already took exactly this step in this reply and nothing has changed since; its "
                + "result is above. Do not repeat it. Change it, try another way, or answer with what you have." }
            : await runTool(chat, calls[i], rows[i], ctrl.signal);
        // The same step twice in one reply is skipped, unless a file was saved or changed in between, or a command
        // that may change things ran (spec 038: a folder listed again after a delete was skipped).
        if ((CHANGES_FILES.has(calls[i].name) || res.may_change === true) && res.ok) done.clear(); else done.add(key);
        if (res.cancelled) cancelled = true;
        const step = { role: "tool", tool_name: calls[i].name, content: String(res.content || ""), label: String(res.label || ""), ok: res.ok === true };
        if (res.allowed === true) step.allowed = true;  // a web step the owner allowed on its card (spec 010)
        if (res.private === true) step.private = true;  // spec 034: an example from a chat that read your files
        // A step skipped as the same step again did not fail: the app did not run it (counted, two skips showed
        // the stuck card for no real reason: code review, 12 Dec 2026).
        if (step.tool_name === "ask_free_model" && res.allowed === true) escalated = true;  // spec 035
        else if (!step.ok && !res.cancelled && !/^(You did not|Refused|Stopped|The approval ran out|Skipped)/.test(step.label)) failedSteps++;
        if (step.tool_name === "keep_notes" && Array.isArray(res.notes)) step.notes = res.notes;  // spec 039
        if (Array.isArray(res.plan)) step.plan = res.plan;  // spec 023: the checklist above the message box
        else if (!newestPlan(chat) && stepsThisTask(chat) === 1) {
          // Spec 023: small models often skip the plan (measured 11 Dec 2026: mimo-v2.6 never called it). At the
          // second step of a task with no plan, its result reminds the model once.
          step.content += "\n\n[From the app: this task has several steps. If more are coming, call update_plan "
            + "now with your plan, so the user can follow it.]";
        }
        chat.messages.push(step);
        if (rows[i]) rows[i].setResult(step);
        if (state.chat === chat) { renderChip(); if (step.plan) { renderPlan(); renderPanel(); } }
      }
      if (!cancelled && !ctrl.signal.aborted && joinQueued(chat)) done.clear();  // spec 024: read before going on
      chat.updated = Date.now();
      saveChat(chat);
      if (cancelled || ctrl.signal.aborted) break;
    }

    state.abort = null;
    chat.updated = Date.now();
    // Spec 035: the reply looks stuck. The card under it offers the Big thinker, or free cloud help with the
    // exact text to send; nothing happens without the owner's click. Once per message, not after the owner
    // stopped it, not for the cloud model, not when the model already asked a free cloud model itself.
    const why = [];
    if (!ctrl.signal.aborted && !cloud && !escalated) {
      if (failedSteps >= 2) why.push("steps");
      if (ranOut) why.push("limit");
      const last = chat.messages[chat.messages.length - 1];
      if (answered && last && last.role === "assistant" && UNSURE.test(last.content || "")) why.push("unsure");
    }
    if (why.length && stuckOptions(chat).length) chat.stuck = { why, n: chat.messages.length };
    setBusy(false);
    await saveChat(chat);
    const error = failed && !answered ? friendlyError(failed) : "";
    if (state.chat === chat) {
      renderThread({ keepScroll: true, error });
      if (failed && answered) toast(friendlyError(failed));
      if (failed) engineTrouble(failed);  // spec 043: "Start anyway", "Use Ollama for now"
    }
    await refreshStatus();
    // Spec 045: stopped by Send now: the next reply starts at once and makes room itself if it needs to.
    if (ctrl.now && queued.some((q) => q.chat === chat.id)) return;
    const full = room ? Budget.estimate(chat, fixedCost(chat)) : 0;
    const job = settle(chat, model, room, error, leave);
    settling.set(chat, job);  // a message sent meanwhile waits for it (see the top of generate)
    const smaller = await job;
    if (settling.get(chat) === job) settling.delete(chat);
    if (state.chat !== chat || leave.aborted) return;
    // Spec 036: room was made (old results shortened or the older part summarised), so the start of the next
    // request is new: the model reads it now instead of after the owner's next message.
    if (full && Budget.estimate(chat, fixedCost(chat)) < full) wakeModel(false, true);
    if (cut && answered) {
      showNotice(smaller ? "The answer stopped early because this chat's memory was full. Room has been made now: ask the model to continue."
        : "The answer stopped early because this chat's memory is full. Continue in a new chat to go on.", smaller ? undefined : GO_ON);
    } else if (cut) {  // the room ran out while the model was still thinking, twice: there is no answer to continue
      showNotice(smaller ? "This chat's memory was full before the model could answer. Room has been made now: press Try again."
        : "This chat's memory is full, so the model could not answer. Continue in a new chat to go on.", smaller ? undefined : GO_ON);
    } else if (!smaller && !cloud && !(failed && failed.alone) && Budget.estimate(chat, fixedCost(chat)) > room * 0.8) {
      // (not when the last message alone is larger than the room: the error line says that, and there is no
      // older part to summarise)
      showNotice("This chat is long, and its older part could not be summarised. Continue in a new chat that starts "
        + "from a handoff of this one.", GO_ON);
    }
  }

  // ---- waking the model while the owner types (spec 021)
  // As soon as the owner writes (or speaks), the server loads the model and lets it read the chat so far, so the
  // answer starts at once (measured 11 Dec 2026: first word after 0.1 to 0.2 s instead of 7 to 39 s after a
  // rest). Once per chat state: typing on does not ask again, a reply or another chat does. Never the cloud.
  let warmTimer = 0, warmedFor = "", warmedAt = 0;
  const WARM_AGAIN = 4 * 60 * 1000;  // Ollama puts a model away after 5 minutes (30 for one larger than the card)

  function wakeSoon() {
    clearTimeout(warmTimer);
    warmTimer = setTimeout(wakeModel, 400);
  }

  // `picked`: the owner just picked this model in the menu, which says as much as starting to write.
  // `ready` (spec 036): the owner opened a chat, clicked into the message box or came back to the app. That
  // wakes the model before the first word, so a model that takes long to load (Qwen4: about 22 s, then the
  // chat) is ready sooner. The server skips it while a game or video holds the graphics card.
  async function wakeModel(picked, ready) {
    if (state.busy || state.engine !== "up" || state.card === "lost") return;
    if (ready && document.hidden) return;
    const draft = els.input.value.trim();
    if (!picked && !ready && !draft && !state.pending.length && !state.pendingFiles.length && !recorder.active) return;
    const chat = state.chat;
    let model = currentModel();
    if (isAuto()) {
      // Which model Auto will pick, from what is written so far. If the finished message goes to another
      // one, the server gives this wake-up up at once. Asked as generate asks it: the outline holds the message
      // being written, so a picture or document waiting in the box keeps the chat on this PC (code review,
      // 12 Dec 2026: without it Auto could pick Cloud here, which is never woken, while the message went to a
      // model on this PC).
      const next = { role: "user", images: state.pending, files: state.pendingFiles };
      try {
        const route = await api("/api/route", { method: "POST", body: {
          text: draft, current: chat ? chat.model : "", vision: state.pending.length > 0, chat: chat ? chat.id : "",
          messages: handoffOutline(chat).concat((chat ? chat.messages : []).concat(next).map(outline)),
        } });
        if (route.model) model = route.model;
      } catch { return; }
    }
    if (!model || isCloud(model) || state.busy) return;
    const key = [chat ? chat.id : "new", chat ? chat.messages.length : 0, chat && chat.summary ? chat.summary.upto : 0, model].join(":");
    if (key === warmedFor && Date.now() - warmedAt < WARM_AGAIN) return;
    const body = { model, tools: anyAccess() || poolOn(chat), chat: chat ? chat.id : "", messages: [] };
    if (chat) {  // the same as streamReply sends, without the new message
      const upto = summaryStart(chat);
      body.messages = chat.messages.slice(upto).map(wire);
      if (upto) body.summary = earlierPart(chat, upto);
      const handoff = handoffPart(chat);
      if (handoff) body.handoff = handoff;  // spec 041
      if (chat.pins && chat.pins.length) body.pins = chat.pins;  // spec 042: the wake-up reads what the reply will
    }
    const info = modelInfo(model);
    if (info && info.thinking) { body.think = thinkOn(info); if (effortOf(info)) body.effort = effortOf(info); }
    if (ready && !picked && !draft) body.soft = true;
    warmedFor = key;
    warmedAt = Date.now();
    try {
      const r = await api("/api/warm", { method: "POST", body });
      if (r.started) {
        state.waking = model;
        renderStatus();
        clearTimeout(statusTimer);
        statusTimer = setTimeout(refreshStatus, 1500);  // "Waking up" until the server says it is done
      } else if (!r.same) {
        // Not now (a reply is being written, a game holds the graphics card, or another chat or model is being
        // woken): the next words ask again (spec 036).
        warmedFor = "";
      }
    } catch { warmedFor = ""; }
  }

  // Spec 036: the message box got the focus (a chat was opened, the owner clicked into it, or the app came back
  // to the front with the box focused). Not at once: passing through does not load a model.
  let readyTimer = 0;
  function readySoon() {
    clearTimeout(readyTimer);
    readyTimer = setTimeout(() => {
      if (document.activeElement === els.input && !document.hidden) wakeModel(false, true);
    }, 700);
  }

  // ---- long chats (spec 012, 021): the chat is kept inside the model's room. The counting is in budget.js.

  // Where the messages the model sees start: after the summary, if the chat has a usable one.
  function summaryStart(chat) { return Budget.summaryStart(chat); }

  // The room a model gets for a chat: what the app asks Ollama for (the server says it for every model).
  function roomFor(model) {
    const info = modelInfo(model);
    const asked = (info && info.ctx) || state.loaded[model] || 0;
    const real = realRoom.get(model);  // the engine's own word, when it refused a chat with a smaller room
    return real && real < asked ? real : asked;
  }

  // The app's own part of every request (its instructions and tool list), in tokens. The server says it with
  // each reply; until the first one, a number measured on 10 Dec 2026 with every access on.
  function fixedCost(chat) {
    return Number.isInteger(chat.fixed) && chat.fixed > 0 ? chat.fixed : anyAccess() ? 4300 : 200;
  }

  // The owner's newest message is larger than the model's whole room by itself (with the app's own part), so no
  // room made in the rest of the chat can help. Worked out from the text (code review, 12 Dec 2026). `sure`: even
  // if the count came out as high as it can (up to 29% over the engine's count, budget.js), so a message that
  // might still fit is tried, not refused.
  function alone(chat, room, sure) {
    const last = chat.messages[chat.messages.length - 1];
    if (!room || !last || last.role !== "user") return false;
    const n = Budget.messageTokens(last);
    return (sure ? n / 1.3 : n) + fixedCost(chat) > room;
  }

  // Results of earlier steps leave the model's memory until `need` tokens are free. The chat keeps showing
  // them; the model keeps their first lines and can take a step again. Returns how many left.
  function takeOut(chat, need, fresh, error) {
    const n = Budget.trim(chat, need, fresh);
    if (!n) return 0;
    workedOut.add(chat);
    saveChat(chat);
    if (state.chat === chat) {
      // Drawn again, so that those steps say what happened to them (stepRow) and the memory bar follows. No
      // reply is being drawn at this point. `error`: the line that says why the last reply failed stays.
      renderThread({ keepScroll: true, error: error || "" });
      toast("To make room, the model now keeps only the first lines of "
        + (n === 1 ? "one earlier step result." : n + " earlier step results."));
    }
    return n;
  }

  // Before a request: makes it fit in the model's room. Results of earlier steps go first, then the older part
  // is summarised, then every result but the newest goes. True if the chat is still too large.
  // Spec 039: the model no longer sees part of this chat (results taken out, an older part summarised). Before
  // the owner's new message goes to it, the app looks in the chat's saved memory for what belongs to the message
  // and sends it along, so the model answers as if it still had it. Asked once a message; true if something
  // was found. The chat is saved first: the memory reads the saved chat.
  const remembered = new WeakSet();
  // `signal`: Stop or leaving the chat ends the question at once (it does not wait for the server).
  async function remember(chat, signal) {
    const last = chat.messages[chat.messages.length - 1];
    if (!last || last.role !== "user" || last.resume || last.recalled || remembered.has(last)) return false;
    if (!String(last.content || "").trim()) return false;
    // spec 041: a continued chat has the chats before it to look in from its first message on
    if (!summaryStart(chat) && !chat.messages.some((m) => m.trimmed) && !chat.handoff) return false;
    remembered.add(last);
    try {
      await saveChat(chat);
      const found = await api("/api/memory/recall", { method: "POST", body: { chat: chat.id, text: last.content }, signal });
      if (!found || !found.text) return false;
      const at = chat.messages.indexOf(last);
      if (at < 0) return false;  // the message is gone (the chat was edited meanwhile)
      last.recalled = { text: found.text, count: found.count || 1 };
      // Spec 039: the engine's last count does not include this text, but it covers this message: add it, so the
      // estimate before the next reply holds it (a message past the count gets it from messageTokens).
      if (Budget.measured(chat) && at < Budget.counted(chat)) chat.used += Budget.textTokens(found.text) + 20;
    } catch {
      if (signal && signal.aborted) remembered.delete(last);  // stopped, not answered: asked again next time
      return false;  // the message goes without it; the model can still look back itself
    }
    if (state.chat === chat) renderThread({ keepScroll: true });
    return true;
  }

  async function makeRoom(chat, model, room, signal) {
    if (!room) return false;
    const base = fixedCost(chat);
    const over = () => Budget.estimate(chat, base) > room * Budget.BEFORE_SEND;
    if (!over()) return false;
    takeOut(chat, Budget.estimate(chat, base) - room * Budget.TRIM_TO);
    if (over()) await compactChat(chat, model, room, signal);
    if (over()) takeOut(chat, Budget.estimate(chat, base) - room * Budget.TRIM_TO, 1);
    return over();
  }

  // After a reply that left the room more than 70% full: the same, so the next message has room. True if the
  // chat is under that line again (or was). `signal`: the owner left the chat, and its summary is given up
  // (code review, 12 Dec 2026: opening another chat waited for it).
  async function settle(chat, model, room, error, signal) {
    if (!room) return true;
    // The summary after the reply before may still be under way (this reply was stopped while it waited for
    // it): that one comes first, or the same part would be summarised twice.
    if (settling.has(chat)) await settling.get(chat);
    const base = fixedCost(chat);
    const over = () => Budget.estimate(chat, base) > room * Budget.AFTER_REPLY;
    if (!over()) return true;
    // Nothing is made smaller for a message that is larger than the room by itself: it has to change first,
    // and summarising the older part would be for nothing (code review, 12 Dec 2026).
    if ((signal && signal.aborted) || alone(chat, room)) return false;
    takeOut(chat, Budget.estimate(chat, base) - room * Budget.TRIM_TO, undefined, error);
    if (over()) await compactChat(chat, model, room, signal, error);
    return !over();
  }

  // ---- the memory bar: how full the model's room is for this chat
  function renderMeter() {
    const chat = state.chat;
    const model = chat && (chat.model || currentModel());
    const info = model && modelInfo(model);
    const room = model ? roomFor(model) : 0;
    if (!chat || !chat.messages.length || !room || (info && info.cloud)) { els.ctxMeter.hidden = true; return; }
    // Exact right after a reply; otherwise the engine's last count plus what was added since, worked out.
    const measured = Budget.measured(chat) && Budget.counted(chat) === chat.messages.length && !workedOut.has(chat);
    const used = Budget.estimate(chat, fixedCost(chat));
    const pct = Math.max(1, Math.min(100, Math.round(used / room * 100)));
    els.ctxMeter.hidden = false;
    els.ctxMeter.classList.toggle("warn", pct >= 70 && pct < 90);
    els.ctxMeter.classList.toggle("full", pct >= 90);
    els.ctxFill.style.width = pct + "%";
    els.ctxText.textContent = pct + "%";
    els.ctxMeter.setAttribute("aria-valuenow", String(pct));
    els.ctxMeter.setAttribute("aria-valuetext", pct + "% of this chat's memory used");
    els.ctxMeter.title = "Chat memory: " + (measured ? "" : "about ") + used.toLocaleString() + " of " + room.toLocaleString()
      + " tokens used (" + pct + "%).\nAt 70% the app makes room: results of earlier steps leave the model's memory first, "
      + "then the older part is summarised.\nClick to see what fills it.";
  }

  // Keeps the newest messages that fit in about a third of the room (starting at one the owner wrote) and has
  // a model on this PC summarise everything before them, together with any earlier summary.
  async function compactChat(chat, model, room, signal, error) {
    const from = summaryStart(chat);
    const keep = Budget.pickKeep(chat, room, fixedCost(chat));
    if (keep < 0) return false;  // nothing old enough to summarise
    const first = chat.messages[keep], before = chat.summary;  // where the kept part starts, and what it follows
    const sameChat = () => state.chat === chat;
    if (sameChat()) setPhase("summarising");
    try {
      const res = await api("/api/compact", { method: "POST", signal, body: {
        model, summary: from ? chat.summary.text : "", messages: chat.messages.slice(from, keep).map(wire),
      } });
      if (!res.summary) return false;
      // Messages were taken out while the model summarised (Edit, Try again, Start over), or another summary
      // came first: this one no longer fits the chat and is not used (code review, 12 Dec 2026: it hid the
      // owner's new question and steps in the middle of the next reply). Messages added at the end change nothing.
      if (chat.messages[keep] !== first || chat.summary !== before) return false;
      Budget.keepChapter(chat);  // spec 040: the summary it replaces is kept as a chapter
      chat.summary = { text: res.summary, upto: keep };
      // the room is emptier now: worked out from the text until the next reply is counted by the engine
      chat.used = Budget.rough(chat, fixedCost(chat));
      chat.counted = chat.messages.length;
      workedOut.add(chat);
      await saveChat(chat);
      if (sameChat()) {
        renderThread({ keepScroll: true, error: error || "" });
        toast("The older part of this chat was summarised, so the model keeps it in mind.");
      }
      return true;
    } catch {
      return false;
    } finally {
      if (sameChat()) setPhase(state.busy ? "replying" : "");
    }
  }

  // Spec 039: under a message, what the app gave the model from the chat's saved memory with it.
  function recalledLine(recalled) {
    const n = recalled.count || 1;
    const box = el("details", "summary-line recalled-line");
    box.append(el("summary", null, "Remembered " + n + (n === 1 ? " earlier part" : " earlier parts") + " of this chat for the model · show"));
    const body = el("div", "thinking-text", recalled.text);
    body.dir = "auto";
    box.append(body);
    return box;
  }

  // The line in the chat where the model's memory switches from the summary to the messages themselves.
  // Spec 040: the summary, and below it each earlier part's own summary (chapters), newest first.
  function summaryDivider(summary, chapters) {
    const parts = Array.isArray(chapters) ? chapters : [];
    const count = parts.length ? " · " + parts.length + " earlier part" + (parts.length === 1 ? "" : "s") : "";
    const box = el("details", "summary-line");
    box.append(el("summary", null, "Earlier part summarised for the model" + count + " · show summary"));
    const body = el("div", "thinking-text", summary.text);
    body.dir = "auto";
    box.append(body);
    for (const part of parts.slice().reverse()) {
      box.append(el("p", "summary-part", "Messages " + (part.from + 1) + "–" + part.upto));
      const text = el("div", "thinking-text", part.text);
      text.dir = "auto";
      box.append(text);
    }
    return box;
  }

  function startReply(chat) {
    const gen = generate(chat).finally(() => {
      if (state.gen === gen) state.gen = null;
      sendQueued();  // spec 024
    });
    state.gen = gen;
  }

  // `leaving` (another chat or a new one is opened, or this one is deleted): the summary that may follow the
  // reply is given up too, so the click does not wait for it (code review, 12 Dec 2026: such clicks did
  // nothing for minutes, then all ran at once). The server finishes it anyway, but nothing comes of it: its
  // chat object is no longer on screen, and a later save of it could overwrite newer messages.
  let chatWork = new AbortController();
  async function stop(leaving) {
    speaker.stop();
    if (state.abort) state.abort.abort();
    if (leaving) {
      chatWork.abort();
      chatWork = new AbortController();
    }
    if (state.gen) await state.gen;
  }

  // Spec 024: the owner's messages written while the assistant works. Shown at once under the steps; they join
  // the chat at the next step, so the model reads them before it goes on. Any left when it is done (or
  // stopped) are sent then as a new message.
  const queued = [];  // { chat: id, msg, text: what the owner typed (msg.content may be words put in for an attachment) }
  function takeBox() {
    const text = els.input.value.trim();
    const images = state.pending.slice();
    const files = state.pendingFiles.slice();
    if (!text && !images.length && !files.length) return null;
    const msg = { role: "user", content: text || (files.length ? "Summarize the attached document." : "What is in this picture?"),
      at: Date.now() };  // the model reads the time of day from it (spec 021)
    if (images.length) msg.images = images;
    if (files.length) msg.files = files;
    els.input.value = "";
    state.pending = [];
    state.pendingFiles = [];
    renderPending();
    autoGrow();
    return { msg, text, files };
  }
  function queueMessage() {
    if (!state.busy || !state.chat || recorder.active) return false;
    const taken = takeBox();
    if (!taken) return false;
    queued.push({ chat: state.chat.id, msg: taken.msg, text: taken.text });
    drawQueued();
    updateSend();
    return true;
  }
  // Spec 045: Send now. The reply is stopped as Stop does it, and what waits for this chat is sent by sendQueued
  // as soon as the reply has ended.
  function interruptForQueued() {
    const mine = state.chat ? queued.filter((q) => q.chat === state.chat.id) : [];
    if (!mine.length) return;
    if (!state.busy) { sendQueued(); return; }  // the reply is over; only its summary is still under way
    for (const q of mine) q.now = true;
    drawQueued();
    if (state.abort) state.abort.now = true;
    stop();
  }
  // The same for what the message box holds.
  function sendNow() {
    if (!queueMessage()) return false;
    interruptForQueued();
    return true;
  }
  // At the end of a step: the waiting messages of this chat join it (marked, so the task and its plan go on).
  function joinQueued(chat) {
    let joined = false;
    for (let i = 0; i < queued.length; i++) {
      if (queued[i].chat !== chat.id) continue;
      chat.messages.push(Object.assign(queued[i].msg, { mid: true }));
      queued.splice(i--, 1);
      joined = true;
    }
    return joined;
  }
  // The reply is over: what still waits for the open chat is sent now; for another chat it is put back in the box.
  function sendQueued() {
    // Another reply is being written (one sent while this reply's older part was summarised): it takes the
    // waiting messages at its next step, or sends them when it is over (code review, 12 Dec 2026: they were
    // cleared here and lost).
    if (state.busy) { updateSend(); return; }
    const chat = state.chat, mine = chat ? queued.filter((q) => q.chat === chat.id) : [];
    const lost = queued.filter((q) => !chat || q.chat !== chat.id);
    queued.length = 0;
    if (lost.length) {
      putBack(lost);
      toast("Your message was not sent: the chat changed. It is back in the message box.");
    }
    if (!mine.length) { updateSend(); return; }
    // Spec 045: Send now cut the reply off, so its task is not finished: the message joins it, as at a step.
    const last = chat.messages[chat.messages.length - 1];
    const cutOff = mine.some((q) => q.now) && !!last && (last.role !== "assistant" || last.stopped === true);
    for (const q of mine) chat.messages.push(cutOff ? Object.assign(q.msg, { mid: true }) : q.msg);
    chat.updated = Date.now();
    saveChat(chat);
    startReply(chat);
  }
  // Waiting messages that are not sent go back into the message box with their pictures and documents, before
  // what the box holds now (code review, 12 Dec 2026: the pictures and documents were dropped, and so was the
  // text when the box was not empty).
  function putBack(list) {
    const words = list.map((q) => q.text).filter(Boolean);
    const now = els.input.value.trim();
    if (words.length) els.input.value = words.concat(now ? [now] : []).join("\n\n");
    for (const q of list) {
      state.pending.push(...(q.msg.images || []));
      state.pendingFiles.push(...(q.msg.files || []));
    }
    autoGrow();
    renderPending();  // (and the Send button)
  }
  function dropQueued() {
    if (!queued.length) return;
    putBack(queued.splice(0));
  }
  function cancelQueued(q) {
    const i = queued.indexOf(q);
    if (i < 0) return;
    queued.splice(i, 1);
    putBack([q]);
    els.input.focus();
    drawQueued();
  }

  function send() {
    if (state.busy) return;
    speaker.stop();   // a new message ends the reading of the last reply
    unlockSound();    // sound may only start after a tap or a key press; this is one
    if (!els.input.value.trim() && !state.pending.length && !state.pendingFiles.length) return;
    clearTimeout(warmTimer);  // the message itself wakes the model now
    const model = currentModel();
    if (!model) {
      toast(state.engine === "up" ? "No model is installed in Ollama yet."
        : (state.engineName || "Ollama") + " is not ready yet. Try again in a few seconds.");
      return;
    }
    let chat = state.chat;
    if (!chat) {
      chat = state.chat = { id: newId(), title: "", model, created: Date.now(), updated: Date.now(), messages: [] };
    }
    chat.model = model;
    const { msg, text, files } = takeBox();
    chat.messages.push(msg);
    if (!chat.title) chat.title = makeTitle(text) || (files.length ? files[0].name : "Picture");
    chat.updated = Date.now();
    hideNotice();
    saveChat(chat);
    startReply(chat);
  }

  // "Try again": drop everything after the last message of the owner, then answer it again.
  async function regenerate() {
    const chat = state.chat;
    if (state.busy || !chat) return;
    const was = chat.messages.length;
    // back to the owner's last own message (a note to carry on, spec 025, is not one)
    while (chat.messages.length && !(chat.messages[chat.messages.length - 1].role === "user" && !chat.messages[chat.messages.length - 1].resume)) chat.messages.pop();
    // A summary that reaches that message summarised the answer being replaced (it can end at a note to carry
    // on): kept, it came back in the middle of the new reply and hid the owner's question and the new steps
    // (code review, 12 Dec 2026). As after Edit, the engine's last count covered what is gone: worked out again.
    const last = chat.messages.length - 1;
    const dropped = Budget.cutSummary(chat, last);  // spec 040: the chapter before it, if any, is the summary again
    if (dropped || chat.messages.length < was) {
      chat.used = Budget.rough(chat, fixedCost(chat));
      chat.counted = chat.messages.length;
      workedOut.add(chat);
    }
    if (!chat.messages.length) { renderThread(); return; }
    if (!modelInfo(chat.model)) chat.model = currentModel();
    if (!chat.model) { toast((state.engineName || "Ollama") + " is not ready yet. Try again in a few seconds."); renderThread(); return; }
    // Spec 039: the model's recall tool reads the SAVED chat. The old reply is gone from the page, so save before
    // the new one starts, or recall returns lines of the discarded reply. Only when something was removed.
    if (dropped || chat.messages.length < was) {
      state.busy = true;  // a second click on Try again while the save runs must not start a second reply
      try { await saveChat(chat); } finally { state.busy = false; }
      if (state.chat !== chat) return;  // the owner moved to another chat meanwhile
    }
    startReply(chat);
  }

  function makeTitle(text) {
    const line = text.split("\n").map((s) => s.trim()).find(Boolean) || "";
    const flat = line.replace(/\s+/g, " ");
    return flat.length > 60 ? flat.slice(0, 57).trimEnd() + "..." : flat;
  }

  async function openChat(id) {
    dropQueued();  // spec 024: not sent into the chat being left
    await stop(!state.chat || state.chat.id !== id);  // the open chat again: its summary is kept, and waited for
    state.pick = "";
    try {
      state.chat = await api("/api/chats/" + id);
    } catch {
      toast("That chat could not be opened.");
      await loadChats();
      return;
    }
    hideNotice();
    closeSide();
    const switched = leaveOlderModel(state.chat);
    renderThread();
    renderChip();
    renderChatList();
    renderStatus();
    renderModelControls();
    els.input.focus();
    if (switched) toast(switched.text, switched.keep);
  }

  // Spec 015: an old chat whose model is no longer installed continues on the owner's default model, and the
  // owner is told. A model still on this PC is kept, also one that is not a main model (Qwen, picked by hand):
  // the owner asked on 11 Dec 2026 that a reopened chat goes on with the model it used.
  function leaveOlderModel(chat) {
    const saved = chat && chat.model;
    if (!saved || saved === "auto" || modelInfo(saved)) return null;
    // Spec 043: a chat written with the other engine goes on with the model that has the same part here (the
    // Coder's chat with the Coder). Nothing to tell: it is the owner's own switch.
    const alias = aliasOf(saved);
    if (alias !== saved && modelInfo(alias)) { chat.model = alias; return null; }
    const mains = state.models.filter((m) => m.label && !m.cloud).map((m) => m.name);
    const fallback = mains.includes(state.defaultModel) ? state.defaultModel : mains[0];
    if (!fallback) return null;
    chat.model = fallback;
    return { text: state.kind === "basalt"
      ? "This chat used " + saved + ", a model in Ollama. With Basalt it uses " + modelLabel(fallback) + "."
      : "This chat used " + saved + ", which is no longer on this PC. It now uses " + modelLabel(fallback) + "." };
  }

  // A chat on a model Auto never picks (one with no role, such as Qwen) was given that model by hand: it stays on
  // it, also when the menu is on Auto for other chats.
  function pickedByHand(chat) {
    const info = chat && modelInfo(chat.model);
    return !!(info && !info.role && !info.cloud);
  }

  async function newChat() {
    dropQueued();  // spec 024: not sent into the chat being left
    await stop(true);
    state.pick = "";
    state.chat = null;
    renderChip();
    hideNotice();
    closeSide();
    renderThread();
    renderChatList();
    renderStatus();
    renderModelControls();
    els.input.focus();
  }

  async function deleteChat(c) {
    const wasOpen = !!state.chat && state.chat.id === c.id;
    if (wasOpen) { dropQueued(); await stop(true); }
    try {
      await api("/api/chats/" + c.id, { method: "DELETE" });
    } catch (e) {
      toast("The chat could not be deleted: " + e.message);
      return;
    }
    state.chats = state.chats.filter((x) => x.id !== c.id);
    if (wasOpen) await newChat(); else renderChatList();
    toast("Chat deleted.", {
      label: "Undo",
      run: async () => {
        await api("/api/chats/" + c.id + "/restore", { method: "POST" });
        await loadChats();
        await openChat(c.id);
      },
    });
  }

  // ------------------------------------------------------------ pictures and documents
  const DOC_LIMIT = 20 * 1024 * 1024;

  async function toJpeg(file) {
    const bmp = await createImageBitmap(file);
    const scale = Math.min(1, 1280 / Math.max(bmp.width, bmp.height));
    const canvas = el("canvas");
    canvas.width = Math.max(1, Math.round(bmp.width * scale));
    canvas.height = Math.max(1, Math.round(bmp.height * scale));
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(bmp, 0, 0, canvas.width, canvas.height);
    if (bmp.close) bmp.close();
    return canvas.toDataURL("image/jpeg", 0.85).split(",")[1];
  }

  const toBase64 = (file) => new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
    reader.onerror = () => reject(new Error("it could not be read"));
    reader.readAsDataURL(file);
  });

  async function addFiles(fileList) {
    const all = [...fileList];
    const pictures = all.filter((f) => f.type.startsWith("image/"));
    const documents = all.filter((f) => !f.type.startsWith("image/"));
    if (pictures.length) {
      const info = modelInfo(currentModel());
      // Spec 026: a model that cannot see gets the pictures described by one that can (on this PC)
      const reader = state.models.some((m) => m.vision && !m.cloud);
      if (!info || (!info.vision && !reader)) {
        toast("This model cannot read pictures.");
      } else {
        if (!info.vision && !isAuto()) {
          toast(modelLabel(info.name) + " cannot see pictures: " + modelLabel(
            (state.models.find((m) => m.vision && !m.cloud && m.role === "everyday") || state.models.find((m) => m.vision && !m.cloud)).name)
            + " will describe them for it first, which takes longer.");
        }
        for (const file of pictures) {
          if (state.pending.length >= 4) { toast("Up to 4 pictures in one message."); break; }
          try { state.pending.push(await toJpeg(file)); } catch { toast("That picture could not be read."); }
        }
      }
    }
    for (const file of documents) {
      if (state.pendingFiles.length >= 4) { toast("Up to 4 documents in one message."); break; }
      if (file.size > DOC_LIMIT) { toast(file.name + " is too large to attach (over 20 MB)."); continue; }
      try {
        const doc = await api("/api/extract", { method: "POST", body: { name: file.name, data: await toBase64(file) } });
        state.pendingFiles.push(doc);
        if (doc.cut) toast(doc.name + " is long: only its first part is attached.");
      } catch (e) {
        toast(file.name + ": " + e.message);
      }
    }
    renderPending();
  }

  function renderPending() {
    els.pending.replaceChildren();
    els.pending.hidden = !state.pending.length && !state.pendingFiles.length;
    state.pending.forEach((b64, i) => {
      const box = el("div", "thumb");
      const img = el("img");
      img.alt = "Picture to send";
      img.src = "data:image/jpeg;base64," + b64;
      const rm = el("button");
      rm.type = "button";
      rm.setAttribute("aria-label", "Remove this picture");
      rm.append(icon("close", 12));
      rm.addEventListener("click", () => { state.pending.splice(i, 1); renderPending(); });
      box.append(img, rm);
      els.pending.append(box);
    });
    state.pendingFiles.forEach((f, i) => {
      els.pending.append(fileChip(f.name + (f.cut ? " (first part)" : ""), () => { state.pendingFiles.splice(i, 1); renderPending(); }));
    });
    updateSend();
  }

  // ------------------------------------------------------------ events and start
  // ------------------------------------------------------------ voice: talk and listen, all on this PC
  // Speech becomes text, and text becomes speech, on the PC (voice.py). The browser's own speech services
  // are not used: they would send the sound to the browser's maker.
  const voice = { listen: false, speak: false, reading: false, ctx: null };
  const HINT = els.hint ? els.hint.textContent : "";

  // Sound may only start after a tap (iPhones insist): make the sound output on the first one.
  function unlockSound() {
    if (!voice.reading) return null;
    if (!voice.ctx) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return null;
      voice.ctx = new Ctx();
    }
    if (voice.ctx.state === "suspended") voice.ctx.resume().catch(() => {});
    return voice.ctx;
  }

  // Reads a reply aloud piece by piece while it is still being written.
  const speaker = {
    run: 0,        // raised by stop(): sound asked for earlier is then dropped
    done: 0,       // how much of the reply text was already taken
    rest: "",      // text after the last full sentence
    held: "",      // short pieces waiting to be joined
    inCode: false,
    chain: Promise.resolve(),
    source: null,

    begin() { this.done = 0; this.rest = ""; this.held = ""; this.inCode = false; },

    feed(text, last) {
      if (!voice.reading || !voice.speak) return;
      this.rest += text.slice(this.done);
      this.done = text.length;
      for (;;) {  // whole sentences and lines only; the unfinished end waits for more text
        const m = /[.!?؟:]+["')\]]*\s+|\n+/.exec(this.rest);
        if (!m) break;
        const piece = this.rest.slice(0, m.index + m[0].length);
        this.rest = this.rest.slice(piece.length);
        this.take(piece);
      }
      if (last) {
        if (this.rest.trim()) this.take(this.rest);
        this.rest = "";
        this.flush();
      }
    },

    take(piece) {
      const fences = (piece.match(/```/g) || []).length;
      const inside = this.inCode;
      if (fences % 2) this.inCode = !this.inCode;
      if (inside || fences) return;  // code is shown, not read
      const text = piece.trim();
      if (!text) return;
      this.held += (this.held ? " " : "") + text;
      if (this.held.length >= 60) this.flush();  // join short pieces so the voice sounds natural
    },

    flush() {
      let text = this.held.trim();
      this.held = "";
      while (text) {  // the PC takes at most about 700 characters in one go
        let cut = text.length <= 600 ? text.length : text.lastIndexOf(" ", 600);
        if (cut <= 0) cut = 600;
        this.say(text.slice(0, cut));
        text = text.slice(cut).trim();
      }
    },

    say(text) {
      const run = this.run;
      const ctx = voice.ctx;
      if (!ctx) return;
      const sound = fetch("/api/voice/speak", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }),
      }).then((res) => (res.ok ? res.arrayBuffer() : null))
        .then((data) => (data ? ctx.decodeAudioData(data) : null))
        .catch(() => null);  // nothing readable in that piece, or the PC is busy: skip it
      this.chain = this.chain.then(async () => {
        const buffer = await sound;
        if (!buffer || run !== this.run) return;
        await new Promise((resolve) => {
          const source = ctx.createBufferSource();
          source.buffer = buffer;
          source.connect(ctx.destination);
          source.onended = resolve;
          this.source = source;
          source.start();
        });
        this.source = null;
      });
    },

    stop() {
      this.run++;
      this.rest = "";
      this.held = "";
      if (this.source) { try { this.source.stop(); } catch { /* already ended */ } }
    },
  };

  // Records what the owner says and has the PC write it down.
  const recorder = {
    rec: null, stream: null, chunks: [], started: 0, timer: 0, sendAfter: false, cancelled: false,
    get active() { return !!this.rec; },

    async start() {
      if (this.rec) return;
      speaker.stop();
      if (!navigator.mediaDevices || !window.MediaRecorder) {
        toast("The microphone cannot be used in this browser window.");
        return;
      }
      try {
        this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
      } catch (e) {
        toast(e && (e.name === "NotAllowedError" || e.name === "SecurityError")
          ? "The microphone is blocked for this page. Allow it in the browser, then try again."
          : "No microphone was found.");
        return;
      }
      this.chunks = [];
      this.cancelled = false;
      this.sendAfter = false;
      this.rec = new MediaRecorder(this.stream);
      this.rec.addEventListener("dataavailable", (e) => { if (e.data && e.data.size) this.chunks.push(e.data); });
      this.rec.addEventListener("stop", () => this.finished());
      this.rec.start();
      this.started = Date.now();
      this.timer = setInterval(() => this.tick(), 500);
      els.mic.classList.add("recording");
      els.mic.setAttribute("aria-label", "Stop listening");
      this.tick();
      updateSend();
      wakeSoon();  // speaking is writing too: the model gets ready meanwhile
    },

    tick() {
      const secs = Math.floor((Date.now() - this.started) / 1000);
      if (els.hint) els.hint.textContent = "Listening " + Math.floor(secs / 60) + ":" + String(secs % 60).padStart(2, "0") + ". Microphone: check the text first. Send: send it now.";
      if (secs >= 120) this.finish(false);  // long enough for one message
    },

    finish(sendAfter) {
      if (!this.rec || this.rec.state === "inactive") return;
      this.sendAfter = sendAfter;
      this.rec.stop();
    },

    cancel() {
      if (!this.rec || this.rec.state === "inactive") return;
      this.cancelled = true;
      this.rec.stop();
    },

    async finished() {
      clearInterval(this.timer);
      const type = this.rec.mimeType || "audio/webm";
      this.stream.getTracks().forEach((track) => track.stop());
      this.rec = null;
      this.stream = null;
      els.mic.classList.remove("recording");
      els.mic.setAttribute("aria-label", "Speak your message");
      updateSend();
      if (this.cancelled || !this.chunks.length) { if (els.hint) els.hint.textContent = HINT; return; }
      if (els.hint) els.hint.textContent = "Writing down what you said";
      els.mic.disabled = true;
      try {
        const heard = await api("/api/voice/transcribe", {
          method: "POST", body: { audio: await toBase64(new Blob(this.chunks, { type })) },
        });
        if (!heard.text) {
          toast("Nothing was heard. Try again, a little closer to the microphone.");
        } else {
          const before = els.input.value.trim();
          els.input.value = (before ? before + " " : "") + heard.text;
          autoGrow();
          updateSend();
          if (this.sendAfter) { if (!answerFromBox() && !state.busy) send(); } else els.input.focus();
        }
      } catch (e) {
        toast(e.message || "That could not be written down.");
      }
      els.mic.disabled = false;
      if (els.hint) els.hint.textContent = HINT;
    },
  };

  function showReading() {
    els.speak.setAttribute("aria-pressed", voice.reading ? "true" : "false");
    els.speak.title = voice.reading ? "Replies are read aloud. Click to turn off." : "Read replies aloud";
  }

  els.mic.addEventListener("click", () => { if (recorder.active) recorder.finish(false); else recorder.start(); });
  els.speak.addEventListener("click", () => {
    voice.reading = !voice.reading;
    prefs.set("speak", voice.reading ? "1" : "0");
    if (voice.reading) unlockSound(); else speaker.stop();
    showReading();
  });
  api("/api/voice/status").then((s) => {
    voice.listen = !!s.listen;
    voice.speak = !!s.speak;
    voice.reading = voice.speak && prefs.get("speak", "0") === "1";
    els.mic.hidden = !voice.listen;
    els.speak.hidden = !voice.speak;
    showReading();
    if (voice.speak && !state.busy) renderThread({ keepScroll: true });  // spec 022: Read aloud under answers
  }).catch(() => { /* no voice on this PC: the buttons stay hidden */ });

  els.form.addEventListener("submit", (e) => {
    e.preventDefault();
    if (recorder.active) { recorder.finish(true); return; }
    if (answerFromBox()) return;
    if (state.busy) { if (!queueMessage()) stop(); } else send();
  });
  els.input.addEventListener("input", () => { autoGrow(); updateSend(); wakeSoon(); });
  els.input.addEventListener("focus", readySoon);  // spec 036
  window.addEventListener("focus", () => { if (document.activeElement === els.input) readySoon(); });
  els.workingBar.addEventListener("click", () => { scrollToEnd(); renderWorking(); });
  els.input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      if (answerFromBox()) return;
      if (!state.busy) send(); else if (e.ctrlKey || e.metaKey) sendNow(); else queueMessage();
    }
  });
  els.sendNow.addEventListener("click", () => { sendNow(); els.input.focus(); });
  els.input.addEventListener("paste", (e) => {
    const files = e.clipboardData ? [...e.clipboardData.files] : [];
    if (files.length) { e.preventDefault(); addFiles(files); }
  });
  els.attach.addEventListener("click", () => els.file.click());
  const setMore = (open) => {
    els.more.classList.toggle("open", open);
    els.moreBtn.setAttribute("aria-expanded", open ? "true" : "false");
  };
  els.moreBtn.addEventListener("click", (e) => { e.stopPropagation(); setMore(!els.more.classList.contains("open")); });
  els.more.addEventListener("click", (e) => { if (e.target.closest("button")) setMore(false); });
  document.addEventListener("click", (e) => {
    if (els.more.classList.contains("open") && !els.more.contains(e.target)) setMore(false);
  });
  els.folderBtn.addEventListener("click", pickChatFolder);
  els.file.addEventListener("change", () => { addFiles(els.file.files); els.file.value = ""; });
  document.addEventListener("dragover", (e) => e.preventDefault());
  document.addEventListener("drop", (e) => {
    e.preventDefault();
    if (e.dataTransfer && e.dataTransfer.files.length) addFiles(e.dataTransfer.files);
  });
  els.effort.addEventListener("change", () => {
    const info = modelInfo(currentModel());
    if (info) prefs.set("effort:" + info.name, els.effort.value);
    wakeModel(true);  // spec 021: what the model read so far depends on the level, so it reads again now
  });
  els.think.addEventListener("change", () => {
    const info = modelInfo(currentModel());
    if (info && typeof info.think === "boolean") {  // spec 043: a mode of Basalt keeps the switch for itself
      prefs.set("think:" + info.name, els.think.checked ? "1" : "0");
    } else {
      state.think = els.think.checked;
      prefs.set("think", state.think ? "1" : "0");
    }
    renderEffort(info);  // spec 029: the level only shows while it thinks
  });
  els.model.addEventListener("change", () => {
    // Cloud is a choice for this chat only: the next new chat starts on this PC again.
    if (isCloud(els.model.value)) state.pick = els.model.value;
    else { state.pick = ""; prefs.set("model", els.model.value); }
    if (els.model.value !== "auto" && state.chat && !state.busy) state.chat.model = els.model.value;
    // Auto picked in a chat that was on a hand-picked model: Auto takes over from the next message
    if (els.model.value === "auto" && state.chat && !state.busy && pickedByHand(state.chat)) {
      state.chat.model = state.defaultModel;
    }
    if (state.chat && !state.busy) saveModelPick(state.chat);
    renderStatus();
    renderModelControls();
    if (els.model.value !== "auto") wakeModel(true);  // spec 021: picking a model wakes it (Auto waits for words)
  });
  // The model menu: click or Enter opens it, arrows move, Escape or a click elsewhere closes it.
  els.modelBtn.addEventListener("click", () => setModelMenu(els.modelList.hidden));
  els.modelBtn.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setModelMenu(true); }
  });
  els.modelList.addEventListener("keydown", (e) => {
    const rows = [...els.modelList.querySelectorAll(".model-item:not(:disabled)")];
    const at = rows.indexOf(document.activeElement);
    const go = (i) => { e.preventDefault(); rows[(i + rows.length) % rows.length]?.focus(); };
    if (e.key === "ArrowDown") go(at + 1);
    else if (e.key === "ArrowUp") go(at - 1);
    else if (e.key === "Home") go(0);
    else if (e.key === "End") go(rows.length - 1);
    else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setModelMenu(false); els.modelBtn.focus(); }
    else if (e.key === "Tab") setModelMenu(false);
  });
  document.addEventListener("click", (e) => {
    if (!els.modelList.hidden && !els.modelMenu.contains(e.target)) setModelMenu(false);
  });
  $("newChat").addEventListener("click", newChat);
  $("menuBtn").addEventListener("click", openSide);
  els.scrim.addEventListener("click", closeSide);
  els.accessBtn.addEventListener("click", openAccess);
  els.accessChip.addEventListener("click", openAccess);
  els.modeBtn.addEventListener("click", () => setModeMenu(els.modeMenu.hidden));
  document.addEventListener("click", (e) => { if (!els.modeWrap.contains(e.target)) setModeMenu(false); });
  els.modeWrap.addEventListener("keydown", (e) => {
    if (els.modeMenu.hidden) return;
    if (e.key === "Escape") { e.stopPropagation(); setModeMenu(false); els.modeBtn.focus(); }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      const items = [...els.modeMenu.querySelectorAll(".model-item")];
      e.preventDefault();
      const i = items.indexOf(document.activeElement);
      items[(i + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length].focus();
    }
  });
  $("accessClose").addEventListener("click", () => els.dialog.close());
  els.dialog.addEventListener("click", (e) => { if (e.target === els.dialog) els.dialog.close(); });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || document.querySelector("dialog[open]")) return;
    if (els.more.classList.contains("open")) { setMore(false); els.moreBtn.focus(); return; }
    if (recorder.active) { recorder.cancel(); return; }
    if (els.app.classList.contains("side-open")) closeSide();
    else if (state.busy) stop();
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return;
    refreshStatus(); loadSettings(); pollBackground();
    if (document.activeElement === els.input) readySoon();  // spec 036: back in the app, the model gets ready
  });
  // spec 027: the status opens the Background section (Ctrl+K "Show background tasks" does the same)
  els.status.classList.add("clickable");
  els.status.addEventListener("click", showBackground);

  state.think = prefs.get("think", "1") === "1";
  wire022();
  wireKeep();  // spec 042
  wireAppSettings();  // spec 042
  wireMerge();  // spec 042
  renderThread();
  renderChatList();
  updateSend();
  refreshStatus();
  loadSettings();
  loadChats();
  els.input.focus();
})();
