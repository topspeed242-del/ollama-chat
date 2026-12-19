/* Tests for the page's reply loop, its waiting messages and the stuck card (web/app.js), from the code review of
   12 Dec 2026. The page needs a browser, so the functions under test are taken out of app.js as they are written
   and run here with small stand-ins for the screen, the server and the model: nothing is sent anywhere.
   Run directly:  node tests/page_test.js   (APP_JS=<file> runs them on another copy of app.js) */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const Budget = require(path.join(__dirname, "..", "web", "budget.js"));
const SRC = fs.readFileSync(process.env.APP_JS || path.join(__dirname, "..", "web", "app.js"), "utf8");

// ---- taking functions out of app.js: a small scanner that knows strings, templates, comments and regexps
const BEFORE_REGEX = new Set(["return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw",
  "instanceof", "yield", "await"]);
function scan(src, i, stop) {
  let depth = 0, prev = "", word = "";
  for (; i < src.length; i++) {
    const c = src[i];
    if (c === "/" && src[i + 1] === "/") { i = src.indexOf("\n", i); continue; }
    if (c === "/" && src[i + 1] === "*") { i = src.indexOf("*/", i + 2) + 1; continue; }
    if (c === '"' || c === "'") {
      for (i++; src[i] !== c; i++) if (src[i] === "\\") i++;
      prev = c; word = "";
      continue;
    }
    if (c === "`") { i = template(src, i); prev = c; word = ""; continue; }
    if (c === "/" && (prev === "" || "(,=:[!&|?{};+-*%<>~^".includes(prev) || BEFORE_REGEX.has(word))) {
      let inClass = false;
      for (i++; ; i++) {
        const d = src[i];
        if (d === "\\") { i++; continue; }
        if (d === "[") inClass = true;
        else if (d === "]") inClass = false;
        else if (d === "/" && !inClass) break;
      }
      while (/[a-z]/i.test(src[i + 1])) i++;
      prev = "/"; word = "";
      continue;
    }
    if (/\s/.test(c)) continue;
    if (/[\w$]/.test(c)) { word = /[\w$]/.test(prev) ? word + c : c; prev = c; continue; }
    if ("([{".includes(c)) depth++;
    else if (")]}".includes(c)) depth--;
    if (stop(c, depth)) return i;
    prev = c; word = "";
  }
  throw new Error("no end found");
}
function template(src, i) {
  for (i++; i < src.length; i++) {
    if (src[i] === "\\") { i++; continue; }
    if (src[i] === "`") return i;
    if (src[i] === "$" && src[i + 1] === "{") i = scan(src, i + 1, (c, depth) => c === "}" && depth === 0);
  }
  throw new Error("template without end");
}
function grabFunction(name) {
  const m = new RegExp("\\n  (async )?function " + name + "\\(").exec(SRC);
  if (!m) return null;
  const params = scan(SRC, m.index + m[0].length - 1, (c, depth) => c === ")" && depth === 0);
  const body = SRC.indexOf("{", params);
  return SRC.slice(m.index + 1, scan(SRC, body, (c, depth) => c === "}" && depth === 0) + 1);
}
function grabConst(name) {
  const m = new RegExp("\\n  const " + name + " = ").exec(SRC);
  if (!m) return null;
  return SRC.slice(m.index + 1, scan(SRC, m.index + m[0].length, (c, depth) => c === ";" && depth === 0) + 1);
}

const FUNCTIONS = ["generate", "settle", "makeRoom", "takeOut", "compactChat", "startReply", "stop", "takeBox",
  "queueMessage", "joinQueued", "sendQueued", "putBack", "dropQueued", "cancelQueued", "send", "regenerate", "resume",
  "fixedCost", "roomFor", "summaryStart", "alone", "friendlyError", "outline", "wire", "wakeModel", "stuckAsk",
  "changeSettings", "switchPool", "askInNewChat", "newChat", "openChat", "remember", "earlierPart", "newestNotes", "wireAll",
  "summaryDivider", "replyBody", "handoffPart", "newestPlan", "continueChat", "carryOn", "retryRow",
  "pinText", "selectionMoved", "unpin", "pinsSection", "leftOutList", "copyBrief", "readyLine", "changeAppSetting",
  "takeSaved", "nightLine", "mergeChoices", "mergeWith", "noteBy", "handoffCard", "planList",
  "engineTrouble", "engineNotice", "useOllama", "startAnyway", "lowMemoryText", "changeEngine",  // spec 043
  "thoughts", "keepLost", "takeLost",  // 43.4
  "interruptForQueued", "sendNow"];  // spec 045
// (toClipboard is the page's clipboard helper; the stand-in above records what was copied)
const CONSTS = ["noteChoices", "PIN_CHARS", "pinClean", "linkContext", "UNSURE", "poolOn", "poolKeyed", "remembered", "CARRY_ON_NOTE", "GO_ON", "handoffOutline", "TOO_FULL", "parentOf", "modeTitle"];
const found = [], PARTS = [];
for (const name of FUNCTIONS.concat(CONSTS)) {
  const part = (CONSTS.includes(name) ? grabConst : grabFunction)(name);
  if (part) { found.push(name); PARTS.push(part); }
}

// What the functions use from the rest of the page, kept small. `hooks` are what a test changes.
const PRELUDE = `
  const { Budget, state, els, recorder, speaker, view, document, hooks, FakeNode } = env;
  const MAX_ROUNDS = 8, PLAN_ROUNDS = 25, WARM_AGAIN = 4 * 60 * 1000;
  const CHANGES_FILES = new Set(["write_file", "edit_file", "download_file"]);  // as in web/app.js
  const settling = new WeakMap(), workedOut = new WeakSet(), realRoom = new Map(), queued = [], fixedParts = new WeakMap();
  let live = null, chatWork = new AbortController(), warmTimer = 0, warmedFor = "", warmedAt = 0, statusTimer = 0;
  const api = (path, opts) => hooks.api(path, opts || {});
  const streamReply = (...a) => hooks.streamReply(...a);
  const runTool = (...a) => hooks.runTool(...a);
  const saveChat = (chat) => hooks.saveChat(chat);
  const toast = (text, action) => hooks.toast(text, action);
  const renderThread = (opts) => hooks.renderThread(opts || {});
  const drawQueued = () => hooks.drawQueued();
  const showNotice = (text, action) => hooks.notice(text, action);
  const copyText = async (text) => hooks.copy(text);
  const toClipboard = async (text) => { hooks.copy(text); return true; };
  let handing = null, briefing = null;  // as in web/app.js (specs 041, 042)
  const accessNote = (text, bad) => hooks.note(text, bad);
  const stuckOptions = (chat) => hooks.stuckOptions(chat);
  const isAuto = () => hooks.auto;
  const anyAccess = () => hooks.access;
  function setBusy(on) { state.busy = on; if (!on) state.phase = ""; }
  function setPhase(phase) { state.phase = phase; }
  async function loadSettings() {}
  async function refreshStatus() {}
  async function loadChats() {}
  async function openAccess() {}
  const modelInfo = (name) => state.models.find((m) => m.name === name);
  const isCloud = (name) => { const m = modelInfo(name); return !!(m && m.cloud); };
  const currentModel = () => (state.chat && modelInfo(state.chat.model) ? state.chat.model : state.models[0].name);
  const nearEnd = () => true, stepsThisTask = () => 0, effortOf = () => "", modelLabel = (n) => n;
  const leaveOlderModel = () => null, unreachableText = () => "The app cannot be reached.", newId = () => "new-chat";
  const makeTitle = (text) => text.slice(0, 60);
  const botView = () => ({ node: {}, render() {} });
  const el = (tag, cls, text) => new FakeNode(tag, cls, text);
  const icon = () => new FakeNode("svg");
  function renderModelControls() {} function renderMeter() {} function renderChip() {} function renderPlan() {}
  function renderPanel() {} function renderStatus() {} function renderChatList() {} function renderPending() {}
  function renderAccess() {} function autoGrow() {} function updateSend() {} function hideNotice() {}
  function closeSide() {} function scrollToEnd() {} function unlockSound() {} function showTab() {}
`;
const BUILD = new Function("env", '"use strict";' + PRELUDE + PARTS.join("\n\n")
  + "\nreturn { " + found.join(", ") + ", queued, settling, workedOut, fixedParts };");

// Just enough of a page element for the stuck card.
class FakeNode {
  constructor(tag, cls, text) {
    Object.assign(this, { tag, className: cls || "", textContent: text == null ? "" : String(text), children: [],
      handlers: {}, isConnected: true, hidden: false, disabled: false, value: "" });
    this.classList = { add: () => {}, remove: () => {} };
  }
  append(...nodes) { this.children.push(...nodes); }
  remove() { this.isConnected = false; }
  replaceChildren(...nodes) { this.children = nodes; }
  addEventListener(type, run) { (this.handlers[type] = this.handlers[type] || []).push(run); }
  setAttribute() {}
  focus() {}
  click() { return Promise.all((this.handlers.click || []).map((run) => run())); }
}

function makePage(o = {}) {
  const page = { toasts: [], toastActions: [], notices: [], noticeActions: [], notes: [], renders: [], saves: [], paths: [],
    streamed: 0 };
  const hooks = {
    auto: false, access: false,
    api: async (p) => { throw new Error("this test has no server for " + p); },
    streamReply: async (chat, msg) => { msg.content = "An answer."; return { used: 0 }; },
    runTool: async () => ({ ok: true, content: "done", label: "Done" }),
    saveChat: async (chat) => { page.saves.push({ chat, n: chat.messages.length, stuck: chat.stuck }); },
    toast: (text, action) => { page.toasts.push(text); if (action) page.toastActions.push(action); },
    notice: (text, action) => { page.notices.push(text); if (action) page.noticeActions.push(action); },
    note: (text, bad) => { page.notes.push({ text, bad: !!bad }); },
    renderThread: (opts) => { page.renders.push(opts); return []; },
    drawQueued: () => { page.drawn = (page.drawn || 0) + 1; },
    stuckOptions: () => [],
    copy: (text) => { page.copied = text; },
  };
  Object.assign(hooks, o.hooks);
  const api = hooks.api, stream = hooks.streamReply;
  hooks.api = (p, opts) => { page.paths.push(p); return api(p, opts); };
  hooks.streamReply = (...a) => { page.streamed++; return stream(...a); };
  const state = { chats: [], chat: null, loaded: {}, busy: false, phase: "", abort: null, gen: null, pending: [],
    pendingFiles: [], think: false, engine: "down", card: "", pick: "", settings: { pool: { services: [], chats: {} } },
    models: [{ name: "m", ctx: o.room || 65536 }] };
  const els = { input: { value: "", focus() {} }, messages: { append() {} } };
  const env = { Budget, state, els, recorder: { active: false }, speaker: { begin() {}, stop() {}, feed() {} },
    view: {}, document: { hidden: false, activeElement: null }, hooks, FakeNode };
  return Object.assign(page, BUILD(env), { state, els, hooks });
}

// ---- helpers
const tick = () => new Promise((r) => setTimeout(r, 1));
async function until(ok, what, ms = 3000) {
  const end = Date.now() + ms;
  while (!ok()) {
    if (Date.now() > end) throw new Error("waited in vain for: " + what);
    await tick();
  }
}
async function quickly(promise, what, ms = 500) {
  let timer;
  const late = new Promise((_, no) => { timer = setTimeout(() => no(new Error("took too long: " + what)), ms); });
  try { return await Promise.race([promise, late]); } finally { clearTimeout(timer); }
}
function deferred() {
  let resolve, reject;
  const promise = new Promise((a, b) => { resolve = a; reject = b; });
  return { promise, resolve, reject };
}
const aborted = () => Object.assign(new Error("The operation was aborted."), { name: "AbortError" });
// The summary request (/api/compact): held open until the test answers it; Stop or leaving the chat ends it.
function summaries(others) {
  const calls = [];
  const api = (p, opts) => {
    if (p !== "/api/compact") return others ? others(p, opts) : Promise.reject(new Error("no server for " + p));
    const d = deferred();
    calls.push({ body: opts.body, signal: opts.signal, answer: d.resolve });
    if (opts.signal) {
      if (opts.signal.aborted) d.reject(aborted());
      opts.signal.addEventListener("abort", () => d.reject(aborted()));
    }
    return d.promise;
  };
  return { calls, api };
}

const user = (text, more) => Object.assign({ role: "user", content: text }, more);
const bot = (text, more) => Object.assign({ role: "assistant", content: text }, more);
const callMsg = (name, args) => bot("", { tool_calls: [{ name, arguments: args }] });
const result = (name, content) => ({ role: "tool", tool_name: name, content, ok: true, label: "Done" });
const words = (n) => "a".repeat(n);  // letters only: 170 tokens for 1,000 characters
const contents = (chat) => chat.messages.map((m) => m.content);
// A chat that fills a room of 8,000 between 70% and 85%: the reply goes out as it is, and the summary starts after it.
const SMALL_ROOM = 8000;
function fullishChat() {
  const messages = [];
  for (let i = 0; i < 10; i++) messages.push(user("question " + i + " " + words(1600)), bot("answer " + i + " " + words(1600)));
  messages.push(user("A"));
  return { id: "c1", title: "Long chat", model: "m", messages };
}

const tests = [];
const test = (name, run) => tests.push([name, run]);

// ---- 1: a message queued while a reply waits for the summary of the reply before
test("1: a message queued while the next reply waits for the summary is sent, not lost", async () => {
  const server = summaries();
  let n = 0;
  const p = makePage({ room: SMALL_ROOM, hooks: { api: server.api,
    streamReply: async (chat, msg) => { msg.content = "reply " + (++n); return { used: 0 }; } } });
  const chat = fullishChat();
  const fill = Budget.estimate(chat, 200) / SMALL_ROOM;
  assert.ok(fill > Budget.AFTER_REPLY && fill < Budget.BEFORE_SEND - 0.01, "the test chat fills " + fill);
  p.state.chat = chat;
  p.startReply(chat);                                   // reply 1, to A
  await until(() => server.calls.length === 1, "the summary after reply 1");
  assert.equal(p.state.busy, false);                    // the owner can write while it summarises
  p.els.input.value = "B";
  p.send();                                             // reply 2 waits for the summary (the existing rule)
  await until(() => p.state.phase === "summarising", "reply 2 waits");
  p.els.input.value = "C";
  assert.equal(p.queueMessage(), true);                 // queued: a reply is being written
  await tick();
  assert.equal(p.streamed, 1, "reply 2 started before the summary was done");
  server.calls[0].answer({ summary: "The older part." });
  await until(() => !p.state.gen && !p.state.busy && n === 3, "three replies");
  assert.deepEqual(contents(chat).slice(-6), ["A", "reply 1", "B", "reply 2", "C", "reply 3"]);
  assert.equal(p.queued.length, 0);
  assert.ok(!p.toasts.some((t) => /not sent/.test(t)), p.toasts.join(" | "));
});

// ---- 10: waiting messages that go back into the box keep their pictures, documents and words
test("10: waiting messages go back into the box with their pictures and documents, after nothing is dropped", () => {
  const p = makePage();
  p.state.chat = { id: "c1", model: "m", messages: [user("task")] };
  p.state.busy = true;
  p.els.input.value = "look at these";
  p.state.pending = ["IMG1"];
  p.state.pendingFiles = [{ name: "a.txt", text: "x" }];
  assert.equal(p.queueMessage(), true);
  p.state.pending = ["IMG2"];                         // a picture alone: no words of the owner's
  assert.equal(p.queueMessage(), true);
  p.els.input.value = "a new draft";
  p.dropQueued();                                     // another chat is opened
  assert.equal(p.els.input.value, "look at these\n\na new draft");
  assert.deepEqual(p.state.pending, ["IMG1", "IMG2"]);
  assert.deepEqual(p.state.pendingFiles.map((f) => f.name), ["a.txt"]);
  assert.equal(p.queued.length, 0);

  // Cancel on a waiting message, while the box holds other words
  p.state.pending = []; p.state.pendingFiles = [];
  p.els.input.value = "first";
  p.queueMessage();
  p.els.input.value = "second";
  p.cancelQueued(p.queued[0]);
  assert.equal(p.els.input.value, "first\n\nsecond");

  // the reply is over and the open chat is another one: put back, and said
  p.els.input.value = "only";
  p.queueMessage();
  p.state.busy = false;
  p.state.chat = { id: "c2", model: "m", messages: [] };
  p.els.input.value = "typed here";
  p.sendQueued();
  assert.equal(p.els.input.value, "only\n\ntyped here");
  assert.ok(p.toasts.some((t) => /not sent/.test(t)));
});

// ---- 2: an old summary after New answer / Try again / Start over / Try with Big thinker
// The chat of the review: a task, two steps, Stop, Continue (the note), two more steps, an answer.
function stoppedTask() {
  const big = "x".repeat(34000);
  const msgs = [];
  for (let i = 0; i < 5; i++) msgs.push(user("older question " + i, { at: 1765000000000 + i }), bot("older answer " + i));
  msgs.push(user("THE OWNER'S TASK", { at: 1765000100000 }));                                       // 10
  msgs.push(callMsg("read_file", { path: "C:/a/1" }), result("read_file", big), callMsg("read_file", { path: "C:/a/2" }),
    result("read_file", big));                                                                      // 11-14
  msgs.push(bot("partial", { stopped: true }));                                                     // 15
  msgs.push(user("[The reply above was interrupted. Continue ...]", { mid: true, resume: true, at: 1765000200000 })); // 16
  msgs.push(callMsg("read_file", { path: "C:/a/3" }), result("read_file", big), callMsg("read_file", { path: "C:/a/4" }),
    result("read_file", big), bot("final answer of the first attempt"));                           // 17-21
  return { id: "c1", title: "Task", model: "m", messages: msgs };
}
test("2: Try again drops a summary that reaches the owner's message, so it cannot come back mid-reply", async () => {
  let round = 0;
  const seen = [];
  const p = makePage({ hooks: { access: true,
    streamReply: async (chat, msg) => {
      const upto = Budget.summaryStart(chat);
      seen.push(chat.messages.slice(upto).some((m) => m.content === "THE OWNER'S TASK"));
      if (round++ < 4) msg.tool_calls = [{ name: "read_file", arguments: { path: "C:/b/" + round } }];
      else msg.content = "the new answer";
      return { used: 0 };
    } } });
  const chat = stoppedTask();
  const keep = Budget.pickKeep(chat, 65536);
  assert.equal(keep, 16);                            // the review's case: the summary ends at the note to carry on
  chat.summary = { text: "Summary of the first attempt", upto: keep };
  chat.used = 30000; chat.counted = chat.messages.length;
  p.state.chat = chat;
  const first = p.regenerate();
  assert.equal(chat.messages.length, 11);
  assert.equal(chat.summary, undefined);
  assert.equal(chat.used, Budget.rough(chat, 4300));  // the count covered what is gone: worked out again
  await first;  // saved first (spec 039), then the reply starts
  await until(() => !p.state.gen, "the new answer");
  assert.equal(contents(chat).at(-1), "the new answer");
  assert.deepEqual(seen, [true, true, true, true, true]);  // every request had the owner's task

  // a summary that ends before the owner's message is still right, and stays
  const again = stoppedTask();
  again.summary = { text: "Summary of the older questions", upto: 10 };
  p.state.chat = again;
  round = 4;
  await p.regenerate();
  assert.deepEqual(again.summary, { text: "Summary of the older questions", upto: 10 });
  await until(() => !p.state.gen, "the second answer");
});

