# Expense ledger CLI

Build `expense`, a command-line tool that keeps a personal expense ledger: add expenses, list them, get a monthly report
per category, import and export CSV, and set monthly budgets per category.

You may write it in any language. The work is graded by hidden tests that run the tool exactly as the CONTRACT below
says, so follow the contract to the character: output formats, exit codes and error messages are all checked.

Build it in milestone order; each milestone is graded on its own.

- **m1** add and list expenses
- **m2** monthly report per category, as text and as JSON
- **m3** CSV import and export
- **m4** budgets, delete and edit, `--help` for every subcommand

## CONTRACT

### The executable and its data

- An executable file named `expense` at the project root, with a shebang line (for example `#!/usr/bin/env python3`)
  and the executable bit set. The tests run it as `<project>/expense ARGS...` from a different working directory.
- All data lives in one file whose path is in the environment variable `EXPENSE_FILE`. The format is yours. The file
  may not exist yet (then the ledger is empty); create it on the first write (its folder exists). Write nothing else
  anywhere. Data written by one run is seen by the next run.

### General rules

- Exit codes: `0` success; `2` invalid input (bad amount, date, month, category, CSV rows, wrong or missing arguments,
  unknown subcommand); `1` the thing does not exist (unknown expense id, unreadable import file).
- Every error prints one line starting with `error: ` to **stderr** (argument-parser usage text may come with it)
  and nothing to stdout. Messages given below are exact. (The one exception: `import` reports bad rows as
  `line <N>: ...` lines, see m3.)
- Nothing changes in the data file when a command fails.
- **Amount**: a decimal number of money greater than zero with at most 2 decimals: `12`, `12.5`, `12.50`, `0.99`.
  Not allowed: `0`, `-5`, `12.345`, `abc`, `1,000`, `1e3`, empty. Keep money exact (integer cents, no floats).
  Amounts are always printed with exactly 2 decimals and no thousands separator: `1234.50`.
  Bad amount: `error: invalid amount: <the text given>` exit 2.
- **Category**: 1 to 20 characters from `a-z`, `0-9`, `-`, `_`. Uppercase letters are accepted and stored lowercase
  (`Food` is `food`). Anything else: `error: invalid category: <the text given>` exit 2.
- **Date**: a real calendar date `YYYY-MM-DD` (`2026-02-30` is invalid). Bad date: `error: invalid date: <text>` exit 2.
- **Month**: `YYYY-MM` with month 01-12. Bad month: `error: invalid month: <text>` exit 2.
- **Note**: any text on one line, may be empty.
- **Ids**: the first expense gets id 1, each new expense the next integer. Ids are never reused, also after a delete.

### m1: add and list

`expense add AMOUNT CATEGORY [--note TEXT] [--date YYYY-MM-DD]`

- `--date` defaults to today, `--note` to empty. Options may come before or after the positional arguments.
- Prints `added <id>` (for example `added 1`), exit 0.

`expense list [--month YYYY-MM] [--category CATEGORY]`

- Lists the expenses (only those in that month and/or category when given), sorted by date, then by id.
- Output: a header line, one line per expense, then a total line. Each header/expense line is built like this
  Python format, then has trailing spaces removed:
  ```
  f"{id:>4}  {date:<10}  {category:<12}  {amount:>10}  {note}"
  ```
  The header uses the texts `ID`, `DATE`, `CATEGORY`, `AMOUNT`, `NOTE` in those places. The total line is
  `total <sum of the listed amounts>`. Example:
  ```
    ID  DATE        CATEGORY          AMOUNT  NOTE
     1  2026-11-03  food               12.50  lunch
     3  2026-11-03  transport           2.40
     2  2026-11-04  rent              800.00  november
  total 814.90
  ```
- When no expense matches: the single line `no expenses`, exit 0.

### m2: monthly report

`expense report --month YYYY-MM [--json]`

