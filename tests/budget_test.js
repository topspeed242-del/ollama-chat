/* Tests for web/budget.js (spec 021): how full a chat's memory is and what is taken out when it is full.
   Run by tests/test_budget.py, or directly:  node tests/budget_test.js */
"use strict";
const assert = require("node:assert/strict");
const path = require("node:path");
const B = require(path.join(__dirname, "..", "web", "budget.js"));

if (process.argv[2] === "constants") {  // for tests/test_budget.py: the numbers that must match server.py
  console.log(JSON.stringify({ TRIM_KEEP: B.TRIM_KEEP, TRIM_NOTE: B.TRIM_NOTE, CUT_ARG: B.CUT_ARG, CUT_MARK: B.CUT_MARK,
    CUT_SAMPLE: B.cutArgs({ command: "c".repeat(500), n: 3, list: ["s".repeat(300), "short"] }) }));
  process.exit(0);
}

const tests = [];
const test = (name, run) => tests.push([name, run]);

const user = (text, more) => Object.assign({ role: "user", content: text }, more);
const bot = (text, more) => Object.assign({ role: "assistant", content: text }, more);
// A step result of plain letters: 170 tokens for 1,000 characters.
const step = (chars, more) => Object.assign({ role: "tool", tool_name: "read_file", content: "x".repeat(chars), ok: true }, more);
// A step result as a file of records reads: numbers and punctuation, about 2.4 characters a token.
const RECORD = "suppliers record 0001: reference 12345, amount 1234 AED, checked by clerk 12.\n";
const records = (chars, more) => Object.assign({ role: "tool", tool_name: "read_file", ok: true,
  content: RECORD.repeat(Math.ceil(chars / RECORD.length)).slice(0, chars) }, more);
const gain = (m) => B.messageTokens(m) - B.trimmedTokens(m);  // what taking a result out frees
const BASE = 4000;

test("each kind of character has its own weight", () => {
  assert.equal(B.textTokens(""), 0);
  assert.equal(B.textTokens(null), 0);
  assert.equal(B.textTokens("hi"), 1);
  assert.equal(B.textTokens("a".repeat(1000)), 170);
  assert.equal(B.textTokens("É".repeat(1000)), 170);
  assert.equal(B.textTokens("7".repeat(1000)), 1150);
  assert.equal(B.textTokens(" ".repeat(1000)), 300);
  assert.equal(B.textTokens("\n".repeat(1000)), 1350);
  assert.equal(B.textTokens(",".repeat(1000)), 800);
  assert.equal(B.textTokens("ع".repeat(1000)), 360);
  assert.equal(B.textTokens("客".repeat(1000)), 620);
  assert.equal(B.textTokens("\u{1F600}".repeat(500)), 620);  // an emoji is two units
  assert.equal(B.textTokens("x".repeat(1000000)), 170000);    // a long text is read whole
});

test("the count stays close to what the models counted on 10 Dec 2026", () => {
  // Each text is the one that was measured (scratch script calib22.py); `real` is the highest of the three
  // models' counts. Never more than 3% under, so a request is not sent that the engine then refuses.
  const near = (text, real, over) => {
    const n = B.textTokens(text);
    assert.ok(n >= real * 0.97 && n <= real * over, n + " worked out, " + real + " counted");
  };
  const PROSE = "The review found that most late orders came from three branches during the evening rush. The team agreed to move "
    + "one agent from the morning shift to the evening, and to call each shop twenty minutes before its busiest hour. "
    + "Nobody expected the change to fix everything, but the first week already showed fewer complaints and shorter waits. ";
  near(PROSE.repeat(30).slice(0, 8000), 1485, 1.15);
  const ARABIC = "يعمل فريق خدمة العملاء على متابعة طلبات المتاجر كل يوم، ويراجع المشرف تقارير الأداء في نهاية كل أسبوع. "
    + "عندما يتأخر الطلب يتصل الموظف بالمتجر ليتأكد من حالة التحضير، ثم يخبر العميل بالوقت المتوقع للوصول. "
    + "نحتاج إلى خطة واضحة لتوزيع المناوبات حتى لا يبقى أي وقت بدون تغطية كافية، خصوصاً في عطلة نهاية الأسبوع. ";
  near(ARABIC.repeat(30).slice(0, 8000), 2709, 1.1);
  near((ARABIC + PROSE).repeat(15).slice(0, 8000), 2086, 1.1);
  const CHINESE = "客服团队每天跟进商店的订单，主管在每周末查看绩效报告。订单延迟时，员工会联系商店确认准备情况，然后告诉顾客预计到达的时间。"
    + "我们需要一个清晰的排班计划，保证每个时段都有足够的人手，尤其是在周末。";
  near(CHINESE.repeat(80).slice(0, 8000), 4560, 1.1);
  // In a table of numbers every digit, comma and line end was a token of its own: 8,000 for 8,000 characters.
  near("48213,7.50,99120,301,0.25,5512\n".repeat(300).slice(0, 8000), 8000, 1.15);
  // The old way (length / 3.5) said 2,286 for each of these.
});

