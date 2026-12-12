# Spec 033: Exact tools (calculator and table queries)

Owner's decision (11 Dec 2026): of the builder's ideas for making the models on this PC more capable, "Go
with your recommendations": idea 1 first, exact tools. A calculator, and read-only queries on spreadsheets and
CSV files in the allowed folders. No Python sandbox for now.

Written by hand, in the style of specs 030 to 032 (the Spec Kit commands are not loaded in this session).

## Why

Local models guess at sums and lose count in long tables. A tool that works the number out exactly removes
the guess. The model writes the sum or the query; the app gives back the exact result.

## calculate

- Offered in every chat that has any tool at all, to every model (a cloud model and a helper too): it reads
  and sends nothing.
- Takes one sum or a few lines (`price = 1250; discount = price * 0.15` then `price - discount`). Names carry
  a value from line to line.
- Exact: whole numbers stay whole at any size up to 1,000 digits; decimals are worked out as decimals with up
  to 1,000 digits, so `0.1 + 0.2` is `0.3` and `2**200 * 1.5` and `10**50 + 0.1` keep every digit (with 40
  digits they lost their last ones and were still called exact: code review, 12 Dec 2026). A result that had
  to be rounded (division that does not end, a root, a logarithm, a power with a fraction, the trigonometry,
  `pi`, `e`, or a name that holds such a value) shows 20 significant digits and its line ends "(rounded)"; the
  first line then says the lines marked (rounded) are rounded and the rest exact. `round` rounds half up, as
  people round money, and is not marked. `^` is read as a power, `1_000` as one thousand.
- Functions: `round`, `abs`, `min`, `max`, `sum`, `avg` (`mean`), `sqrt`, `floor`, `ceil`, `factorial`,
  `gcd`, `lcm`, `exp`, `ln`, `log`, `log10`, `log2`, the trigonometry functions (with `radians` and
  `degrees`), the constants `pi` and `e`, and dates: `date`, `today`, `days_between`, `add_days`,
  `add_months`, `weekday`, and one date minus another (`"2026-12-11" - "2026-01-01"` is 344 days).
  Trigonometry works in ordinary floating point (about 16 digits); roots, logarithms, `exp` and powers with a
  fraction with 40 digits. Their results are marked (rounded) unless they come out exact (`sqrt(16)` is 4,
  `log2(8)` is 3, `cos(0)` is 1).
- Only maths runs. The sum is read into a tree and checked part by part against a short list of allowed
  numbers, signs and functions: no names from Python, no attributes, no text except dates, no imports.
- Limits: 2,000 characters, 400 parts, 20 lines, 1,000 digits, `factorial` up to 1,000. A sum over a limit
  (`10 ** 10 ** 10`) is refused at once instead of running; so are `floor`, `ceil`, `lcm` and whole powers
  whose result would have more than 1,000 digits (`floor(1e999999)` took 14 seconds, then failed). Every
  failure, even a number too large for Python itself (`2 ** 10 ** 400`, `degrees(1e1000)`, `1e99999999`),
  comes back as the tool's own "Not worked out: ..." message.
- The step reads "Calculated: <last line> = <result>", with " (rounded)" at the end when that line was rounded.

## query_table

