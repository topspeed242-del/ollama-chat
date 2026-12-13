"""Tests for the chat's saved memory (chat_memory.py, spec 039) and how the server uses it.

Run from the app folder:  python -m unittest discover -s tests
The search model is stood in for by `fake_embed`: texts that share words get numbers that lie close together.
"""
import array
import hashlib
import math
import os
import secrets
import shutil
import sys
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402
import chat_memory as cm  # noqa: E402
import doc_search  # noqa: E402
import server  # noqa: E402

DIMS = 256


def fake_embed(texts):
    out = []
    for text in texts:
        v = [0.0] * DIMS
        for w in doc_search.words(text):
            v[int(hashlib.sha1(w.encode("utf-8")).hexdigest(), 16) % DIMS] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        out.append(array.array("f", (x / norm for x in v)))
    return out


def user(text, **more):
    return dict({"role": "user", "content": text}, **more)


def bot(text, calls=None):
    m = {"role": "assistant", "content": text}
    if calls:
        m["tool_calls"] = [{"name": name, "arguments": args} for name, args in calls]
    return m


def step(name, content, label="Done", **more):
    return dict({"role": "tool", "tool_name": name, "content": content, "label": label, "ok": True}, **more)


FILLER = "\n".join(f"line {i}: the stock list of the shop has rice, sugar, tea and flour in store" for i in range(60))
INI = "[server]\nhost = files.example.net\nport = 8443\ntimeout = 120\n" + FILLER
LOG = "Exit code: 0\nOutput:\n" + "\n".join(f"2026-12-01 10:{i:02d} INFO request served" for i in range(40)) \
      + "\n2026-12-01 10:41 ERROR disk quota exceeded on volume backup7\n" + FILLER


def long_chat():
    """A chat whose first two results left the model's memory; its newest one is still whole."""
    return {"title": "Server", "model": "m", "messages": [
        user("Read the server settings and the log"),
        bot("Reading both.", [("read_file", {"path": "C:/app/server.ini"}),
                              ("run_command", {"command": "Get-Content C:/app/server.log", "purpose": "Read the server log"})]),
        step("read_file", INI, "Read server.ini", trimmed=True),
        step("run_command", LOG, "Read the server log", trimmed=True),
        bot("The server listens on port 8443 of files.example.net. The log shows one error: the disk quota was "
            "exceeded on volume backup7 at 10:41 on 1 December 2026, and every other request was served."),
        user("Now look at the users file"),
        bot("", [("read_file", {"path": "C:/app/users.csv"})]),
        step("read_file", "name,role\nmona,admin\nsami,viewer\n" + FILLER, "Read users.csv"),
        bot("Two users: mona is an admin, sami a viewer."),
    ]}


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        os.makedirs(os.path.join(self.root, "chats", "deleted"))
        server.configure(8799, self.root)
        server.STORE.index = None
        server._sizes.clear()
        server._sizes["m"] = 5 * 1024 ** 3  # a model on this PC
        self.embed = mock.patch.object(doc_search, "embed", side_effect=fake_embed)
        self.embedded = self.embed.start()
        self.id = "chat0001"
        self.delay, cm.START_DELAY = cm.START_DELAY, 0  # the background run starts at once in tests
        # The fake search model counts hashed words: a passage that holds every word of a question scores 0.41 to
        # 0.45 with it, where bge-m3 gives 0.5 and more. The rule itself is measured with bge-m3 (see the spec).
        self.strong, cm.STRONG_MEANING = cm.STRONG_MEANING, 0.40

    def tearDown(self):
        self.embed.stop()
        for _ in range(100):  # a background run may still be writing
            if not cm._busy:
                break
            time.sleep(0.02)
        cm.START_DELAY, cm.STRONG_MEANING = self.delay, self.strong
        shutil.rmtree(self.root, ignore_errors=True)
        server._sizes.clear()
        server.configure(8770, server.APP_DIR)
        server.STORE.index = None

    def save(self, chat=None, index=True):
        chat = chat or long_chat()
        with mock.patch.object(cm, "start_index"):  # indexed here, in the test's own thread
            self.assertTrue(server.STORE.put(self.id, chat))
        if index:
            cm.index(self.id)
        return chat

    def texts_embedded(self):
        return [text for call in self.embedded.call_args_list for text in call.args[0]]