test("a message counts its text, files, pictures, tool calls and time line", () => {
  assert.equal(B.messageTokens(user("a".repeat(1000))), 170 + B.FRAME);
  assert.equal(B.messageTokens(user("a".repeat(1000), { at: 1796928090000 })), 170 + B.FRAME + B.STAMP);
  assert.equal(B.messageTokens(user("hi", { images: ["x", "y"] })), 1 + B.FRAME + 1600);
  assert.equal(B.messageTokens(user("hi", { files: [{ name: "a", text: "b".repeat(10000) }] })), 1 + B.FRAME + 1700 + 20);
  const call = bot("", { tool_calls: [{ name: "read_file", arguments: { path: "C:\\a.txt" } }] });
  assert.ok(B.messageTokens(call) > B.FRAME + 20);
  assert.equal(B.messageTokens(step(10000)), 1700 + B.FRAME);
});

test("a result that was taken out counts as its first lines and the note", () => {
  assert.equal(B.trimmedTokens(step(10000)), 51 + B.NOTE_TOKENS);  // 300 letters, then the note
  assert.equal(B.messageTokens(step(10000, { trimmed: true })), 51 + B.NOTE_TOKENS);
  assert.equal(gain(step(10000)), 1700 + B.FRAME - 51 - B.NOTE_TOKENS);
  assert.ok(B.trimmedTokens(records(10000)) > B.trimmedTokens(step(10000)));  // numbers cost more to keep than letters
  // a result no longer than what would be kept plus the note is sent whole, so it counts whole
  const short = step(B.TRIM_KEEP + B.TRIM_NOTE, { trimmed: true });
  assert.equal(B.messageTokens(short), B.textTokens(short.content) + B.FRAME);
  assert.equal(B.messageTokens(step(35, { trimmed: true })), 6 + B.FRAME);
  assert.equal(B.messageTokens(step(B.TRIM_KEEP + B.TRIM_NOTE + 1, { trimmed: true })), 51 + B.NOTE_TOKENS);  // one more: cut
});

test("the summary decides where the model's messages begin", () => {
  const chat = { messages: [user("a"), bot("b"), user("c")] };
  assert.equal(B.summaryStart(chat), 0);
  chat.summary = { text: "- notes", upto: 2 };
  assert.equal(B.summaryStart(chat), 2);
  for (const bad of [{ text: "", upto: 2 }, { text: "x", upto: 0 }, { text: "x", upto: 3 }, { text: "x", upto: 1.5 }, "x", null]) {
    chat.summary = bad;
    assert.equal(B.summaryStart(chat), 0);
  }
});

test("without a count from the engine the fill is worked out from the text", () => {
  const chat = { messages: [user("a".repeat(10000)), bot("b".repeat(10000))] };
  assert.equal(B.rough(chat, BASE), BASE + 1712 + 1712);
  assert.equal(B.estimate(chat, BASE), B.rough(chat, BASE));
  chat.messages.push(user("c"));
  chat.summary = { text: "s".repeat(1000), upto: 2 };
  assert.equal(B.rough(chat, BASE), BASE + 170 + 60 + 13);  // the summarised messages no longer count
});

test("the engine's count is used, plus what was added since", () => {
  const chat = { messages: [user("q"), bot("a")], used: 9000, counted: 2 };
  assert.equal(B.estimate(chat, BASE), 9000);
  chat.messages.push(user("x".repeat(10000), { files: [{ name: "f", text: "y".repeat(10000) }] }));
  assert.equal(B.estimate(chat, BASE), 9000 + 1712 + 1720);
  delete chat.counted;  // an older chat: everything counts as covered
  assert.equal(B.estimate(chat, BASE), 9000);
  chat.counted = 99;    // more than there is (messages were removed for "Try again")
  assert.equal(B.estimate(chat, BASE), 9000);
  for (const bad of [0, -5, 1.5, "9000", null]) {
    chat.used = bad;
    assert.equal(B.estimate(chat, BASE), B.rough(chat, BASE));
  }
});

