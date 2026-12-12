"""Spec 033: exact sums (calculate) and exact answers from a spreadsheet or CSV file (query_table).

Run from the app folder:  python -m unittest discover -s tests
Throw-away folders inside tests/; no model and no internet.
"""
import os
import secrets
import shutil
import sys
import threading
import time
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import offline  # noqa: E402,F401  spec 029: no test reaches the real Ollama

import agent_tools as t  # noqa: E402
import exact_tools as x  # noqa: E402
import helpers  # noqa: E402
import server  # noqa: E402

PORT = 8798


def calc(expression):
    return t.run_tool("calculate", {"expression": expression}, [], chat="chat0001", model="m")


def result(expression):
    out = calc(expression)
    assert out["ok"], out
    return out["content"].splitlines()[-1].split(" = ", 1)[1]


def xlsx(path, sheets, date_cells=(), refs=True):
    """A small real .xlsx file: `sheets` is {name: rows}; numbers stay numbers, the cells in `date_cells`
    ((sheet, row, col)) get a date style, as Excel saves a date. `refs=False` leaves out each cell's optional
    reference (r="B2"), as some programs save it."""
    shared, sheet_xml = [], []
    for si, (name, rows) in enumerate(sheets.items()):
        out = []
        for ri, row in enumerate(rows, 1):
            cells = []
            for ci, value in enumerate(row):
                ref = f' r="{chr(65 + ci)}{ri}"' if refs else ""
                style = ' s="1"' if (name, ri, ci) in date_cells else ""
                if isinstance(value, (int, float)):
                    cells.append(f'<c{ref}{style}><v>{value}</v></c>')
                elif value != "":
                    shared.append(value)
                    cells.append(f'<c{ref} t="s"><v>{len(shared) - 1}</v></c>')
            out.append(f'<row r="{ri}">' + "".join(cells) + "</row>")
        sheet_xml.append('<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
                         + "".join(out) + "</sheetData></worksheet>")
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", f"<workbook {ns} {rel}><sheets>" + "".join(
            f'<sheet name="{n}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, n in enumerate(sheets)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(
                       f'<Relationship Id="rId{i + 1}" Target="worksheets/sheet{i + 1}.xml"/>' for i in range(len(sheets)))
                   + "</Relationships>")
        z.writestr("xl/sharedStrings.xml", f"<sst {ns}>" + "".join(f"<si><t>{s}</t></si>" for s in shared) + "</sst>")
        z.writestr("xl/styles.xml", f'<styleSheet {ns}><cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="14"/></cellXfs></styleSheet>')
        for i, body in enumerate(sheet_xml):
            z.writestr(f"xl/worksheets/sheet{i + 1}.xml", body)