test("2: Try again before the summary's end brings back the chapter before it (spec 040)", async () => {
  let round = 0;
  const seen = [];
  const p = makePage({ hooks: { access: true,
    streamReply: async (chat, msg) => {
      seen.push(chat.messages.slice(Budget.summaryStart(chat)).some((m) => m.content === "THE OWNER'S TASK"));
      if (round++ < 1) msg.tool_calls = [{ name: "read_file", arguments: { path: "C:/b/" + round } }];
      else msg.content = "the new answer";
      return { used: 0 };
    } } });
  const chat = stoppedTask();
  chat.chapters = [{ text: "Summary of the older questions", from: 0, upto: 10 }];
  chat.summary = { text: "Summary of the first attempt", upto: 16 };
  p.state.chat = chat;
  await p.regenerate();
  assert.deepEqual(chat.summary, { text: "Summary of the older questions", upto: 10 });
  assert.equal(chat.chapters, undefined);
  await until(() => !p.state.gen, "the new answer");
  assert.ok(seen.length && seen.every(Boolean), "every request had the owner's task");
});

test("the app's own part, part by part, is kept for the memory panel", async () => {
  const parts = { instructions: 2100, skills: 0, rules: 0, notes: 0, memory: 0, tools: 3000 };
  const p = makePage({ hooks: {
    streamReply: async (chat, msg) => { msg.content = "An answer."; return { used: 6000, fixed: 5140, parts }; } } });
  const chat = { id: "c1", title: "T", model: "m", messages: [user("hello")] };
  p.state.chat = chat;
  p.startReply(chat);
  await until(() => !p.state.gen && !p.state.busy, "the answer");
  assert.equal(chat.fixed, 5140);
  assert.deepEqual(p.fixedParts.get(chat), parts);
});

test("2: a large app part still lets the older exchange be summarised (bug summary-keeps-too-much)", async () => {
  // 13 Dec 2026: 16,384 tokens of room, 8,322 of them the app's instructions and tools. All messages after the
  // summary fit in a third of the room, so compactChat sent nothing and the page said the chat could not be
  // summarised, while the chat stayed over 70%.
  const server = summaries();
  const p = makePage({ room: 16384, hooks: { api: server.api } });
  const chat = { id: "c1", title: "Long chat", model: "m", fixed: 8322, summary: { text: "Earlier", upto: 2 },
    messages: [user("old"), bot("old"), user("go"), bot("a".repeat(5779)), user("go"), bot("b".repeat(2901))] };
  p.state.chat = chat;
  const run = p.compactChat(chat, "m", 16384);
  assert.equal(server.calls.length, 1, "the older exchange was sent to be summarised");
  assert.equal(server.calls[0].body.messages.length, 2);
  server.calls[0].answer({ summary: "Earlier, and the first go" });
  assert.equal(await run, true);
  assert.deepEqual(chat.summary, { text: "Earlier, and the first go", upto: 4 });
});

test("2: a second summary keeps the first one as a chapter (spec 040)", async () => {
  const server = summaries();
  const p = makePage({ room: SMALL_ROOM, hooks: { api: server.api } });
  const chat = fullishChat();
  p.state.chat = chat;
  const keep = Budget.pickKeep(chat, SMALL_ROOM);
  const run = p.compactChat(chat, "m", SMALL_ROOM);
  server.calls[0].answer({ summary: "S1" });
  assert.equal(await run, true);
  assert.equal(chat.chapters, undefined, "the first summary replaces nothing");
  for (let i = 10; i < 20; i++) chat.messages.push(bot("answer " + i + " " + words(1600)), user("question " + i + " " + words(1600)));
  const keep2 = Budget.pickKeep(chat, SMALL_ROOM);
  assert.ok(keep2 > keep);
  const run2 = p.compactChat(chat, "m", SMALL_ROOM);
  assert.equal(server.calls[1].body.summary, "S1");
  server.calls[1].answer({ summary: "S2" });
  assert.equal(await run2, true);
  assert.deepEqual(chat.summary, { text: "S2", upto: keep2 });
  assert.deepEqual(chat.chapters, [{ text: "S1", from: 0, upto: keep }]);
});

test("2: the summary line says how many earlier parts there are and shows them, newest first (spec 040)", () => {
  const p = makePage();
  const texts = (node) => node.children.map((c) => c.textContent);
  const box = p.summaryDivider({ text: "S3", upto: 40 }, [{ text: "S1", from: 0, upto: 10 }, { text: "S2", from: 10, upto: 25 }]);
  assert.equal(box.className, "summary-line");
  assert.deepEqual(texts(box), ["Earlier part summarised for the model · 2 earlier parts · show summary", "S3",
    "Messages 11–25", "S2", "Messages 1–10", "S1"]);
  const one = p.summaryDivider({ text: "S2", upto: 25 }, [{ text: "S1", from: 0, upto: 10 }]);
  assert.equal(one.children[0].textContent, "Earlier part summarised for the model · 1 earlier part · show summary");
  const none = p.summaryDivider({ text: "S1", upto: 10 });
  assert.deepEqual(texts(none), ["Earlier part summarised for the model · show summary", "S1"]);
});

test("2: a summary that was being made while messages were taken out is not used", async () => {
  const server = summaries();
  const p = makePage({ room: SMALL_ROOM, hooks: { api: server.api } });
  const chat = fullishChat();
  p.state.chat = chat;
  const keep = Budget.pickKeep(chat, SMALL_ROOM);
  assert.ok(keep > 4);
  const run = p.compactChat(chat, "m", SMALL_ROOM);
  chat.messages.splice(3);                                       // Edit of the 4th message (as editMessage does)
  chat.messages.push(user("question 1, edited"));
  server.calls[0].answer({ summary: "made from the messages before the edit" });
  assert.equal(await run, false);
  assert.equal(chat.summary, undefined);

  // a message added at the end meanwhile changes nothing: that summary is used
  const other = fullishChat();
  p.state.chat = other;
  const keep2 = Budget.pickKeep(other, SMALL_ROOM);
  const run2 = p.compactChat(other, "m", SMALL_ROOM);
  other.messages.push(bot("an answer"), user("one more"));
  server.calls[1].answer({ summary: "the older part" });
  assert.equal(await run2, true);
  assert.deepEqual(other.summary, { text: "the older part", upto: keep2 });
});

// ---- 3 and 4: steps taken twice in one reply
// Four results of 24,000 characters fill a room of 65,536 past 85%: the oldest are taken out before the next request.
const SHOP = "2026-12-01,Shop 12,Dubai Mall,1250.50,AED,approved\n".repeat(470).slice(0, 24000);
test("3: a result taken out to make room can be fetched again in the same reply; other repeats are still skipped", async () => {
  const asked = ["a", "b", "c", "d", "a", "a"];  // a.txt again after it was taken out, then once more right away
  let round = 0;
  const ran = [];
  const p = makePage({ hooks: { access: true,
    streamReply: async (chat, msg) => {
      const f = asked[round++];
      if (f) msg.tool_calls = [{ name: "read_file", arguments: { path: "C:/shops/" + f + ".txt" } }];
      else msg.content = "The four reports compared.";
      return { used: 0 };
    },
    runTool: async (chat, call) => { ran.push(call.arguments.path); return { ok: true, content: SHOP, label: "Read" }; } } });
  const chat = { id: "c1", model: "m", messages: [user("Compare the four shop reports", { at: 1765000000000 })] };
  p.state.chat = chat;
  p.startReply(chat);
  await until(() => !p.state.gen, "the reply");
  assert.equal(chat.messages[2].trimmed, true, "a.txt was taken out to make room");
  assert.deepEqual(ran, ["C:/shops/a.txt", "C:/shops/b.txt", "C:/shops/c.txt", "C:/shops/d.txt", "C:/shops/a.txt"]);
  const steps = chat.messages.filter((m) => m.role === "tool");
  assert.equal(steps.length, 6);
  assert.notEqual(steps[4].label, "Skipped: the same step again");
  assert.equal(steps[5].label, "Skipped: the same step again");  // whole and just read: still refused
  assert.equal(contents(chat).at(-1), "The four reports compared.");
});

test("3b: a command that may change things lets a looking step run again; a read-only one does not", async () => {
  // spec 038, watched 12 Dec 2026: after a delete, listing the folder to check was skipped as the same step
  const calls = [["list_folder", { path: "out" }], ["run_command", { command: "Remove-Item out\\*" }],
    ["list_folder", { path: "out" }], ["run_command", { command: "Get-ChildItem out" }], ["list_folder", { path: "out" }]];
  let round = 0;
  const ran = [];
  const p = makePage({ hooks: { access: true,
    streamReply: async (chat, msg) => {
      const c = calls[round++];
      if (c) msg.tool_calls = [{ name: c[0], arguments: c[1] }];
      else msg.content = "The out folder is empty now.";
      return { used: 0 };
    },
    runTool: async (chat, call) => {
      ran.push(call.name);
      return { ok: true, content: "done", label: "Ran", may_change: call.name === "run_command" && /remove/i.test(call.arguments.command) };
    } } });
  const chat = { id: "c1", model: "m", messages: [user("Empty the out folder", { at: 1765000000000 })] };
  p.state.chat = chat;
  p.startReply(chat);
  await until(() => !p.state.gen, "the reply");
  assert.deepEqual(ran, ["list_folder", "run_command", "list_folder", "run_command"]);
  const steps = chat.messages.filter((m) => m.role === "tool");
  assert.notEqual(steps[2].label, "Skipped: the same step again");  // listed again after the delete
  assert.equal(steps[4].label, "Skipped: the same step again");  // a read-only command changed nothing
});

test("3c: an engine error is asked once more, quietly; a second one is shown", async () => {
  // spec 038: "qwen tool call parsing failed: XML syntax error" from the Coder model (12 Dec 2026)
  for (const [fails, shown] of [[1, false], [2, true]]) {
    let round = 0;
    const p = makePage({ hooks: { access: true,
      streamReply: async (chat, msg) => {
        if (round++ < fails) {
          const err = new Error("XML syntax error on line 1: unexpected EOF");
          err.status = 500;
          return { used: 0, failed: err };
        }
        msg.content = "Done.";
        return { used: 0 };
      },
      runTool: async () => ({ ok: true, content: "", label: "" }) } });
    const chat = { id: "c1", model: "m", messages: [user("Change the timeout", { at: 1765000000000 })] };
    p.state.chat = chat;
    p.startReply(chat);
    await until(() => !p.state.gen, "the reply");
    if (shown) assert.notEqual(contents(chat).at(-1), "Done.", "a second error is not hidden");
    else assert.equal(contents(chat).at(-1), "Done.");
    assert.equal(round, 2, "asked once more, never twice");
  }
});

test("4: steps skipped as the same step again do not make the reply look stuck; failed steps do", async () => {
  const run = async (tool) => {
    let round = 0;
    const p = makePage({ hooks: { access: true, stuckOptions: () => ["thinker"], runTool: tool,
      streamReply: async (chat, msg) => {
        if (round < 3) msg.tool_calls = [{ name: "read_file", arguments: { path: "C:/x" + (tool.differ ? round : "") } }];
        else msg.content = "Here it is.";
        round++;
        return { used: 0 };
      } } });
    const chat = { id: "c1", model: "m", messages: [user("Read x")] };
    p.state.chat = chat;
    p.startReply(chat);
    await until(() => !p.state.gen, "the reply");
    return chat;
  };
  const skipped = await run(async () => ({ ok: true, content: "x", label: "Read" }));
  assert.equal(skipped.messages.filter((m) => /^Skipped/.test(m.label || "")).length, 2);
  assert.equal(skipped.stuck, undefined);
  const failing = Object.assign(async () => ({ ok: false, content: "This step failed: no", label: "This step did not work" }),
    { differ: true });
  const broken = await run(failing);
  assert.deepEqual(broken.stuck && broken.stuck.why, ["steps"]);
});

// ---- 5: the stuck card's Send
function stuckChat() {
  return { id: "c1", model: "m", stuck: { why: ["steps"], n: 3 },
    messages: [user("Why is the total wrong?"), bot("", { tool_calls: [] }), bot("I'm not sure.")] };
}
function stuckPage(answer) {
  const asking = deferred();
  const p = makePage({ hooks: { api: (path) => (path === "/api/pool/direct" ? asking.promise : Promise.reject(new Error(path))) } });
  p.state.settings.pool.services = [{ name: "Groq", key: true }];
  return { p, answer: () => asking.resolve(answer || { ok: true, content: "Answer from a free cloud model: 42", service: "Groq", model: "llama" }) };
}
const sendButton = (part) => part.children[2].children[0];
test("5: the stuck card goes before free cloud help is asked, so a redraw cannot offer a second Send", async () => {
  const { p, answer } = stuckPage();
  const chat = stuckChat();
  p.state.chat = chat;
  const part = p.stuckAsk(chat);
  const sent = sendButton(part).click();
  assert.equal(chat.stuck, undefined);
  assert.equal(p.saves.at(-1).stuck, undefined);  // saved without it
  answer();
  await sent;
  assert.equal(contents(chat).at(-1), "Answer from a free cloud model: 42");  // nothing changed meanwhile: added
  assert.equal(p.saves.at(-1).n, 4);
});
test("5: an answer that comes while a new reply is written is not pushed into it", async () => {
  const { p, answer } = stuckPage();
  const chat = stuckChat();
  p.state.chat = chat;
  const sent = sendButton(p.stuckAsk(chat)).click();
  p.state.busy = true;                       // the owner sent a new message meanwhile
  chat.messages.push(user("never mind, another question"));
  const renders = p.renders.length, saves = p.saves.length;
  answer();
  await sent;
  assert.deepEqual(contents(chat).slice(-1), ["never mind, another question"]);
  assert.equal(p.renders.length, renders);   // the reply on screen is not drawn over
  assert.equal(p.saves.length, saves);
  assert.ok(p.toasts.some((t) => /not added/.test(t)));
});
test("5: an answer for a chat that was opened again is not saved over its newer copy", async () => {
  const { p, answer } = stuckPage();
  const chat = stuckChat();
  p.state.chat = chat;
  const sent = sendButton(p.stuckAsk(chat)).click();
  p.state.chat = Object.assign({}, chat, { messages: chat.messages.concat(user("newer")) });  // opened again
  const saves = p.saves.length;
  answer();
  await sent;
  assert.equal(chat.messages.length, 3);
  assert.equal(p.saves.length, saves);
});
test("5: when no free service answers, the card stays to try again", async () => {
  const { p, answer } = stuckPage({ ok: false, content: "No free service answered (Groq: busy)." });
  const chat = stuckChat();
  p.state.chat = chat;
  const part = p.stuckAsk(chat);
  const sent = sendButton(part).click();
  answer();
  await sent;
  assert.deepEqual(chat.stuck, { why: ["steps"], n: 3 });
  assert.equal(part.children[3].textContent, "No free service answered (Groq: busy).");
  assert.equal(sendButton(part).disabled, false);
});

// ---- 6: Auto and the note to carry on
test("6: in Auto, Continue is routed on the owner's message, not on the note to carry on", async () => {
  const routed = [];
  const p = makePage({ hooks: { auto: true,
    api: async (path, opts) => { if (path === "/api/route") { routed.push(opts.body); return { model: "coder" }; } throw new Error(path); } } });
  p.state.models.push({ name: "coder", ctx: 65536, role: "coder" });
  const task = "Write a python script that renames my photos by the date they were taken";
  const chat = { id: "c1", model: "coder", messages: [user(task, { images: ["IMG"] }), bot("Here is the start", { stopped: true })] };
  p.state.chat = chat;
  p.resume();
  await until(() => !p.state.gen, "the reply");
  assert.equal(chat.messages[2].resume, true);
  assert.equal(routed[0].text, task);
  assert.equal(routed[0].vision, true);
  assert.equal(chat.model, "coder");
});
test("6: Ask this in a new chat takes the owner's message, not the note", async () => {
  const p = makePage();
  p.state.chat = { id: "c1", model: "m", messages: [user("What is in my folder?"), bot("..."),
    user("[The reply above was interrupted. Continue ...]", { mid: true, resume: true })] };
  await p.askInNewChat();
  assert.equal(p.els.input.value, "What is in my folder?");
});
test("6: a wake-up in Auto asks the router with the message being written, picture included", async () => {
  const routed = [];
  const p = makePage({ hooks: { auto: true,
    api: async (path, opts) => { if (path === "/api/route") routed.push(opts.body); return { started: false, same: true }; } } });
  p.state.engine = "up";
  p.state.chat = { id: "c1", model: "m", messages: [user("hi"), bot("hello")] };
  p.els.input.value = "what is this";
  p.state.pending = ["IMG"];
  await p.wakeModel();
  assert.deepEqual(routed[0].messages.at(-1), { role: "user", attached: false, images: true });
  assert.equal(routed[0].messages.length, 3);
});

