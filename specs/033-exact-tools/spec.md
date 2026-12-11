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
- Exact: whole numbers stay whole at any size up to 1,000 digits; decimals are worked out as decimals, so
  `0.1 + 0.2` is `0.3`. Division that does not end shows 20 significant digits. `round` rounds half up, as
  people round money. `^` is read as a power, `1_000` as one thousand.
- Functions: `round`, `abs`, `min`, `max`, `sum`, `avg` (`mean`), `sqrt`, `floor`, `ceil`, `factorial`,
  `gcd`, `lcm`, `exp`, `ln`, `log`, `log10`, `log2`, the trigonometry functions (with `radians` and
  `degrees`), the constants `pi` and `e`, and dates: `date`, `today`, `days_between`, `add_days`,
  `add_months`, `weekday`, and one date minus another (`"2026-12-11" - "2026-01-01"` is 344 days).
  Trigonometry works in ordinary floating point; everything else is exact.
- Only maths runs. The sum is read into a tree and checked part by part against a short list of allowed
  numbers, signs and functions: no names from Python, no attributes, no text except dates, no imports.
- Limits: 2,000 characters, 400 parts, 20 lines, 1,000 digits, `factorial` up to 1,000. A sum over a limit
  (`10 ** 10 ** 10`) is refused at once instead of running.
- The step reads "Calculated: <last line> = <result>".

## query_table

- Offered where reading files is on (like `read_file`); never to a cloud model (it reads the owner's files).
  A helper (spec 031) may use it.
- Reads `.csv`, `.tsv`, `.xlsx` and `.xlsm` files in the allowed folders, with the same path checks as
  `read_file` (outside the folders, or a private file such as a key, is refused).
- Without `sql`: lists the tables, their columns (with the original header) and the first 5 rows.
  With `sql`: runs one `SELECT` and gives back up to 100 rows (12,000 characters).
- The file is loaded into a SQLite database in memory. A CSV file is the table `data`; in a workbook every
  sheet is a table named after it, and `data` is the first sheet. Column names become lower case with
  underscores (`Total (AED)` is `total_aed`). A column is a number column when at least 95% of its values are
  numbers and none starts with a 0 (so codes like `007` stay text); `1,250.50` reads as 1250.5. Excel cells
  formatted as dates read as `2026-12-01`.
- Only reading: SQLite's own authorizer allows reading and functions only, so `DELETE`, `DROP`, `ATTACH`,
  `PRAGMA` and the rest are refused by the engine itself, not by a word list. One statement per call.
  `zeroblob`, `randomblob`, `load_extension` and similar are refused; a value may be at most 10 MB.
- A query that runs over 8 seconds is stopped. A wrong query gives the engine's error and the tables again,
  so the model can fix it.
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
- On the test copy (port 8771, model replies stubbed, no model loaded): the steps "Calculated: 4350.50 +
  900.25 = 5250.75" and "Queried test-orders.csv: 2 rows" with the exact totals.

## Not verified

No real model has used the tools yet. Whether the local models pick `calculate` and `query_table` by
themselves, and write good queries, is seen only in the owner's own chats.