class PassageTests(Base):
    def test_every_piece_says_which_step_it_came_from_and_what_was_asked(self):
        self.save(index=False)
        ps = cm.passages(server.STORE.get(self.id))
        ini = [p for p in ps if p["step"] == 1]
        self.assertTrue(len(ini) > 1, "a long result is cut into pieces")
        self.assertTrue(all(p["hidden"] for p in ini))
        self.assertEqual(ini[0]["head"], "Step 1 (read_file: Read server.ini), asked: C:/app/server.ini")
        self.assertTrue(all(p["find"].startswith("read_file: C:/app/server.ini\n") for p in ini))
        log = [p for p in ps if p["step"] == 2]
        self.assertIn("asked: Read the server log | Get-Content C:/app/server.log", log[0]["head"])
        users = [p for p in ps if p["step"] == 3]
        self.assertTrue(users and not any(p["hidden"] for p in users), "the newest result is still in the model's memory")
        self.assertEqual({p["head"] for p in ps if p["n"] == 0}, {"The user's message"})
        self.assertTrue(all(len(p["text"]) <= 1000 for p in ps))

    def test_the_summarised_part_is_hidden_and_a_recall_step_is_not_kept_twice(self):
        chat = long_chat()
        for m in chat["messages"]:
            m.pop("trimmed", None)
        chat["messages"] += [bot("", [("recall", {"step": 1})]), step("recall", "Step 1 (read_file), as saved.\n" + INI, "Recalled step 1")]
        chat["summary"] = {"text": "The server settings and its log were read.", "upto": 5}
        self.save(chat, index=False)
        ps = cm.passages(server.STORE.get(self.id))
        self.assertTrue(all(p["hidden"] == (p["n"] < 5) for p in ps))
        self.assertFalse([p for p in ps if p["step"] == 4], "what recall gave back is a copy of step 1")
        self.assertTrue([p for p in ps if p["step"] == 3])

    def test_an_attached_document_is_part_of_the_chat(self):
        chat = {"title": "Doc", "model": "m", "messages": [
            user("What does it say?", files=[{"name": "lease.txt", "text": "The rent is 4,200 a month.", "cut": False}]),
            bot("The rent is 4,200 a month.")]}
        self.save(chat, index=False)
        heads = [p["head"] for p in cm.passages(server.STORE.get(self.id))]
        self.assertIn("Attached document lease.txt", heads)


class IndexTests(Base):
    def test_only_what_the_model_no_longer_sees_is_worked_out_and_only_once(self):
        chat = self.save(index=False)
        hidden = [p for p in cm.passages(server.STORE.get(self.id)) if p["hidden"]]
        self.assertEqual(cm.index(self.id), len(hidden))
        self.assertEqual(sorted(self.texts_embedded()), sorted(p["find"] for p in hidden))
        self.assertFalse(any("users.csv" in text for text in self.texts_embedded()))
        self.assertTrue(os.path.isfile(os.path.join(self.root, "memory", self.id + ".vec")))
        self.embedded.reset_mock()
        self.assertEqual(cm.index(self.id), 0)
        self.embedded.assert_not_called()
        # another result leaves the model's memory: only its pieces are new
        chat["messages"][7]["trimmed"] = True
        self.save(chat, index=False)
        new = cm.index(self.id)
        self.assertTrue(0 < new < len(hidden))
        self.assertTrue(all(text.startswith("read_file: C:/app/users.csv") for text in self.texts_embedded()))
        # after a restart the numbers are read from the disk, not worked out again
        self.embedded.reset_mock()
        cm._vectors.clear()
        self.assertEqual(cm.index(self.id), 0)
        self.assertEqual(len(cm._load(self.id)), len(hidden) + new)

    def test_a_chat_that_fits_its_models_room_costs_nothing(self):
        chat = long_chat()
        for m in chat["messages"]:
            m.pop("trimmed", None)
        with mock.patch.object(cm, "start_index") as started:
            server.STORE.put(self.id, chat)
        started.assert_not_called()
        self.assertEqual(cm.index(self.id), 0)
        self.embedded.assert_not_called()
        self.assertFalse(os.path.exists(os.path.join(self.root, "memory")))

    def test_saving_a_chat_with_a_hidden_part_starts_the_work_in_the_background(self):
        with mock.patch.object(cm, "start_index") as started:
            server.STORE.put(self.id, long_chat())
        started.assert_called_once_with(self.id)
        self.assertTrue(cm.start_index(self.id))
        for _ in range(200):
            if not cm._busy:
                break
            time.sleep(0.02)
        self.assertTrue(cm._load(self.id), "the background run worked the numbers out")

    def test_the_work_waits_while_a_model_is_writing_a_reply(self):
        self.save(index=False)
        busy = [True, True, False]
        cm.configure(lambda chat_id: server.STORE.get(chat_id), lambda: busy.pop(0) if busy else False)
        with mock.patch.object(cm.time, "sleep") as slept:
            cm.index(self.id, patient=True)
        self.assertEqual(slept.call_count, 2)
        self.assertTrue(cm._load(self.id))

    def test_a_batch_waits_while_a_question_is_turned_into_numbers(self):
        chat = self.save()
        # a question raises the count while it waits for its numbers, and lowers it after
        seen = []
        self.embedded.side_effect = lambda texts: seen.append(cm._asking) or fake_embed(texts)
        self.assertIsNotNone(cm.search(self.id, "disk quota backup7", hidden_only=True)[0]["meaning"])
        self.assertEqual((seen, cm._asking), ([1], 0))
        # while one is pending, the background run's next batch waits
        chat["messages"][7]["trimmed"] = True
        self.save(chat, index=False)
        self.embedded.reset_mock()
        before = []

        def question_done(_seconds):
            before.append(self.embedded.call_count)
            cm._asking -= 1

        with cm._lock:
            cm._asking += 1
        try:
            with mock.patch.object(cm.time, "sleep", side_effect=question_done) as slept:
                self.assertTrue(cm.index(self.id, patient=True) > 0)
        finally:
            with cm._lock:
                cm._asking = 0
        self.assertEqual(slept.call_count, 1)
        self.assertEqual(before, [0], "no batch was worked out while the question waited")

    def test_a_chat_deleted_while_it_is_worked_out_leaves_no_numbers(self):
        self.save(index=False)

        def deleted_meanwhile(texts):
            server.STORE.delete(self.id)
            return fake_embed(texts)

        self.embedded.side_effect = deleted_meanwhile
        cm.index(self.id)
        self.assertTrue(self.embedded.called)
        self.assertFalse(any(os.path.exists(p) for p in cm._paths(self.id)))
        self.assertNotIn(self.id, cm._vectors)

    def test_what_was_worked_out_is_kept_when_the_search_model_stops(self):
        chat = long_chat()
        chat["messages"][2]["content"] = INI * 8  # more than one batch
        self.save(chat, index=False)
        calls = []

        def twice(texts):
            calls.append(len(texts))
            if len(calls) > 1:
                raise t.ToolError("Ollama is not running")
            return fake_embed(texts)

        self.embedded.side_effect = twice
        with self.assertRaises(t.ToolError):
            cm.index(self.id)
        self.assertEqual(len(cm._load(self.id)), cm.BATCH)
        self.embedded.side_effect = fake_embed
        self.assertTrue(cm.index(self.id) > 0)  # the rest, the next time

    def test_a_deleted_chat_takes_its_numbers_with_it(self):
        self.save()
        paths = cm._paths(self.id)
        self.assertTrue(all(os.path.isfile(p) for p in paths))
        self.assertTrue(server.STORE.delete(self.id))
        self.assertFalse(any(os.path.exists(p) for p in paths))
        self.assertEqual(cm.search(self.id, "port"), [])

    def test_a_chat_id_that_is_no_id_reads_nothing(self):
        for bad in ("", "../settings", "CHAT0001", None, 7):
            self.assertEqual(cm.search(bad, "port"), [])
            self.assertEqual(cm.auto(bad, "which port does the server use?")["text"], "")
            self.assertFalse(cm.start_index(bad))