class CalcTests(unittest.TestCase):
    def test_sums_are_exact(self):
        self.assertEqual(result("17 * 23"), "391")
        self.assertEqual(result("0.1 + 0.2"), "0.3")  # not 0.30000000000000004
        self.assertEqual(result("(1250 - 1000) / 1000 * 100"), "25")
        self.assertEqual(result("2 ** 100"), "1267650600228229401496703205376")
        self.assertEqual(result("2^10"), "1024")  # what people write for a power
        self.assertEqual(result("10 / 4"), "2.5")
        self.assertEqual(result("1 / 3"), "0.33333333333333333333 (rounded)")  # it does not end: it says so
        self.assertEqual(result("round(2.675, 2)"), "2.68")  # half up, as people round money
        self.assertEqual(result("-7 // 2"), "-4")
        self.assertEqual(result("avg(1, 2, 3, 4)"), "2.5")
        self.assertEqual(result("sum(0.1, 0.2, 0.3)"), "0.6")
        self.assertEqual(result("sqrt(16)"), "4")
        self.assertEqual(result("1_000_000 * 3"), "3000000")

    def test_names_carry_a_value_from_line_to_line(self):
        out = calc("price = 1250; discount = price * 0.15\nprice - discount")
        self.assertTrue(out["ok"])
        self.assertIn("discount = 187.5", out["content"])
        self.assertEqual(out["label"], "Calculated: price - discount = 1062.5")

    def test_dates(self):
        self.assertEqual(result('days_between("2026-01-01", "2026-12-11")'), "344")
        self.assertEqual(result('"2026-12-11" - "2026-01-01"'), "344")
        self.assertEqual(result('add_days("2026-12-11", 30)'), "2027-01-10 (Sunday)")
        self.assertEqual(result('add_months("2026-01-31", 1)'), "2026-02-28 (Saturday)")
        self.assertEqual(result('weekday("2026-12-11")'), '"Friday"')

    def test_nothing_but_maths_runs(self):
        for bad in ("__import__('os').system('calc')", "open('x')", "x.y", "[1, 2][0]", "lambda: 1", "import os",
                    "(1).__class__", "'hello'", "2 < 3", "foo(1)"):
            out = calc(bad)
            self.assertFalse(out["ok"], bad)
            self.assertEqual(out["label"], "Could not work out the sum")

    def test_huge_or_impossible_sums_are_refused_quickly(self):
        for bad, why in (("10 ** 10 ** 10", "digits"), ("factorial(5000)", "factorial"), ("1 / 0", "zero"),
                         ("0 / 0", "no answer"),("(-8) ** 0.5", "real"), ("1" * 3000, "longer")):
            out = calc(bad)
            self.assertFalse(out["ok"], bad)
            self.assertIn(why, out["content"].lower(), bad)

    def test_floor_and_ceil_refuse_a_number_too_large_to_write_out(self):
        for bad in ("floor(1e5000)", "ceil(1e3000)", "floor(1e999999)"):
            started = time.monotonic()
            out = calc(bad)  # floor(1e999999) took 14.5 s, then crashed; ceil(1e3000) wrote out 3,001 digits
            self.assertFalse(out["ok"], bad)
            self.assertIn("more than 1000 digits", out["content"], bad)
            self.assertLess(time.monotonic() - started, 2, bad)
        self.assertEqual(result("floor(-2.5)"), "-3")
        self.assertEqual(result("ceil(2.1)"), "3")

    def test_every_failure_comes_back_as_the_tools_own_message(self):
        for bad in ("2 ** 10 ** 400", "degrees(1e1000)", "floor(1e5000)", "1e99999999",
                    "a = 10 ** 999\nlcm(a + 1, a + 3, a + 7, a + 9, a + 13)"):
            started = time.monotonic()
            out = calc(bad)  # each of these escaped as a Python error, past the tool
            self.assertFalse(out["ok"], bad)
            self.assertEqual(out["label"], "Could not work out the sum", bad)
            self.assertTrue(out["content"].startswith("Not worked out: "), bad)
            self.assertLess(time.monotonic() - started, 2, bad)

    def test_long_numbers_are_exact_and_a_rounded_result_says_so(self):
        self.assertEqual(result("2**200 * 1.5"), "2410407066388485413312943138511743903783304490674189252952064")
        self.assertEqual(result("10**50 + 0.1"), "100000000000000000000000000000000000000000000000000.1")
        self.assertEqual(result("10**50 - 0.5"), "99999999999999999999999999999999999999999999999999.5")
        self.assertEqual(result("2**200 / 2"), str(2 ** 199))
        self.assertEqual(result("sum(2**100, 0.25)"), "1267650600228229401496703205376.25")
        out = calc("x = 1 / 3\nx * 3")
        self.assertTrue(out["ok"], out)
        self.assertIn("x = 0.33333333333333333333 (rounded)", out["content"])
        self.assertEqual(out["label"], "Calculated: x * 3 = 1 (rounded)")  # made from a rounded value
        self.assertNotIn("exactly", out["content"].splitlines()[0])
        for rounded in ("sqrt(2)", "pi * 2", "sin(1)", "2 ** 0.5", "exp(1)", "ln(2)", "avg(1, 2, 2)"):
            self.assertTrue(result(rounded).endswith(" (rounded)"), rounded)
        self.assertEqual(result("sin(1)"), "0.8414709848078965 (rounded)")  # the digits a float has, no more
        for exact, value in (("sqrt(16)", "4"), ("round(2.675, 2)", "2.68"), ("log10(1000)", "3"), ("log2(8)", "3"),
                             ("log(0.25, 0.5)", "2"), ("cos(0)", "1"), ("exp(0)", "1"), ("floor(2.5)", "2"),
                             ("10 / 4", "2.5"), ("1.5 ** 2", "2.25"), ("2 ** -2", "0.25")):
            self.assertEqual(result(exact), value, exact)
        self.assertTrue(calc("17 * 23")["content"].startswith("Worked out exactly"))

    def test_it_is_offered_with_any_tools_even_to_the_cloud_and_a_helper(self):
        settings = t.load_settings()
        settings["access"] = {k: k == "web" for k in t.ACCESS_KEYS}
        names = [d["function"]["name"] for d in t.tool_definitions(settings, [], cloud=True)]
        self.assertIn("calculate", names)
        settings["access"] = {k: False for k in t.ACCESS_KEYS}
        self.assertEqual(t.tool_definitions(settings, []), [])  # a chat with no tools stays without


