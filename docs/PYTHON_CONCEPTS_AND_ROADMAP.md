# Python Concepts and Enhancement Roadmap

This guide describes the Python concepts and libraries currently used by the Finance Tracker, then suggests practical concepts that can support future features and improve reliability. It is based on the backend in `app.py` and `excel_service.py`, plus the dependencies in `requirements.txt`.

## 1. Current application structure

The backend is organized mainly with procedural Python:

1. `app.py` defines Flask page and API routes, validates some incoming fields, calls service functions, and returns HTML or JSON.
2. `excel_service.py` contains finance calculations and reads/writes the Excel workbooks through `openpyxl`.
3. The browser UI is built with HTML, CSS, and JavaScript; those are not Python.

The usual data flow is:

```text
Browser form or filter
    -> Flask route in app.py
    -> service function in excel_service.py
    -> Excel workbook or JSON cache
    -> result returned as JSON or rendered HTML
```

The main backend modules are daily expenses, incomes, loans and EMI history, the dashboard, land records, property taxes, statements, and exchange-rate lookup. The investments page currently has a Flask page route, but no corresponding Python investment-record service in these backend files.

## 2. Python language concepts already in use

| Concept | How the app uses it |
|---|---|
| Modules and imports | Separates routes from workbook logic and imports standard-library, Flask, and `openpyxl` functionality. |
| Functions and parameters | Operations such as creating, updating, deleting, and summarizing records are functions. Default arguments support optional values such as MYR currency. |
| Lists and tuples | Lists hold headers, categories, rows, and report periods; tuples are used for fixed values such as provider configuration. |
| Dictionaries | API payloads, normalized workbook rows, lookup tables, and dashboard summaries use key/value data. |
| Conditions and loops | Branches handle currencies, validation, legacy workbook layouts, and loan types; loops traverse worksheet rows and reporting periods. |
| Comprehensions and built-ins | Comprehensions, `sum`, `max`, `sorted`, and `enumerate` help filter, total, order, and number records. |
| Strings and formatting | Dates, IDs, sheet names, error messages, and report labels are built and normalized as strings. |
| Numeric conversion and arithmetic | `float` and `int` convert request/workbook values; calculations use rounding for displayed and stored amounts. |
| Date and time handling | `datetime` and `date` parse dates, select monthly files, compute payment periods, and label reports. |
| Exceptions | `try`/`except` blocks handle invalid inputs, date parsing problems, network failures, and locked Excel files. |
| File and path operations | Directory creation, path joining, existence checks, file copying, and JSON file access use Python's file APIs. |
| Decorators | Flask's `@app.route(...)` decorator maps a URL and HTTP method to a Python function. |
| Threads and shared state | A daemon thread checks the browser heartbeat; a re-entrant lock serializes property-tax workbook operations. |
| Program entry point | `if __name__ == "__main__":` starts the local Flask development server when `app.py` is run directly. |

The current backend does not use Python classes or type annotations; it favors functions and built-in data structures.

## 3. Python standard library versus installed packages

### Standard library (ships with Python)

- `os` and `shutil`: paths, directories, file existence, and backup copying.
- `datetime`: parsing, formatting, and date calculations.
- `json`: exchange-rate cache and tax-history serialization.
- `re`: parsing values and validating text/date formats.
- `threading` and `time`: the tax lock and heartbeat watchdog.
- `urllib.request`: fetching an exchange rate over HTTP.

### Third-party packages

- **Flask**: the web application, URL routing, request handling, JSON responses, and HTML template rendering.
- **openpyxl**: opening, creating, reading, styling, and saving `.xlsx` workbooks.

The declared dependencies are in `requirements.txt`. The frontend's HTML, CSS, and JavaScript and the bundled chart script are separate from the Python backend.

## 4. Concepts used by each finance area