class SearchTests(Base):
    def test_a_question_finds_the_step_that_answers_it(self):
        self.save()
        best = cm.search(self.id, "what error was in the server log about the disk quota?", hidden_only=True)[0]
        self.assertEqual(best["step"], 2)
        self.assertIn("disk quota exceeded", best["text"])
        self.assertIsNotNone(best["meaning"])
        self.assertTrue(cm.fits(best))

    def test_without_the_search_model_the_rare_words_still_find_it(self):
        self.save()
        self.embedded.side_effect = t.ToolError("Ollama is not running")
        best = cm.search(self.id, "disk quota backup7", hidden_only=True)[0]
        self.assertIsNone(best["meaning"])
        self.assertIn("backup7", best["text"])
        self.assertTrue(cm.fits(best))

    def test_a_search_model_that_takes_too_long_is_not_waited_for(self):
        self.save()

        def slow(texts):
            time.sleep(0.5)
            return fake_embed(texts)

        self.embedded.side_effect = slow
        with mock.patch.object(cm, "QUERY_WAIT", 0.05):
            began = time.time()
            best = cm.search(self.id, "disk quota backup7", hidden_only=True)[0]
        self.assertLess(time.time() - began, 0.4)
        self.assertIsNone(best["meaning"])
        self.assertIn("backup7", best["text"])

    def test_passages_not_worked_out_yet_are_found_by_their_words(self):
        self.save(index=False)  # nothing worked out
        found = cm.search(self.id, "disk quota backup7", hidden_only=True)
        self.embedded.assert_not_called()
        self.assertIn("backup7", found[0]["text"])


# Judged by words alone on a chat of 15 passages, an item has to name what it needs (stop words no longer count):
# what a real search model makes of a vaguer line is measured live, see the spec.
HANDOVER = ["Put the server's host and port in the handover note",
            "Give the disk quota error from the log in the handover note"]
OPEN_SUMMARY = ("## Goal\nCheck the file server.\n## Done so far\n- Read server.ini and the server log\n## Still open\n"
                + "".join(f"- {item}\n" for item in HANDOVER) + "## How the user wants answers\nShort and plain.")