test("the newest third of the room is kept through a summary, from a message of the user", () => {
  const messages = [];
  for (let i = 0; i < 10; i++) messages.push(user("q".repeat(5000)), bot("a".repeat(5000)));  // 862 tokens each
  const chat = { messages };
  assert.equal(B.messageTokens(messages[0]), 862);
  assert.equal(B.pickKeep(chat, 16000), 14);  // 5,600 tokens are kept: six messages fit, and the sixth is the user's
  assert.equal(chat.messages[14].role, "user");
  assert.equal(B.pickKeep(chat, 14000), 16);  // 4,900: five fit, so the last four, from a message of the user
  assert.equal(B.pickKeep(chat, 1000000), -1);  // everything fits: nothing is old enough
  // the newest exchange alone is larger than a third: it is kept whole
  const big = { messages: [user("old"), bot("old"), user("read it"), bot("", { tool_calls: [] }), step(70000), bot("done")] };
  assert.equal(B.pickKeep(big, 16000), 2);
  assert.equal(B.pickKeep({ messages: [user("only"), bot("x".repeat(90000))] }, 16000), -1);
  // an earlier summary is the lower limit
  chat.summary = { text: "s", upto: 14 };
  assert.equal(B.pickKeep(chat, 16000), -1);
  chat.summary = { text: "s", upto: 4 };
  assert.equal(B.pickKeep(chat, 16000), 14);
});

test("what fills the memory: the app's parts, the summary and the messages", () => {
  const chat = { messages: [user("q".repeat(5000)), bot("a".repeat(5000))] };  // 862 tokens each
  const parts = { instructions: 2000, skills: 1500, rules: 300, notes: 0, memory: 700, tools: 3782 };
  assert.deepEqual(B.memoryParts(chat, 8322, parts), [
    ["Instructions", 2000], ["Skills list", 1500], ["Saved rules", 300], ["Step list and earlier parts", 700],
    ["Tool list", 3782], ["Messages", 1724]]);  // a part of 0 is left out
  // spec 041 (FR-10): a continued chat's handoff is a line of its own, after the instructions
  const withHandoff = B.memoryParts(chat, 8322, Object.assign({}, parts, { handoff: 950 }));
  assert.deepEqual(withHandoff.slice(0, 2), [["Instructions", 2000], ["Handoff from the earlier chat", 950]]);
  // not told the parts yet (a page opened before the newest answer): the app's part in one line
  assert.deepEqual(B.memoryParts(chat, 8322), [["The app's instructions and tools", 8322], ["Messages", 1724]]);
  // a summary: its own line, and only the messages after it
  const summed = { messages: [user("old"), bot("old"), user("q".repeat(5000))], summary: { text: "s".repeat(400), upto: 2 } };
  const rows = B.memoryParts(summed, 8322);
  assert.equal(rows[1][0], "Summary of the older part");
  assert.equal(rows[1][1], B.textTokens("s".repeat(400)) + 60);
  assert.deepEqual(rows[2], ["Messages", 862]);
  // the engine's count, when there is one, decides the messages' line
  const counted = { messages: chat.messages, used: 11000, counted: 2 };
  assert.deepEqual(B.memoryParts(counted, 8322).at(-1), ["Messages", 2678]);
});

test("the app's own part leaves less room for the kept messages (bug summary-keeps-too-much)", () => {
  // 13 Dec 2026: a Coder with 16,384 tokens of room; the app's instructions and tools took 8,322. Everything after
  // the summary fit in a third of the room, so nothing was summarised and the chat stayed over 70%.
  const messages = [];
  for (let i = 0; i < 4; i++) messages.push(user("q".repeat(5000)), bot("a".repeat(5000)));  // 862 tokens each
  const chat = { messages };
  assert.equal(B.pickKeep(chat, 16384), 2);           // no app part given: a third of the room, as before
  assert.equal(B.pickKeep(chat, 16384, 200), 2);      // a small app part changes nothing
  assert.equal(B.pickKeep(chat, 16384, 4300), 4);     // half the room less 4,300: four messages fit
  assert.equal(B.pickKeep(chat, 16384, 8322), 6);     // more than half the room: only the newest exchange stays
  // the case seen: a summary, then two short questions with long answers that all fit in a third of the room
  const seen = { summary: { text: "s", upto: 2 },
    messages: [user("old"), bot("old"), user("go"), bot("a".repeat(5779)), user("go"), bot("b".repeat(2901))] };
  assert.equal(B.pickKeep(seen, 16384), -1);
  assert.equal(B.pickKeep(seen, 16384, 8322), 4);     // the first exchange after the summary can now be summarised
});