| Area | Python ideas applied |
|---|---|
| Daily expenses | Currency normalization, worksheet selection/creation, calendar-day row arithmetic, category totals, cumulative totals, and legacy-sheet normalization. |
| Incomes | Currency-specific worksheets, record ID generation, chronological sorting, and monthly/yearly aggregation. |
| Loans | Branching by repayment type, reducing-balance interest calculations, date arithmetic, and a separate EMI transaction history. |
| Dashboard | Reading data from multiple workbooks, aggregating month/year dictionaries, and calculating cash flow and summary metrics. |
| Land records | Parsing numeric text with regular expressions, mapping legacy headers, and deriving per-area and total costs. |
| Property taxes | Payload validation, duplicate/overlap checks, workbook history, and a thread lock around tax workbook operations. |
| Statements | Resolving month, quarter, year, and custom date ranges, then sorting and aggregating records for reports. |
| Exchange rates | HTTP requests with timeouts, JSON parsing, local caching, and an offline fallback. |

## 5. Recommended concepts to add

These are suggestions, not descriptions of features that are already implemented.

### Priority 1: Improve correctness and make changes safer

1. **`decimal.Decimal` for money**
   - Binary floating-point can represent some decimal fractions approximately. Use `Decimal` for amounts, rates, and financial calculations where exact decimal arithmetic matters.
   - Convert from request strings (not from an already-created `float`) and define a consistent rounding policy at storage/display boundaries.
   - Add regression tests for totals, interest, currency conversion, and rounding before changing existing calculations.

2. **Automated tests**
   - Start with Python's built-in `unittest`; it does not require another package. Test calculations and validation without touching the real OneDrive workbooks.
   - Use temporary directories and small test workbooks for Excel service tests. Keep API tests isolated from personal financial files.
   - Consider `pytest` later if fixtures and parametrized test cases become useful; it is an additional package.

3. **Type hints and clearer data contracts**
   - Add annotations to service functions and shared payload/result structures. Use `TypedDict` (standard library on supported Python versions) for JSON shapes, or dataclasses for internal records.
   - This makes expected fields and return values easier to understand and lets a type checker catch some mistakes before runtime.

4. **Structured logging**
   - Use the standard-library `logging` module instead of `print` for operational messages.
   - Log useful context such as the operation and workbook path, but never log sensitive financial values unnecessarily.

5. **Configuration outside source code**
   - Move the base data folder and runtime options into environment variables or a local configuration file that is not committed.
   - Validate configuration during startup and report a clear error if the folder cannot be accessed.

### Priority 2: Make the backend easier to extend

1. **Flask Blueprints**
   - Split routes into groups such as expenses, incomes, loans, land, taxes, and reports. Blueprints keep `app.py` from growing into one large route file.
   - Keep workbook operations in service functions rather than placing them directly in route handlers.

2. **Application factory**
   - Create an `app` factory that builds the Flask application from configuration. This helps tests use a temporary data directory and makes future environments easier to configure.

3. **Shared validation and error responses**
   - Reuse validation helpers for dates, amounts, categories, and currencies.
   - Add consistent Flask error handlers so API responses have a predictable shape and appropriate HTTP status codes.

4. **Domain models and enums**
   - Dataclasses can describe internal concepts such as `IncomeEntry`, `Loan`, or `TaxRecord`; `Enum` can represent a fixed set of currencies or repayment modes.
   - These are useful when the same fields and rules are passed through many functions. They are optional; small payloads can remain dictionaries.

### Priority 3: Support growth and new features

1. **SQLite and transactions**
   - Python includes `sqlite3`. A database can provide indexed searches, safer concurrent updates, and transactions for related changes such as a loan update plus its payment-history entry.
   - A gradual approach is to keep Excel import/export for user access while making SQLite the primary store. Back up the workbooks and verify migrated totals before switching any live data.

2. **CSV import/export**
   - Python's standard-library `csv` module can support importing bank statements and exporting filtered reports. Validate rows and preview changes before writing them into financial records.

3. **Budgeting and recurring entries**
   - Budgets can build on monthly category totals; recurring entries can be generated from user-defined schedules. Store the recurrence rule separately and guard against generating the same occurrence twice.
   - If scheduled work must happen while the browser is closed, introduce a deliberate scheduler or operating-system task rather than relying on a page request.

4. **Forecasts and savings goals**
   - Forecasts can use historical monthly summaries and explicit assumptions. Savings goals can track a target, current balance, and contributions.
   - Keep estimates separate from actual ledger entries so projections never alter recorded transactions.