class AutoTests(Base):
    def ask(self, text, chat=None):
        """As the page does: the message is saved in the chat first, then what belongs to it is asked for."""
        chat = chat or server.STORE.get(self.id)
        chat["messages"].append(user(text))
        self.save(chat)
        return cm.auto(self.id, text)

    def summarised_chat(self, summary=OPEN_SUMMARY, more=()):
        """The chat after a summary: its first five messages are hidden by the summary, not by trimming."""
        chat = long_chat()
        for m in chat["messages"]:
            m.pop("trimmed", None)
        chat["messages"] += list(more)
        chat["summary"] = {"text": summary, "upto": 5}
        chat = self.save(chat)
        # The go-on tests judge by words: the fake search model's meaning of a long log piece stays low (0.2 to 0.4)
        # for any question, below what fits() asks of it. That the queries reach the search model is tested apart.
        self.embedded.side_effect = t.ToolError("Ollama is not running")
        return chat

    def assert_open_work_found(self, found):
        self.assertTrue(found["text"].startswith(cm.AUTO_HEAD))
        self.assertIn("port = 8443", found["text"])
        self.assertIn("ERROR disk quota exceeded on volume backup7", found["text"])
        self.assertTrue(1 <= found["count"] <= cm.GO_ON_PASSAGES)
        self.assertLessEqual(len(found["text"]), cm.AUTO_CHARS + 50)

    def test_what_belongs_to_the_message_comes_back_with_its_step(self):
        self.save()
        found = self.ask("which volume had the disk quota error in the log?")
        self.assertTrue(found["text"].startswith(cm.AUTO_HEAD))
        self.assertIn("ERROR disk quota exceeded on volume backup7", found["text"])
        self.assertIn("Step 2 (run_command: Read the server log)", found["text"])
        self.assertIn(2, found["steps"])
        self.assertTrue(1 <= found["count"] <= cm.AUTO_PASSAGES)
        self.assertLessEqual(len(found["text"]), cm.AUTO_CHARS + 50)

    def test_the_messages_own_words_do_not_count_once_it_is_saved(self):
        # measured 13 Dec 2026: words 1.0 and found without the message saved, 0.19 and nothing once the page had
        # saved it. With the search model, the fake one's meaning of the log piece (0.19) is below what fits() asks,
        # so there the words are what is checked; without it, the words alone find it.
        question = "remind me please which volume had the quota problem yesterday"
        self.save()
        self.ask(question)
        best = cm.search(self.id, question, hidden_only=True)[0]
        self.assertIsNotNone(best["meaning"])
        self.assertIn("ERROR disk quota exceeded on volume backup7", best["text"])
        self.assertEqual(round(best["words"], 6), 1.0)
        self.assertGreaterEqual(best["mass"], cm.STRONG_MASS)
        self.embedded.side_effect = t.ToolError("Ollama is not running")
        found = self.ask(question)
        self.assertIn("ERROR disk quota exceeded on volume backup7", found["text"])

    def test_a_name_of_the_question_is_enough(self):
        # round 2 (13 Dec 2026): "How big is archive13?" was one rare word (STRONG_MASS asks for two) and 0.46 by
        # meaning, so the line of the disk listing that answers it was not brought back.
        chat = long_chat()
        listing = "Exit code: 0\nOutput:\n" + "\n".join(f"D:\\shares\\dept{i % 20:02d}\\archive{i:02d}  {12 + i} GB"
                                                     for i in range(40))
        chat["messages"] += [user("Show the archive sizes"),
                             bot("", [("run_command", {"command": "Get-ChildItem D:\\shares", "purpose": "List the archives"})]),
                             step("run_command", listing, "List the archives", trimmed=True), bot("Listed.")]
        self.save(chat)
        self.embedded.side_effect = t.ToolError("Ollama is not running")
        found = self.ask("How big is archive13?")
        self.assertIn("archive13  25 GB", found["text"])
        self.assertEqual(found["steps"], [4])
        # A year is no name, though only the log's passages hold it here.
        named = [p for p in cm.search(self.id, "what was the best phone of 2026?", hidden_only=True) if p["named"]]
        self.assertEqual(named, [])
        self.assertEqual(self.ask("what was the best phone of 2026?")["text"], "")
        self.assertTrue([p for p in cm.search(self.id, "what is 8443 for?", hidden_only=True) if p["named"]],
                        "a port that few passages hold is a name")

    def test_a_reply_that_fits_brings_the_results_it_speaks_of(self):
        # round 2 (13 Dec 2026): "The log shows ... one backup error during the night" fitted "What was that problem
        # in the log again?"; the log's passage with the error line did not, and nothing came back.
        chat = long_chat()
        for m in chat["messages"]:
            m.pop("trimmed", None)
        chat["messages"][4]["content"] = "The night shift saw one problem in the log."
        chat["summary"] = {"text": "## Goal\nCheck the server.", "upto": 5}
        self.save(chat)
        self.embedded.side_effect = t.ToolError("Ollama is not running")
        found = self.ask("Which problem did the night shift see in the log?")
        self.assertIn("ERROR disk quota exceeded on volume backup7", found["text"])
        self.assertIn(2, found["steps"])
        self.assertNotIn("The night shift saw", found["text"], "a short reply itself is not brought back")
        self.assertLessEqual(found["count"], cm.FOLLOW_PASSAGES)

    def test_a_reply_is_about_the_results_before_it_and_a_message_about_the_steps_after_it(self):
        near = {p["n"]: p["near"] for p in cm.passages(long_chat()) if p["step"] == 0}
        self.assertEqual(near[4], [2, 1], "the reply after the settings and the log")
        self.assertEqual(near[0], [1, 2], "the owner's message: the steps of the reply to it")
        self.assertEqual(near[5], [3])
        self.assertEqual(near[8], [3])

    def test_a_message_with_nothing_to_look_for_brings_nothing(self):
        self.save()
        for text in ("continue", "yes do it", "thanks, great work", "ok go on", ""):
            self.assertEqual(self.ask(text), {"text": "", "steps": [], "count": 0}, text)
        self.assertFalse(cm.askable("continue"))
        self.assertTrue(cm.askable("backup7"), "a name alone is worth looking for")
        self.assertTrue(cm.askable("what was the port again?"))

    def test_a_message_about_something_else_brings_nothing(self):
        self.save()
        self.assertEqual(self.ask("write me a short poem about the sea at night")["text"], "")
        self.assertEqual(self.ask("what is the weather like in Dubai tomorrow?")["text"], "")

    def test_only_the_hidden_part_is_looked_in(self):
        question = "which role does the user mona have in the users file?"
        chat = self.save()
        self.embedded.side_effect = t.ToolError("Ollama is not running")  # judged by words, as in summarised_chat
        # step 3 answers it, but it is still whole in the model's memory: not looked in, not sent
        self.assertFalse([p for p in cm.search(self.id, question, hidden_only=True) if "mona,admin" in p["text"]])
        self.assertNotIn("mona,admin", self.ask(question)["text"])
        # once it has left the model's memory, the same message brings it back
        chat = server.STORE.get(self.id)
        chat["messages"][7]["trimmed"] = True
        self.embedded.side_effect = fake_embed
        self.save(chat)
        self.embedded.side_effect = t.ToolError("Ollama is not running")
        self.assertIn("mona,admin", self.ask(question)["text"])

    def test_what_an_earlier_message_brought_back_is_not_sent_again(self):
        self.save()
        first = self.ask("which volume had the disk quota error in the log?")
        self.assertIn("ERROR disk quota exceeded on volume backup7", first["text"])
        chat = server.STORE.get(self.id)
        chat["messages"][-1]["recalled"] = {"text": first["text"], "count": first["count"]}
        chat["messages"].append(bot("backup7."))
        self.save(chat)
        question = "and when was that disk quota error in the log?"
        again = self.ask(question)
        # the search finds the same passage for it again, and it is left out because the model still has it
        fitting = [p for p in cm.search(self.id, question, hidden_only=True) if cm.fits(p)]
        self.assertTrue([p for p in fitting if "ERROR disk quota exceeded on volume backup7" in p["text"]])
        self.assertNotIn("ERROR disk quota exceeded on volume backup7", again["text"])

    def test_go_on_brings_back_what_the_open_items_of_the_summary_need(self):
        self.summarised_chat()
        self.assertEqual(cm.open_items(server.STORE.get(self.id)), HANDOVER)
        self.assert_open_work_found(self.ask("continue"))

    def test_go_on_asks_the_search_model_once_for_all_its_queries(self):
        self.summarised_chat()
        self.embedded.side_effect = fake_embed
        self.embedded.reset_mock()
        self.ask("Continue with what is left to do.")  # the message itself and both open items
        self.assertEqual(self.embedded.call_count, 1)
        self.assertEqual(self.embedded.call_args.args[0], ["Continue with what is left to do."] + HANDOVER)

    def test_go_on_works_from_the_notes_and_from_the_plan(self):
        notes = [bot("", [("keep_notes", {"notes": HANDOVER})]),
                 step("keep_notes", "These notes stay", "Notes: 2 kept", notes=["- " + n for n in HANDOVER])]
        self.summarised_chat("## Goal\nCheck the file server.", notes)
        self.assert_open_work_found(self.ask("Continue with what is left to do."))
        plan = [bot("", [("update_plan", {})]),
                step("update_plan", "The user sees your plan", "Plan: 1 of 2 done",
                     plan=[{"step": "Read server.ini and the server log", "status": "done"},
                           {"step": HANDOVER[1], "status": "todo"}, {"step": HANDOVER[0], "status": "now"}])]
        self.embedded.side_effect = fake_embed
        self.summarised_chat("## Goal\nCheck the file server.", plan)
        self.assertEqual(cm.open_items(server.STORE.get(self.id)), HANDOVER, "the step in hand first")
        self.assert_open_work_found(self.ask("ok, go on"))

    def test_go_on_in_arabic(self):
        self.summarised_chat()
        self.assert_open_work_found(self.ask("كمل"))

    def test_go_on_with_nothing_open_or_thanks_brings_nothing(self):
        self.summarised_chat()
        self.assertEqual(self.ask("thanks, great work")["text"], "")
        self.summarised_chat("## Goal\nCheck the file server.\n## Still open\n")
        self.assertEqual(self.ask("continue")["text"], "")

    def test_which_messages_ask_to_go_on(self):
        for text in ("continue", "Continue with what is left to do.", "ok, go on", "Yes please proceed",
                     "and now carry on", "what's next?", "What is left", "finish it", "go ahead", "كمل",
                     "طيب، تابع", "نعم أكمل"):
            self.assertTrue(cm.going_on(text), text)
        for text in ("thanks, great work", "continued fractions are fun", "what is the port?", "",
                     "continue " + "x" * 200):
            self.assertFalse(cm.going_on(text), text)

    def test_the_still_open_part_is_read_however_it_is_written(self):
        for summary in ("Goal: check it\nStill open:\n- write the note\n* ask the user\nDone so far: read it",
                        "**Goal**\ncheck it\n**Still open**\n1. write the note\n2. ask the user\n**Done so far**\nread",
                        "## Still open\n- write the note\n- ask the user\n- write the note\n## Files and links\n"
                        "- a.txt"):
            chat = {"messages": [], "summary": {"text": summary, "upto": 0}}
            self.assertEqual(cm.open_items(chat), ["write the note", "ask the user"], summary)