test("results of earlier steps leave first, oldest first, the newest two stay", () => {
  const chat = { messages: [user("go"), bot(""), step(35000), bot(""), step(3500), bot(""), step(35000), bot(""), step(35000), bot("done")] };
  assert.equal(gain(step(35000)), 5866);
  assert.equal(gain(step(3500)), 511);
  const all = B.pickTrim(chat, 1e9);
  assert.deepEqual(all.indexes, [2, 4]);  // the two newest results (6 and 8) stay
  assert.equal(all.freed, 5866 + 511);
  assert.deepEqual(B.pickTrim(chat, 5000).indexes, [2]);  // enough after the first one
  assert.deepEqual(B.pickTrim(chat, 1e9, 1).indexes, [2, 4, 6]);
  assert.deepEqual(B.pickTrim(chat, 1e9, 0).indexes, [2, 4, 6, 8]);
  assert.deepEqual(B.pickTrim(chat, 0).indexes, []);
  chat.messages[4] = step(700);  // too small to be worth it
  assert.deepEqual(B.pickTrim(chat, 1e9).indexes, [2]);
  chat.summary = { text: "s", upto: 3 };  // what the summary covers is not touched
  assert.deepEqual(B.pickTrim(chat, 1e9).indexes, []);
});

test("taking results out marks them and lowers the engine's count", () => {
  const chat = { messages: [user("go"), bot(""), step(35000), bot(""), step(35000), bot(""), step(35000), bot(""), step(35000)],
    used: 30000, counted: 7 };
  assert.equal(B.estimate(chat, BASE), 30000 + 12 + 5962);
  assert.equal(B.trim(chat, 9000), 2);
  assert.deepEqual(chat.messages.map((m) => !!m.trimmed), [false, false, true, false, true, false, false, false, false]);
  assert.equal(chat.used, 30000 - 2 * 5866);
  assert.equal(chat.messages[2].content.length, 35000);  // the chat itself keeps the whole result
  assert.equal(B.trim(chat, 1e9), 0);  // only the newest two are left
  assert.equal(B.trim(chat, 1e9, 1), 1);  // index 6 was covered by the count
  assert.equal(chat.used, 30000 - 3 * 5866);
  assert.equal(B.trim(chat, 1e9, 0), 1);  // index 8 was added after the count: the count stays
  assert.equal(chat.used, 30000 - 3 * 5866);
  assert.equal(B.estimate(chat, BASE), chat.used + 12 + 51 + B.NOTE_TOKENS);
  assert.equal(B.trim(chat, -5), 0);
  const unmeasured = { messages: [user("go"), step(35000), step(35000), step(35000)] };
  assert.equal(B.trim(unmeasured, 1e9), 1);
  assert.equal(unmeasured.used, undefined);  // nothing to correct
});

test("a long tool loop: taking results out brings the next request back under the line", () => {
  // The Everyday model's room. The model reads files of records, 24,000 characters each (the most one read
  // gives): about 10,000 tokens a file, where length / 3.5 said 6,900.
  const room = 65536, base = 4300;
  const one = B.messageTokens(records(24000));
  assert.ok(one > 9500 && one < 11000, String(one));
  const chat = { messages: [user("compare the files")] };
  for (let i = 0; i < 4; i++) chat.messages.push(bot(""), records(24000));
  chat.used = 46000; chat.counted = 9;  // the engine's count after the fourth read
  assert.ok(B.estimate(chat, base) < room * B.BEFORE_SEND);
  chat.messages.push(bot(""), records(24000));
  assert.ok(B.estimate(chat, base) > room * B.BEFORE_SEND);  // the fifth read would not leave room for the answer
  assert.equal(B.trim(chat, B.estimate(chat, base) - room * B.TRIM_TO), 3);
  assert.ok(B.estimate(chat, base) <= room * B.TRIM_TO);
  assert.deepEqual(chat.messages.filter((m) => m.role === "tool").map((m) => !!m.trimmed), [true, true, true, false, false]);
});