5. **Multi-user or network access (only if needed)**
   - Before exposing the app beyond localhost, add authentication, authorization, CSRF protection for browser-based writes, secure secret/configuration handling, and production server settings.
   - Plan for database-backed concurrency and user-specific data; a shared Excel workbook is not a suitable multi-user transaction system.

## 6. Feature ideas using existing workflows

Savings Goals and Loan Due Reminders are now implemented as additive modules. The remaining items are possible future additions, ordered to favor low-risk extensions of existing records.

| Feature | How it could use existing data | Important design point | Status |
|---|---|---|---|
| Monthly budgets | Compare expense category totals with monthly limits. Keep budgets separate by currency. | A budget is a target, not an expense; never write budget amounts into the expense ledger. | Proposed |
| Recurring income and expenses | Use templates for salary, subscriptions, rent, or other repeating entries. | Store the schedule separately and prevent duplicate entries for the same occurrence. | Proposed |
| Bank-statement CSV import | Map imported rows to income or expense fields and suggest categories. | Preview, validate, and check for duplicates before the user confirms an import. | Proposed |
| Due-date reminders | Use loan terms and tax due dates to list upcoming obligations. | A reminder should not record a payment. | Loan reminders implemented; tax reminders proposed |
| Savings goals | Track a target amount, target date, and user-entered contributions. | Keep contributions separate from income and expense entries to avoid double-counting. | Implemented |
| Ledger search and CSV export | Search transactions across months by date, amount, category/source, or currency. | Export only the selected records and preserve their original currencies. | Proposed |
| Loan payoff planner | Estimate payoff dates or compare optional extra-payment scenarios. | Present scenarios as estimates and do not modify loan balances or payment history. | Proposed |
| Investment records | Extend the existing Investments page into a holdings and dividend register. | Keep investment valuations distinct from realized income and cash transactions. | Proposed |
| Data checks and safe maintenance | Report duplicate records, missing currency tabs, or workbook layout issues. | Show a preview and require confirmation before making repairs. | Proposed |
| Change history and restore | Record edits and deletions so accidental changes can be reviewed or reversed. | Keep an audit trail; do not silently overwrite prior values. | Proposed |

## 7. Delivered first additions: savings goals and loan reminders

**Savings Goals** and **Loan Due Reminders** are integrated as a separate page. Savings goals use a separate SQLite database; reminders read `Loans.xlsx` without changing loan rows or EMI history. Existing expense, income, and loan save calculations remain unchanged.

### Integration boundary

- A truly standalone tool would avoid edits to existing app files but would not appear in its navigation.
- The integrated page required additive route/navigation changes; existing finance module calculations and save workflows were left unchanged.
- Browser notifications work while the page is open. Windows alerts while the app is closed use a separate daily Windows Task Scheduler worker and require the user to be signed in.

### Feature behavior and safeguards

1. **Savings goals:** Each goal has a name, currency, target amount, optional target date, and dated contributions. Contributions are separate from income and expense ledgers.
2. **Loan schedule:** Monthly EMI next due date is one month after `Last_Paid`; a zero-EMI bullet/renewal loan uses `Tenure_Mos` months after `Last_Paid`.
3. **Reminder window:** The default is seven days before the due date; overdue active loans are also shown. Closed loans are excluded.
4. **Missing schedule data:** Loans without a valid `Last_Paid` date or required bullet-loan tenure are flagged for correction instead of receiving an inferred due date.
5. **Safety:** The reminder service opens the loan workbook read-only and never marks a payment as made because a reminder appeared or was acknowledged.

## 8. Suggested learning and implementation order

1. Expand isolated tests for existing calculations and Excel service behavior.
2. Adopt `Decimal` in a focused financial calculation and verify it against current expected totals.
3. Add type hints, shared validation helpers, and structured logging.
4. Split routes into Flask Blueprints when adding or substantially changing modules.
5. Expand or adjust the new Savings Goals and Loan Due Reminders modules only after reviewing their behavior with real loan schedules.
6. Evaluate SQLite only when search, concurrent access, auditability, or new features exceed what the workbook design handles comfortably.

Make these changes incrementally. For every storage or calculation change, preserve a backup, test against copies of the workbooks, and compare record counts and totals before using it with live data.