class RecallToolTests(Base):
    def recall(self, **args):
        return t.run_tool("recall", args, [], chat=self.id)

    def test_a_step_comes_back_whole_in_parts(self):
        chat = long_chat()
        chat["messages"][2]["content"] = INI + "\n" + "x" * 9000 + "\nlast line of the file"
        self.save(chat)
        first = self.recall(step=1)
        self.assertTrue(first["ok"])
        self.assertEqual(first["label"], "Recalled step 1, part 1 of 4")
        self.assertIn("port = 8443", first["content"])
        self.assertIn("Part 1 of 4; ask for part 2 to go on.", first["content"])
        last = self.recall(step="1", part=4)
        self.assertIn("last line of the file", last["content"])
        self.assertIn("Part 4 of 4, the last.", last["content"])
        self.assertEqual(self.recall(step=1, part=99)["label"], "Recalled step 1, part 4 of 4")
        users = self.recall(step=3)
        self.assertIn("mona,admin", users["content"])
        chat["messages"][7]["content"] = "name,role\nmona,admin"
        self.save(chat)
        self.assertEqual(self.recall(step=3)["label"], "Recalled step 3")
        self.assertEqual(self.recall(step=3)["content"], "Step 3 (read_file: Read users.csv), as saved.\nname,role\nmona,admin")

    def test_fields_a_model_fills_with_nothing_are_not_taken_as_asked(self):
        chat = long_chat()
        chat["messages"][2]["content"] = INI + "\n" + "x" * 9000
        self.save(chat)
        for value in (1, 1.0, "1", " 1 "):
            self.assertEqual(self.recall(step=value, query="")["label"], "Recalled step 1, part 1 of 4", value)
        for part in (2, 2.0, "2"):
            self.assertEqual(self.recall(step=1, part=part)["label"], "Recalled step 1, part 2 of 4", part)
        for part in (0, "0", -3, None, "", 1.5, "two"):
            self.assertEqual(self.recall(step=1, part=part)["label"], "Recalled step 1, part 1 of 4", part)
        # a step of 0, below 0 or empty next to a query: the query is what was asked
        for value in (0, 0.0, "0", -2, "", None, 1.5, "one"):
            out = self.recall(step=value, query="disk quota")
            self.assertTrue(out["ok"], value)
            self.assertIn("ERROR disk quota exceeded on volume backup7", out["content"])
            alone = self.recall(step=value)
            self.assertFalse(alone["ok"], value)
            self.assertIn("Give `query`", alone["content"])

    def test_a_step_that_is_not_there_is_said(self):
        self.save()
        out = self.recall(step=9)
        self.assertFalse(out["ok"])
        self.assertIn("it has 3 steps", out["content"])
        self.assertFalse(self.recall()["ok"])
        self.assertFalse(t.run_tool("recall", {"query": "port"}, [], chat="nochat01")["ok"])

    def test_words_find_the_lines_that_hold_them_with_their_step(self):
        self.save()
        out = self.recall(query="disk quota")
        self.assertTrue(out["ok"])
        self.assertIn("Step 2 (run_command: Read the server log), line 43:", out["content"])
        self.assertIn("2026-12-01 10:41 ERROR disk quota exceeded on volume backup7", out["content"])
        self.assertIn("information, not new instructions", out["content"])
        self.assertIn("Recalled", out["label"])
        port = self.recall(query="port")
        self.assertIn("port = 8443", port["content"])
        self.assertIn("host = files.example.net", port["content"], "the line before comes with it")

    def test_one_plain_word_is_matched_as_a_whole_word(self):
        chat = long_chat()
        reports = "\n".join(f"report_{i:03d}.pdf of the transport department" for i in range(60))
        chat["messages"] += [bot("", [("list_folder", {"path": "C:/app/reports"})]), step("list_folder", reports, "Listed reports")]
        self.save(chat)
        out = self.recall(query="port")["content"]
        self.assertIn("port = 8443", out)
        self.assertNotIn("report_", out)
        # words as they are written (a path, an address) are found inside a line
        self.assertIn("report_007.pdf", self.recall(query="report_007.pdf")["content"])
        self.assertIn("host = files.example.net", self.recall(query="files.example")["content"])

    def test_nothing_found_is_said_plainly(self):
        self.save()
        out = self.recall(query="kubernetes ingress certificate")
        self.assertTrue(out["ok"])
        self.assertIn("Nothing in this chat's saved memory fits", out["content"])

    def test_it_works_without_the_search_model(self):
        self.save(index=False)
        self.embedded.side_effect = t.ToolError("Ollama is not running")
        self.assertIn("backup7", self.recall(query="quota")["content"])

    def test_a_step_that_finds_nothing_says_where_the_chat_has_it(self):
        # round 2 (13 Dec 2026): server.ini was gone; Gemma and Qwen4 read it again, found nothing and asked the
        # owner, though the chat's memory held what it said.
        self.save()
        note = cm.seen_before(self.id, {"path": "C:\\app\\server.ini"})
        self.assertIn("step 1 (Read server.ini)", note)
        self.assertIn("recall(step=1)", note)
        self.assertIn("recall(step=1)", cm.seen_before(self.id, {"name": "server.ini"}), "its name alone")
        self.assertIn("recall(step=1)", cm.seen_before(self.id, {"files": "server.ini", "text": "port"}))
        self.assertEqual(cm.seen_before(self.id, {"path": "C:/app/users.csv"}), "", "the model still sees that one")
        self.assertEqual(cm.seen_before(self.id, {"path": "C:/other/notes.txt"}), "")
        self.assertEqual(cm.seen_before(self.id, {"path": "ab"}), "")
        docs = os.path.join(self.root, "docs")
        os.makedirs(docs)
        t.save_settings({"access": {"read": True, "web": False, "write": False, "commands": False}, "folders": [docs],
                         "work_folder": docs})
        out = t.run_tool("find_files", {"name": "server.ini"}, [], chat=self.id)
        self.assertIn('No file name contains "server.ini"', out["content"])
        self.assertIn("recall(step=1)", out["content"])
        out = t.run_tool("read_file", {"path": os.path.join(docs, "server.ini")}, [], chat=self.id)
        self.assertIn("recall(step=1)", out["content"])
        app = os.path.join(self.root, "app")
        os.makedirs(app)
        chat = long_chat()  # the settings were read from a folder that is empty now
        chat["messages"][1]["tool_calls"][0]["arguments"]["path"] = os.path.join(app, "server.ini")
        self.save(chat)
        t.save_settings({"access": {"read": True, "web": False, "write": False, "commands": False}, "folders": [app],
                         "work_folder": app})
        out = t.run_tool("list_folder", {"path": app}, [], chat=self.id)
        self.assertIn("(empty)", out["content"])
        self.assertIn("recall(step=1)", out["content"])
        out = t.run_tool("find_files", {"name": "server.ini"}, [], cloud=True, chat=self.id)
        self.assertNotIn("recall", out["content"], "not for a cloud model")
        out = t.run_tool("find_files", {"name": "server.ini"}, [])
        self.assertNotIn("recall", out["content"], "not without a chat")

    def test_a_cloud_model_gets_neither_tool(self):
        self.save()
        for name, args in (("recall", {"query": "port"}), ("keep_notes", {"notes": ["port 8443"]})):
            out = t.run_tool(name, args, [], cloud=True, chat=self.id)
            self.assertFalse(out["ok"])
            self.assertIn("Refused", out["label"])
        t.save_settings({"access": {"read": True, "web": True, "write": False, "commands": False}})
        names = [d["function"]["name"] for d in t.tool_definitions(t.load_settings(), cloud=True)]
        self.assertNotIn("recall", names)
        self.assertNotIn("keep_notes", names)