test("what a reply leaves in the chat: its thinking is not carried into the next request", () => {
  // Measured 11 Dec 2026 on the three models: the engine counts thinking and answer together, and the next
  // request holds the answer only. One reply was counted as 76 + 968 tokens; the next request held 171.
  assert.equal(B.kept(1044, 968, ""), 1044);                       // no thinking: the engine's count as it is
  assert.equal(B.kept(1044, 968, undefined), 1044);
  assert.equal(B.kept(1044, 968, "a".repeat(1000)), 1044 - 170);   // the thinking, worked out from its text
  assert.equal(B.kept(1044, 968, "7".repeat(1000)), 1044 - 968);   // never more than the reply itself
  assert.equal(B.kept(1044, 0, "a".repeat(1000)), 1044);           // a reply the engine did not count
  // a thinking text as the Everyday model wrote it: numbers, colons and short lines
  const thought = "The train leaves at 09:40 and arrives at 13:05.\n- Total: 3 h 25 min = 205 min.\n- Stops: 3 x 12 = 36 min.\n".repeat(20);
  const off = B.textTokens(thought);
  assert.ok(off > thought.length / 4 && off < thought.length / 1.8, String(off));  // about 2.4 characters a token there
  assert.equal(B.kept(5000, 2000, thought), 5000 - off);
});

test("a request the engine refused: its count becomes the chat's fill, and the summary's reach follows", () => {
  // Measured 10 Dec 2026: eight pasted reports of 23,000 characters with short answers were 83,151 tokens in
  // a room of 65,536. The page had been told a fill of 5,000, so it sent the chat as it was.
  const room = 65536, base = 1057;
  const report = () => user(RECORD.repeat(300).slice(0, 23000), { at: 1 });
  const chat = { messages: [], used: 5000, counted: 16 };
  for (let i = 0; i < 8; i++) chat.messages.push(report(), bot("OK"));
  chat.messages.push(user("Just say hello.", { at: 2 }));
  assert.ok(B.estimate(chat, base) < room * B.BEFORE_SEND);          // so nothing was done before the request
  assert.equal(B.refused(chat, 83151, room, base, 0), true);         // the engine said the size
  assert.deepEqual([chat.used, chat.counted], [83151, 17]);
  assert.equal(B.estimate(chat, base), 83151);
  // what the summary keeps: the newest messages in about a third of the room, from a message of the user
  const keep = B.pickKeep(chat, room);
  assert.equal(keep, 12);                                             // the last two reports and the question stay
  chat.summary = { text: "- notes", upto: keep };
  chat.used = B.rough(chat, base); chat.counted = chat.messages.length;
  assert.ok(B.estimate(chat, base) < room * B.BEFORE_SEND, String(B.estimate(chat, base)));

  // a last round goes out without the tool list: what it left out is added back to the engine's count
  const last = { messages: [user("a"), bot("b")], used: 10, counted: 2 };
  assert.equal(B.refused(last, 70000, room, 4300, 3243), true);
  assert.equal(last.used, 73243);
  // a refusal without a number (one message larger than the room): the chat is taken as just over the room
  const blind = { messages: [user("a"), bot("b"), user("c")], used: 900, counted: 2 };
  assert.equal(B.refused(blind, 0, room, base, 0), false);
  assert.deepEqual([blind.used, blind.counted], [room + 1, 3]);
  const huge = { messages: [user("x".repeat(600000))] };            // worked out at more than the room: that stays
  assert.equal(B.refused(huge, undefined, room, base, 0), false);
  assert.ok(huge.used > 100000);
});