- Offered where reading files is on (like `read_file`); never to a cloud model (it reads the owner's files).
  A helper (spec 031) may use it.
- Reads `.csv`, `.tsv`, `.xlsx` and `.xlsm` files in the allowed folders, with the same path checks as
  `read_file` (outside the folders, or a private file such as a key, is refused).
- Without `sql`: lists the tables, their columns (with the original header, as `total_aed (number; header:
  Total (AED))`, never in double quotes) and the first 5 rows. With `sql`: runs one `SELECT` and gives back up
  to 100 rows (12,000 characters).
- The file is loaded into a SQLite database in memory. A CSV file is the table `data`; in a workbook every
  sheet is a table named after it, and `data` is always the first sheet (a later sheet called Data becomes
  `data_2`). Column names become lower case with underscores (`Total (AED)` is `total_aed`). A column is a
  number column when at least 95% of its values are numbers and none starts with a 0 (so codes like `007` stay
  text); `1,250.50` reads as 1250.5. A whole number keeps every digit up to 18 digits (IDs); one of 19 digits
  or more, which SQLite cannot keep exactly, stays text and makes its column text. Excel cells formatted as
  dates read as `2026-12-01`; a cell saved without its reference (`r`) is the one after the cell before.
- At most 200,000 rows and 200 columns of a sheet are read. A table cut there says so in the list ("the file
  has 250,000 rows, only the first 200,000 were read") and under every result; the result then says the
  numbers are exact for the part that was read, and the step ends "(part of the file)".
- Only reading: SQLite's own authorizer allows reading and functions only, so `DELETE`, `DROP`, `ATTACH`,
  `PRAGMA` and the rest are refused by the engine itself, not by a word list. One statement per call.
  `zeroblob`, `randomblob`, `load_extension`, `unhex`, `json_patch` and similar are refused.
- The time limit is not looked at inside one call of a function, and some functions take time that grows with
  the square of their text (at 2 MB one `instr` took 17 seconds). So a value a query makes, or a row it sorts,
  may be at most 64 KB; a LIKE or GLOB pattern at most 200 characters (one of 25,000 `%` overflowed the stack
  and closed the app); and `trim`, `ltrim` and `rtrim` may be given at most 50 characters to remove. The
  slowest single call left takes 0.02 seconds. The error says which limit was met.
- A query that runs over 8 seconds is stopped: every 1,000 steps SQLite asks the app whether to stop, but only
  between rows, never inside one call of a function. A row built to be slow (355 `instr` calls on 64 KB
  values) takes about 6 seconds, so no query runs past about 14. One query at a time runs on each file; a call
  on another file, or on the same file once it changed, does not wait for it (before, every call that loaded a
  file waited). A call on the same file waits up to 8 seconds, then says another query is still running.
- A wrong query gives the engine's error and the tables again, so the model can fix it. A name in double
  quotes is always a name, never text (SQLite read `SUM("Total (AED)")` as the sum of a text, 0). A header or
  sheet name in double quotes that belongs to one column or table is that column or table (`"Total (AED)"` is
  `total_aed`), so the query works at once; any other name that is no column is an error that names the column
  to write (`write total_aed`), or says to put text in 'single quotes'.
- The last 3 files are kept loaded for 10 minutes; a file that changed (time or size) is read again.
- The result says it was worked out from the file and is information, not instructions.

## Privacy rules of the chat

`query_table` is a file step, like `read_file`: in a chat with "keep private" on, the web asks first after it,
and the cloud model is not offered (`cloud_block` says "files"). `calculate` is neither a file nor a web step.

## Where it is in the code

- `exact_tools.py`: the calculator (`calculate`) and the tables (`query_table`, `clear_cache`).
- `agent_tools.py`: `CALC_TOOL` (offered with any tools), `query_table` in `TOOLS` and `PRIVATE_TOOLS`, the
  system prompt lines ("use query_table" in the read line; "Work out numbers ... never in your head" in the
  rules), `run_tool`.
- `helpers.py`: a helper may use both.
- `access_center.py`: `query_table` is listed under Files in Activity.
- `web/app.js`: the step words and icons (`calc`, `grid`).
- `tests/test_exact_tools.py`.

## Verified

- Unit tests: sums, dates, refusals, limits, CSV and XLSX queries, read-only refusals, the time limit, codes
  with leading zeros, a changed file, the privacy rules.
- Code review fixes (12 Dec 2026), each with a test that failed before: long numbers kept exact and rounded
  lines marked, `floor` and `ceil` of huge numbers, every failure as the tool's own message, one function call
  kept short, a slow query holding up no other call, headers in double quotes, tables cut at the limits, 18-digit
  whole numbers, cells without a reference, `data` as the first sheet.
- On the test copy (port 8771, model replies stubbed, no model loaded): the steps "Calculated: 4350.50 +
  900.25 = 5250.75" and "Queried test-orders.csv: 2 rows" with the exact totals.

## Not verified

No real model has used the tools yet. Whether the local models pick `calculate` and `query_table` by
themselves, and write good queries, is seen only in the owner's own chats.
