"use strict";
/* Ollama Chat - the page. It talks only to the local server that serves it.
   The server decides what the assistant may do (see agent_tools.py); this page shows it and asks the owner. */
(() => {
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
    close: "M6 6l12 12M18 6L6 18",
    folder: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
    file: "M7 3h7l5 5v13H7zM14 3v5h5",
    search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4",
    globe: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c2.5 2.5 3.8 5.5 3.8 9s-1.3 6.5-3.8 9c-2.5-2.5-3.8-5.5-3.8-9s1.3-6.5 3.8-9z",
    save: "M5 4h11l3 3v13H5zM8 4v5h7V4M8 20v-6h8v6",
    terminal: "M4 5h16v14H4zM7 9l3 3-3 3M12 15h5",
    ask: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM9.6 9.4a2.5 2.5 0 1 1 3.6 2.3c-.8.5-1.2 1-1.2 1.9M12 17h.01",
    shield: "M12 3l7 3v6c0 4.5-3 7.6-7 9-4-1.4-7-4.5-7-9V6zM9.5 12l1.8 1.8 3.4-3.6",
    plus: "M12 5v14M5 12h14",
    check: "M5 12.5l4.5 4.5L19 7.5",
    steps: "M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01",
  };
  const TOOL_ICON = {
    list_folder: "folder", find_files: "search", read_file: "file", web_search: "globe",
    open_page: "globe", write_file: "save", edit_file: "save", download_file: "save", run_command: "terminal", search_documents: "search", ask_user: "ask", use_skill: "file", read_skill_file: "file",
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
  const CHANGES_FILES = new Set(["write_file", "edit_file", "download_file"]);  // after these, a step may run again

  const state = {
    chats: [],        // sidebar entries: {id, title, model, updated}
    chat: null,       // the open chat: {id, title, model, created, updated, messages}
    models: [],       // installed chat models: {name, vision, thinking, size}
    loaded: {},       // model name -> context length, for models in memory right now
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
    app: $("app"), list: $("chatList"), sideFoot: $("sideFoot"), scrim: $("scrim"),
    title: $("chatTitle"), model: $("modelPick"), status: $("status"), statusText: $("statusText"),
    thread: $("thread"), messages: $("messages"), notice: $("notice"),
    form: $("composer"), input: $("input"), send: $("sendBtn"), attach: $("attachBtn"), file: $("fileInput"),
    folderBtn: $("folderBtn"), chatFolders: $("chatFolders"),
    pending: $("attachments"), thinkWrap: $("thinkWrap"), think: $("thinkToggle"), toast: $("toast"),
    accessBtn: $("accessBtn"), accessChip: $("accessChip"), dialog: $("accessDialog"),
    accessList: $("accessList"), accessNote: $("accessNote"),
    mic: $("micBtn"), speak: $("speakBtn"), hint: document.querySelector(".composer .hint"),
    moreBtn: $("moreBtn"), more: $("composerMore"), accessLead: $("accessLead"),
    // spec 014: the model menu drives the hidden <select>, which stays the single source of the choice
    modelMenu: $("modelMenu"), modelBtn: $("modelBtn"), modelBtnText: $("modelBtnText"), modelList: $("modelList"),
    sendText: $("sendText"),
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

  function showNotice(text) {
    const close = el("button", "icon-btn");
    close.type = "button";
    close.setAttribute("aria-label", "Hide this note");
    close.append(icon("close", 16));
    close.addEventListener("click", hideNotice);
    els.notice.replaceChildren(el("span", null, text), close);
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
  }, { passive: true });
  const nearEnd = () => following;
  const scrollToEnd = () => { following = true; els.thread.scrollTop = els.thread.scrollHeight; lastTop = els.thread.scrollTop; };

  function autoGrow() {
    els.input.style.height = "auto";
    els.input.style.height = Math.min(els.input.scrollHeight, 220) + "px";
  }

  function updateSend() {
    // The words sit in their own span: on a wide window the button shows an arrow (or a square for Stop).
    const say = (text) => { els.sendText.textContent = text; els.send.setAttribute("aria-label", text); els.send.title = text; };
    if (recorder.active) {  // while listening, Send means: stop listening and send what was said
      say("Send");
      els.send.classList.remove("stop");
      els.send.disabled = false;
      return;
    }
    const answering = !!state.pendingAnswer && !!els.input.value.trim();
    say(answering ? "Answer" : state.busy ? "Stop" : "Send");
    els.send.classList.toggle("stop", state.busy && !answering);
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
    if (!on) state.phase = "";
    updateSend();
    renderStatus();
  }

  function setPhase(phase) {
    state.phase = phase;
    renderStatus();
  }

  const openSide = () => { els.app.classList.add("side-open"); els.scrim.hidden = false; };
  const closeSide = () => { els.app.classList.remove("side-open"); els.scrim.hidden = true; };

  // ------------------------------------------------------------ models and status
  const modelInfo = (name) => state.models.find((m) => m.name === name);
  // The one model that runs on Ollama's servers. What is written in a chat it answers is sent there.
  const isCloud = (name) => { const m = modelInfo(name); return !!(m && m.cloud); };

  function currentModel() {
    const names = state.models.map((m) => m.name);
    if (state.chat && names.includes(state.chat.model)) return state.chat.model;
    if (state.pick && names.includes(state.pick)) return state.pick;  // Cloud, picked for the chat about to start
    const saved = prefs.get("model", "");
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
    const model = currentModel();
    if (state.busy && state.phase === "waiting") {
      cls = "warn"; text = "Waiting for your answer";
    } else if (state.busy) {
      cls = "busy"; text = (state.phase === "working" ? "Working" : state.phase === "summarising" ? "Summarising the older part"
        : "Replying") + (isCloud(model) ? " · Cloud" : "");
    } else if (state.engine === "offline") {
      cls = "bad"; text = state.settings.remote ? "PC not reachable" : "Not connected";
      tip = unreachableText();
    } else if (state.engine === "starting") {
      cls = "warn"; text = "Starting Ollama";
    } else if (state.engine === "down") {
      cls = "bad"; text = "Ollama is not running";
      tip = "Ollama could not be started. Open Ollama from the Start menu, then come back.";
    } else if (state.engine === "up" && !model) {
      cls = "warn"; text = "No model installed";
    } else if (state.engine === "up" && isCloud(model)) {
      const ready = modelInfo(model).ready;
      cls = ready ? "ok" : "warn"; text = ready ? "Cloud" : "Cloud: sign in first";
      tip = ready
        ? "This chat is answered on Ollama's servers. What you write in this chat is sent there."
        : "This PC is not signed in to Ollama. Open Access to sign in, or pick a model that runs on this PC.";
    } else if (state.engine === "up" && model in state.loaded) {
      cls = "ok"; text = "Ready";
    } else if (state.engine === "up") {
      text = "Resting";
      tip = "The model is put away after 5 minutes without use. Your next message wakes it up; that takes about half a minute.";
    }
    els.status.className = "status " + cls;
    els.status.title = tip;
    els.statusText.textContent = text;
  }

  function renderModelControls() {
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
      opt.title = m.name + (m.gb ? ", " + m.gb + " GB" : "");
      opt.disabled = !!m.cloud && !m.ready && m.name !== model;
      opt.selected = !auto && m.name === model;
      options.push(opt);
    }
    els.model.replaceChildren(...options);
    renderModelMenu(sorted, model, auto);
    els.thinkWrap.hidden = !(info && info.thinking);
    els.think.checked = state.think;
    // the friendly name and the model's own name, as the owner likes it: "Big thinker (bonsai-2:27b)"
    const shown = info && info.label ? info.label + " (" + model + ")" : model;
    els.sideFoot.textContent = !model ? "Runs on this PC"
      : shown + (info && info.cloud ? " · runs on Ollama's servers" : " · runs on this PC");
    els.sideFoot.removeAttribute("title");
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

  // Auto: the server picks the model for each message from its wording.
  const isAuto = () => !!state.autoOffered && prefs.get("model", "") === "auto" && !state.pick;
  const modelLabel = (name) => { const m = modelInfo(name); return m && m.label ? m.label : name; };

  let statusTimer = 0;
  async function refreshStatus() {
    clearTimeout(statusTimer);
    try {
      const s = await api("/api/status");
      state.engine = s.engine;
      state.models = s.models || [];
      state.loaded = s.loaded || {};
      state.defaultModel = s.default || "";
      state.autoOffered = !!s.auto;
    } catch {
      state.engine = "offline";
    }
    renderStatus();
    renderModelControls();
    statusTimer = setTimeout(refreshStatus, state.engine === "up" ? 15000 : 3000);
  }

  // ------------------------------------------------------------ access: what the assistant may do
  const ACCESS = [
    { key: "read", word: "files", title: "Read my files",
      short: "Reads files in folders you choose. It cannot change them.",
      text: "The assistant can look inside the folders listed here, in every chat, and in the folders you give one chat with the folder button. It reads Word, Excel, PowerPoint and text files. It cannot change anything there." },
    { key: "web", word: "web", title: "Search the web",
      short: "Searches online and reads web pages.",
      text: "Your search words go to a search service (Firecrawl, or DuckDuckGo if that fails) and the pages it opens are fetched from their sites. Nothing else leaves this PC." },
    { key: "write", word: "saving", title: "Create and edit files",
      short: "Saves text files in the work folder, or in a chat's own folder.",
      text: "It keeps a copy of anything it replaces, and it cannot delete. It only saves text files, never programs or Office files." },
    { key: "commands", word: "commands", title: "Run commands",
      short: "Runs a command on this PC after you click Allow on it.",
      text: "Each command is shown to you first, with a sentence about what it does. Commands run with your own Windows rights. A small local model makes mistakes: allow only what you understand." },
    { key: "documents", word: "documents", title: "Search my documents",
      short: "Looks things up in a library of your documents, on this PC.",
      text: "The library is built from folders you choose, and searched on this PC only. Answers name the files they come from." },
    { key: "skills", word: "skills", title: "Skills",
      short: "Follows the playbooks you built in Claude for your recurring work.",
      text: "A skill is a step-by-step playbook. The assistant opens the one that fits and does the steps it can with files, documents and commands. Steps that need your browser, Google, Slack or Jira it cannot do here: it tells you to do those in Claude." },
  ];

  // A group title in the Access window.
  const groupHead = (text) => el("h3", "access-group", text);

  // One line always shown, the rest behind "More".
  function wordsFor(title, short, more) {
    const words = el("span", "access-words");
    words.append(el("b", null, title), el("span", null, short));
    if (!more) return [words, null];
    const details = el("details", "access-more");
    details.append(el("summary", null, "More"), el("p", null, more));
    return [words, details];
  }

  const anyAccess = () => ACCESS.some((a) => state.settings.access[a.key]);

  function accessNote(text, bad) {
    els.accessNote.textContent = text || "";
    els.accessNote.hidden = !text;
    els.accessNote.classList.toggle("bad", !!bad);
  }

  // Which side of "keep my files away from the web" the open chat is on, from its own steps (as the server judges it).
  const FILE_TOOLS = new Set(["list_folder", "find_files", "read_file", "search_documents", "use_skill", "read_skill_file"]);
  const WEB_TOOLS = new Set(["web_search", "open_page"]);
  function chatSide() {
    let files = false, web = false;
    for (const m of state.chat ? state.chat.messages : []) {
      if (m.role === "tool" && m.ok !== false) {
        files = files || FILE_TOOLS.has(m.tool_name);
        web = web || (WEB_TOOLS.has(m.tool_name) && m.allowed !== true);  // allowed on its card: files stay open
      } else if (m.role === "user" && m.files && m.files.length) {
        files = true;
      }
    }
    return { files, web };
  }

  function renderChip() {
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

  async function changeSettings(change) {
    accessNote("");
    try {
      state.settings = await api("/api/settings", { method: "PUT", body: change });
    } catch (e) {
      accessNote("That could not be saved: " + e.message, true);
    }
    renderAccess();
    renderChip();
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

  function renderAccess() {
    const s = state.settings;
    els.accessList.replaceChildren();
    const count = ACCESS.filter((a) => s.access[a.key]).length;
    els.accessLead.textContent = count
      ? count + " of " + ACCESS.length + " are on. You can change them at any time."
      : "Everything is off. Turn on what the assistant may do.";
    els.accessList.append(groupHead("What it may do"));
    for (const item of ACCESS) {
      const row = el("section", "access-row");
      const head = el("label", "access-head");
      const [words, more] = wordsFor(item.title, item.short, item.text);
      const sw = el("input", "switch");
      sw.type = "checkbox";
      sw.setAttribute("role", "switch");
      sw.setAttribute("aria-label", item.title);
      sw.checked = !!s.access[item.key];
      sw.addEventListener("change", () => changeSettings({ access: { [item.key]: sw.checked } }));
      head.append(words, sw);
      row.append(head);
      if (more) row.append(more);
      if (s.remote) { row.classList.add("view-only"); sw.disabled = true; }

      if (item.key === "read" && s.access.read) {
        const extra = el("div", "access-extra");
        const box = el("div", "folders");
        for (const path of s.folders) {
          const line = el("div", "folder");
          const remove = el("button", "ghost", "Remove");
          remove.type = "button";
          remove.addEventListener("click", () => changeSettings({ remove_folder: path }));
          line.append(icon("folder", 15), el("span", null, path), remove);
          box.append(line);
        }
        if (!s.folders.length) extra.append(el("p", null, "No folder yet. Add one so the assistant has something to read."));
        else extra.append(box);
        const add = el("button", "btn small", "Add folder");
        add.type = "button";
        add.addEventListener("click", () => pickFolder("read", add));
        extra.append(add);
        if (!s.pdf) extra.append(el("p", "pdf-note", "Word, Excel, PowerPoint and text files can be read. PDF files cannot be read yet."));
        row.append(extra);
      }
      if (item.key === "write" && s.access.write) {
        const extra = el("div", "access-extra");
        const line = el("div", "folder");
        const change = el("button", "ghost", "Change");
        change.type = "button";
        change.addEventListener("click", () => pickFolder("work", change));
        line.append(icon("folder", 15), el("span", null, s.work_folder), change);
        extra.append(el("p", null, "Work folder:"), line);
        row.append(extra);
      }
      if (item.key === "documents" && s.access.documents) row.append(libraryBox(s));
      if (item.key === "skills" && s.access.skills) row.append(skillsBox(s));
      els.accessList.append(row);
    }

    // Spec 016: project folders where some steps run without a card, each with a way to stop it.
    const allowed = Object.entries(s.project_allow || {});
    if (allowed.length) {
      els.accessList.append(groupHead("Allowed for projects"));
      const row = el("section", "access-row");
      const extra = el("div", "access-extra");
      extra.append(el("p", null, "In chats with one of these folders, these steps run without asking. Commands that could harm your PC are still refused, and the phone always asks."));
      const box = el("div", "folders");
      const words = { commands: "commands", downloads: "downloads", web: "web steps" };
      for (const [path, kinds] of allowed) {
        const line = el("div", "folder");
        line.append(icon("folder", 15), el("span", null, path + " · " + kinds.map((k) => words[k] || k).join(", ")));
        if (!s.remote) {
          const stop = el("button", "ghost", "Stop allowing");
          stop.type = "button";
          stop.addEventListener("click", () => changeSettings({ remove_project_allow: path }));
          line.append(stop);
        }
        box.append(line);
      }
      extra.append(box);
      row.append(extra);
      els.accessList.append(row);
    }

    // Not a kind of access but a protection: files and the web never meet in one chat.
    els.accessList.append(groupHead("Protection"));
    const row = el("section", "access-row protect");
    const head = el("label", "access-head");
    const [words, more] = wordsFor("Keep my files away from the web and the cloud",
      "A chat that read your files can't use the web or the cloud, and the reverse.",
      "This stops a web page from talking the assistant into sending your documents out. The cloud model never gets a chat that holds your files, an attachment or the result of a command. For both, use two chats.");
    const sw = el("input", "switch");
    sw.type = "checkbox";
    sw.setAttribute("role", "switch");
    sw.setAttribute("aria-label", "Keep my files away from the web and the cloud");
    sw.checked = s.keep_private !== false;
    sw.addEventListener("change", () => {
      if (sw.checked) { changeSettings({ keep_private: true }); return; }
      // Turning a protection off is asked once more, in words, before it happens.
      sw.checked = true;
      if (row.querySelector(".confirm")) return;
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
      row.append(box);
      keep.focus();
    });
    head.append(words, sw);
    row.append(head);
    if (more) row.append(more);
    if (s.remote) { row.classList.add("view-only"); sw.disabled = true; }
    els.accessList.append(row);
    const cloud = cloudRow(s);
    if (cloud || !s.remote) els.accessList.append(groupHead("Phone and cloud"));
    if (cloud) els.accessList.append(cloud);
    if (s.remote) accessNote("You are on your phone. What the assistant may do can only be changed at the PC.");
    else els.accessList.append(phoneRow(s));
    refreshLibrary();
    refreshCloud();
  }

  // The cloud model: a large model on Ollama's servers, paid per answer, for chats without the owner's files.
  function cloudRow(s) {
    const name = (s.model_roles || {}).cloud || "";
    if (!name) return null;
    const on = s.cloud_on !== false;
    const row = el("section", "access-row");
    const head = el("label", "access-head");
    const [words, more] = wordsFor("Use a cloud model", "Adds Cloud to the model list for hard questions. Paid per answer.",
      "A chat you give to Cloud is answered on Ollama's servers, and each answer is paid from your Ollama credits, usually a few US cents. A chat that has read your files or documents, holds an attachment or a picture, or ran a command is never sent there. New chats start on this PC as before.");
    const sw = makeSwitch(on, "Use a cloud model", (value) => changeSettings({ cloud_on: value }).then(refreshStatus));
    head.append(words, sw);
    row.append(head);
    if (more) row.append(more);
    if (s.remote) { row.classList.add("view-only"); sw.disabled = true; }
    if (!on) return row;
    const extra = el("div", "access-extra");
    const line = el("p", "library-status", "Checking the sign-in");
    line.id = "cloudStatus";
    line.setAttribute("role", "status");
    const actions = el("div", "library-actions cloud-actions");
    actions.id = "cloudActions";
    extra.append(el("p", null, "Cloud model: " + name), line, actions);
    row.append(extra);
    return row;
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
    const row = el("section", "access-row");
    const head = el("label", "access-head");
    const [words, more] = wordsFor("Use from my phone", "Open this app on your iPhone. This PC must be on.",
      "It goes through your private Tailscale network. Only your own Tailscale sign-in is accepted, and the app is never on the public internet.");
    head.append(words, makeSwitch(phone.on, "Use from my phone", (on) => changeSettings({ phone: { on } })));
    row.append(head);
    if (more) row.append(more);
    if (!phone.on) return row;
    const extra = el("div", "access-extra");
    if (phone.host) {
      const line = el("div", "folder");
      const copy = el("button", "ghost", "Copy");
      copy.type = "button";
      copy.addEventListener("click", () => copyText("https://" + phone.host, copy));
      line.append(el("span", "address", "https://" + phone.host), copy);
      extra.append(el("p", null, "Address to open on the phone:"), line);
    } else {
      extra.append(el("p", null, "Not set up on this PC yet."));
    }
    const sub = el("label", "access-head");
    const subWords = el("span", "access-words");
    subWords.append(el("b", null, "Allow commands from my phone"), el("span", null,
      "Off: the assistant cannot run commands in chats on the phone. On: each command still needs a tap on its card there."));
    sub.append(subWords, makeSwitch(phone.commands, "Allow commands from my phone", (commands) => changeSettings({ phone: { commands } })));
    extra.append(sub);
    row.append(extra);
    return row;
  }

  // ---- the document library inside the Access window
  let libraryTimer = 0;

  // The skills the assistant may open: a tick list, saved as it is changed.
  function skillsBox(s) {
    const extra = el("div", "access-extra");
    const list = s.skill_list || [];
    if (!list.length) {
      extra.append(el("p", null, "No skills were found on this PC."));
      return extra;
    }
    // Spec 015: the list folds behind one line; each skill shows a readable title (its file name on hover).
    const more = el("details", "access-more skill-more");
    more.append(el("summary", null, list.filter((x) => x.on).length + " of " + list.length + " skills are on · Manage"));
    const box = el("div", "skill-list");
    for (const skill of list) {
      const line = el("label", "skill");
      const tick = el("input");
      tick.type = "checkbox";
      tick.checked = !!skill.on;
      tick.disabled = !!s.remote;
      tick.addEventListener("change", () => {
        changeSettings({ skills: list.filter((x) => (x.name === skill.name ? tick.checked : x.on)).map((x) => x.name) });
      });
      const words = el("span", "skill-words");
      const title = skill.name.replace(/[-_]+/g, " ").replace(/^\w/, (c) => c.toUpperCase());
      const name = el("b", null, title);
      name.title = skill.name;
      const about = el("span", null, skill.description || "");
      about.title = skill.description || "";  // shown in full on hover; two lines in the list
      words.append(name, about);
      line.append(tick, words);
      box.append(line);
    }
    more.append(box);
    extra.append(more);
    return extra;
  }

  function libraryBox(s) {
    const extra = el("div", "access-extra");
    const box = el("div", "folders");
    for (const path of s.doc_folders || []) {
      const line = el("div", "folder");
      const remove = el("button", "ghost", "Remove");
      remove.type = "button";
      remove.addEventListener("click", () => changeSettings({ remove_doc_folder: path }));
      line.append(icon("folder", 15), el("span", null, path), remove);
      box.append(line);
    }
    if ((s.doc_folders || []).length) extra.append(box);
    else extra.append(el("p", null, "No folder yet. Add the folders that hold your documents."));
    const actions = el("div", "library-actions");
    const add = el("button", "btn small", "Add folder");
    add.type = "button";
    add.addEventListener("click", () => pickFolder("documents", add));
    const update = el("button", "btn small", "Update now");
    update.type = "button";
    update.addEventListener("click", async () => {
      update.disabled = true;
      try { await api("/api/documents/update", { method: "POST", body: {} }); } catch (e) { accessNote(e.message, true); }
      refreshLibrary();
    });
    actions.append(add, update);
    const line = el("p", "library-status", "Checking your library");
    line.id = "libraryStatus";
    line.setAttribute("role", "status");
    const skipped = el("details", "library-skipped");
    skipped.id = "librarySkipped";
    skipped.hidden = true;
    extra.append(actions, line, skipped);
    return extra;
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
    if (!els.dialog.open) els.dialog.showModal();
    renderAccess();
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
    let group = "";
    for (const c of state.chats) {
      const g = dayGroup(c.updated);
      if (g !== group) { group = g; els.list.append(el("div", "group-label", g)); }
      const row = el("div", "chat-item" + (state.chat && state.chat.id === c.id ? " active" : ""));
      const open = el("button", "chat-open", c.title);
      open.type = "button";
      open.dir = "auto";
      open.title = c.title;
      open.addEventListener("click", () => openChat(c.id));
      const del = el("button", "icon-btn chat-del");
      del.type = "button";
      del.title = "Delete this chat";
      del.setAttribute("aria-label", "Delete chat: " + c.title);
      del.append(icon("trash", 16));
      del.addEventListener("click", () => deleteChat(c));
      row.append(open, del);
      els.list.append(row);
    }
  }

  async function loadChats() {
    try { state.chats = (await api("/api/chats")).chats || []; } catch { state.chats = []; }
    renderChatList();
  }

  async function saveChat(chat) {
    try {
      await api("/api/chats/" + chat.id, { method: "PUT", body: chat });
    } catch (e) {
      toast("This chat could not be saved: " + e.message);
      return;
    }
    const meta = { id: chat.id, title: chat.title, model: chat.model, updated: chat.updated };
    state.chats = [meta, ...state.chats.filter((c) => c.id !== chat.id)].sort((a, b) => (b.updated || 0) - (a.updated || 0));
    renderChatList();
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
    function render() {
      // Everything after the thinking box is drawn again; the box itself stays (bug thinking-autoscroll).
      while (body.lastChild && !(think && body.lastChild === think.box)) body.lastChild.remove();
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
        if (box.parentNode !== body) body.prepend(box);
        // The live box follows the newest thought only while the owner has not scrolled up in it; otherwise it is
        // left alone, so a scroll the owner is making is not cut short.
        if (thinkingNow && spot.follow && text.isConnected) text.scrollTop = text.scrollHeight;
      } else if (think) {
        think.box.remove();
        think = null;
      }
      if (m.content) {
        body.append(markdown(m.content));
      } else if (view.live && !m.thinking) {
        const wait = el("div", "waiting");
        wait.append(dots(), el("span", null, (view.waitText || "Working on it") + clock));
        body.append(wait);
      }
      if (m.stopped && !view.live) body.append(el("div", "note", "Stopped before the end."));
      tools.replaceChildren();
      tools.removeAttribute("dir");
      if (mostlyArabic(m.content)) tools.dir = "rtl";  // under an Arabic reply, Copy and Try again sit on its side
      if (!view.live && !opts.inner) {
        const copy = toolButton("copy", "Copy");
        copy.addEventListener("click", () => copyText(m.content, copy));
        tools.append(copy);
        if (opts.last) {
          const again = toolButton("retry", "Try again");
          again.addEventListener("click", regenerate);
          tools.append(again);
        }
        if (m.model && opts.showModel) tools.append(el("span", "by-model", modelLabel(m.model)));
      }
    }
    render();
    return view;
  }

  // ---- steps: one row for each thing the assistant did with a tool
  function describeCall(call) {
    const a = call.arguments || {};
    switch (call.name) {
      case "list_folder": return a.path ? "Looking in " + baseName(a.path) : "Looking at your allowed folders";
      case "find_files": return 'Searching your files for "' + (a.name || "") + '"';
      case "read_file": return "Reading " + baseName(a.path);
      case "web_search": return 'Searching the web: "' + (a.query || "") + '"';
      case "open_page": {
        let host = "";
        try { host = new URL(a.url).hostname; } catch { /* not an address */ }
        return "Opening " + (host || "a page");
      }
      case "write_file": return "Saving " + baseName(a.path);
      case "edit_file": return "Changing " + baseName(a.path);
      case "run_command": return "Wants to run a command";
      case "download_file": return "Wants to download " + (a.name || baseName(String(a.url || "").split("?")[0]) || "a file");
      case "search_documents": return 'Searching your documents: "' + (a.query || "") + '"';
      case "ask_user": return "Has a question for you";
      case "use_skill": return "Opening the skill " + (a.name || "");
      case "read_skill_file": return "Reading " + baseName(a.path) + " of the skill " + (a.name || "");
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
    let timer = 0;
    return {
      node: box, body,
      // In progress: dots and, after two seconds, how long it has been running.
      working(text) {
        box.classList.add("working");
        if (text) label.textContent = text;
        const started = Date.now();
        const clock = el("span", "step-clock");
        flag.replaceChildren(dots(), clock);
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
        if (call.name === "run_command" && args.command) {
          body.append(el("div", "step-cap", "Command"), preBlock(String(args.command), true));
        } else if (call.name === "write_file" && typeof args.content === "string") {
          body.append(el("div", "step-cap", "Text saved to " + (args.path || "")), preBlock(clip(args.content, 3000)));
        } else {
          const what = args.path || args.url || args.query || args.name || args.question;
          if (what) body.append(el("div", "step-cap", String(what)));
        }
        body.append(el("div", "step-cap", m.ok === false ? "What happened" : "Result"), preBlock(clip(m.content || "", 4000)));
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
    web_search: ["searched the web once", "searched the web # times"], open_page: ["opened 1 page", "opened # pages"],
    search_documents: ["searched your documents once", "searched your documents # times"],
    run_command: ["ran 1 command", "ran # commands"], write_file: ["saved 1 file", "saved # files"],
    edit_file: ["changed a file once", "changed files # times"],
    download_file: ["downloaded 1 file", "downloaded # files"], use_skill: ["opened 1 skill", "opened # skills"],
    read_skill_file: ["read 1 skill file", "read # skill files"], ask_user: ["asked you 1 question", "asked you # questions"],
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
    const asked = state.chat && state.chat.messages.slice().reverse().find((m) => m.role === "user");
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
  const linkContext = (chat) => chat.messages
    .filter((m) => m.role === "user" || m.role === "tool")
    .map((m) => (m.role === "tool"
      ? { role: "tool", tool_name: m.tool_name, ok: m.ok !== false, allowed: m.allowed === true,
        content: m.tool_name === "web_search" ? m.content : "" }
      : { role: "user", content: m.content, attached: !!(m.files && m.files.length) }));

  async function runTool(chat, call, row, signal) {
    row.working();
    setPhase("working");
    try {
      let res = await api("/api/tool", {
        method: "POST", signal,
        body: { name: call.name, arguments: call.arguments, messages: linkContext(chat), model: chat.model, chat: chat.id },
      });
      if (res.ask) {
        const answer = await askQuestion(row, res, signal);
        return { ok: true, content: "The user answered: " + answer, label: "You answered: " + answer };
      }
      // Spec 016: `auto` means this kind of step is allowed for the chat's project, so no card is shown.
      const auto = res.auto === true, where = res.project ? baseName(res.project) : "";
      const byProject = (r) => {  // the history says it ran because of the project, not a click
        if (auto && r && typeof r.label === "string") r.label = r.label.replace(/^You allowed/, "Allowed for " + where);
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
          const who = auto ? "Allowed for " + where : "You allowed";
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

  function retryRow(text, isError) {
    const row = el("div", "retry-row" + (isError ? " error" : ""));
    if (isError) row.setAttribute("role", "alert");
    const btn = el("button", "ghost strong", "Try again");
    btn.type = "button";
    btn.addEventListener("click", regenerate);
    row.append(el("span", null, text), btn);
    return row;
  }

  // Draws the open chat. Returns the step rows that have no result yet (the last message's tool calls).
  function renderThread(opts = {}) {
    const chat = state.chat;
    const top = els.thread.scrollTop, stick = nearEnd();
    let pending = [];
    els.title.textContent = (chat && chat.title) || "New chat";
    els.messages.replaceChildren();
    if (!chat || !chat.messages.length) {
      els.messages.append(welcome());
      return pending;
    }
    const n = chat.messages.length;
    const showModel = new Set(chat.messages.filter((m) => m.role === "assistant" && m.model).map((m) => m.model)).size > 1;
    const upto = summaryStart(chat);
    chat.messages.forEach((m, i) => {
      if (upto && i === upto) els.messages.append(summaryDivider(chat.summary.text));
      if (m.role === "user") {
        els.messages.append(userNode(m));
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
    const last = chat.messages[n - 1];
    const unfinished = last.role !== "assistant" || (last.tool_calls && last.tool_calls.length);
    if (!state.busy && unfinished) {
      els.messages.append(retryRow(opts.error || (last.role === "user" ? "No reply yet." : "This reply was not finished."), !!opts.error));
    }
    foldSteps();
    els.thread.scrollTop = opts.keepScroll && !stick ? top : els.thread.scrollHeight;
    return pending;
  }

  function friendlyError(e) {
    if (e.status === 502 || e.message === "ollama_unreachable") {
      return "Ollama is not running. It is being started now. Try again in a few seconds.";
    }
    if (e instanceof TypeError) return unreachableText();
    if (e.status === 409) return e.message;  // the app kept this chat on this PC, and says why
    return "The model could not answer: " + e.message;
  }

  // A chat's outline for Auto: which kinds of steps and attachments it holds, without what they say.
  // The server decides from it whether the chat may go to the cloud model.
  function outline(m) {
    if (m.role === "tool") {
      return { role: "tool", tool_name: m.tool_name, ok: m.ok !== false, allowed: m.allowed === true,
        content: m.ok === false ? String(m.content || "").slice(0, 200) : "" };
    }
    return { role: m.role, attached: !!(m.files && m.files.length), images: !!(m.images && m.images.length) };
  }

  // A saved message in the form the server passes to the model. Attached documents travel inside the text.
  function wire(m) {
    if (m.role === "tool") return { role: "tool", tool_name: m.tool_name, content: m.content, ok: m.ok !== false, allowed: m.allowed === true };
    if (m.role === "assistant") {
      return m.tool_calls && m.tool_calls.length
        ? { role: "assistant", content: m.content, tool_calls: m.tool_calls }
        : { role: "assistant", content: m.content };
    }
    let content = m.content;
    for (const f of m.files || []) {
      content += "\n\n[Attached document: " + f.name + (f.cut ? " (only its first part)" : "") + "]\n" + f.text + "\n[End of " + f.name + "]";
    }
    const out = { role: "user", content };
    if (m.images && m.images.length) out.images = m.images;
    if (m.files && m.files.length) out.attached = true;  // tells the server this chat holds the owner's files
    return out;
  }

  // One request to the model, written into `msg` as it arrives. tools: false | true | "finish".
  async function streamReply(chat, msg, view, signal, tools) {
    const out = { failed: null, aborted: false, used: 0 };
    let queued = false;
    const paint = () => { queued = false; const stick = nearEnd(); view.render(); if (stick) scrollToEnd(); };
    const queue = () => { if (!queued) { queued = true; requestAnimationFrame(paint); } };
    const tick = setInterval(() => { if (!msg.content) queue(); }, 1000);  // keeps the seconds counting
    try {
      // Spec 012: in a long chat the model gets the summary of the older part and the messages after it; the
      // server still sees an outline of every earlier step for the privacy rules.
      const upto = summaryStart(chat);
      const body = { model: chat.model, messages: chat.messages.slice(upto).map(wire), tools, chat: chat.id };
      if (upto) body.summary = { text: chat.summary.text, outline: chat.messages.slice(0, upto).map(outline) };
      const info = modelInfo(chat.model);
      if (info && info.thinking) body.think = state.think;
      const res = await fetch("/api/chat", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal,
      });
      if (!res.ok) {
        let message = "error " + res.status;
        try { message = (await res.json()).error || message; } catch { /* not JSON */ }
        const err = new Error(message);
        err.status = res.status;
        throw err;
      }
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
          if (part.error) throw new Error(part.error);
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
          if (part.done) out.used = (part.prompt_eval_count || 0) + (part.eval_count || 0);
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
    setBusy(true);
    setPhase("replying");
    await Promise.all([loadSettings(), refreshStatus()]);  // the switches and the loaded model as they are right now
    if (isAuto()) {
      const asked = chat.messages.slice().reverse().find((m) => m.role === "user");
      try {
        const route = await api("/api/route", { method: "POST", body: {
          text: asked ? asked.content : "", current: chat.model, vision: !!(asked && asked.images && asked.images.length),
          messages: chat.messages.map(outline),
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
    const tools = anyAccess();
    let failed = null, used = 0, answered = false, retried = 0;
    const done = new Set();  // steps already taken in this reply (name + arguments)

    for (let round = 0; ; round++) {
      setPhase("replying");
      // The first round shows the new message; later rounds (after tool steps) keep the owner's place if they
      // scrolled up to read (bug thinking-autoscroll).
      renderThread(round > 0 ? { keepScroll: true } : {});
      const msg = { role: "assistant", content: "", model };
      const view = botView(msg, {
        live: true,
        waitText: cloud ? (round === 0 ? "Sending to the cloud model" : "Reading what it found")
          : round === 0 && !(model in state.loaded)
          ? "Loading " + (modelLabel(model) === model ? "the model" : "the " + modelLabel(model) + " model") + ". This takes about half a minute."
          : round === 0 ? "Reading your message" : "Reading what it found",
      });
      els.messages.append(view.node);
      if (round === 0 || nearEnd()) scrollToEnd();
      speaker.begin();
      const r = await streamReply(chat, msg, view, ctrl.signal, !tools ? false : round < MAX_ROUNDS ? true : "finish");
      if (r.aborted) speaker.stop(); else speaker.feed(msg.content, true);  // read the last sentence too
      used = r.used || used;
      failed = r.failed;
      // On the last round ("finish") tools are not offered; a step the model asks for anyway is not run.
      const mode = !tools ? false : round < MAX_ROUNDS ? true : "finish";
      const calls = mode !== "finish" && !r.aborted && !r.failed && msg.tool_calls && msg.tool_calls.length ? msg.tool_calls : null;
      if (!calls && !msg.content && !r.aborted && !r.failed && retried < 1) {
        retried++;  // the model said nothing at all: ask it once more
        round--;
        continue;
      }
      if (!calls) {
        delete msg.tool_calls;
        if (r.aborted || r.failed) msg.stopped = true;
        if (msg.content) { chat.messages.push(msg); answered = true; }
        break;
      }
      chat.messages.push(msg);
      const rows = renderThread();
      let cancelled = false;
      for (let i = 0; i < calls.length; i++) {
        const key = calls[i].name + " " + JSON.stringify(calls[i].arguments || {});
        const res = cancelled
          ? { ok: false, content: "The user stopped this step.", label: "Stopped" }
          : done.has(key)
            ? { ok: false, label: "Skipped: the same step again",
              content: "Not run: you already took exactly this step in this reply and nothing has changed since; its "
                + "result is above. Do not repeat it. Change it, try another way, or answer with what you have." }
            : await runTool(chat, calls[i], rows[i], ctrl.signal);
        // The same step twice in one reply is skipped, unless a file was saved or changed in between.
        if (CHANGES_FILES.has(calls[i].name) && res.ok) done.clear(); else done.add(key);
        if (res.cancelled) cancelled = true;
        const step = { role: "tool", tool_name: calls[i].name, content: String(res.content || ""), label: String(res.label || ""), ok: res.ok === true };
        if (res.allowed === true) step.allowed = true;  // a web step the owner allowed on its card (spec 010)
        chat.messages.push(step);
        if (rows[i]) rows[i].setResult(step);
        if (state.chat === chat) renderChip();
      }
      chat.updated = Date.now();
      saveChat(chat);
      if (cancelled || ctrl.signal.aborted) break;
    }

    state.abort = null;
    chat.updated = Date.now();
    setBusy(false);
    await saveChat(chat);
    if (state.chat === chat) {
      renderThread({ keepScroll: true, error: failed && !answered ? friendlyError(failed) : "" });
      if (failed && answered) toast(friendlyError(failed));
    }
    await refreshStatus();
    const room = state.loaded[model] || 4096;
    if (used > room * 0.7 && !(await compactChat(chat, model, room)) && state.chat === chat && !cloud && used > room * 0.8) {
      showNotice("This chat is getting long, so the model starts to forget its beginning. For a new topic, start a new chat.");
    }
  }

  // ---- long chats (spec 012): the older part is summarised so the model keeps it in mind

  // Where the messages the model sees start: after the summary, if the chat has a usable one.
  function summaryStart(chat) {
    const s = chat.summary;
    return s && typeof s.text === "string" && s.text && Number.isInteger(s.upto) && s.upto > 0 && s.upto < chat.messages.length
      ? s.upto : 0;
  }

  const roughTokens = (m) => Math.ceil(String(m.content || "").length / 3.5) + 12
    + (m.images ? m.images.length * 800 : 0)
    + (m.files || []).reduce((n, f) => n + Math.ceil(String(f.text || "").length / 3.5), 0);

  // Keeps the newest messages that fit in about a third of the room (starting at one the owner wrote) and has
  // a model on this PC summarise everything before them, together with any earlier summary.
  async function compactChat(chat, model, room) {
    const from = summaryStart(chat);
    let keep = chat.messages.length, size = 0;
    while (keep > from && size + roughTokens(chat.messages[keep - 1]) < room * 0.35) size += roughTokens(chat.messages[--keep]);
    while (keep < chat.messages.length && chat.messages[keep].role !== "user") keep++;
    if (keep >= chat.messages.length) {
      // the newest exchange alone is big: keep it whole, from the owner's last message
      keep = chat.messages.map((m) => m.role).lastIndexOf("user");
    }
    if (keep <= from) return false;  // nothing old enough to summarise
    const sameChat = () => state.chat === chat;
    if (sameChat()) setPhase("summarising");
    try {
      const res = await api("/api/compact", { method: "POST", body: {
        model, summary: from ? chat.summary.text : "", messages: chat.messages.slice(from, keep).map(wire),
      } });
      if (!res.summary) return false;
      chat.summary = { text: res.summary, upto: keep };
      await saveChat(chat);
      if (sameChat()) {
        renderThread({ keepScroll: true });
        toast("The older part of this chat was summarised, so the model keeps it in mind.");
      }
      return true;
    } catch {
      return false;
    } finally {
      if (sameChat()) setPhase(state.busy ? "replying" : "");
    }
  }

  // The line in the chat where the model's memory switches from the summary to the messages themselves.
  function summaryDivider(text) {
    const box = el("details", "summary-line");
    box.append(el("summary", null, "Earlier part summarised for the model · show summary"));
    const body = el("div", "thinking-text", text);
    body.dir = "auto";
    box.append(body);
    return box;
  }

  function startReply(chat) {
    state.gen = generate(chat).finally(() => { state.gen = null; });
  }

  async function stop() {
    speaker.stop();
    if (state.abort) state.abort.abort();
    if (state.gen) await state.gen;
  }

  function send() {
    if (state.busy) return;
    speaker.stop();   // a new message ends the reading of the last reply
    unlockSound();    // sound may only start after a tap or a key press; this is one
    const text = els.input.value.trim();
    const images = state.pending.slice();
    const files = state.pendingFiles.slice();
    if (!text && !images.length && !files.length) return;
    const model = currentModel();
    if (!model) {
      toast(state.engine === "up" ? "No model is installed in Ollama yet." : "Ollama is not ready yet. Try again in a few seconds.");
      return;
    }
    let chat = state.chat;
    if (!chat) {
      chat = state.chat = { id: newId(), title: "", model, created: Date.now(), updated: Date.now(), messages: [] };
    }
    chat.model = model;
    const msg = { role: "user", content: text || (files.length ? "Summarize the attached document." : "What is in this picture?") };
    if (images.length) msg.images = images;
    if (files.length) msg.files = files;
    chat.messages.push(msg);
    if (!chat.title) chat.title = makeTitle(text) || (files.length ? files[0].name : "Picture");
    chat.updated = Date.now();
    els.input.value = "";
    state.pending = [];
    state.pendingFiles = [];
    renderPending();
    autoGrow();
    hideNotice();
    saveChat(chat);
    startReply(chat);
  }

  // "Try again": drop everything after the last message of the owner, then answer it again.
  function regenerate() {
    const chat = state.chat;
    if (state.busy || !chat) return;
    while (chat.messages.length && chat.messages[chat.messages.length - 1].role !== "user") chat.messages.pop();
    if (!chat.messages.length) { renderThread(); return; }
    if (!modelInfo(chat.model)) chat.model = currentModel();
    if (!chat.model) { toast("Ollama is not ready yet. Try again in a few seconds."); renderThread(); return; }
    startReply(chat);
  }

  function makeTitle(text) {
    const line = text.split("\n").map((s) => s.trim()).find(Boolean) || "";
    const flat = line.replace(/\s+/g, " ");
    return flat.length > 60 ? flat.slice(0, 57).trimEnd() + "..." : flat;
  }

  async function openChat(id) {
    await stop();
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

  // Spec 015: an old chat whose model is no longer one of the owner's main models (or no longer installed)
  // continues on the owner's default model, and the owner is told, instead of silently using the old one.
  function leaveOlderModel(chat) {
    const saved = chat && chat.model;
    if (!saved || saved === "auto") return null;
    const info = modelInfo(saved);
    if (info && (info.label || info.cloud)) return null;  // still one of the main models: keep it
    const mains = state.models.filter((m) => m.label && !m.cloud).map((m) => m.name);
    const fallback = mains.includes(state.defaultModel) ? state.defaultModel : mains[0];
    if (!fallback) return null;
    chat.model = fallback;
    const now = modelLabel(fallback);
    if (!info) return { text: "This chat used " + saved + ", which is no longer on this PC. It now uses " + now + "." };
    return {
      text: "This chat used an older model (" + saved + "). It now uses " + now + ".",
      keep: { label: "Keep the older one", run: () => {
        if (state.chat === chat) { chat.model = saved; renderModelControls(); renderStatus(); }
      } },
    };
  }

  async function newChat() {
    await stop();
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
    if (wasOpen) await stop();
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
      if (!info || !info.vision) {
        toast("This model cannot read pictures.");
      } else {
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
  }).catch(() => { /* no voice on this PC: the buttons stay hidden */ });

  els.form.addEventListener("submit", (e) => {
    e.preventDefault();
    if (recorder.active) { recorder.finish(true); return; }
    if (answerFromBox()) return;
    if (state.busy) stop(); else send();
  });
  els.input.addEventListener("input", () => { autoGrow(); updateSend(); });
  els.input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      if (answerFromBox()) return;
      if (!state.busy) send();
    }
  });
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
  els.think.addEventListener("change", () => {
    state.think = els.think.checked;
    prefs.set("think", state.think ? "1" : "0");
  });
  els.model.addEventListener("change", () => {
    // Cloud is a choice for this chat only: the next new chat starts on this PC again.
    if (isCloud(els.model.value)) state.pick = els.model.value;
    else { state.pick = ""; prefs.set("model", els.model.value); }
    if (els.model.value !== "auto" && state.chat && !state.busy) state.chat.model = els.model.value;
    renderStatus();
    renderModelControls();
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
  $("accessClose").addEventListener("click", () => els.dialog.close());
  els.dialog.addEventListener("click", (e) => { if (e.target === els.dialog) els.dialog.close(); });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || els.dialog.open) return;
    if (els.more.classList.contains("open")) { setMore(false); els.moreBtn.focus(); return; }
    if (recorder.active) { recorder.cancel(); return; }
    if (els.app.classList.contains("side-open")) closeSide();
    else if (state.busy) stop();
  });
  document.addEventListener("visibilitychange", () => { if (!document.hidden) { refreshStatus(); loadSettings(); } });

  state.think = prefs.get("think", "1") === "1";
  renderThread();
  renderChatList();
  updateSend();
  refreshStatus();
  loadSettings();
  loadChats();
  els.input.focus();
})();