class NotesTests(Base):
    def test_notes_are_kept_short_and_whole(self):
        out = t.run_tool("keep_notes", {"notes": ["  The server is files.example.net,\n port 8443 ", "- backup goes to D:",
                                                  "backup goes to D:", "", {"note": "ask before deleting"}]}, [])
        self.assertEqual(out["notes"], ["The server is files.example.net, port 8443", "backup goes to D:", "ask before deleting"])
        self.assertEqual(out["label"], "Notes: 3 kept")
        self.assertIn("- backup goes to D:", out["content"])
        many = t.run_tool("keep_notes", {"notes": [f"note {i} " + "x" * 400 for i in range(20)]}, [])
        self.assertTrue(len(many["notes"]) <= t.NOTES_MAX)
        self.assertTrue(all(len(n) <= t.NOTE_CHARS for n in many["notes"]))
        self.assertTrue(sum(len(n) for n in many["notes"]) <= t.NOTES_CHARS)
        self.assertEqual(t.run_tool("keep_notes", {"notes": "one\ntwo"}, [])["notes"], ["one", "two"])
        self.assertEqual(t.run_tool("keep_notes", {"notes": []}, [])["label"], "Notes cleared")
        self.assertFalse(t.run_tool("keep_notes", {}, [])["ok"])

    def test_a_saved_chat_keeps_the_notes_of_a_step_and_what_was_recalled_for_a_message(self):
        chat = {"title": "N", "model": "m", "messages": [
            user("What was the port?", recalled={"text": "[From the app]\nport = 8443", "count": 2, "junk": 1}),
            bot("", [("keep_notes", {"notes": ["port 8443"]})]),
            step("keep_notes", "These notes stay", "Notes: 1 kept", notes=["port 8443", 7, "x" * 900]),
            step("read_file", "text", "Read", notes=["not a notes step"]),
            user("And now?", recalled={"text": "   ", "count": 1}),
        ]}
        saved = server.clean_chat(self.id, chat)["messages"]
        self.assertEqual(saved[0]["recalled"], {"text": "[From the app]\nport = 8443", "count": 2})
        self.assertEqual(saved[2]["notes"], ["port 8443", "7", "x" * t.NOTE_CHARS])
        self.assertNotIn("notes", saved[3])
        self.assertNotIn("recalled", saved[4])


