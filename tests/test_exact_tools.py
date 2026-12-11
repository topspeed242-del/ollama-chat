"""Spec 033: exact sums (calculate) and exact answers from a spreadsheet or CSV file (query_table).

Run from the app folder:  python -m unittest discover -s tests
Throw-away folders inside tests/; no model and no internet.
"""
import os
import secrets
import shutil
import sys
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


def xlsx(path, sheets, date_cells=()):
    """A small real .xlsx file: `sheets` is {name: rows}; numbers stay numbers, the cells in `date_cells`
    ((sheet, row, col)) get a date style, as Excel saves a date."""
    shared, sheet_xml = [], []
    for si, (name, rows) in enumerate(sheets.items()):
        out = []
        for ri, row in enumerate(rows, 1):
            cells = []
            for ci, value in enumerate(row):
                ref = chr(65 + ci) + str(ri)
                style = ' s="1"' if (name, ri, ci) in date_cells else ""
                if isinstance(value, (int, float)):
                    cells.append(f'<c r="{ref}"{style}><v>{value}</v></c>')
                elif value != "":
                    shared.append(value)
                    cells.append(f'<c r="{ref}" t="s"><v>{len(shared) - 1}</v></c>')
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
        self.assertEqual(result("1 / 3"), "0.33333333333333333333")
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
        self.assertIn('- data (3 rows): order_id (number) = "Order ID", shop_name = "Shop Name", '
                      'total_aed (number) = "Total (AED)", date, code', out["content"])
        self.assertIn("1 | Beanz Cafe | 1250.5 | 2026-12-01 | 007", out["content"])  # a code keeps its zeros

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


if __name__ == "__main__":
    unittest.main()