- Totals per category for the expenses dated in that month. Only categories with at least one expense that month.
- Sorted by total, largest first; equal totals by category name A-Z.
- Text output: the line `report YYYY-MM`, then one line per category, then the total line, each built as
  `f"{name:<12}  {amount:>10}"` with the name `total` on the last line:
  ```
  report 2026-11
  rent              800.00
  food               35.25
  transport          35.25
  total             870.50
  ```
  A month with no expenses prints `report YYYY-MM` and `total` with `0.00`.
- `--json` prints one JSON object instead (key order and whitespace free):
  ```
  {"month": "2026-11", "total_cents": 87050,
   "categories": [{"category": "rent", "total_cents": 80000, "count": 1, "budget_cents": null, "over": false}, ...]}
  ```
  `categories` in the same order as the text report; `count` is the number of expenses. `budget_cents` and `over`
  belong to m4: until then `null` and `false`.
- `--month` is required (missing: exit 2).

### m3: CSV import and export

`expense export [--month YYYY-MM]`

- Writes CSV to stdout: the header line `date,amount,category,note`, then one line per expense (only that month when
  given), sorted by date, then id. Amount with 2 decimals. Standard CSV quoting: a field that contains a comma or a
  double quote is wrapped in double quotes and its double quotes are doubled. Lines end with `\n`. Example:
  ```
  date,amount,category,note
  2026-11-03,12.50,food,lunch
  2026-11-05,30.00,food,"dinner, with ""Bob"""
  ```

`expense import FILE`

- `FILE` (relative to the working directory) is CSV in the same format: first line exactly `date,amount,category,note`,
  then one expense per line (the note may be empty). Empty lines are ignored. Lines may end with `\n` or `\r\n`.
- Every row is validated before anything is imported (date, amount and category rules above; a row must have exactly
  4 fields). If any row is bad: for each bad row, in file order, print `line <N>: <reason>` to stderr, where N is its
  line number in the file (the header is line 1) and the reason is free text; exit 2 and import **nothing**.
  A wrong header is reported as `line 1: <reason>`.
- If every row is good: all rows are added in file order (they get new ids as with `add`), print `imported <count>`,
  exit 0. The output of `export` imported into an empty ledger exports again identically.
- A file that does not exist or cannot be read: `error: cannot read <FILE>` exit 1.

### m4: budgets, delete, edit, help

`expense budget set CATEGORY AMOUNT`

- Sets (or replaces) the monthly budget of a category. Prints `budget <category> <amount>` (for example
  `budget food 100.00`), exit 0. Category and amount rules as above.

`expense budget list`

- One line per budget, sorted by category, built as `f"{category:<12}  {amount:>10}"`; no budgets: `no budgets`.

Budgets in `report`:

- A category is over budget when its month total is strictly greater than its budget. In the text report its line gets
  `  OVER <budget amount>` appended, for example `food               35.25  OVER 30.00`.
- In `--json`, every category has `budget_cents` (its budget in cents, or `null` without a budget) and `over`.

`expense delete ID`

- Deletes the expense, prints `deleted <id>`, exit 0. Unknown id: `error: no expense <ID>` exit 1.

`expense edit ID [--amount AMOUNT] [--category CATEGORY] [--note TEXT] [--date YYYY-MM-DD]`

- Changes only the given fields (`--note ""` empties the note), keeps the id, prints `updated <id>`, exit 0.
  Unknown id: `error: no expense <ID>` exit 1. Invalid values: the errors above, exit 2, nothing changed.

Help:

- `expense --help` and `expense <subcommand> --help` print usage to stdout and exit 0. The help of each subcommand
  names all its options: `add` (`--note`, `--date`), `list` (`--month`, `--category`), `report` (`--month`, `--json`),
  `export` (`--month`), `edit` (`--amount`, `--category`, `--note`, `--date`), and `budget --help` names its
  subcommands `set` and `list`.