test("spec 029: a step's long arguments are cut with its result", () => {
  const command = "adb shell " + "x".repeat(1200);
  const chat = { messages: [user("go"),
    bot("", { tool_calls: [{ name: "run_command", arguments: { command, purpose: "look" } }, { name: "read_file", arguments: { path: "a" } }] }),
    step(4000, { tool_name: "run_command" }), step(4000), user("more"), bot("", { tool_calls: [{ name: "read_file", arguments: { path: "b" } }] }),
    step(4000), step(10), bot("done")] };
  assert.equal(B.callOf(chat.messages, 2).call.name, "run_command");
  assert.equal(B.callOf(chat.messages, 3).call.name, "read_file");
  assert.equal(B.callOf(chat.messages, 6).at, 5);
  const before = B.messageTokens(chat.messages[1]);
  assert.ok(B.trimGain(chat.messages, 2) > gain(chat.messages[2]));  // the command counts too
  assert.equal(B.trim(chat, 1, 2), 1);
  assert.equal(chat.messages[1].tool_calls[0].cut, true);
  assert.ok(!chat.messages[1].tool_calls[1].cut);
  assert.ok(B.messageTokens(chat.messages[1]) < before - 150);
  const short = B.cutArgs({ command, purpose: "look" });
  assert.equal(short.command, command.slice(0, B.CUT_ARG) + B.CUT_MARK);
  assert.equal(short.purpose, "look");
});

test("spec 039: what the app found in the chat's memory for a message is counted with it", () => {
  const plain = user("Which port does the server use?", { at: 1765000000000 });
  const found = "[From the app: found earlier in this chat]\nStep 1 (read_file):\n" + "x".repeat(1000);
  const withMemory = Object.assign({}, plain, { recalled: { text: found, count: 1 } });
  assert.equal(B.messageTokens(withMemory), B.messageTokens(plain) + B.textTokens(found) + 20);
});

test("spec 039: the model's newest notes never leave its memory; older ones can", () => {
  const notes = (chars) => step(chars, { tool_name: "keep_notes" });
  const chat = { messages: [user("task"), notes(2000), step(2000), notes(2000), step(2000), step(2000), step(2000)] };
  const { indexes } = B.pickTrim(chat, 100000, 2);
  assert.deepEqual(indexes, [1, 2, 4], "the older notes and the old results go; the newest notes (3) stay");
  B.trim(chat, 100000, 0);
  assert.ok(!chat.messages[3].trimmed);
  assert.ok(chat.messages[1].trimmed && chat.messages[6].trimmed);
});

// Spec 040: chapters. Each summary a new one replaces is kept, with the messages it covered.
const summarised = () => ({ messages: Array.from({ length: 50 }, (_, i) => user("m" + i)) });

test("a summary that is replaced is kept as a chapter", () => {
  const chat = summarised();
  B.keepChapter(chat);
  assert.equal(chat.chapters, undefined, "without a summary nothing changes");
  chat.summary = { text: "S1", upto: 10 };
  B.keepChapter(chat);
  assert.deepEqual(chat.chapters, [{ text: "S1", from: 0, upto: 10 }]);
  chat.summary = { text: "S2", upto: 25 };
  B.keepChapter(chat);
  assert.deepEqual(chat.chapters, [{ text: "S1", from: 0, upto: 10 }, { text: "S2", from: 10, upto: 25 }]);
});

test("a cut before the summary's end brings back the newest chapter before it", () => {
  const make = () => Object.assign(summarised(), { summary: { text: "S3", upto: 40 },
    chapters: [{ text: "S1", from: 0, upto: 10 }, { text: "S2", from: 10, upto: 25 }] });
  let chat = make();
  assert.equal(B.cutSummary(chat, 30), true);
  assert.deepEqual(chat.summary, { text: "S2", upto: 25 });
  assert.deepEqual(chat.chapters, [{ text: "S1", from: 0, upto: 10 }]);
  chat = make();
  assert.equal(B.cutSummary(chat, 5), true, "before every chapter's end: all of them go");
  assert.equal(chat.summary, undefined);
  assert.equal(chat.chapters, undefined);
  chat = make();
  assert.equal(B.cutSummary(chat, 50), false, "after the summary: nothing changes");
  assert.deepEqual(chat.summary, { text: "S3", upto: 40 });
  assert.equal(chat.chapters.length, 2);
  chat = make();
  assert.equal(B.cutSummary(chat, 40), false, "a cut at the summary's end keeps it");
  chat = { messages: [user("a")] };
  assert.equal(B.cutSummary(chat, 0), false, "a chat without a summary");
});

let failed = 0;
for (const [name, run] of tests) {
  try { run(); console.log("ok   " + name); } catch (e) { failed++; console.log("FAIL " + name + "\n" + (e.stack || e)); }
}
console.log(failed ? failed + " of " + tests.length + " failed" : tests.length + " passed");
process.exit(failed ? 1 : 0);