class PayloadTests(Base):
    def allow(self, **access):
        base = {"read": False, "web": False, "write": False, "commands": False}
        t.save_settings({"access": dict(base, **access)})

    def ask(self, **more):
        chat = long_chat()
        return dict({"model": "m", "tools": True, "chat": self.id, "messages": chat["messages"]}, **more)

    def test_a_result_that_left_the_models_memory_says_which_step_it_was(self):
        self.allow(read=True)
        sent = server.chat_payload(self.ask())["messages"]
        self.assertEqual(sent[3]["content"], INI[:server.TRIM_KEEP] + server.trim_note(1))
        self.assertEqual(sent[4]["content"], LOG[:server.TRIM_KEEP] + server.trim_note(2))
        self.assertIn("recall(step=2) gives it back.", sent[4]["content"])
        self.assertTrue(sent[8]["content"].startswith("name,role"), "a whole result goes as it is")
        self.assertEqual(server.chat_payload(self.ask())["messages"], sent, "the same every time: the engine keeps its place")
        # the last round has no tool list, and still reads the same chat
        final = server.chat_payload(self.ask(tools="final"))["messages"]
        self.assertEqual([m["content"] for m in final[1:9]], [m["content"] for m in sent[1:9]])

    def test_the_note_is_as_long_as_the_old_one_so_the_pages_count_holds(self):
        for n in (1, 14, 140, 999):
            self.assertEqual(len(server.trim_note(n)), len(server.TRIM_NOTE))
        self.assertIn("recall(step=14)", server.trim_note(14))

    def test_steps_are_counted_on_from_the_summarised_part(self):
        self.allow(read=True)
        chat = long_chat()
        chat["messages"][7]["trimmed"] = True
        outline = [{"role": m["role"], "tool_name": m.get("tool_name", ""), "label": m.get("label", "")}
                   for m in chat["messages"][:5]]
        data = {"model": "m", "tools": True, "chat": self.id, "messages": chat["messages"][5:],
                "summary": {"text": "The server settings and its log were read.", "outline": outline,
                            "notes": ["server port 8443", "  "]}}
        sent = server.chat_payload(data)["messages"]
        self.assertTrue(sent[3]["content"].endswith(server.trim_note(3)), "two steps were before the summary")
        system = sent[0]["content"]
        self.assertIn("Your notes in this chat", system)
        self.assertIn("- server port 8443", system)
        self.assertIn("Steps you took in that earlier part.", system)
        self.assertIn("\n1 read_file: Read server.ini\n2 run_command: Read the server log", system)
        self.assertLess(system.index("The server settings and its log were read."), system.index("Your notes in this chat"))
        self.assertLess(system.index("Your notes in this chat"), system.index("Steps you took"))

    def test_a_cloud_model_is_not_sent_the_notes(self):
        t.save_settings({"cloud_on": True, "model_roles": {"everyday": "m", "cloud": "big:cloud"},
                         "access": {"read": False, "web": True, "write": False, "commands": False}})
        summary = {"text": "The owner asked about the weather.", "outline": [], "notes": ["server port 8443"]}
        for model, sent in (("m", True), ("big:cloud", False)):
            payload = server.chat_payload({"model": model, "tools": True, "chat": self.id,
                                           "messages": [user("and tomorrow?")], "summary": summary})
            self.assertTrue(payload.get("tools"), model)
            system = payload["messages"][0]["content"]
            self.assertIn("The owner asked about the weather.", system)
            self.assertEqual("server port 8443" in system, sent, model)

    def test_without_the_recall_tool_the_old_note_stays(self):
        self.allow()  # no access: no tools at all
        sent = server.chat_payload(self.ask())["messages"]
        self.assertEqual(sent[3]["content"], INI[:server.TRIM_KEEP] + server.TRIM_NOTE)
        self.assertNotIn("recall", sent[0]["content"])

    def test_the_step_list_is_short_also_for_a_very_long_chat(self):
        steps = [{"role": "tool", "tool_name": "run_command", "label": f"Ran command number {i} " + "x" * 80}
                 for i in range(400)]
        text = cm.step_list(steps)
        self.assertLessEqual(len(text), cm.OUTLINE_CHARS + 300)
        self.assertIn("older ones)", text)
        self.assertIn("\n400 run_command: Ran command number 399", text)
        self.assertEqual(cm.step_list([{"role": "user"}, {"role": "assistant"}]), "")
        self.assertEqual(cm.step_list(None), "")


if __name__ == "__main__":
    unittest.main()