// ---- 7: a message larger than the whole room
test("7: a message larger than the room by itself: nothing is summarised, taken out or sent, and the error says why", async () => {
  const msgs = [];
  for (let i = 0; i < 20; i++) msgs.push(user("question " + i + " " + "words ".repeat(300), { at: 1765000000000 + i }),
    bot("answer " + i + " " + "words ".repeat(600)));
  msgs.push(callMsg("read_file", { path: "C:/log.txt" }), result("read_file", SHOP));
  msgs.push(user("12:00:01 ERROR 0x8007 1234 5678\n".repeat(3400), { at: 1765100000000 }));
  const chat = { id: "c1", model: "m", messages: msgs };
  const p = makePage({ hooks: { access: true } });
  assert.ok(Budget.messageTokens(msgs.at(-1)) / 1.3 + 4300 > 65536);  // too large even if counted 29% high
  p.state.chat = chat;
  p.startReply(chat);
  await until(() => !p.state.gen, "the reply");
  assert.equal(p.streamed, 0);
  assert.deepEqual(p.paths, []);                                    // no summary was asked for
  assert.ok(!chat.messages.some((m) => m.trimmed), "a result was taken out");
  assert.equal(chat.summary, undefined);
  assert.match(p.renders.at(-1).error, /larger than this model's whole memory/);
  assert.deepEqual(p.notices, []);
});

test("7: a message only counted as too large is still tried (the count can come out 29% high)", async () => {
  const big = user("12:00:01 ERROR 0x8007 1234 5678\n".repeat(2600), { at: 1765100000000 });
  const n = Budget.messageTokens(big);
  assert.ok(n + 4300 > 65536 && n / 1.3 + 4300 < 65536, "the test message counts " + n);
  const chat = { id: "c1", model: "m", messages: [big] };
  const p = makePage({ hooks: { access: true } });
  p.state.chat = chat;
  p.startReply(chat);
  await until(() => !p.state.gen, "the reply");
  assert.equal(p.streamed, 1);
  assert.equal(chat.messages.at(-1).content, "An answer.");
});

// ---- 8: leaving a chat while its older part is summarised
async function summarising() {
  const server = summaries(async (path) => {
    if (path.startsWith("/api/chats/")) return { id: path.slice(11), title: "Other", model: "m", messages: [user("hi")] };
    throw new Error("no server for " + path);
  });
  const p = makePage({ room: SMALL_ROOM, hooks: { api: server.api } });
  const chat = fullishChat();
  p.state.chat = chat;
  p.state.engine = "up";  // so a wake-up of the model after the summary would be asked for
  p.startReply(chat);
  await until(() => server.calls.length === 1, "the summary after the reply");
  return { p, chat, server };
}
test("8: a new chat opens at once while the summary after a reply is being made", async () => {
  const { p, chat, server } = await summarising();
  await quickly(p.newChat(), "New chat waited for the summary");
  assert.equal(p.state.chat, null);
  assert.equal(server.calls[0].signal.aborted, true);
  await tick();
  assert.equal(chat.summary, undefined);
  assert.ok(!p.paths.includes("/api/warm"), "the chat that was left was woken");
});
test("8: another chat opens at once also while a reply waits for that summary", async () => {
  const { p, server } = await summarising();
  p.els.input.value = "B";
  p.send();
  await until(() => p.state.phase === "summarising", "the reply waits");
  await quickly(p.openChat("c2"), "opening another chat waited for the summary");
  assert.equal(p.state.chat.id, "c2");
  assert.equal(p.streamed, 1);                 // the waiting reply was not sent
  assert.equal(server.calls.length, 1);        // and no second summary was started for the chat left
});
test("8: opening the chat that is already open keeps its summary", async () => {
  const { p, chat, server } = await summarising();
  const opening = p.openChat("c1");
  await tick();
  assert.ok(!(server.calls[0].signal && server.calls[0].signal.aborted), "its summary was given up");
  server.calls[0].answer({ summary: "The older part." });
  await opening;
  assert.equal(chat.summary.text, "The older part.");
  assert.ok(p.saves.some((s) => s.chat === chat && s.chat.summary));
});
test("8: Stop ends a reply that waits for the summary; the summary goes on and is made once", async () => {
  const { p, chat, server } = await summarising();
  p.els.input.value = "B";
  p.send();
  await until(() => p.state.phase === "summarising", "the reply waits");
  p.stop();
  await quickly(until(() => !p.state.busy, "Stop"), "Stop waited for the summary");
  assert.equal(server.calls[0].signal.aborted, false);
  server.calls[0].answer({ summary: "The older part." });
  await until(() => !p.state.gen && p.settling.get(chat) === undefined, "the summary");
  assert.equal(server.calls.length, 1);
  assert.equal(chat.summary.text, "The older part.");
});

// ---- 9: the free cloud help switch
test("9: a refused switch keeps the server's reason, not 'no key is saved'", async () => {
  const p = makePage({ hooks: { api: async () => { throw new Error("This can only be changed at the PC."); } } });
  p.state.chat = { id: "c1", model: "m", messages: [] };
  await p.switchPool(true);
  assert.deepEqual(p.notes.at(-1), { text: "That could not be saved: This can only be changed at the PC.", bad: true });
  const pc = makePage({ hooks: { api: async () => ({ pool: { services: [], chats: {} } }) } });  // taken, but no key
  pc.state.chat = { id: "c1", model: "m", messages: [] };
  await pc.switchPool(true);
  assert.match(pc.notes.at(-1).text, /no key is saved/);
});

// ---- 13: the server sees which messages belong to the task before them
test("13: the free cloud check sees messages written while it worked and the note to carry on", () => {
  const p = makePage();
  const chat = { id: "c1", messages: [user("task"), user("also this", { mid: true }), user("[carry on]", { mid: true, resume: true })] };
  const sent = p.linkContext(chat, true);
  assert.equal(sent[0].mid, undefined);
  assert.equal(sent[0].resume, undefined);
  assert.equal(sent[1].mid, true);
  assert.equal(sent[1].resume, undefined);
  assert.deepEqual([sent[2].mid, sent[2].resume], [true, true]);
});

// ---- 14 (spec 039): the chat's saved memory
// A chat with one result that already left the model's memory.
function trimmedChat(question) {
  return { id: "c1", title: "Long chat", model: "m", messages: [
    user("Read the server settings", { at: 1765000000000 }), callMsg("read_file", { path: "C:/app/server.ini" }),
    Object.assign(result("read_file", "port = 8443\n" + words(2000)), { trimmed: true, label: "Read server.ini" }),
    bot("The settings are read."), user(question, { at: 1765000100000 })] };
}
const memory = (found, seen) => async (p, opts) => {
  if (p !== "/api/memory/recall") throw new Error("no server for " + p);
  seen.push(opts.body);
  if (found instanceof Error) throw found;
  return found;
};

test("14: before a message goes to the model, the app looks in the chat's saved memory and sends what it found with it", async () => {
  const seen = [], sent = [], order = [];
  const found = { text: "[From the app: found earlier in this chat for this message.]\nStep 1 (read_file):\nport = 8443", count: 1, steps: [1] };
  const ask = memory(found, seen);
  const p = makePage({ hooks: { access: true,
    api: async (path, opts) => { order.push(path); return ask(path, opts); },
    saveChat: async () => { order.push("save"); },
    streamReply: async (chat, msg) => { sent.push(chat.messages.filter((m) => m !== msg).map(p.wire)); msg.content = "Port 8443."; return { used: 0 }; } } });
  const chat = trimmedChat("Which port does the server use?");
  p.state.chat = chat;
  p.startReply(chat);
  await until(() => !p.state.gen, "the reply");
  assert.deepEqual(seen, [{ chat: "c1", text: "Which port does the server use?" }]);
  assert.ok(order.indexOf("save") >= 0 && order.indexOf("save") < order.indexOf("/api/memory/recall"), "the chat is saved before the memory is asked");
  assert.deepEqual(chat.messages[4].recalled, { text: found.text, count: 1 });
  const wired = sent[0][4];
  assert.ok(wired.content.startsWith(found.text + "\n[End of what the app found. The user's message:]\n"));
  assert.ok(wired.content.endsWith("Which port does the server use?"));
  assert.equal(sent[0][0].content, "Read the server settings", "other messages go as they are");
  // a second reply to the same message (Try again: the answer is taken off first) asks nothing again and
  // sends the same text
  chat.messages.pop();
  p.startReply(chat);
  await until(() => !p.state.gen, "the second reply");
  assert.equal(seen.length, 1);
  assert.equal(sent[1][4].content, wired.content);
});

test("14: a chat the model still sees whole asks the memory nothing; nor does a cloud model's chat", async () => {
  const seen = [];
  const p = makePage({ hooks: { access: true, api: memory({ text: "x", count: 1 }, seen) } });
  const whole = trimmedChat("Which port?");
  delete whole.messages[2].trimmed;
  p.state.chat = whole;
  p.startReply(whole);
  await until(() => !p.state.gen, "the reply");
  assert.equal(seen.length, 0);
  assert.equal(whole.messages[4].recalled, undefined);

  const pc = makePage({ hooks: { access: true, api: memory({ text: "x", count: 1 }, seen) } });
  pc.state.models = [{ name: "m", ctx: 65536, cloud: true }];
  const chat = trimmedChat("Which port?");
  pc.state.chat = chat;
  pc.startReply(chat);
  await until(() => !pc.state.gen, "the cloud reply");
  assert.equal(seen.length, 0);
});

test("14: when the memory finds nothing or cannot be asked, the message goes as it is", async () => {
  for (const found of [{ text: "", count: 0 }, new Error("down")]) {
    const seen = [];
    const p = makePage({ hooks: { access: true, api: memory(found, seen) } });
    const chat = trimmedChat("Which port does the server use?");
    p.state.chat = chat;
    p.startReply(chat);
    await until(() => !p.state.gen, "the reply");
    assert.equal(seen.length, 1);
    assert.equal(chat.messages[4].recalled, undefined);
    assert.equal(p.wire(chat.messages[4]).content, "Which port does the server use?");
    assert.equal(contents(chat).at(-1), "An answer.");
  }
});

test("14: the note to carry on is not looked up, and a message is asked about once", async () => {
  const seen = [];
  const p = makePage({ hooks: { access: true, api: memory({ text: "", count: 0 }, seen) } });
  const chat = trimmedChat("[carry on]");
  chat.messages[4].resume = true;
  p.state.chat = chat;
  assert.equal(await p.remember(chat), false);
  chat.messages[4] = user("Which port does the server use?");
  assert.equal(await p.remember(chat), false);  // asked, nothing found
  assert.equal(await p.remember(chat), false);
  assert.equal(seen.length, 1);
});

test("14: the model's notes go with the summary once the step that wrote them is in the summarised part", () => {
  const p = makePage();
  const notes = (list) => Object.assign(result("keep_notes", "These notes stay"), { notes: list, label: "Notes: " + list.length + " kept" });
  const chat = { id: "c1", summary: { text: "They set up a server.", upto: 4 }, messages: [
    user("Set up the server"), callMsg("keep_notes", { notes: ["port 8443"] }), notes(["port 8443"]), bot("Done."),
    user("Now the backup"), bot("Working on it.")] };
  const early = p.earlierPart(chat, 4);
  assert.deepEqual(early.notes, ["port 8443"]);
  assert.equal(early.text, "They set up a server.");
  assert.equal(early.outline[2].label, "Notes: 1 kept", "the outline says what each earlier step was");
  assert.equal(early.outline[2].tool_name, "keep_notes");
  // newer notes after the summary: the notes written before it are still sent, so the instructions (and the
  // engine's saved place) do not change when the model writes new ones
  chat.messages.push(callMsg("keep_notes", { notes: ["port 8443", "backup to D:"] }), notes(["port 8443", "backup to D:"]));
  assert.deepEqual(p.earlierPart(chat, 4).notes, ["port 8443"]);
  assert.deepEqual(p.newestNotes(chat), { at: 7, notes: ["port 8443", "backup to D:"] });
});

test("14: Try again saves the shortened chat before the new reply starts (the recall tool reads the saved chat)", async () => {
  const order = [];
  const p = makePage({ hooks: { access: true,
    saveChat: async (chat) => { order.push("save " + chat.messages.length); },
    streamReply: async (chat, msg) => { order.push("stream"); msg.content = "Again."; return { used: 0 }; } } });
  const chat = { id: "c1", title: "t", model: "m", messages: [user("Question"), bot("Old answer")] };
  p.state.chat = chat;
  await p.regenerate();
  await until(() => !p.state.gen, "the new reply");
  assert.deepEqual(order.slice(0, 2), ["save 1", "stream"]);
});

test("14: a memory text found for a message the engine already counted is added to the chat's count", async () => {
  const found = { text: "[From the app: found.]\nport = 8443", count: 1 };
  const p = makePage({ hooks: { api: memory(found, []) } });
  const chat = trimmedChat("Which port?");
  chat.used = 1000; chat.counted = chat.messages.length;   // the engine's count covers the message
  assert.equal(await p.remember(chat), true);
  assert.equal(chat.used, 1000 + Budget.textTokens(found.text) + 20);
  const fresh = trimmedChat("Which port?");                  // a message past the count: messageTokens adds it
  fresh.used = 1000; fresh.counted = 4;
  await p.remember(fresh);
  assert.equal(fresh.used, 1000);
});

test("14: Stop ends the memory question at once (the signal reaches the request)", async () => {
  const ctrl = new AbortController();
  let signal = null;
  const p = makePage({ hooks: { api: (path, opts) => new Promise((_, no) => {
    signal = opts.signal;
    opts.signal.addEventListener("abort", () => no(aborted()));
  }) } });
  const chat = trimmedChat("Which port?");
  const run = p.remember(chat, ctrl.signal);
  await until(() => signal, "the question");
  assert.equal(signal, ctrl.signal);
  ctrl.abort();
  assert.equal(await quickly(run, "remember after Stop"), false);
  assert.equal(chat.messages[4].recalled, undefined);
});

test("14: a cloud model gets no recalled text; the stored message keeps it", () => {
  const p = makePage();
  const m = user("Which port?", { recalled: { text: "found: port 8443", count: 1 } });
  assert.ok(p.wireAll([m], false)[0].content.startsWith("found: port 8443"));
  assert.equal(p.wireAll([m], true)[0].content, "Which port?");
  assert.deepEqual(m.recalled, { text: "found: port 8443", count: 1 });
});

// ---- spec 041: continue in a new chat
const HANDOFF = { text: "Goal: a trip. Next step: book the train.", title: "Plan a trip", from: "aaaa1111", at: 1,
  outline: [{ role: "tool", tool_name: "read_file", ok: true, allowed: false, content: "" },
    { role: "tool", tool_name: "web_search", ok: true, allowed: true, content: "   https://a.example/one" }],
  notes: ["Hotel is booked"], plan: [{ step: "Book the hotel", status: "done" }, { step: "Book the train", status: "todo" }] };
const continued = (messages) => ({ id: "c2", title: "Continued: Plan a trip", model: "m", kind: "continued",
  parent: "aaaa1111", handoff: HANDOFF, messages: messages || [] });

test("041: a continued chat's reply carries the handoff", () => {
  const p = makePage();
  const body = p.replyBody(continued([user("go on")]), true);
  assert.equal(body.handoff.text, HANDOFF.text);
  assert.deepEqual(body.handoff.outline, HANDOFF.outline);
  assert.deepEqual(body.handoff.plan, HANDOFF.plan);
  assert.deepEqual(body.handoff.notes, HANDOFF.notes);
  assert.deepEqual(contents({ messages: body.messages }), ["go on"]);
  assert.equal(p.replyBody({ id: "c1", model: "m", messages: [user("hi")] }, true).handoff, undefined);
});

test("041: the summary of a continued chat does not carry the handoff", async () => {
  const server = summaries();
  const p = makePage({ room: SMALL_ROOM, hooks: { api: server.api } });
  const chat = Object.assign(fullishChat(), { kind: "continued", parent: "aaaa1111", handoff: HANDOFF });
  p.state.chat = chat;
  p.compactChat(chat);
  await until(() => server.calls.length === 1, "the summary request");
  const body = server.calls[0].body;
  assert.equal(body.handoff, undefined);
  assert.ok(!JSON.stringify(body.messages).includes(HANDOFF.text));
  server.calls[0].answer({ summary: "S" });
});

test("041: links and plan reach back", () => {
  const p = makePage();
  const chat = continued([user("go on", { mid: true, resume: true })]);
  const ctx = p.linkContext(chat, false);
  assert.deepEqual(ctx.slice(0, 2), HANDOFF.outline);
  assert.equal(ctx.length, 3);
  const all = p.linkContext(chat, true);
  assert.ok(all.some((m) => m.role === "tool" && m.content === HANDOFF.text), "a free cloud question may not copy the handoff");
  assert.deepEqual(p.newestPlan(chat), HANDOFF.plan);
  assert.equal(p.newestPlan(continued([user("something new")])), null);
  assert.equal(p.newestPlan({ messages: [] }), null);
});

// The server for Continue in a new chat: /api/continue as the test says, and the new chat when it is opened.
function continuing(answer) {
  const calls = [];
  const api = (p, opts) => {
    if (p === "/api/continue") { calls.push(opts); return answer(opts); }
    if (p === "/api/chats/c2") return Promise.resolve(continued());
    return Promise.reject(new Error("no server for " + p));
  };
  return { calls, api };
}
const oldChat = () => ({ id: "c1", title: "Plan a trip", model: "m", messages: [user("Plan my trip"), bot("The hotel is booked.")] });

test("041: not during a reply", async () => {
  const p = makePage({ hooks: { api: continuing(async () => ({ chat: continued(), carry_on: false })).api } });
  p.state.chat = oldChat();
  p.state.busy = true;
  await p.continueChat();
  assert.ok(p.toasts.some((t) => /Stop/.test(t)), p.toasts.join(" | "));
  assert.ok(!p.paths.includes("/api/continue"));
});

test("041: an empty chat has nothing to hand over", async () => {
  const p = makePage({ hooks: { api: continuing(async () => ({ chat: continued(), carry_on: false })).api } });
  p.state.chat = { id: "c1", title: "New chat", model: "m", messages: [] };
  await p.continueChat();
  p.state.chat = null;
  await p.continueChat();
  assert.deepEqual(p.toasts, ["Nothing to hand over yet.", "Nothing to hand over yet."]);
  assert.ok(!p.paths.includes("/api/continue"));
});

test("041: continued and carrying on", async () => {
  const server = continuing(async () => ({ chat: continued(), carry_on: true }));
  const p = makePage({ hooks: { api: server.api } });
  const old = oldChat();
  p.state.chat = old;
  p.els.input.value = "and book the train";
  await p.continueChat();
  assert.equal(p.saves[0].chat, old);                       // saved before the server reads it
  assert.deepEqual(server.calls[0].body, { chat: "c1" });
  assert.ok(p.notices.some((t) => /handoff/i.test(t)), p.notices.join(" | "));
  assert.equal(p.state.chat.id, "c2");
  assert.equal(p.els.input.value, "and book the train");    // moved, not sent
  await until(() => p.streamed === 1 && !p.state.busy && !p.state.gen, "the reply that carries on");
  const [note, answer] = p.state.chat.messages;
  assert.equal(note.content, p.CARRY_ON_NOTE);
  assert.ok(note.resume && note.mid, "the note is the hidden one");
  assert.equal(answer.content, "An answer.");
  assert.equal(old.messages.length, 2);                     // the old chat is as it was
});

test("041: waits when the old chat was finished", async () => {
  const p = makePage({ hooks: { api: continuing(async () => ({ chat: continued(), carry_on: false })).api } });
  p.state.chat = oldChat();
  await p.continueChat();
  await tick();
  assert.equal(p.state.chat.id, "c2");
  assert.equal(p.streamed, 0);
  assert.deepEqual(p.state.chat.messages, []);
});

test("041: cancel and failure change nothing", async () => {
  const held = deferred();
  const server = continuing((opts) => {
    opts.signal.addEventListener("abort", () => held.reject(aborted()));
    return held.promise;
  });
  const p = makePage({ hooks: { api: server.api } });
  const old = oldChat();
  p.state.chat = old;
  const run = p.continueChat();
  await until(() => server.calls.length === 1, "the handoff request");
  assert.equal(p.noticeActions.at(-1).label, "Cancel");
  p.noticeActions.at(-1).run();
  await quickly(run, "Cancel");
  assert.equal(p.state.chat, old);
  assert.deepEqual(p.toasts, []);
  assert.ok(!p.paths.includes("/api/chats/c2"));
  const q = makePage({ hooks: { api: continuing(async () => { throw new Error("The handoff could not be made."); }).api } });
  q.state.chat = old;
  await q.continueChat();
  assert.equal(q.state.chat, old);
  assert.ok(q.toasts.some((t) => t.includes("The handoff could not be made.")), q.toasts.join(" | "));
});

test("041: ready while the owner is elsewhere", async () => {
  const held = deferred();
  const p = makePage({ hooks: { api: continuing(() => held.promise).api } });
  p.state.chat = oldChat();
  const run = p.continueChat();
  await until(() => p.paths.includes("/api/continue"), "the handoff request");
  const other = { id: "c9", title: "Other", model: "m", messages: [user("hi"), bot("hello")] };
  p.state.chat = other;
  held.resolve({ chat: continued(), carry_on: true });
  await run;
  assert.equal(p.state.chat, other);
  assert.equal(p.streamed, 0);
  assert.ok(p.toasts.includes("The continued chat is ready."), p.toasts.join(" | "));
  await p.toastActions.at(-1).run();
  assert.equal(p.state.chat.id, "c2");
});

// ---- spec 041: the final review
test("041 review: the automatic lookup runs in a fresh continued chat", async () => {
  const seen = [];
  const p = makePage({ hooks: { access: true, api: memory({ text: "", count: 0 }, seen) } });
  const chat = continued([user("Which port did the server use?")]);
  p.state.chat = chat;
  p.startReply(chat);
  await until(() => !p.state.gen, "the reply");
  assert.deepEqual(seen, [{ chat: "c2", text: "Which port did the server use?" }]);
});

test("041 review: what the memory found counts as read for a free cloud question", () => {
  const p = makePage();
  const chat = { id: "c1", model: "m", messages: [user("Which port?", { recalled: { text: "port = 8443", count: 1 } })] };
  const entry = p.linkContext(chat, true)[0];
  assert.ok((entry.read || []).includes("port = 8443"), JSON.stringify(entry));
  assert.equal(p.linkContext(chat, false)[0].read, undefined);
});

test("041 review: Auto asks with the chat's id and the outline its handoff carries", async () => {
  const routed = [];
  const p = makePage({ hooks: { auto: true,
    api: async (path, opts) => { if (path === "/api/route") routed.push(opts.body); return { started: false, same: true }; } } });
  p.state.engine = "up";
  p.state.chat = continued([user("hi"), bot("hello")]);
  p.els.input.value = "what next";
  await p.wakeModel();
  assert.equal(routed[0].chat, "c2");
  assert.deepEqual(routed[0].messages.slice(0, 2), HANDOFF.outline);
});

test("041 review: a handoff that is ready while the owner goes on in the old chat waits for them", async () => {
  for (const meanwhile of ["busy", "wrote"]) {
    const held = deferred();
    const p = makePage({ hooks: { api: continuing(() => held.promise).api } });
    const old = oldChat();
    p.state.chat = old;
    const run = p.continueChat();
    await until(() => p.paths.includes("/api/continue"), "the handoff request");
    if (meanwhile === "busy") p.state.busy = true;
    else old.messages.push(user("one more thing"), bot("sure"));
    held.resolve({ chat: continued(), carry_on: true });
    await run;
    assert.equal(p.state.chat, old, meanwhile);
    assert.equal(p.streamed, 0, meanwhile);
    assert.ok(p.toasts.includes("The continued chat is ready."), meanwhile + ": " + p.toasts.join(" | "));
  }
});

test("041: a chat too full to answer offers Continue in a new chat on its error line", async () => {
  const p = makePage({ hooks: { api: continuing(async () => ({ chat: continued(), carry_on: false })).api } });
  const text = p.friendlyError({ code: "too_long" });
  assert.equal(text, p.TOO_FULL);
  assert.match(text, /Continue in a new chat/);
  p.state.chat = oldChat();
  const buttons = p.retryRow(text, true, false).children.filter((c) => c.tag === "button");
  assert.deepEqual(buttons.map((b) => b.textContent), ["Continue in a new chat", "Try again"]);
  assert.equal(buttons[0].className, "ghost strong");
  await buttons[0].click();
  assert.ok(p.paths.includes("/api/continue"));
  // any other error keeps its row as it was
  const other = p.retryRow(p.friendlyError({ code: "too_long", alone: true }), true, false).children.filter((c) => c.tag === "button");
  assert.deepEqual(other.map((b) => [b.textContent, b.className]), [["Try again", "ghost strong"]]);
});

// ---- spec 042: handoff and memory extras
const sec = (title) => { const s = new FakeNode("section"); s.append(new FakeNode("h3", null, title)); return s; };
const texts = (node) => [node.textContent].concat(...node.children.map(texts)).filter(Boolean);

test("042: Keep this pins the selected text once", () => {
  const p = makePage();
  const chat = { id: "c1", model: "m", messages: [user("the port is listen_port = 7443")] };
  p.state.chat = chat;
  assert.equal(p.pinText(chat, "  listen_port   = 7443 "), true);
  assert.equal(p.pinText(chat, "listen_port = 7443"), false);
  assert.deepEqual(chat.pins, ["listen_port = 7443"]);
  assert.equal(p.saves.length, 1);
  assert.equal(p.pinText(chat, "x".repeat(501)), false);
  assert.match(p.toasts.at(-1), /500 characters/);
  chat.pins = Array.from({ length: 30 }, (_, i) => "fact " + i);
  assert.equal(p.pinText(chat, "one more"), false);
  assert.match(p.toasts.at(-1), /30/);
  chat.pins = ["y".repeat(3900)];
  assert.equal(p.pinText(chat, "z".repeat(200)), false);
  assert.match(p.toasts.at(-1), /4,000/);
});

test("042: Keep this follows a selection moved without the mouse (phone handles)", () => {
  const p = makePage();
  const sel = (text) => ({ isCollapsed: !text, toString: () => text });
  assert.equal(p.selectionMoved(sel(""), false), "hide");
  assert.equal(p.selectionMoved(null, false), "hide");
  assert.equal(p.selectionMoved(sel("listen_port = 7443"), false), "show");  // a handle was dragged: show it again there
  assert.equal(p.selectionMoved(sel("listen_port"), true), "wait");  // the mouse is still selecting: mouseup shows it
});

test("042: a reply and a wake-up carry the pins", async () => {
  const warmed = [];
  const p = makePage({ hooks: { api: async (path, opts) => { if (path === "/api/warm") warmed.push(opts.body); return { started: true }; } } });
  const chat = { id: "c1", model: "m", messages: [user("hi"), bot("hello")], pins: ["listen_port = 7443"] };
  assert.deepEqual(p.replyBody(chat, true).pins, ["listen_port = 7443"]);
  assert.equal(p.replyBody({ id: "c2", model: "m", messages: [user("hi")] }, true).pins, undefined);
  p.state.engine = "up";
  p.state.chat = chat;
  p.els.input.value = "next";
  await p.wakeModel();
  assert.deepEqual(warmed[0].pins, ["listen_port = 7443"]);
});

test("042: the panel lists the pins with remove", async () => {
  const p = makePage();
  const chat = { id: "c1", model: "m", messages: [user("hi")], pins: ["listen_port = 7443", "Keep 14 days"] };
  assert.equal(p.pinsSection(sec, { id: "c2", messages: [] }), null);
  const s = p.pinsSection(sec, chat);
  assert.ok(texts(s).includes("Pinned"));
  assert.ok(texts(s).includes("listen_port = 7443"));
  const remove = (function find(n) { return n.textContent === "Remove" ? n : n.children.map(find).find(Boolean); })(s);
  await remove.click();
  assert.deepEqual(chat.pins, ["Keep 14 days"]);
  assert.equal(p.saves.length, 1);
});

test("042: Left out lists the lines with Add and Add all", async () => {
  const asked = [];
  const p = makePage({ hooks: { api: async (path, opts) => {
    asked.push(opts.body);
    const left = ["a = 111", "b = 222", "c = 333"].filter((x) => !opts.body.lines.includes(x));
    return { handoff: Object.assign({}, HANDOFF, { text: "NOTE + " + opts.body.lines.join(", "), left_out: left }) };
  } } });
  const chat = continued([]);
  chat.handoff = Object.assign({}, HANDOFF, { left_out: ["a = 111", "b = 222", "c = 333"] });
  const changed = [];
  const box = p.leftOutList(chat, (h) => changed.push(h.text));
  assert.ok(texts(box).includes("Left out of the note (3)"));
  const find = (n, t) => n.textContent === t ? n : n.children.map((c) => find(c, t)).find(Boolean);
  const adds = (function all(n) { return (n.textContent === "Add" ? [n] : []).concat(...n.children.map(all)); })(box);
  assert.equal(adds.length, 3);
  await adds[1].click();
  assert.deepEqual(asked[0], { chat: "c2", lines: ["b = 222"] });
  assert.deepEqual(changed, ["NOTE + b = 222"]);
  assert.deepEqual(chat.handoff.left_out, ["a = 111", "c = 333"]);
  assert.ok(texts(box).includes("Left out of the note (2)"));
  await find(box, "Add all").click();
  assert.deepEqual(asked[1].lines, ["a = 111", "c = 333"]);
  assert.equal(p.leftOutList(continued([]), () => {}), null);
});

test("042: Copy as brief copies and says so", async () => {
  const p = makePage({ hooks: { api: async (path, opts) => {
    assert.equal(path, "/api/brief");
    return { text: "## Goal of the chat\nT", ready: { text: "N", upto: 2, at: 1, model: "m", mark: "x" } };
  } } });
  const chat = { id: "c1", model: "m", title: "T", messages: [user("hi"), bot("hello")] };
  p.state.chat = chat;
  await p.copyBrief();
  assert.equal(p.copied, "## Goal of the chat\nT");
  assert.equal(p.toasts.at(-1), "Copied the brief");
  assert.equal(chat.ready.upto, 2);
  assert.ok(p.notices.length >= 1, "a notice with Cancel while the note is written");
  const q = makePage();
  q.state.chat = { id: "c3", model: "m", messages: [] };
  await q.copyBrief();
  assert.equal(q.toasts.at(-1), "Nothing to hand over yet.");
});

test("042: Handoff ready shows only for a note that covers the newest message", () => {
  const p = makePage();
  const chat = { id: "c1", model: "m", messages: [user("hi"), bot("hello")] };
  assert.equal(p.readyLine(chat), null);
  chat.ready = { text: "N", upto: 1 };
  assert.equal(p.readyLine(chat), null);
  chat.ready.upto = 2;
  assert.match(texts(p.readyLine(chat)).join(" "), /^Handoff ready/);
});

test("42.1: the note line names the model and the time", () => {
  const p = makePage();
  assert.equal(p.noteBy({ model: "qwen4-slim-160:latest", secs: 25 }), "Note by qwen4-slim-160 \u00b7 25 s");
  assert.equal(p.noteBy({ model: "gemma", secs: 59 }), "Note by gemma \u00b7 59 s");
  assert.equal(p.noteBy({ model: "gemma", secs: 60 }), "Note by gemma \u00b7 1 min");
  assert.equal(p.noteBy({ model: "gemma4:12b-it-qat", secs: 130 }), "Note by gemma4:12b-it-qat \u00b7 2 min");
  assert.equal(p.noteBy({ model: "qwen4-slim-160:latest + gemma:latest", secs: 40 }),
    "Note by qwen4-slim-160 + gemma \u00b7 40 s");
  assert.equal(p.noteBy({ model: "gemma" }), "Note by gemma");  // a note from 42 has no time
  assert.equal(p.noteBy({ secs: 5 }), "");
  assert.equal(p.noteBy(null), "");
});

test("42.1: Handoff ready and the handoff card say which model wrote the note", () => {
  const p = makePage();
  const chat = { id: "c1", model: "m", messages: [user("hi"), bot("hello")],
    ready: { text: "N", upto: 2, model: "qwen4-slim-160:latest", secs: 25 } };
  assert.ok(texts(p.readyLine(chat)).includes("Note by qwen4-slim-160 \u00b7 25 s"));
  delete chat.ready.model;
  assert.ok(!texts(p.readyLine(chat)).some((t) => t.startsWith("Note by")));
  const next = { id: "c2", kind: "continued", parent: "c1", messages: [],
    handoff: { text: "NOTE", from: "c1", model: "gemma:latest", secs: 8 } };
  p.state.chats = [chat, next];
  assert.ok(texts(p.handoffCard(next)).includes("Note by gemma \u00b7 8 s"));
  delete next.handoff.model;
  assert.ok(!texts(p.handoffCard(next)).some((t) => t.startsWith("Note by")));
});

test("042: the note model list holds only models on this PC", () => {
  const p = makePage();
  const models = [{ name: "gemma:12b", label: "Gemma" }, { name: "big:cloud", label: "Big", cloud: true },
    { name: "qwen:30b", label: "Qwen" }];
  assert.deepEqual(p.noteChoices(models), [{ value: "", label: "The chat's own model" },
    { value: "gemma:12b", label: "Gemma" }, { value: "qwen:30b", label: "Qwen" }]);
});

test("042: changing a setting saves it", async () => {
  const sent = [];
  const p = makePage({ hooks: { api: async (path, opts) => { sent.push([path, opts.method, opts.body]); return { note_model: "qwen:30b", night_tidy: false }; } } });
  assert.equal(await p.changeAppSetting({ note_model: "qwen:30b" }), true);
  assert.deepEqual(sent[0], ["/api/settings", "PUT", { note_model: "qwen:30b" }]);
  assert.equal(p.state.settings.note_model, "qwen:30b");
  const q = makePage({ hooks: { api: async () => { throw new Error("That model is not on this PC."); } } });
  assert.equal(await q.changeAppSetting({ note_model: "gone" }), false);
  assert.equal(q.toasts.at(-1), "That could not be saved: That model is not on this PC.");
});

test("042: a PUT answer with a summary replaces the page's", () => {
  const p = makePage();
  const chat = { id: "c1", model: "m", messages: [user("a"), bot("b")], summary: { text: "OLD", upto: 2 } };
  assert.equal(p.takeSaved(chat, { ok: true }), false);
  assert.equal(chat.summary.text, "OLD");
  assert.equal(p.takeSaved(chat, { ok: true, summary: { text: "NEW", upto: 2 } }), true);
  assert.deepEqual(chat.summary, { text: "NEW", upto: 2 });
});

test("042: Tidied up last night with Undo", async () => {
  const asked = [];
  const p = makePage({ hooks: { api: async (path, opts) => { asked.push([path, opts.body]); return { summary: { text: "OLD", upto: 2 } }; } } });
  const chat = { id: "c1", model: "m", messages: [user("a"), bot("b")], summary: { text: "NEW", upto: 2 } };
  assert.equal(p.nightLine(chat), null);
  chat.night = { old: { text: "OLD", upto: 2 }, new: { text: "NEW", upto: 2 }, at: Date.now() / 1000 - 3600 };
  const line = p.nightLine(chat);
  assert.ok(texts(line).includes("Tidied up last night"));
  const undo = (function find(n) { return n.textContent === "Undo last night's summary" ? n : n.children.map(find).find(Boolean); })(line);
  await undo.click();
  assert.deepEqual(asked[0], ["/api/night/undo", { chat: "c1" }]);
  assert.deepEqual(chat.summary, { text: "OLD", upto: 2 });
  assert.equal(chat.night.undone, true);
  assert.equal(p.nightLine(chat), null);
  chat.night = { old: {}, new: {}, at: Date.now() / 1000 - 25 * 3600 };
  assert.equal(p.nightLine(chat), null, "only within a day");
});

test("042: the whole page script parses (no name declared twice)", () => {
  const vm = require("node:vm");
  assert.doesNotThrow(() => new vm.Script(SRC, { filename: "app.js" }));
});

test("042: the picker lists the other chats newest first and searches", () => {
  const p = makePage();
  p.state.chats = [{ id: "a", title: "Old trip", updated: 1 }, { id: "b", title: "Mail setup", updated: 3 },
    { id: "c", title: "This one", updated: 5 }, { id: "d", title: "Trip budget", updated: 4 }];
  assert.deepEqual(p.mergeChoices("c", "").map((x) => x.id), ["d", "b", "a"]);
  assert.deepEqual(p.mergeChoices("c", "trip").map((x) => x.id), ["d", "a"]);
});

test("042: merging opens the new chat", async () => {
  const asked = [];
  const opened = [];
  const made = { id: "n1", title: "Continued: A + B", model: "m", messages: [], kind: "continued", parent: "a",
    handoff: { text: "From \u201cA\u201d:\nN", from: "a", title: "A", with: { id: "b", title: "B" }, outline: [] } };
  const p = makePage({ hooks: { api: async (path, opts) => {
    asked.push([path, opts.body]);
    return path === "/api/chats/n1" ? made : { chat: made };
  } } });
  p.state.chat = { id: "a", model: "m", title: "A", messages: [user("hi"), bot("hello")] };
  p.state.chats = [{ id: "a", title: "A", updated: 2 }, { id: "b", title: "B", updated: 1 }];
  await p.mergeWith("b");
  assert.deepEqual(asked.find(([path]) => path === "/api/merge"), ["/api/merge", { chat: "a", with: "b" }]);
  assert.equal(p.state.chat.id, "n1");
  assert.ok(p.notices.some((t) => /both chats/.test(t)), p.notices.join(" | "));
  p.state.chat = { id: "a", model: "m", title: "A", messages: [] };
  await p.mergeWith("b");
  assert.equal(p.toasts.at(-1), "Nothing to hand over yet.");
});

// ---------------------------------------------------------------- spec 043: one model on Basalt
// Functions the reply loop's stand-ins replace (the stream itself, the status line, which model a chat uses) are
// taken out of app.js on their own here, each with the few things it needs.
function lift(names, prelude, env) {
  const parts = names.map((n) => grabFunction(n) || grabConst(n));
  names.forEach((n, i) => assert.ok(parts[i], "app.js has no " + n));
  return new Function("env", '"use strict";' + prelude + parts.join("\n\n") + "\nreturn { " + names.join(", ") + " };")(env);
}
const fakePrefs = (kept = {}) => ({ kept, get: (k, d) => (k in kept ? kept[k] : d), set: (k, v) => { kept[k] = v; } });
const GB = 1024 ** 3;
const MODES = [
  { name: "qwen4:everyday", title: "Qwen4 \u00b7 Everyday", label: "Everyday", role: "everyday", thinking: true, think: false,
    levels: ["low", "high", "max"], level: "low", ctx: 128000, keep: 30 },
  { name: "qwen4:coder", title: "Qwen4 \u00b7 Coder", label: "Coder", role: "coder", thinking: true, think: true,
    levels: ["low", "high", "max"], level: "high", ctx: 128000, keep: 30 },
  { name: "qwen4:thinker", title: "Qwen4 \u00b7 Big thinker", label: "Big thinker", role: "thinker", thinking: true, think: true,
    levels: ["low", "high", "max"], level: "max", ctx: 128000, keep: 30 }];
const TITLES = Object.fromEntries(MODES.map((m) => [m.name, m.title]));
// The reply as the server streams it: one JSON line each.
function streamed(lines) {
  const data = new TextEncoder().encode(lines.map((l) => JSON.stringify(l) + "\n").join(""));
  let sent = false;
  return { ok: true, status: 200, headers: { get: () => null },
    body: { getReader: () => ({ read: async () => (sent ? { done: true } : ((sent = true), { value: data, done: false })) }) } };
}
function streamPage(answer, o = {}) {
  const asked = [];
  const env = { state: Object.assign({ models: MODES, think: true }, o.state), prefs: fakePrefs(o.prefs), asked,
    spoken: [], fetch: async (url, opts) => { asked.push(JSON.parse(opts.body)); return answer(); } };
  const page = lift(["thinkOn", "thoughts", "keepThinking", "streamReply"], `
    const { state, prefs } = env;
    const fetch = (url, opts) => env.fetch(url, opts);
    const replyBody = (chat, tools) => ({ model: chat.model, messages: [], tools });
    const modelInfo = (name) => state.models.find((m) => m.name === name);
    const effortOf = () => "";
    const nearEnd = () => true, scrollToEnd = () => {}, requestAnimationFrame = (f) => f();
    const speaker = { feed: (text) => env.spoken.push(text), stop: () => env.spoken.push("<stop>"), begin: () => env.spoken.push("<begin>") };
  `, env);
  return Object.assign(page, env);
}
const say = (content, more) => ({ message: Object.assign({ role: "assistant", content }, more), done: false });
const DONE = { message: { role: "assistant", content: "" }, done: true, done_reason: "stop", prompt_eval_count: 900,
  eval_count: 30, eval_duration: 150000000 };

test("043: a restart line clears the half answer and marks it", async () => {
  const p = streamPage(() => streamed([say("half ", { thinking: "hm" }),
    { message: { role: "assistant", content: "", tool_calls: [{ function: { name: "read_file", arguments: { path: "a" } } }] }, done: false },
    { restart: true }, say("whole"), DONE]));
  const msg = { role: "assistant", content: "", model: "qwen4:coder" };
  const out = await p.streamReply({ id: "c", model: "qwen4:coder", messages: [] }, msg, { render() {} }, undefined, false);
  assert.equal(out.failed, null);
  assert.equal(msg.content, "whole");
  assert.equal(msg.restarted, true);
  assert.equal(msg.thinking, undefined, "the new try begins its own thinking");
  assert.deepEqual(msg.earlier, ["hm"], "43.4: what the lost try thought stays readable");
  assert.equal(msg.tool_calls, undefined, "a step asked for in the lost try is not run");
  assert.equal(out.used, 930);
  assert.ok(p.spoken.includes("<stop>"), "reading aloud starts again too");
});

test("043: an answer without a restart is not marked", async () => {
  const p = streamPage(() => streamed([say("fine"), DONE]));
  const msg = { role: "assistant", content: "", model: "qwen4:coder" };
  await p.streamReply({ id: "c", model: "qwen4:coder", messages: [] }, msg, { render() {} }, undefined, false);
  assert.equal(msg.content, "fine");
  assert.equal("restarted" in msg, false);
});

test("043: an error line of the engine keeps its code", async () => {
  const p = streamPage(() => streamed([say("half "), { restart: true },
    { error: "The engine stopped twice on this request. Try again in a moment.", code: "engine_froze" }]));
  const msg = { role: "assistant", content: "", model: "qwen4:coder" };
  const out = await p.streamReply({ id: "c", model: "qwen4:coder", messages: [] }, msg, { render() {} }, undefined, false);
  assert.equal(out.failed.code, "engine_froze");
  assert.equal(out.failed.message, "The engine stopped twice on this request. Try again in a moment.");
});

test("043: a refusal before the answer keeps what the server said with it", async () => {
  const told = { error: "Only 3.0 GB of this PC's memory is free. The model needs more to start.", code: "low_memory",
    free_gb: 3, programs: [{ name: "Game", mem: 9 * GB }] };
  const p = streamPage(() => ({ ok: false, status: 503, json: async () => told }));
  const out = await p.streamReply({ id: "c", model: "qwen4:coder", messages: [] }, { content: "" }, { render() {} }, undefined, false);
  assert.equal(out.failed.code, "low_memory");
  assert.equal(out.failed.status, 503);
  assert.deepEqual(out.failed.told.programs, told.programs);
});

test("043: an engine_froze error is offered again", async () => {
  const froze = Object.assign(new Error("The engine stopped twice on this request. Try again in a moment."), { code: "engine_froze" });
  let n = 0;
  const p = makePage({ hooks: { streamReply: async (chat, msg) => {
    if (++n === 1) return { failed: froze, used: 0 };
    msg.content = "Second time lucky.";
    return { used: 0 };
  } } });
  const chat = { id: "c1", title: "t", model: "m", messages: [user("hi")] };
  p.state.chat = chat;
  p.startReply(chat);
  await until(() => !p.state.busy && p.renders.some((r) => r.error), "the error row");
  // the error row (with its Try again button) says the engine's own sentence, not "The model could not answer: ..."
  assert.equal(p.renders.find((r) => r.error).error, "The engine stopped twice on this request. Try again in a moment.");
  assert.equal(p.friendlyError(Object.assign(new Error("The model was unloaded before it finished."), { code: "engine_stopped" })),
    "The model was unloaded before it finished.");
  await p.regenerate();                               // Try again
  await until(() => !p.state.busy && n === 2, "the second try");
  assert.equal(chat.messages.at(-1).content, "Second time lucky.");
});

test("043: thinking follows the mode until the owner switches it", async () => {
  const p = streamPage(() => streamed([say("ok"), DONE]));
  const [everyday, coder] = MODES;
  assert.equal(p.thinkOn(everyday), false);           // Everyday answers at once
  assert.equal(p.thinkOn(coder), true);
  p.state.think = false;                              // the one switch of the other models is not theirs
  assert.equal(p.thinkOn(coder), true);
  assert.equal(p.thinkOn({ name: "gemma:12b", thinking: true }), false);
  p.state.think = true;
  assert.equal(p.thinkOn({ name: "gemma:12b", thinking: true }), true);
  assert.equal(p.thinkOn(undefined), true);
  p.prefs.set("think:qwen4:everyday", "1");           // the owner switched it on for Everyday
  assert.equal(p.thinkOn(everyday), true);
  p.prefs.set("think:qwen4:coder", "0");
  assert.equal(p.thinkOn(coder), false);
  assert.equal(p.thinkOn(MODES[2]), true);            // the Big thinker keeps its own
  // and that is what a reply sends
  await p.streamReply({ id: "c", model: "qwen4:coder", messages: [] }, { content: "" }, { render() {} }, undefined, false);
  assert.equal(p.asked.at(-1).think, false);
  await p.streamReply({ id: "c", model: "qwen4:thinker", messages: [] }, { content: "" }, { render() {} }, undefined, false);
  assert.equal(p.asked.at(-1).think, true);
});

function modelPage(state, kept) {
  const env = { state: Object.assign({ models: MODES, chat: null, pick: "", defaultModel: "qwen4:everyday", aliases: {},
    kind: "basalt", engineName: "Basalt", settings: {}, loaded: {}, onCard: {}, tooBig: [], waking: "", card: "",
    engine: "up", engineState: "stopped", engineNote: "", busy: false, phase: "" }, state),
    prefs: fakePrefs(kept), els: { status: {}, statusText: {} } };
  return Object.assign(lift(["modelInfo", "isCloud", "aliasOf", "modelLabel", "currentModel", "leaveOlderModel",
    "unreachableText", "renderStatus"], `
    const { state, prefs, els } = env;
    const isAuto = () => false;
  `, env), env);
}

test("043: a chat of the other engine takes the same mode", () => {
  const p = modelPage({ aliases: { "gemma:12b": "qwen4:everyday", "slim:latest": "qwen4:coder", "bonsai:27b": "qwen4:thinker" } },
    { model: "bonsai:27b" });
  assert.equal(p.currentModel(), "qwen4:thinker");    // the model saved for new chats keeps its part
  const chat = { id: "c", model: "slim:latest", messages: [] };
  assert.equal(p.leaveOlderModel(chat), null, "nothing to tell: it is the same part");
  assert.equal(chat.model, "qwen4:coder");
  p.state.chat = chat;
  assert.equal(p.currentModel(), "qwen4:coder");
  // a model of Ollama's that has no part: the owner is told, in words that fit
  const odd = { id: "d", model: "qwen-odd:35b", messages: [] };
  const told = p.leaveOlderModel(odd);
  assert.equal(odd.model, "qwen4:everyday");
  assert.ok(/qwen-odd:35b/.test(told.text) && /Basalt/.test(told.text), told.text);
  assert.ok(!/no longer on this PC/.test(told.text), told.text);
  // and back: with Ollama a chat written in a mode goes to the model with that part
  const back = modelPage({ kind: "ollama", engineName: "Ollama", defaultModel: "gemma:12b",
    models: [{ name: "gemma:12b", label: "Everyday", role: "everyday" }, { name: "slim:latest", label: "Coder", role: "coder" }],
    aliases: { "qwen4:everyday": "gemma:12b", "qwen4:coder": "slim:latest" } });
  const old = { id: "e", model: "qwen4:coder", messages: [] };
  assert.equal(back.leaveOlderModel(old), null);
  assert.equal(old.model, "slim:latest");
  const gone = { id: "f", model: "llama-gone:1b", messages: [] };
  assert.ok(/no longer on this PC/.test(back.leaveOlderModel(gone).text), "as before with Ollama");
});

test("043: the status says Starting the model while it loads", () => {
  const p = modelPage({ engineState: "starting", enginePercent: 40 });
  p.renderStatus();
  assert.equal(p.els.statusText.textContent, "Starting the model");
  assert.ok(/15 seconds/.test(p.els.status.title), p.els.status.title);
  assert.ok(/busy/.test(p.els.status.className));
  p.state.engineState = "ready";
  p.state.loaded = { "qwen4:everyday": 128000, "qwen4:coder": 128000, "qwen4:thinker": 128000 };
  p.state.onCard = { "qwen4:everyday": 100, "qwen4:coder": 100, "qwen4:thinker": 100 };
  p.renderStatus();
  assert.equal(p.els.statusText.textContent, "Ready");
  p.state.engineState = "stopped"; p.state.loaded = {};
  p.renderStatus();
  assert.equal(p.els.statusText.textContent, "Resting");
  assert.ok(/30 minutes/.test(p.els.status.title), p.els.status.title);
});

test("043: the engine's name is said in the texts", () => {
  const p = modelPage({ engine: "down", engineNote: "Basalt was not found in D:/engines/basalt." });
  p.renderStatus();
  assert.equal(p.els.statusText.textContent, "Basalt is not running");
  assert.ok(/Basalt was not found/.test(p.els.status.title));
  assert.ok(!/Ollama/.test(p.els.statusText.textContent + p.els.status.title), p.els.status.title);
  const o = modelPage({ kind: "ollama", engineName: "Ollama", engine: "down", models: [] });
  o.renderStatus();
  assert.equal(o.els.statusText.textContent, "Ollama is not running");
  o.state.engine = "starting";
  o.renderStatus();
  assert.equal(o.els.statusText.textContent, "Starting Ollama");
  // a reply that could not start: the server's own sentence for Basalt, the old one for Ollama
  const page = makePage();
  assert.equal(page.friendlyError(Object.assign(new Error("Basalt did not finish starting in three minutes."),
    { status: 502, code: "engine_down" })), "Basalt did not finish starting in three minutes.");
  assert.ok(/^Ollama is not running/.test(page.friendlyError(Object.assign(new Error("x"), { status: 502, code: "ollama_unreachable" }))));
});

const lowMemory = () => Object.assign(new Error("Only 3.0 GB of this PC's memory is free. The model needs more to start."),
  { status: 503, code: "low_memory", told: { free_gb: 3, programs: [{ name: "Game", mem: 9 * GB },
    { name: "Browser", mem: 4.5 * GB }, { name: "Small", mem: 0.4 * GB }] } });

test("043: low memory offers Start anyway", async () => {
  let n = 0;
  const asked = [];
  const p = makePage({ hooks: {
    api: async (path, opts) => { asked.push([path, opts.method, opts.body]); return { ok: true, state: "starting" }; },
    streamReply: async (chat, msg) => {
      if (++n === 1) return { failed: lowMemory(), used: 0 };
      msg.content = "Here I am.";
      return { used: 0 };
    } } });
  p.state.kind = "basalt";
  const chat = { id: "c1", title: "t", model: "m", messages: [user("hi")] };
  p.state.chat = chat;
  p.startReply(chat);
  await until(() => !p.state.busy && p.notices.length, "the note");
  const note = p.notices.at(-1);
  assert.ok(/Only 3\.0 GB/.test(note) && /Game \(9\.0 GB\), Browser \(4\.5 GB\), Small \(0\.4 GB\)/.test(note), note);
  const action = p.noticeActions.at(-1);
  assert.equal(action.label, "Start anyway");
  await action.run();
  assert.deepEqual(asked.find(([path]) => path === "/api/engine/start"), ["/api/engine/start", "POST", { force: true }]);
  await until(() => !p.state.busy && n === 2, "the message is asked again");
  assert.equal(chat.messages.at(-1).content, "Here I am.");
  // on the phone the model cannot be started against the warning: no button
  const phone = makePage({ hooks: { streamReply: async () => ({ failed: lowMemory(), used: 0 }) } });
  phone.state.kind = "basalt";
  phone.state.settings.remote = true;
  phone.state.chat = { id: "c2", title: "t", model: "m", messages: [user("hi")] };
  phone.startReply(phone.state.chat);
  await until(() => !phone.state.busy && phone.notices.length, "the note on the phone");
  assert.equal(phone.noticeActions.length, 0);
  assert.ok(/at the PC/.test(phone.notices.at(-1)), phone.notices.at(-1));
});

test("043: not set up offers Use Ollama for now", async () => {
  const asked = [];
  const p = makePage({ hooks: { api: async (path, opts) => { asked.push([path, opts.method, opts.body]); return { engine: "ollama" }; } } });
  p.els.notice = { dataset: {} };
  Object.assign(p.state, { kind: "basalt", engine: "down", engineNote: "The model file for Basalt was not found: D:/m.basalt." });
  p.engineNotice();
  p.engineNotice();                                   // said once, like the note about the graphics card
  assert.equal(p.notices.length, 1);
  assert.ok(/model file for Basalt was not found/.test(p.notices[0]), p.notices[0]);
  assert.equal(p.noticeActions[0].label, "Use Ollama for now");
  await p.noticeActions[0].run();
  assert.deepEqual(asked.find(([path]) => path === "/api/settings"), ["/api/settings", "PUT", { engine: "ollama" }]);
  assert.equal(p.state.settings.engine, "ollama");
  assert.ok(p.toasts.some((t) => /Ollama answers/.test(t)), p.toasts.join(" | "));
  // a start that fails when a message is sent offers the same
  const q = makePage({ hooks: { streamReply: async () => ({ used: 0, failed: Object.assign(
    new Error("Basalt stopped while it was starting. Its own words are in basalt.log."), { status: 502, code: "engine_down" }) }) } });
  q.state.kind = "basalt";
  q.state.chat = { id: "c1", title: "t", model: "m", messages: [user("hi")] };
  q.startReply(q.state.chat);
  await until(() => !q.state.busy && q.notices.length, "the note");
  assert.ok(/stopped while it was starting/.test(q.notices.at(-1)));
  assert.equal(q.noticeActions.at(-1).label, "Use Ollama for now");
  // with Ollama as the engine nothing of this is offered
  const o = makePage({ hooks: { streamReply: async () => ({ used: 0, failed: Object.assign(new Error("x"), { status: 502 }) }) } });
  o.state.chat = { id: "c1", title: "t", model: "m", messages: [user("hi")] };
  o.startReply(o.state.chat);
  await until(() => !o.state.busy && o.renders.some((r) => r.error), "the error row");
  assert.equal(o.notices.length, 0);
});

test("043: the model's name is shown as Qwen4 \u00b7 Coder", () => {
  const p = makePage();
  p.state.titles = TITLES;
  assert.equal(p.noteBy({ model: "qwen4:coder", secs: 12 }), "Note by Qwen4 \u00b7 Coder \u00b7 12 s");
  assert.equal(p.noteBy({ model: "slim:latest", secs: 12 }), "Note by slim \u00b7 12 s");   // Ollama's, as before
  const env = { state: { models: MODES, titles: TITLES } };
  const q = lift(["modelInfo", "modelLabel", "modeTitle", "answerMeta"], "const { state } = env;", env);
  assert.equal(q.answerMeta({ model: "qwen4:coder", speed: 204 }), "Qwen4 \u00b7 Coder \u00b7 204 tokens a second");
  assert.equal(q.answerMeta({ model: "qwen4:everyday" }), "Qwen4 \u00b7 Everyday");
  env.state.models = [{ name: "gemma:12b", label: "Everyday" }];                         // read later, with Ollama
  assert.equal(q.answerMeta({ model: "qwen4:thinker" }), "Qwen4 \u00b7 Big thinker");
  assert.equal(q.answerMeta({ model: "gemma:12b" }), "Everyday");
});

test("043: the Engine setting is changed at the PC and hides the note model with Basalt", async () => {
  const nodes = {};
  const env = { state: { settings: { engine: "basalt", note_model: "", night_tidy: true }, models: MODES },
    $: (id) => (nodes[id] = nodes[id] || new FakeNode("div")), FakeNode };
  const q = lift(["noteChoices", "fillAppSettings"], `
    const { state, $ } = env;
    const el = (tag, cls, text) => new env.FakeNode(tag, cls, text);
  `, env);
  q.fillAppSettings();
  assert.equal(nodes.enginePick.value, "basalt");
  assert.equal(nodes.enginePick.disabled, false);
  assert.equal(nodes.noteRow.hidden, true, "the one model writes its own notes");
  env.state.settings = { engine: "ollama", remote: true };
  q.fillAppSettings();
  assert.equal(nodes.enginePick.value, "ollama");
  assert.equal(nodes.enginePick.disabled, true, "changed at the PC only");
  assert.equal(nodes.noteRow.hidden, false);
  // changing it: saved, and the models are read again
  const asked = [];
  const p = makePage({ hooks: { api: async (path, opts) => { asked.push([path, opts.body]); return { engine: opts.body.engine }; } } });
  assert.equal(await p.changeEngine("ollama"), true);
  assert.deepEqual(asked, [["/api/settings", { engine: "ollama" }]]);
  p.state.busy = true;
  assert.equal(await p.changeEngine("basalt"), false);
  assert.ok(p.toasts.some((t) => /answer is finished/.test(t)), p.toasts.join(" | "));
  assert.equal(asked.length, 1);
});

test("043: the background panel names the one model once", () => {
  const env = { state: { models: MODES, titles: TITLES, kind: "basalt", onCard: {},
    loaded: { "qwen4:everyday": 128000, "qwen4:coder": 128000, "qwen4:thinker": 128000 } } };
  const q = lift(["modelInfo", "modelLabel", "modeTitle", "loadedRows"], "const { state } = env;", env);
  assert.deepEqual(q.loadedRows(), [["model", "Qwen4 is loaded. Every mode uses it."]]);
  env.state.loaded = {};
  assert.deepEqual(q.loadedRows(), []);
  Object.assign(env.state, { kind: "ollama", models: [{ name: "gemma:12b", label: "Everyday" }], loaded: { "gemma:12b": 16384, "odd:1b": 4096 },
    onCard: { "gemma:12b": 100, "odd:1b": 40 } });
  assert.deepEqual(q.loadedRows(), [["model", "Everyday is loaded, all on the graphics card"],
    ["model", "odd:1b is loaded, 40% on the graphics card, the rest on the processor"]]);
});

test("043: the whole page script parses (no name declared twice)", () => {
  const vm = require("node:vm");
  assert.doesNotThrow(() => new vm.Script(SRC, { filename: "app.js" }));
  assert.ok(/const PAGE_VERSION = "46\.2";/.test(SRC), "the page says version 46.2");
});

// ---- 046: Basalt froze twice on a message: Ollama answers it
const FROZE = () => Object.assign(new Error("The engine stopped twice on this request. Try again in a moment."), { code: "engine_froze" });
// `plays`: what each request does, in order. Keeps what each was asked as: [spare, what stood above it].
function freezing(plays, more) {
  const asked = [];
  const p = makePage({ hooks: Object.assign({ streamReply: async (chat, msg, view, signal, tools, spare) => {
    asked.push([!!spare, msg.earlier ? msg.earlier.slice() : null]);
    return Object.assign({ used: 0 }, plays[asked.length - 1](msg, chat));
  } }, more) });
  p.state.kind = "basalt";
  p.asked = asked;
  p.state.chat = { id: "c1", title: "t", model: "m", messages: [user("the task")] };
  p.startReply(p.state.chat);
  return p;
}
const froze = (msg) => { msg.earlier = ["first try"]; msg.thinking = "second try"; return { failed: FROZE() }; };
const answers = (text) => (msg) => { msg.content = text; };
const steps = (msg) => { msg.tool_calls = [{ name: "read_file", arguments: { path: String(Math.random()) } }]; };

test("046: after two freezes Ollama is asked, and the next message goes to Basalt again", async () => {
  const p = freezing([froze, answers("from Ollama"), answers("from Basalt")]);
  await until(() => !p.state.gen && !p.state.busy, "the reply");
  assert.deepEqual(p.asked, [[false, null], [true, ["first try", "second try"]]]);
  assert.deepEqual(contents(p.state.chat), ["the task", "from Ollama"]);
  assert.equal(p.state.chat.messages[1].spare, true);
  assert.equal(p.state.chat.model, "m", "the chat keeps its model");
  assert.ok(!p.renders.some((r) => r.error));
  p.els.input.value = "next";
  p.send();
  await until(() => !p.state.gen && !p.state.busy && p.streamed === 3, "the next reply");
  assert.equal(p.asked[2][0], false);
  assert.ok(!("spare" in p.state.chat.messages[3]));
});

test("046: the later steps of the same reply stay with Ollama", async () => {
  const p = freezing([steps, froze, steps, answers("done")], { access: true });
  await until(() => !p.state.gen && !p.state.busy, "the reply");
  assert.deepEqual(p.asked.map((a) => a[0]), [false, false, true, true]);
  assert.equal(p.state.chat.messages.at(-1).content, "done");
});

test("046: when Ollama cannot answer either, the reply ends as before and says why", async () => {
  const none = () => ({ failed: Object.assign(new Error("Ollama has no model for this part."), { code: "no_spare" }) });
  const p = freezing([froze, none]);
  await until(() => !p.state.gen && !p.state.busy, "the reply");
  assert.equal(p.streamed, 2);
  assert.equal(p.renders.find((r) => r.error).error,
    "The engine stopped twice on this request. Ollama could not answer it either: Ollama has no model for this part.");
  assert.deepEqual(p.state.chat.lost.texts, ["first try", "second try"], "the thinking is kept");
});

test("046: a chat too long for Ollama is not cut for it", async () => {
  const long = () => ({ failed: Object.assign(new Error("no room"), { code: "too_long", tokens: 90000, room: 65536, status: 413 }) });
  const p = freezing([froze, long]);
  await until(() => !p.state.gen && !p.state.busy, "the reply");
  assert.equal(p.streamed, 2);
  assert.match(p.renders.find((r) => r.error).error, /^The engine stopped twice .* too long for Ollama's model/);
  assert.ok(!p.paths.includes("/api/compact"));
  assert.ok(!p.state.chat.summary);
  assert.equal(p.roomFor("m"), 65536, "the room of Basalt's model is as it was");
});

test("046: too long for Ollama in the middle of the reply: Basalt takes the next step, once", async () => {
  const long = () => ({ failed: Object.assign(new Error("no room"), { code: "too_long", tokens: 90000, room: 60000, status: 413 }) });
  const p = freezing([froze, steps, long, froze], { access: true });
  await until(() => !p.state.gen && !p.state.busy, "the reply");
  assert.deepEqual(p.asked.map((a) => a[0]), [false, true, true, false]);
  assert.match(p.renders.find((r) => r.error).error, /^The engine stopped twice/);
});

test("046: with Ollama as the engine, or a cloud model, nothing changes", async () => {
  const p = makePage({ hooks: { streamReply: async () => ({ failed: FROZE(), used: 0 }) } });
  p.state.kind = "ollama";
  p.state.chat = { id: "c1", title: "t", model: "m", messages: [user("hi")] };
  p.startReply(p.state.chat);
  await until(() => !p.state.gen && !p.state.busy, "the reply");
  assert.equal(p.streamed, 1);
});

test("046: the request says it is for Ollama, and the answer is named after the model that wrote it", async () => {
  const p = streamPage(() => streamed([Object.assign({ model: "slim:latest" }, say("ok")), DONE]));
  const msg = { role: "assistant", content: "", model: "qwen4:coder" };
  await p.streamReply({ id: "c", model: "qwen4:coder", messages: [] }, msg, { render() {} }, undefined, true, true);
  assert.equal(p.asked[0].spare, true);
  assert.equal(p.asked[0].model, "qwen4:coder");
  assert.equal(msg.model, "slim:latest");
  const own = { role: "assistant", content: "", model: "qwen4:coder" };
  await p.streamReply({ id: "c", model: "qwen4:coder", messages: [] }, own, { render() {} }, undefined, true);
  assert.ok(!("spare" in p.asked[1]));
  assert.equal(own.model, "qwen4:coder");
});

// ---- 045: Send now stops the reply and sends the waiting message at once
// A model that writes until it is stopped; from the second reply on it answers.
function writesUntilStopped(words, then) {
  let n = 0;
  return async (chat, msg, view, signal) => {
    if (++n > 1) { if (then) then(chat, msg); msg.content = "reply " + n; return { used: 0 }; }
    Object.assign(msg, words);
    await new Promise((go) => signal.addEventListener("abort", go, { once: true }));
    return { used: 0, aborted: true };
  };
}
function working(words, then, hooks) {
  const p = makePage({ hooks: Object.assign({ streamReply: writesUntilStopped(words, then) }, hooks) });
  p.state.chat = { id: "c1", title: "t", model: "m", messages: [user("the task")] };
  p.startReply(p.state.chat);
  return p;
}
const settled = (p, n) => until(() => !p.state.gen && !p.state.busy && p.streamed === n, n + " replies");

test("045: Send now stops the answer, keeps its words and sends the message at once", async () => {
  let asked = null;
  const p = working({ content: "half an ans" }, (chat) => { asked = chat.messages.map((m) => p.wire(m).content); });
  await until(() => p.streamed === 1, "the first reply");
  p.els.input.value = "use blue";
  assert.equal(p.sendNow(), true);
  await settled(p, 2);
  assert.deepEqual(contents(p.state.chat), ["the task", "half an ans", "use blue", "reply 2"]);
  assert.equal(p.state.chat.messages[1].stopped, true);
  assert.equal(p.state.chat.messages[2].mid, true, "the task goes on");
  assert.match(asked[2], /^\[Written while you were working\..*\]\nuse blue$/);
  assert.equal(p.queued.length, 0);
  assert.equal(p.els.input.value, "");
});

test("045: Send now on a waiting message takes the other waiting ones along, not the words in the box", async () => {
  const p = working({ content: "half" });
  await until(() => p.streamed === 1, "the first reply");
  p.els.input.value = "one"; p.queueMessage();
  p.els.input.value = "two"; p.queueMessage();
  p.els.input.value = "still writing";
  p.interruptForQueued();
  p.interruptForQueued();  // a double click
  await settled(p, 2);
  assert.deepEqual(contents(p.state.chat), ["the task", "half", "one", "two", "reply 2"]);
  assert.equal(p.els.input.value, "still writing");
});

test("045: what the model had thought before Send now is kept with the next reply", async () => {
  const p = working({ thinking: "let me see" });
  await until(() => p.streamed === 1, "the first reply");
  p.els.input.value = "one"; p.queueMessage();
  p.els.input.value = "two"; p.sendNow();
  await settled(p, 2);
  assert.deepEqual(contents(p.state.chat), ["the task", "one", "two", "reply 2"]);
  assert.deepEqual(p.state.chat.messages[3].earlier, ["let me see"]);
});

test("045: Send now does not wait for the summary after the stopped reply", async () => {
  const server = summaries();
  const p = makePage({ room: SMALL_ROOM, hooks: { api: server.api, streamReply: writesUntilStopped({ content: "half" }) } });
  const chat = fullishChat();
  p.state.chat = chat;
  p.startReply(chat);
  await until(() => p.streamed === 1, "the first reply");
  p.els.input.value = "B";
  p.sendNow();
  await until(() => p.streamed === 2, "the second reply, with no summary answered");
  assert.equal(chat.messages[chat.messages.length - 2].content === "B" || contents(chat).includes("B"), true);
});

test("045: Send now during a step stops the step and sends the message", async () => {
  let n = 0, stopped = false;
  const p = makePage({ hooks: { access: true,
    streamReply: async (chat, msg) => {
      if (++n === 1) msg.tool_calls = [{ name: "run_command", arguments: {} }]; else msg.content = "done";
      return { used: 0 };
    },
    runTool: (chat, call, row, signal) => new Promise((go) => signal.addEventListener("abort", () => {
      stopped = true;
      go({ ok: false, cancelled: true, label: "Stopped", content: "The user stopped this step." });
    })) } });
  p.hooks.renderThread = () => [];
  p.state.chat = { id: "c1", title: "t", model: "m", messages: [user("the task")] };
  p.startReply(p.state.chat);
  await until(() => p.streamed === 1 && p.state.chat.messages.length === 2, "the step runs");
  await tick();
  p.els.input.value = "other file";
  p.sendNow();
  await settled(p, 2);
  assert.ok(stopped);
  assert.deepEqual(p.state.chat.messages.map((m) => m.role), ["user", "assistant", "tool", "user", "assistant"]);
  assert.equal(p.state.chat.messages[3].mid, true);
});

test("045: after a complete answer the message is an ordinary new one, and nothing waiting means nothing happens", async () => {
  const p = makePage();
  p.state.chat = { id: "c1", title: "t", model: "m", messages: [user("a"), bot("b")] };
  p.state.busy = true;
  p.interruptForQueued();
  assert.equal(p.sendNow(), false);
  assert.equal(p.streamed, 0);
  p.els.input.value = "c";
  p.queueMessage();
  p.state.busy = false;  // the reply ended by itself; its summary may still be under way
  p.interruptForQueued();
  await settled(p, 1);
  assert.deepEqual(contents(p.state.chat), ["a", "b", "c", "An answer."]);
  assert.ok(!p.state.chat.messages[2].mid);
});

test("045: a waiting message is drawn without redrawing the chat, so the answer being written stays in view", async () => {
  const p = working({ content: "half" });
  await until(() => p.streamed === 1, "the first reply");
  const before = p.renders.length;
  p.els.input.value = "one"; p.queueMessage();
  p.els.input.value = "two"; p.queueMessage();
  p.cancelQueued(p.queued[1]);
  assert.equal(p.renders.length, before, "the whole chat was drawn again");
  assert.equal(p.drawn, 3);
  p.interruptForQueued();
  assert.equal(p.drawn, 4);
  await settled(p, 2);
});

test("045: the waiting messages move to the end, each drawn once", () => {
  const kids = [], mine = { id: "c1" };
  const node = (text) => ({ text, classList: { add() {} }, append() {}, remove() { kids.splice(kids.indexOf(this), 1); } });
  const els = { messages: { append: (n) => kids.push(n), querySelectorAll: () => kids.filter((k) => k.waiting) } };
  const draw = new Function("env", "const { state, els, queued, userNode, el, cancelQueued, interruptForQueued, nearEnd, scrollToEnd } = env;"
    + grabFunction("drawQueued") + "\nreturn drawQueued;")({ state: { chat: mine }, els,
    queued: [{ chat: "c1", msg: "one" }, { chat: "c2", msg: "other" }, { chat: "c1", msg: "two" }],
    userNode: (m) => Object.assign(node(m), { waiting: true }), el: () => ({ append() {}, addEventListener() {} }),
    cancelQueued() {}, interruptForQueued() {}, nearEnd: () => true, scrollToEnd() {} });
  draw();
  kids.push(node("the answer being written"));
  draw();
  assert.deepEqual(kids.map((k) => k.text), ["the answer being written", "one", "two"]);
});

test("045: the box shows Send now only while it works and holds something", () => {
  const run = new Function("state", "els", "recorder", grabFunction("updateSend") + "\nupdateSend();");
  const shown = (busy, value, more = {}) => {
    const b = () => ({ setAttribute() {}, classList: { toggle() {}, remove() {} } });
    const els = { input: { value }, send: b(), sendText: {}, sendNow: { hidden: null } };
    run(Object.assign({ busy, pending: [], pendingFiles: [], pendingAnswer: null }, more), els, { active: !!more.rec });
    return !els.sendNow.hidden;
  };
  assert.equal(shown(true, "x"), true);
  assert.equal(shown(true, "", { pending: ["IMG"] }), true);
  assert.equal(shown(true, ""), false);
  assert.equal(shown(false, "x"), false);
  assert.equal(shown(true, "x", { pendingAnswer() {} }), false);
  assert.equal(shown(true, "x", { rec: true }), false);
});

// ---- 43.1: reading has its own moving mark, so it does not look like thinking
// A page element with just enough of a tree for the reply view: children, the last child, and leaving the parent.
class TreeNode {
  constructor(tag, cls, text) {
    Object.assign(this, { tag, className: cls || "", textContent: text == null ? "" : String(text), children: [], parent: null, hidden: false });
  }
  append(...kids) { for (const k of kids) { k.parent = this; this.children.push(k); } }
  prepend(...kids) { for (const k of kids) k.parent = this; this.children.unshift(...kids); }
  after(...kids) { for (const k of kids) k.parent = this.parent; const at = this.parent.children.indexOf(this); this.parent.children.splice(at + 1, 0, ...kids); }
  get lastChild() { return this.children[this.children.length - 1] || null; }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter((k) => k !== this); this.parent = null; }
  replaceChildren(...kids) { this.children = []; this.append(...kids); }
  removeAttribute() {} setAttribute() {} addEventListener() {}
}
const treeEl = (tag, cls, text) => new TreeNode(tag, cls, text);
const MARKS = ["dots", "readingMark", "stageMark"];

test("43.1: a stage that reads gets the lines, every other stage keeps the dots", () => {
  const q = lift(MARKS, "const { el } = env;", { el: treeEl });
  for (const text of ["Reading your message", "Reading what it found", "Reading server.ini", "Reading your message · 4 s"]) {
    const mark = q.stageMark(text);
    assert.equal(mark.className, "lines", text);
    assert.equal(mark.children.length, 3, "three lines of text");
  }
  for (const text of ["Thinking", "Writing the answer", "Working on it", "Starting the model. This takes about 15 seconds.",
    "Sending to the cloud model", "Already reading", "", undefined]) {
    const mark = q.stageMark(text);
    assert.equal(mark.className, "dots", String(text));
    assert.equal(mark.children.length, 3);
  }
});

test("43.1: the waiting line in the chat shows the lines while it reads and the dots while the model starts", () => {
  const env = { el: treeEl, state: { liveStage: "" } };
  const q = lift([...MARKS, "botView"], `const { el, state } = env; const views = new WeakMap(), voice = { speak: false };
    function renderPanel() {} const mostlyArabic = () => false; const markdown = (t) => el("div", "md", t);`, env);
  const waitingMark = (waitText) => {
    const view = q.botView({ role: "assistant", content: "" }, { live: true, waitText });
    const line = view.node.children[0].children[0];  // the article, its body, the waiting line
    assert.equal(line.className, "waiting");
    assert.ok(line.children[1].textContent.startsWith(waitText), "the words stay as they were");
    return line.children[0].className;
  };
  assert.equal(waitingMark("Reading your message"), "lines");
  assert.equal(waitingMark("Reading what it found"), "lines");
  assert.equal(waitingMark("Starting the model. This takes about 15 seconds."), "dots");
  assert.equal(env.state.liveStage, "Starting the model. This takes about 15 seconds.");
});

// ---- 43.2: an answer written after a start with little free memory says so, quietly, under it.
// "Slower" is what was measured (15 Dec 2026: about half the speed); it does not say that answers stop.
const LOW_NOTE = "Memory is low (15.4 GB free): answers are slower. Close programs you do not need.";
const low = (line, gb) => Object.assign(line, { low_free: gb });
const answer = async (lines) => {
  const p = streamPage(() => streamed(lines));
  const msg = { role: "assistant", content: "", model: "qwen4:coder" };
  const out = await p.streamReply({ id: "c", model: "qwen4:coder", messages: [] }, msg, { render() {} }, undefined, false);
  return { msg, out };
};

test("43.2: a line that says memory was low at the start marks the answer", async () => {
  const { msg, out } = await answer([low(say("fine "), 15.4), say("thanks"), DONE]);
  assert.equal(out.failed, null);
  assert.equal(msg.content, "fine thanks", "the line's own words are kept");
  assert.equal(msg.lowFree, 15.4);
});

test("43.2: an answer after a start with enough memory is not marked", async () => {
  const { msg } = await answer([say("fine"), DONE]);
  assert.equal("lowFree" in msg, false);
});

test("43.2: a restart takes the mark of the failed start away, and the new start says its own", async () => {
  const gone = await answer([low(say("half "), 15.4), { restart: true }, say("whole"), DONE]);
  assert.equal(gone.msg.content, "whole");
  assert.equal(gone.msg.restarted, true);
  assert.equal("lowFree" in gone.msg, false, "the engine that wrote this answer had enough");
  const again = await answer([low(say("half "), 15.4), { restart: true }, low(say("whole"), 16), DONE]);
  assert.equal(again.msg.lowFree, 16);
});

test("43.2: only a sensible number marks the answer", async () => {
  for (const odd of ["15.4", 0, -3, null, true, {}, NaN]) {
    const { msg } = await answer([low(say("fine"), odd), DONE]);
    assert.equal("lowFree" in msg, false, JSON.stringify(odd));
    assert.equal(msg.content, "fine");
  }
});

test("43.2: the note stands under the answer, after the note of a restart", () => {
  const env = { el: treeEl, state: { liveStage: "" } };
  const q = lift([...MARKS, "botView"], `const { el, state } = env; const views = new WeakMap(), voice = { speak: false };
    function renderPanel() {} const mostlyArabic = () => false; const markdown = (t) => el("div", "md", t);`, env);
  const notes = (m) => q.botView(Object.assign({ role: "assistant", content: "fine" }, m), { live: true }).node.children[0]
    .children.filter((c) => c.className === "note").map((c) => c.textContent);
  assert.deepEqual(notes({ lowFree: 15.4 }), [LOW_NOTE]);
  assert.deepEqual(notes({ lowFree: 15.4, restarted: true }), ["The engine restarted. Asked again.", LOW_NOTE]);
  assert.deepEqual(notes({ lowFree: 15 }), [LOW_NOTE.replace("15.4", "15")]);
  assert.deepEqual(notes({}), []);
  assert.deepEqual(notes({ restarted: true }), ["The engine restarted. Asked again."]);
});

test("43.2: the note is of the moment: it is not kept with the saved chat", () => {
  const server = fs.readFileSync(path.join(__dirname, "..", "server.py"), "utf8");
  assert.equal(/lowFree|low_free/.test(server), false, "the server neither reads nor saves it: it passes the engine's lines on");
});

// ---- 43.4: what the model thought in a try that stopped is kept (spec 043 FR-19)
const BEFORE = "How it reasoned before it stopped";

test("43.4: a restart keeps what the stopped try thought, the newest six tries", async () => {
  const { msg } = await answer([say("", { thinking: "first " }), say("", { thinking: "idea" }), { restart: true },
    say("", { thinking: "second idea" }), say("whole"), DONE]);
  assert.deepEqual(msg.earlier, ["first idea"]);
  assert.equal(msg.thinking, "second idea");
  assert.equal(msg.content, "whole");
  const none = await answer([say("half "), { restart: true }, say("whole"), DONE]);
  assert.equal("earlier" in none.msg, false, "a try that had not thought leaves nothing");
  const q = lift(["thoughts", "keepThinking"], "", {});
  const long = { thinking: "t7", earlier: ["t1", "t2", "t3", "t4", "t5", "t6"] };
  q.keepThinking(long);
  assert.deepEqual(long.earlier, ["t2", "t3", "t4", "t5", "t6", "t7"]);
  assert.equal("thinking" in long, false);
  assert.deepEqual(q.thoughts(["a", "", "  ", 7, null, "b"], " \n"), ["a", "b"], "only text counts");
  assert.deepEqual(q.thoughts(undefined, "now"), ["now"]);
  assert.deepEqual(q.thoughts("not a list"), []);
});

test("43.4: the reply shows each stopped try in a closed box above its own thinking", () => {
  const env = { el: treeEl, state: { liveStage: "" } };
  const q = lift([...MARKS, "earlierBox", "botView"], `const { el, state } = env; const views = new WeakMap(), voice = { speak: false };
    function renderPanel() {} const mostlyArabic = () => false; const markdown = (t) => el("div", "md", t);`, env);
  const view = q.botView({ role: "assistant", content: "fine", earlier: ["first try", "second try"] }, { live: true });
  view.render();
  const body = view.node.children[0];
  const past = body.children[0];
  assert.equal(past.className, "earlier");
  assert.deepEqual(past.children.map((b) => [b.tag, b.className, b.children[0].tag, b.children[0].textContent, !!b.open]),
    [["details", "thinking earlier", "summary", BEFORE, false], ["details", "thinking earlier", "summary", BEFORE, false]]);
  assert.deepEqual(past.children.map((b) => b.children[1].children[0].textContent), ["first try", "second try"]);
  assert.equal(body.children[1].textContent, "fine", "the answer comes after them");
  const first = past.children[0];
  first.open = true;  // the owner opened it while the answer is still being written
  view.render();
  assert.equal(body.children[0], past, "the boxes are kept between renders");
  assert.equal(past.children[0], first);
  assert.equal(first.open, true, "so an opened box stays open");
  assert.equal(body.children.filter((c) => c.className === "earlier").length, 1);
  const plain = q.botView({ role: "assistant", content: "fine" }, { live: true });
  plain.render();
  assert.equal(plain.node.children[0].children.some((c) => c.className === "earlier"), false);
});

test("43.4: a reply that ended without an answer leaves its thinking with the chat", () => {
  const q = lift(["thoughts", "keepLost", "takeLost"], "", {});
  const chat = { messages: [{ role: "user", content: "hi" }] };
  q.keepLost(chat, { role: "assistant", content: "", earlier: ["try one"], thinking: "try two" });
  assert.deepEqual(chat.lost, { n: 1, texts: ["try one", "try two"] });
  const quiet = { messages: [{ role: "user", content: "hi" }] };
  q.keepLost(quiet, { role: "assistant", content: "" });
  assert.equal("lost" in quiet, false, "nothing thought, nothing kept");
});

test("43.4: the next try of the same request takes that thinking along, a new message does not", () => {
  const q = lift(["thoughts", "keepLost", "takeLost"], "", {});
  const user = { role: "user", content: "hi" }, step = { role: "tool", tool_name: "read_file", content: "x" };
  const again = { messages: [user], lost: { n: 1, texts: ["a", "b"] } };  // Try again
  assert.deepEqual(q.takeLost(again), ["a", "b"]);
  assert.equal("lost" in again, false, "taken once");
  assert.equal(q.takeLost(again), null);
  const goOn = { messages: [user, step, { role: "user", mid: true, resume: true, content: "carry on" }], lost: { n: 2, texts: ["a"] } };
  assert.deepEqual(q.takeLost(goOn), ["a"], "Continue adds its note for the model");
  const over = { messages: [user], lost: { n: 3, texts: ["a"] } };  // Start over went back to the message
  assert.deepEqual(q.takeLost(over), ["a"]);
  const next = { messages: [user, { role: "user", content: "something else" }], lost: { n: 1, texts: ["a"] } };
  assert.equal(q.takeLost(next), null, "a new message is a new request");
  assert.equal("lost" in next, false);
  for (const odd of [{ n: 1 }, { n: "1", texts: ["a"] }, { n: 1, texts: [""] }, "x", null]) {
    assert.equal(q.takeLost({ messages: [user], lost: odd }), null, JSON.stringify(odd));
  }
});

test("43.4: the engine stopped twice: the thinking of both tries is kept, and Try again carries it into the answer", async () => {
  const froze = Object.assign(new Error("The engine stopped twice on this request. Try again in a moment."), { code: "engine_froze" });
  const began = [];
  let n = 0;
  const p = makePage({ hooks: { streamReply: async (chat, msg) => {
    began.push(msg.earlier ? msg.earlier.slice() : null);
    if (++n === 1) {  // as streamReply leaves it: the first try moved to `earlier` at the restart, the second froze too
      msg.earlier = ["first try"];
      msg.thinking = "second try";
      return { failed: froze, used: 0 };
    }
    msg.thinking = "third try";
    msg.content = "Third time lucky.";
    return { used: 0 };
  } } });
  const chat = { id: "c1", title: "t", model: "m", messages: [user("hi")] };
  p.state.chat = chat;
  p.startReply(chat);
  await until(() => !p.state.busy && p.renders.some((r) => r.error), "the error row");
  assert.deepEqual(chat.lost, { n: 1, texts: ["first try", "second try"] });
  assert.equal(chat.messages.length, 1, "no empty answer is added to the chat");
  assert.deepEqual(p.saves.at(-1).chat.lost, chat.lost, "saved with the chat");
  await p.regenerate();                               // Try again
  await until(() => !p.state.busy && n === 2, "the third try");
  assert.deepEqual(began, [null, ["first try", "second try"]]);
  const answer = chat.messages.at(-1);
  assert.equal(answer.content, "Third time lucky.");
  assert.deepEqual(answer.earlier, ["first try", "second try"]);
  assert.equal(answer.thinking, "third try");
  assert.equal("lost" in chat, false, "it lives with the answer now");
});

test("43.4: the kept thinking stands above the line that says the reply failed", () => {
  const q = lift(["earlierBox", "lostNode"], "const { el } = env; const markdown = (t) => el('div', 'md', t);", { el: treeEl });
  const node = q.lostNode(["try one", "try two"]);
  assert.equal(node.className, "msg bot inner");
  const boxes = node.children[0].children;
  assert.deepEqual(boxes.map((b) => [b.className, b.children[0].textContent, b.children[1].children[0].textContent]),
    [["thinking earlier", BEFORE, "try one"], ["thinking earlier", BEFORE, "try two"]]);
  const lost = SRC.indexOf("els.messages.append(lostNode(chat.lost.texts))");
  const retry = SRC.indexOf("els.messages.append(retryRow(");
  assert.ok(lost > 0 && lost < retry, "drawn before the retry row");
  assert.ok(/if \(!state\.busy && chat\.lost && chat\.lost\.n === n\) els\.messages\.append\(lostNode/.test(SRC),
    "only while it is about the newest request");
});

test("43.4: the reply loop keeps the thinking when no answer came and hands it to the next try", () => {
  const loop = SRC.slice(SRC.indexOf("async function generate(chat)"), SRC.indexOf("// ---- waking the model while the owner types"));
  assert.ok(/let carried = takeLost\(chat\);/.test(loop), "taken at the start of a reply");
  assert.ok(/if \(carried\) msg\.earlier = carried\.slice\(\);/.test(loop), "each try of this reply starts with it");
  assert.ok(/if \(msg\.content\) \{ chat\.messages\.push\(msg\); answered = true; \}\s*else keepLost\(chat, msg\);/.test(loop),
    "no answer: kept with the chat");
  assert.ok(/chat\.messages\.push\(msg\);\s*carried = null;/.test(loop), "a step that was kept carries it from then on");
  assert.equal(/earlier|lost/.test(SRC.slice(SRC.indexOf("function wire(m)"), SRC.indexOf("function wireAll("))), false,
    "none of it is sent to the model");
});

// ---- 43.3: the PC's free memory stands under the model's name in the sidebar (spec 043 FR-18)
test("43.3: the words of the memory line", () => {
  const q = lift(["memoryWords"], "", {});
  assert.equal(q.memoryWords({ gb: 21, at: "now", low: false }), "Memory: 21 GB free");
  assert.equal(q.memoryWords({ gb: 20.7, at: "start", low: false }), "Memory at start: 20.7 GB free");
  assert.equal(q.memoryWords({ gb: 15.4, at: "now", low: true }), "Memory: 15.4 GB free, slower answers");
  assert.equal(q.memoryWords({ gb: 15.4, at: "start", low: true }), "Memory at start: 15.4 GB free, slower answers");
  assert.equal(q.memoryWords(null), "");
  assert.equal(q.memoryWords(undefined), "");
});

test("43.3: only a sensible answer of the server becomes the memory line", () => {
  const q = lift(["freeOf"], "", {});
  assert.deepEqual(q.freeOf({ free: { gb: 21, at: "now", low: false } }), { gb: 21, at: "now", low: false });
  assert.deepEqual(q.freeOf({ free: { gb: 15.4, at: "start", low: true, more: 1 } }), { gb: 15.4, at: "start", low: true });
  assert.deepEqual(q.freeOf({ free: { gb: 9, at: "odd", low: "yes" } }), { gb: 9, at: "now", low: false });
  for (const odd of [{}, { free: null }, { free: "21" }, { free: { gb: "21" } }, { free: { gb: 0 } }, { free: { gb: -2 } },
    { free: { gb: NaN } }, { free: [] }]) {
    assert.equal(q.freeOf(odd), null, JSON.stringify(odd));
  }
});

test("43.3: the line shows under a mode of Basalt's model, and nowhere else", () => {
  const line = { textContent: "old", hidden: false, title: "old" };
  const env = { state: { kind: "basalt", free: { gb: 21, at: "now", low: false } }, els: { sideMem: line } };
  const q = lift(["memoryWords", "renderMemoryLine"], "const { state, els } = env;", env);
  q.renderMemoryLine({ name: "qwen4:everyday", title: "Qwen4 · Everyday" });
  assert.deepEqual([line.textContent, line.hidden, line.title], ["Memory: 21 GB free", false, ""]);
  env.state.free = { gb: 15.4, at: "start", low: true };
  q.renderMemoryLine({ name: "qwen4:coder" });
  assert.equal(line.textContent, "Memory at start: 15.4 GB free, slower answers");
  assert.equal(line.hidden, false);
  assert.ok(/Close programs you do not need/.test(line.title), line.title);
  q.renderMemoryLine({ name: "kimi:cloud", cloud: true });  // the cloud model does not use this PC's memory
  assert.deepEqual([line.textContent, line.hidden, line.title], ["", true, ""]);
  env.state.free = { gb: 21, at: "now", low: false };
  q.renderMemoryLine(null);  // no model chosen
  assert.equal(line.hidden, true);
  env.state.kind = "ollama";  // Ollama loads and frees its models itself
  q.renderMemoryLine({ name: "gemma:12b" });
  assert.equal(line.hidden, true);
  env.state.kind = "basalt"; env.state.free = null;  // an engine found running: its start is not known
  q.renderMemoryLine({ name: "qwen4:everyday" });
  assert.deepEqual([line.textContent, line.hidden], ["", true]);
});

test("43.3: the page reads the memory with the status and draws the line with the model's name", () => {
  assert.ok(/state\.free = freeOf\(s\);/.test(SRC), "read with every status");
  assert.ok(/renderMemoryLine\(info\);/.test(SRC), "drawn with the model's name");
  assert.ok(/sideMem: \$\("sideMem"\)/.test(SRC), "the page knows the line");
  const html = fs.readFileSync(path.join(__dirname, "..", "web", "index.html"), "utf8");
  assert.ok(/<div class="side-note" id="sideFoot">Runs on this PC<\/div>\s*<div class="side-note" id="sideMem" hidden><\/div>/.test(html),
    "a second quiet line right under the model's name, empty until there is something to say");
});

test("43.1: the bar above the message box shows the same mark as the stage it names", () => {
  const bar = treeEl("button");
  const env = { el: treeEl, els: { workingBar: bar, thread: {} }, state: { busy: true, phase: "working", liveStage: "Reading what it found" } };
  const q = lift([...MARKS, "renderWorking"], "const { el, els, state } = env; const atEnd = () => false; let busySince = Date.now();", env);
  q.renderWorking();
  assert.equal(bar.hidden, false);
  assert.equal(bar.children[0].className, "lines");
  assert.equal(bar.children[1].textContent, "Reading what it found");
  env.state.liveStage = "Thinking";
  q.renderWorking();
  assert.equal(bar.children[0].className, "dots");
  env.state.phase = "waiting";  // waiting for the owner: nothing is being read
  env.state.liveStage = "Reading what it found";
  q.renderWorking();
  assert.equal(bar.children[0].className, "dots");
});

test("43.1: a step and a row of the This chat panel take their mark from their own words", () => {
  assert.ok(/if \(r\.kind === "run"\) li\.append\(stageMark\(r\.text\)\);/.test(SRC), "a running row of the panel");
  assert.ok(/flag\.replaceChildren\(stageMark\(label\.textContent\), clock\);/.test(SRC), "a running step in the chat");
});

test("43.1: the lines are styled, sit where the dots sat and keep moving on a PC that asks for less motion", () => {
  const css = fs.readFileSync(path.join(path.dirname(process.env.APP_JS || path.join(__dirname, "..", "web", "app.js")), "app.css"), "utf8")
    .replace(/\r\n/g, "\n");
  assert.ok(/\n\.lines \{[^}]*flex-direction: column/.test(css), "three lines, one under the other");
  assert.ok(/\n\.lines i \{[^}]*animation: read /.test(css), "they light up in turn");
  assert.ok(/@keyframes read \{/.test(css));
  assert.ok(/\.working-bar \.dots, \.working-bar \.lines \{/.test(css), "the bar colours both marks alike");
  assert.ok(/\.cp-steps \.run \.lines \{/.test(css), "the panel has room for the lines");
  const calm = css.slice(css.indexOf("@media (prefers-reduced-motion: reduce) {\n  *, *::before"));
  const block = calm.slice(0, calm.indexOf("\n}\n"));
  assert.ok(/\.dots i \{ animation: wave [^}]*!important; \}/.test(block), "the dots still move");
  assert.ok(/\.lines i \{ animation: read [^}]*!important; \}/.test(block), "and so do the lines");
});

// ---- spec 044: what llmfit says fits this PC (Settings)
const FITS = ["FIT_USES", "FITS_UNREAD", "fitsOf", "pcWords", "fitWords", "fitRow", "fitsNote", "renderFits", "loadFits"];
const FIT_ROW = { name: "Qwen2.5-Coder-14B-Instruct-AWQ", by: "Alibaba", size: "14.8B", kind: "AWQ-4bit", needs_gb: 9.4,
  context: 8192, speed: 50, fit: "Good", where: "GPU", here: false };
const FIT_PC = { cpu: "AMD Ryzen 7 9800X3D", ram_gb: 31.1, gpu: "NVIDIA GeForce RTX 5070", vram_gb: 11.9 };
const fitAnswer = (more) => Object.assign({ found: true, error: "", at: 1, pc: FIT_PC,
  lists: { everyday: [Object.assign({}, FIT_ROW, { name: "Everyday-8B", by: "someone", here: true })], coder: [FIT_ROW], thinker: [] } }, more);
function fitsPage(o = {}) {
  const radios = ["everyday", "coder", "thinker"].map((value) => ({ value, checked: false }));
  const part = () => ({ textContent: "", hidden: false });
  const env = {
    el: treeEl, calls: [], answers: o.answers || [],
    state: Object.assign({ fits: null, fitsUse: "everyday", fitsBusy: false, kind: "basalt", settings: {} }, o.state),
    ui: { fits: { pc: part(), seg: { hidden: false, querySelectorAll: () => radios }, list: treeEl("div", "fits"), note: part(),
      again: { textContent: "", hidden: false, disabled: false } } },
    api: async (path, opts) => {
      env.calls.push([path, opts && opts.method ? opts.method : "GET"]);
      const next = env.answers.shift();
      if (next instanceof Error) throw next;
      return next;
    },
  };
  return Object.assign(env, { radios, q: lift(FITS, "const { el, state, ui, api } = env;", env) });
}
const fitTexts = (p) => p.ui.fits.list.children.map((k) => k.className + ": " + (k.children.length ? k.children[0].children[0].textContent : k.textContent));

test("044: only a sensible answer of the server becomes the list", () => {
  const { q } = fitsPage();
  const row = { name: "Qwen2.5-Coder-14B-Instruct-AWQ", by: "Alibaba", size: "14.8B", kind: "AWQ-4bit", needs: 9.4, context: 8192, speed: 50, here: false };
  assert.deepEqual(q.fitsOf(fitAnswer()), { found: true, error: "", pc: { cpu: "AMD Ryzen 7 9800X3D", ram: 31.1, gpu: "NVIDIA GeForce RTX 5070", vram: 11.9 },
    lists: { everyday: [Object.assign({}, row, { name: "Everyday-8B", by: "someone", here: true })], coder: [row], thinker: [] } });
  assert.deepEqual(q.fitsOf({ found: false }), { found: false, error: "", pc: null, lists: { everyday: [], coder: [], thinker: [] } });
  assert.deepEqual(q.fitsOf({ found: true, error: "llmfit did not answer", pc: null, lists: {} }),
    { found: true, error: "llmfit did not answer", pc: null, lists: { everyday: [], coder: [], thinker: [] } });
  for (const odd of [null, undefined, "found", 7, [], true]) assert.equal(q.fitsOf(odd), null, JSON.stringify(odd));
  const many = Array.from({ length: 9 }, (_, i) => Object.assign({}, FIT_ROW, { name: "M" + i }));
  const got = q.fitsOf(fitAnswer({ pc: "a pc", lists: { coder: [null, "x", { by: "nobody" }, { name: 7 }, { name: "" },
    { name: "Odd", by: 3, size: null, kind: ["Q"], needs_gb: "9", context: -1, speed: NaN, here: "yes" }].concat(many), everyday: "none" } }));
  assert.equal(got.pc, null);
  assert.deepEqual(got.lists.everyday, []);
  assert.deepEqual(got.lists.coder.map((r) => r.name), ["Odd", "M0", "M1", "M2", "M3"], "rows without a name are left out, five at most");
  assert.deepEqual(got.lists.coder[0], { name: "Odd", by: "", size: "", kind: "", needs: null, context: null, speed: null, here: false });
  const part = q.fitsOf(fitAnswer({ lists: { everyday: null, coder: [FIT_ROW] } }));  // the call for Everyday failed
  assert.deepEqual([part.lists.everyday, part.lists.coder.length, part.lists.thinker], [null, 1, []], "a failed list is not an empty list");
});

test("044: the PC in one line", () => {
  const { q } = fitsPage();
  assert.equal(q.pcWords({ cpu: "AMD Ryzen 7 9800X3D", ram: 31.1, gpu: "NVIDIA GeForce RTX 5070", vram: 11.9 }),
    "AMD Ryzen 7 9800X3D · 31 GB memory · NVIDIA GeForce RTX 5070, 12 GB");
  assert.equal(q.pcWords({ cpu: "Some CPU", ram: 16, gpu: "", vram: null }), "Some CPU · 16 GB memory · no graphics card found");
  assert.equal(q.pcWords({ cpu: "", ram: null, gpu: "A card", vram: null }), "A card");
  assert.equal(q.pcWords(null), "");
});

test("044: the words of a row", () => {
  const { q } = fitsPage();
  assert.equal(q.fitWords({ size: "14.8B", kind: "AWQ-4bit", needs: 9.4, speed: 50, context: 8192 }),
    "14.8B · AWQ-4bit · needs 9.4 GB · about 50 tokens a second · for chats up to 8,192 tokens");
  assert.equal(q.fitWords({ size: "", kind: "Q8_0", needs: null, speed: null, context: null }), "Q8_0");
  assert.equal(q.fitWords({ size: "7.6B", kind: "", needs: 8.9, speed: null, context: 4096 }),
    "7.6B · needs 8.9 GB · for chats up to 4,096 tokens");
});

test("044: a row is the model's name, who uploaded it, and its facts, as plain text", () => {
  const { q } = fitsPage();
  const row = q.fitRow({ name: "<b>Coder</b>", by: "Alibaba", size: "14.8B", kind: "AWQ-4bit", needs: 9.4, speed: 50, context: 8192, here: true });
  assert.equal(row.className, "fit-row");
  const [head, facts] = row.children;
  assert.deepEqual(head.children.map((k) => [k.className, k.textContent]),
    [["fit-model", "<b>Coder</b>"], ["fit-by", "by Alibaba"], ["fit-here", "on this PC"]]);
  assert.deepEqual([facts.className, facts.textContent], ["fit-facts", q.fitWords({ size: "14.8B", kind: "AWQ-4bit", needs: 9.4, speed: 50, context: 8192 })]);
  const bare = q.fitRow({ name: "Plain", by: "", size: "", kind: "", needs: null, speed: null, context: null, here: false });
  assert.deepEqual(bare.children[0].children.map((k) => k.className), ["fit-model"], "no uploader, not on this PC");
});

test("044: the section shows the PC, one of three lists and the honest note", () => {
  const p = fitsPage();
  p.state.fits = p.q.fitsOf(fitAnswer());
  p.q.renderFits();
  const at = p.ui.fits;
  assert.equal(at.pc.textContent, "AMD Ryzen 7 9800X3D · 31 GB memory · NVIDIA GeForce RTX 5070, 12 GB");
  assert.deepEqual([at.pc.hidden, at.seg.hidden, at.note.hidden, at.again.hidden, at.again.disabled], [false, false, false, false, false]);
  assert.deepEqual(p.radios.map((r) => r.checked), [true, false, false]);
  assert.deepEqual(fitTexts(p), ["fit-row: Everyday-8B"]);
  assert.ok(/llmfit/.test(at.note.textContent) && /estimates, not measured on this PC/.test(at.note.textContent), at.note.textContent);
  assert.ok(/little-known/.test(at.note.textContent), "says what kind of list it is");
  assert.ok(/The model this app runs on Basalt is not in that list\.$/.test(at.note.textContent), at.note.textContent);
  assert.equal(at.again.textContent, "Check again");
  p.state.fitsUse = "coder";
  p.q.renderFits();
  assert.deepEqual(p.radios.map((r) => r.checked), [false, true, false]);
  assert.deepEqual(fitTexts(p), ["fit-row: Qwen2.5-Coder-14B-Instruct-AWQ"]);
  p.state.fitsUse = "thinker";
  p.q.renderFits();
  assert.deepEqual(fitTexts(p), ["fit-none: Nothing in llmfit's list fits."]);
  p.state.kind = "ollama";
  p.q.renderFits();
  assert.ok(!/Basalt/.test(at.note.textContent), "with Ollama the app's models may well be in the list");
});

test("044: without llmfit, after an error, while it asks, and from the phone", () => {
  const p = fitsPage(), at = p.ui.fits;
  p.state.fitsBusy = true;  // the first look: nothing to show yet
  p.q.renderFits();
  assert.deepEqual(fitTexts(p), ["fit-none: Asking llmfit. This takes about five seconds."]);
  assert.deepEqual([at.pc.hidden, at.seg.hidden, at.note.hidden, at.again.hidden], [true, true, true, true]);
  p.state.fitsBusy = false;
  p.state.fits = p.q.fitsOf({ found: false });
  p.q.renderFits();
  assert.ok(/^fit-none: llmfit is not on this PC\./.test(fitTexts(p)[0]) && /github\.com\/AlexsJones\/llmfit/.test(fitTexts(p)[0]), fitTexts(p)[0]);
  assert.deepEqual([at.pc.hidden, at.seg.hidden, at.note.hidden, at.again.hidden], [true, true, true, false], "Check again finds it once it is installed");
  p.state.fits = p.q.fitsOf({ found: true, error: "llmfit did not answer", pc: null, lists: {} });
  p.q.renderFits();
  assert.deepEqual(fitTexts(p), ["fit-none: llmfit did not answer."]);
  assert.deepEqual([at.seg.hidden, at.note.hidden, at.again.hidden], [true, true, false]);
  p.state.fits = p.q.fitsOf(fitAnswer({ lists: { everyday: null, coder: [FIT_ROW], thinker: [] } }));  // one call failed
  p.q.renderFits();
  assert.deepEqual(fitTexts(p), ["fit-none: llmfit did not answer."], "not: nothing fits");
  assert.deepEqual([at.pc.hidden, at.seg.hidden, at.note.hidden, at.again.hidden], [false, false, false, false], "the other lists stay");
  p.state.fitsUse = "coder";
  p.q.renderFits();
  assert.deepEqual(fitTexts(p), ["fit-row: Qwen2.5-Coder-14B-Instruct-AWQ"]);
  p.state.fitsUse = "everyday";
  p.state.fits = p.q.fitsOf(fitAnswer());
  p.state.fitsBusy = true;  // Check again was pressed: the list stays while llmfit is asked
  p.q.renderFits();
  assert.deepEqual(fitTexts(p), ["fit-row: Everyday-8B"]);
  assert.deepEqual([at.again.disabled, at.again.textContent], [true, "Asking llmfit…"]);
  p.state.fitsBusy = false;
  p.state.settings = { remote: true };  // on the phone: read only
  p.q.renderFits();
  assert.deepEqual([at.again.hidden, fitTexts(p).length], [true, 1]);
});

test("044: opening Settings reads the list; Check again asks llmfit anew", async () => {
  const p = fitsPage({ answers: [fitAnswer(), fitAnswer({ lists: { coder: [Object.assign({}, FIT_ROW, { name: "Newer-7B" })] } })] });
  await p.q.loadFits(false);
  assert.deepEqual(p.calls, [["/api/fits", "GET"]]);
  assert.deepEqual([p.state.fitsBusy, p.state.fits.found, fitTexts(p)], [false, true, ["fit-row: Everyday-8B"]]);
  p.state.fitsUse = "coder";
  await p.q.loadFits(true);
  assert.deepEqual(p.calls[1], ["/api/fits", "POST"]);
  assert.deepEqual(fitTexts(p), ["fit-row: Newer-7B"]);
  assert.ok(/fillAppSettings\(\);[^\n]*\n\s*loadFits\(false\);/.test(grabFunction("openSettings")), "asked when Settings opens, not when the page loads");
  assert.equal((SRC.match(/loadFits\(false\)/g) || []).length, 1, "and nowhere else");
  assert.ok(/ui\.fits\.again\.addEventListener\("click", \(\) => loadFits\(true\)\)/.test(SRC), "the button asks anew");
  assert.ok(/r\.addEventListener\("change", \(\) => \{ if \(r\.checked\) \{ state\.fitsUse = r\.value; renderFits\(\); \} \}\)/.test(SRC), "the switch shows the other list");
  assert.ok(/await changeEngine\(\$\("enginePick"\)\.value\);\s*fillAppSettings\(\);[^\n]*\n\s*renderFits\(\);/.test(SRC), "the note follows the engine when it is changed in Settings");
});

test("044: a look that is still running is not started twice, and a failed read says so", async () => {
  const p = fitsPage({ answers: [new Error("offline"), "not an answer"] });
  p.state.fitsBusy = true;
  await p.q.loadFits(false);
  assert.deepEqual(p.calls, [], "one look at a time");
  p.state.fitsBusy = false;
  await p.q.loadFits(false);
  assert.deepEqual(fitTexts(p), ["fit-none: The list could not be read."]);
  assert.deepEqual([p.state.fitsBusy, p.ui.fits.again.hidden], [false, false]);
  await p.q.loadFits(true);
  assert.deepEqual(fitTexts(p), ["fit-none: The list could not be read."], "an answer that is not a list is the same");
});

test("044: the section is in the Settings window, between the PC's settings and the shortcuts", () => {
  const html = fs.readFileSync(path.join(__dirname, "..", "web", "index.html"), "utf8");
  const at = (s) => html.indexOf(s);
  assert.ok(at('id="pcSetNote"') > 0 && at('id="pcSetNote"') < at(">What fits this PC</h3>") && at(">What fits this PC</h3>") < at(">Keyboard shortcuts</h3>"));
  for (const id of ["fitsPc", "fitsSeg", "fitsList", "fitsNote", "fitsAgain"]) assert.ok(at('id="' + id + '"') > at(">What fits this PC</h3>"), id);
  assert.deepEqual([...html.matchAll(/name="fitsUse" value="(\w+)"><span>([^<]+)</g)].map((m) => [m[1], m[2]]),
    [["everyday", "Everyday"], ["coder", "Coder"], ["thinker", "Big thinker"]]);
  assert.ok(/fits: \{ pc: \$\("fitsPc"\), seg: \$\("fitsSeg"\), list: \$\("fitsList"\), note: \$\("fitsNote"\), again: \$\("fitsAgain"\) \}/.test(SRC), "the page knows its parts");
  const css = fs.readFileSync(path.join(__dirname, "..", "web", "app.css"), "utf8");
  for (const cls of [".fit-row", ".fit-model", ".fit-by", ".fit-here", ".fit-facts", ".fit-none"]) assert.ok(css.includes(cls), cls);
});


// ---- 46.2: what is using the graphics card, a line in Settings
test("46.2: opening Settings reads what works on the graphics card and shows it as one line", async () => {
  const line = { textContent: "", hidden: true };
  const env = { calls: [], answers: [{ pc: { card_line: "Graphics card: 1.9 of 11.9 GB in use. Working on it now: Sunshine (game streaming), video encoding 12%." } },
    new Error("offline"), { pc: { card_line: "" } }],
    ui: { cardLine: line },
    api: async (p) => { env.calls.push(p); const a = env.answers.shift(); if (a instanceof Error) throw a; return a; } };
  const q = lift(["loadCardLine"], "const { ui, api } = env;", env);
  await q.loadCardLine();
  assert.deepEqual(env.calls, ["/api/background"]);
  assert.deepEqual([line.hidden, line.textContent], [false, "Graphics card: 1.9 of 11.9 GB in use. Working on it now: Sunshine (game streaming), video encoding 12%."]);
  await q.loadCardLine();
  assert.equal(line.hidden, true, "a failed read hides the line");
  await q.loadCardLine();
  assert.equal(line.hidden, true, "no card, no line");
  assert.ok(/loadFits\(false\);[^\n]*\n\s*loadCardLine\(\);/.test(grabFunction("openSettings")), "read when Settings opens");
  const html = fs.readFileSync(path.join(__dirname, "..", "web", "index.html"), "utf8");
  assert.ok(html.indexOf('id="enginePick"') < html.indexOf('id="cardLine"') && html.indexOf('id="cardLine"') < html.indexOf('id="pcSetNote"'),
    "under the engine");
});


(async () => {
  let failed = 0;
  for (const [name, run] of tests) {
    try {
      await run();
      console.log("ok   " + name);
    } catch (e) {
      failed++;
      console.log("FAIL " + name + "\n" + (e.stack || e));
    }
  }
  console.log(failed ? failed + " of " + tests.length + " failed" : tests.length + " passed");
  process.exit(failed ? 1 : 0);
})();