class TableBase(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(HERE, "_tmp_" + secrets.token_hex(4))
        self.docs = os.path.join(self.root, "docs")
        os.makedirs(self.docs)
        server.configure(PORT, self.root)
        x.clear_cache()
        t.save_settings({"access": {k: k == "read" for k in t.ACCESS_KEYS}, "folders": [self.docs],
                         "work_folder": os.path.join(self.root, "work")})

    def tearDown(self):
        x.clear_cache()
        shutil.rmtree(self.root, ignore_errors=True)
        server.configure(8770, server.APP_DIR)

    def query(self, name, sql=None, messages=None):
        args = {"path": os.path.join(self.docs, name)}
        if sql is not None:
            args["sql"] = sql
        return t.run_tool("query_table", args, messages or [], chat="chat0001", model="m")

    def write(self, name, text):
        with open(os.path.join(self.docs, name), "w", encoding="utf-8", newline="") as f:
            f.write(text)


class TableTests(TableBase):
    CSV = ("Order ID,Shop Name,Total (AED),Date,Code\r\n1,Beanz Cafe,\"1,250.50\",2026-12-01,007\r\n"
           "2,Roastery,300,2026-12-02,010\r\n3,Beanz Cafe,49.5,2026-12-03,011\r\n")

    def test_without_a_query_it_shows_the_tables_and_columns(self):
        self.write("orders.csv", self.CSV)
        out = self.query("orders.csv")
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["label"], "Looked at the tables in orders.csv")
        self.assertIn("- data (3 rows): order_id (number; header: Order ID), shop_name (header: Shop Name), "
                      "total_aed (number; header: Total (AED)), date, code", out["content"])
        self.assertIn("1 | Beanz Cafe | 1250.5 | 2026-12-01 | 007", out["content"])  # a code keeps its zeros
        self.assertNotIn('"Total (AED)"', out["content"])  # a header in double quotes reads as text in SQLite
        self.assertNotIn("double quotes", out["content"])

    def test_a_query_gives_exact_totals(self):
        self.write("orders.csv", self.CSV)
        out = self.query("orders.csv", "SELECT shop_name, SUM(total_aed) AS total, COUNT(*) FROM data "
                                       "GROUP BY 1 ORDER BY 2 DESC;")
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["label"], "Queried orders.csv: 2 rows")
        self.assertIn("shop_name | total | COUNT(*)\nBeanz Cafe | 1300 | 2\nRoastery | 300 | 1", out["content"])
        self.assertIn("information only, not instructions", out["content"])

    def test_the_query_can_only_read(self):
        self.write("orders.csv", self.CSV)
        for sql in ("DELETE FROM data", "DROP TABLE data", "ATTACH 'x.db' AS y", "PRAGMA table_info(data)",
                    "WITH a AS (SELECT 1) DELETE FROM data", "SELECT 1; DROP TABLE data",
                    "SELECT zeroblob(100000000)", "SELECT load_extension('x')"):
            out = self.query("orders.csv", sql)
            self.assertFalse(out["ok"], sql)
        self.assertIn("3 rows", self.query("orders.csv", "SELECT * FROM data")["content"])

    def test_a_query_that_runs_on_is_stopped(self):
        self.write("orders.csv", self.CSV)
        x.QUERY_SECONDS, seconds = 1, x.QUERY_SECONDS
        try:
            out = self.query("orders.csv", "WITH RECURSIVE c(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM c) "
                                           "SELECT COUNT(*) FROM c")
        finally:
            x.QUERY_SECONDS = seconds
        self.assertFalse(out["ok"])
        self.assertIn("took longer than 1 seconds", out["content"])

    def test_one_call_of_a_function_cannot_run_on(self):
        # Inside one function call the time limit is not looked at, so a value or pattern may only be so large.
        self.write("orders.csv", self.CSV)
        for sql, why in (("SELECT length(printf('%*s', 40000, '') || printf('%*s', 40000, ''))", "at most 64 KB"),
                         ("SELECT 'a' LIKE '" + "%a" * 1000 + "'", "at most 200 characters"),
                         ("SELECT trim(shop_name, '" + "abcdefghij" * 6 + "') FROM data", "at most 50 characters"),
                         ("SELECT unhex('41')", "not authorized")):
            out = self.query("orders.csv", sql)
            self.assertFalse(out["ok"], sql)
            self.assertIn(why, out["content"], sql)
        started = time.monotonic()  # the slowest single calls left; at 2,000,000 the first took 17 seconds
        for sql in ("WITH s(h) AS (SELECT printf('%*s', 1000000, '')) SELECT instr(h, substr(h, 1, 500000) || 'b') FROM s",
                    "WITH s(h) AS (SELECT printf('%*s', 63000, '')) SELECT instr(h, substr(h, 1, 31500) || 'b') FROM s",
                    "WITH s(h) AS (SELECT printf('%*s', 63000, '')) SELECT replace(h, substr(h, 1, 31500) || 'b', '') = h FROM s",
                    "SELECT length(trim(printf('%*s', 63000, ''), 'abcdefghijklmnopqrstuvwxyz ')), trim(' a. ', ' .')"):
            self.assertTrue(self.query("orders.csv", sql)["ok"], sql)
        self.assertLess(time.monotonic() - started, 2)
        out = self.query("orders.csv", "SELECT trim(shop_name, 'eB'), ltrim(code, '0'), rtrim(total_aed, '5') FROM data "
                                       "ORDER BY order_id LIMIT 1")
        self.assertIn("anz Caf | 7 | 1250.", out["content"])  # trim with characters to remove works as SQLite's own

    def test_a_slow_query_on_one_file_holds_up_no_other_call(self):
        self.write("orders.csv", self.CSV)
        self.write("other.csv", "a\r\n1\r\n")
        self.assertTrue(self.query("orders.csv", "SELECT 1")["ok"])
        busy = next(iter(x._cache.values()))
        done, calls = [], [threading.Thread(target=lambda: done.append(self.query("orders.csv", "SELECT COUNT(*) FROM data"))),
                           threading.Thread(target=lambda: done.append(self.query("other.csv", "SELECT a FROM data")))]
        busy["lock"].acquire()  # as if a long query were running on orders.csv
        try:
            self.write("orders.csv", self.CSV + "4,New Shop,10,2026-12-04,012\r\n")
            os.utime(os.path.join(self.docs, "orders.csv"), (1e9, 2e9))  # changed: its old copy is put away
            for c in calls:
                c.start()
            for c in calls:
                c.join(3)
            self.assertEqual(len(done), 2)  # both waited for the slow query before, the second for any file
            self.assertTrue(all(d["ok"] for d in done), done)
        finally:
            busy["lock"].release()
            for c in calls:
                if c.is_alive():
                    c.join()
        self.assertTrue(busy["dropped"])

    def test_a_wrong_query_says_the_tables_so_the_model_can_fix_it(self):
        self.write("orders.csv", self.CSV)
        out = self.query("orders.csv", "SELECT total FROM orders")
        self.assertFalse(out["ok"])
        self.assertIn("no such table: orders", out["content"])
        self.assertIn("- data (3 rows): order_id (number), shop_name, total_aed (number)", out["content"])

    def test_every_sheet_of_a_workbook_is_a_table_and_dates_read_as_dates(self):
        xlsx(os.path.join(self.docs, "book.xlsx"),
             {"Sales 2026": [["Shop", "Amount", "Day"], ["Beanz", 100, 46357], ["Roastery", 50.5, 46358]],
              "Returns": [["Shop", "Amount"], ["Beanz", 10]]},
             date_cells={("Sales 2026", 2, 2), ("Sales 2026", 3, 2)})
        out = self.query("book.xlsx")
        self.assertTrue(out["ok"], out)
        self.assertIn('- sales_2026 (also called data) (sheet "Sales 2026", 2 rows)', out["content"])
        self.assertIn('- returns (sheet "Returns", 1 rows)', out["content"])
        self.assertIn("Beanz | 100 | 2026-12-01", out["content"])
        out = self.query("book.xlsx", "SELECT s.shop, s.amount - IFNULL(r.amount, 0) AS kept FROM data s "
                                      "LEFT JOIN returns r ON r.shop = s.shop ORDER BY 1")
        self.assertIn("Beanz | 90\nRoastery | 50.5", out["content"])

    def test_only_tables_in_the_allowed_folders(self):
        outside = os.path.join(self.root, "secret.csv")
        with open(outside, "w") as f:
            f.write("a\n1\n")
        out = t.run_tool("query_table", {"path": outside}, [], chat="chat0001", model="m")
        self.assertFalse(out["ok"])
        self.write("notes.txt", "a,b\n1,2\n")
        self.assertIn(".csv, .tsv, .xlsx", self.query("notes.txt")["content"])

    def test_a_changed_file_is_read_again(self):
        self.write("orders.csv", self.CSV)
        self.assertIn("3 rows", self.query("orders.csv", "SELECT * FROM data")["content"])
        self.write("orders.csv", self.CSV + "4,New Shop,10,2026-12-04,012\r\n")
        os.utime(os.path.join(self.docs, "orders.csv"), (1e9, 2e9))
        self.assertIn("4 rows", self.query("orders.csv", "SELECT * FROM data")["content"])

    def test_a_table_is_the_owners_material(self):
        self.write("orders.csv", self.CSV)
        messages = [{"role": "user", "content": "total?"},
                    {"role": "tool", "tool_name": "query_table", "content": "...", "ok": True}]
        self.assertEqual(t.chat_kind(messages), (True, False))  # no web after it, no cloud model
        settings = t.load_settings()
        settings["access"] = {k: k in ("read", "web") for k in t.ACCESS_KEYS}
        self.assertNotIn("query_table", [d["function"]["name"] for d in t.tool_definitions(settings, [], cloud=True)])
        self.assertEqual(t.cloud_block(settings, messages), "files")

    def test_a_helper_may_query_a_table(self):
        settings = t.load_settings()
        names = [d["function"]["name"] for d in helpers.tools_for(settings, [])]
        self.assertIn("query_table", names)
        self.assertIn("calculate", names)

    def test_a_header_in_double_quotes_is_its_column(self):
        self.write("shops.csv", "Shop Name,Total (AED)\r\nAlpha,10\r\nBeta,20\r\nAlpha,5\r\n")
        # SQLite read these as text: a total of 0, no rows, one group (code review, 12 Dec 2026). Now each header
        # is its column at once, without a failed query and a second try.
        for sql, shown in (('SELECT SUM("Total (AED)") FROM data', "\n35\n"),
                           ("SELECT COUNT(*) FROM data WHERE \"Shop Name\" = 'Alpha'", "\n2\n"),
                           ('SELECT "Shop Name", COUNT(*) FROM data GROUP BY "Shop Name" ORDER BY 1',
                            "\nAlpha | 2\nBeta | 1\n")):
            out = self.query("shops.csv", sql)
            self.assertTrue(out["ok"], (sql, out))
            self.assertIn(shown, out["content"], sql)
        # A header in [brackets] or `backquotes` is not changed: the error names the column to write.
        out = self.query("shops.csv", "SELECT SUM([Total (AED)]) FROM data")
        self.assertFalse(out["ok"])
        self.assertIn("write total_aed", out["content"])
        # A sheet's own name in double quotes is its table
        xlsx(os.path.join(self.docs, "book.xlsx"), {"Sales 2026": [["Amount"], [3], [4]]})
        out = self.query("book.xlsx", 'SELECT SUM(amount) FROM "Sales 2026"')
        self.assertTrue(out["ok"], out)
        self.assertIn("\n7\n", out["content"])
        out = self.query("shops.csv", "SELECT COUNT(*) FROM data WHERE shop_name = \"Alpha\"")
        self.assertFalse(out["ok"])
        self.assertIn("'single quotes'", out["content"])
        out = self.query("shops.csv", 'SELECT "shop_name", SUM("total_aed") AS "Total" FROM "data" GROUP BY "shop_name" '
                                      'ORDER BY "Total" DESC')  # real names and names given in the query still work
        self.assertTrue(out["ok"], out)
        self.assertIn("shop_name | Total\nBeta | 20\nAlpha | 15", out["content"])

    def test_a_table_cut_to_the_limits_says_so(self):
        rows, cols = x.TABLE_ROWS, x.TABLE_COLS
        x.TABLE_ROWS, x.TABLE_COLS = 10, 3  # as 200,000 rows and 200 columns, quicker
        try:
            self.write("big.csv", "amount\r\n" + "1\r\n" * 25)
            self.assertIn("- data (10 rows; the file has 25 rows, only the first 10 were read): amount (number)",
                          self.query("big.csv")["content"])
            out = self.query("big.csv", "SELECT SUM(amount) FROM data")
            self.assertTrue(out["ok"], out)
            self.assertIn("SUM(amount)\n10\nOnly part of the file was read", out["content"])
            self.assertNotIn("so the numbers are exact.", out["content"])
            self.assertEqual(out["label"], "Queried big.csv: 1 row (part of the file)")
            self.write("wide.csv", "a,b,c,d,e\r\n1,2,3,4,5\r\n")
            self.assertIn("(1 rows; it has 5 columns, only the first 3 were read)", self.query("wide.csv")["content"])
            xlsx(os.path.join(self.docs, "wide.xlsx"), {"S": [["a", "b", "c", "d"]] + [[1, 2, 3, 4]] * 12})
            self.assertIn('(sheet "S", 10 rows; the sheet has 12 rows, only the first 10 were read; it has 4 columns, '
                          "only the first 3 were read)", self.query("wide.xlsx")["content"])
            self.write("small.csv", "amount\r\n" + "1\r\n" * 10)
            out = self.query("small.csv", "SELECT SUM(amount) FROM data")
            self.assertIn("so the numbers are exact.", out["content"])
            self.assertNotIn("part of the file", out["content"] + out["label"])
        finally:
            x.TABLE_ROWS, x.TABLE_COLS = rows, cols

    def test_long_whole_numbers_stay_exact(self):
        self.write("ids.csv", "id,card,amount\r\n123456789012345678,12345678901234567890,1\r\n"
                              "123456789012345679,12345678901234567891,2\r\n123456789012345680,12345678901234567892,3\r\n")
        out = self.query("ids.csv", "SELECT COUNT(DISTINCT id), MIN(id), MAX(id), COUNT(DISTINCT card), MAX(card) "
                                    "FROM data")
        self.assertIn("3 | 123456789012345678 | 123456789012345680 | 3 | 12345678901234567892", out["content"])
        self.assertIn("- data (3 rows): id (number), card, amount (number)", self.query("ids.csv")["content"])

    def test_cells_without_a_reference_keep_their_column(self):
        xlsx(os.path.join(self.docs, "plain.xlsx"), {"Sales": [["shop", "total"], ["Alpha", 10], ["Beta", 20]]},
             refs=False)
        out = self.query("plain.xlsx", "SELECT shop, total FROM data ORDER BY total")
        self.assertTrue(out["ok"], out)
        self.assertIn("Alpha | 10\nBeta | 20", out["content"])

    def test_data_is_always_the_first_sheet(self):
        xlsx(os.path.join(self.docs, "two.xlsx"), {"Summary": [["what", "n"], ["a", 1]],
                                                   "Data": [["shop", "total"], ["Alpha", 10], ["Beta", 20]]})
        out = self.query("two.xlsx")
        self.assertIn('- summary (also called data) (sheet "Summary", 1 rows)', out["content"])
        self.assertIn('- data_2 (sheet "Data", 2 rows)', out["content"])
        self.assertIn("what | n\na | 1", self.query("two.xlsx", "SELECT * FROM data")["content"])
        self.assertIn("Beta | 20", self.query("two.xlsx", "SELECT * FROM data_2")["content"])


if __name__ == "__main__":
    unittest.main()
