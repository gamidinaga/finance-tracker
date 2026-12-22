# Personal Finance Tracker - Functional Documentation

## 1. Purpose

Personal Finance Tracker is a local, browser-based Flask application for recording and reviewing personal financial data. It stores financial ledgers and master registers in Excel workbooks, savings goals in a separate SQLite database, and exchange-rate data in a JSON cache under a configurable local data directory. Set `BASE_DATA_DIR` in `excel_service.py` for each installation; see [SETUP_GUIDE.md](SETUP_GUIDE.md).

The application is intended primarily for local desktop use. The Flask server listens on `127.0.0.1:5000`, and the launcher opens the master dashboard in a browser. It has no user accounts or multi-user access controls.

## 2. Technology and Runtime

- **Backend:** Python, Flask
- **Excel engine:** `openpyxl`
- **Goals store:** Python `sqlite3` (embedded SQLite database)
- **Windows notifications:** `winotify`
- **Frontend:** HTML, CSS, vanilla JavaScript
- **Charts:** bundled lightweight Chart implementation (`static/js/chart.min.js`)
- **Data store:** `.xlsx` files
- **Server host:** `127.0.0.1`
- **Server port:** `5000`
- **Primary base URL:** `http://127.0.0.1:5000`
- **Launcher URL:** `http://127.0.0.1:5000/dashboard`
- **Dependencies:** `requirements.txt`
- **Startup:** `Launch_Finance_Tracker.bat` or the virtual-environment Python command in `SETUP_GUIDE.md`
- **Shutdown:** inactivity heartbeat watchdog

The application has no database server or external application authentication. Existing finance ledgers remain in Excel; savings goals use a separate SQLite file and the FX rate uses a JSON cache. Keep the development server bound to localhost; do not expose it to a shared network or the internet.

## 3. Data Storage Layout

The base directory is configured by `BASE_DATA_DIR` in `excel_service.py` and imported by `app.py`. Configure it for the current Windows user before starting the application; see [SETUP_GUIDE.md](SETUP_GUIDE.md).

| File | Purpose |
|---|---|
| `<year>\<Month>.xlsx` | Monthly expenses and income ledgers |
| `Loans.xlsx` | Master loan register and EMI/payment history |
| `Land_Details.xlsx` | Permanent land/property master register |
| `Property_Taxes.xlsx` | Permanent property-tax payment register |
| `fx_rate_cache.json` | Manual/current rate, each provider's latest rate, and provider-specific MYR-to-INR history |
| `Savings_Goals.db` | Savings goals, contributions, and adjustments, stored separately from income and expense ledgers |
| `Agriculture.db` | Agriculture-owned lands, season activities, and harvest sales, independent of `Land_Details.xlsx` and household ledgers |
| `loan_reminder_worker.log` | Errors from the scheduled Windows loan-reminder worker |

### Monthly workbook

A workbook created for a month contains:

- `expense_MYR`: MYR daily expense categories, day totals, and cumulative totals
- `expense_INR`: INR daily expense categories, day totals, and cumulative totals
- `income_MYR`: MYR income entries
- `income_INR`: INR income entries

`Loans.xlsx` contains the loan register and an `EMI_History` sheet for payment transactions. Land and property-tax records are kept in their respective master workbooks. Monthly workbooks and master workbooks are created or initialized as needed.

## 4. Application Modules

## 4.1 Master Overview Dashboard

**Route:** `/dashboard`  
**Template:** `templates/dashboard.html`  
**Backend:** `get_master_dashboard_data()`  
**Frontend:** `static/js/dashboard.js`

The dashboard combines records from all modules.

### Functional capabilities

- Select a year and month.
- Switch dashboard display currency between MYR and INR.
- Apply a manual MYR-to-INR exchange rate.
- Refresh the exchange rate from live providers.
- Convert an entered amount between MYR and INR using the displayed rate.
- Optionally include converted cross-currency amounts in totals.
- View selected-month earnings, expenses, net savings, and savings rate.
- View selected-year earnings, expenses, net savings, and cumulative running savings.
- View selected-month and selected-year expense category allocation.
- View a 12-month earnings-versus-expenses chart and table.
- View long-term INR metrics:
  - land investment value and acreage
  - active loan principal
  - original sanctioned debt
  - EMI commitment
  - interest and principal paid during the selected year
  - total property taxes
- View active-loan payoff gauges.
- Open or save A4 PDF statements.

### Currency behavior

Daily expenses and income can each be recorded in MYR or INR, with each currency stored separately. Loans, land and property taxes are tracked in INR. MYR expenses and INR income are not automatically converted into the other currency. “Include converted cross-currency in totals” enables conversion for dashboard cashflow totals using the current rate; it does not change stored ledger values. Long-term loan, land and tax metrics remain INR.

## 4.2 Daily Expenses

**Route:** `/`  
**Template:** `templates/index.html`  
**Backend API:** `/api/expenses`  
**Frontend:** `static/js/expenses.js`

### Expense categories

- Food
- Transport
- Utilities
- Shopping
- Entertainment
- Gov_Tax
- EPF
- Other

### Entry workflow

1. Select year and month.
2. Enter date, category, amount, and currency.
3. Save to the relevant month workbook's `expense_MYR` or `expense_INR` sheet.
4. The application maps day 1-31 to Excel rows 2-32.
5. The selected currency sheet's category total, day total, and cumulative running total are recalculated.

The view defaults to MYR. Use **View Currency** to switch between MYR, INR, or all currencies. Legacy `Expenses` sheets are treated as MYR. On the next MYR expense write, a legacy-only sheet is renamed to `expense_MYR`; if both sheets exist, legacy-only dated entries are merged into `expense_MYR` and the old sheet is removed. Existing non-zero values in `expense_MYR` are preserved; conflicting non-zero amounts stop the write with an error so they can be resolved without overwriting data.

### User actions

- Create a MYR or INR daily expense entry.
- Add to an existing category amount for the same date.
- Edit a date/category amount.
- Clear/delete a date row.
- Review monthly category totals.
- Review category doughnut and daily spending charts.
- Sort the table by any data-column header; click again to reverse the sort. Actions are not sortable.
- Horizontally scroll the table when its columns exceed the available width; dates stay on one line.

Deleting a date clears that row in place; it does not shift lower rows.

## 4.3 Incomes

**Route:** `/incomes`  
**Template:** `templates/incomes.html`  
**Backend API:** `/api/incomes`  
**Frontend:** `static/js/incomes.js`

### Income types

- Monthly Salary
- Random / Freelance
- Bonus
- Investment / Dividend
- Other

### Entry workflow

- Record date received, income type, amount, and currency.
- MYR entries are written to `income_MYR`.
- INR entries are written to `income_INR`.
- IDs are permanent and currency-specific:
  - `MYR-001`, `MYR-002`, ...
  - `INR-001`, `INR-002`, ...
- Entries are sorted chronologically by date inside each tab.
- Monthly totals are recalculated after create, update, and delete operations.

### User actions

- Create MYR or INR income.
- Edit amount, source, date, currency, or move the entry to another month/year.
- Delete an income entry.
- Review monthly MYR and INR KPIs.
- Review yearly totals and 12-month yearly charts.
- Review income-source doughnuts separately by currency.
- Use **View Currency** to filter the entry table and its monthly total row to MYR or INR, or show both. The filter defaults to MYR; the KPI cards and charts continue to show both currencies separately.
- Sort the table by ID, income type, currency, amount, or received date; click again to reverse the sort. Monthly total rows remain at the bottom, and actions are not sortable.
- Horizontally scroll the table when its columns exceed the available width; dates stay on one line.

Editing across month or currency moves the entry: the old entry is removed and a new entry is created in the target workbook/tab.

## 4.4 Loans

**Route:** `/loans`  
**Template:** `templates/loans.html`  
**Backend API:** `/api/loans`  
**Frontend:** `static/js/loans.js`

### Loan types

- Home Loan
- Car Loan
- Gold Loan
- Agriculture Loan
- Personal Loan
- Education Loan
- Credit Card
- Other

### Loan fields

- Record number
- Loan type
- Lender
- Original loan amount
- Balance principal
- Annual interest rate
- EMI amount
- Tenure
- Start date
- Last payment date
- EMI progress
- Interest paid
- Status
- Gold items
- Gold weight
- Land document details for agriculture loans

### Monthly EMI loan behavior

For loans with a positive EMI amount, the `+1 EMI` action:

1. Shows a confirmation with the loan amount, next EMI number, remaining principal, estimated interest and principal portions, and projected new balance.
2. Uses annual interest divided by 12, applied to the current remaining principal.
3. Applies the EMI less that month's interest to principal, updates the balance and EMI count, and records the payment date.
4. Appends a transaction to `EMI_History`.
5. Closes the loan when the recorded EMI count reaches the tenure.

The user must confirm before a payment is recorded. Each loan can be paid at most once per calendar month. After a successful payment the action is disabled for that month; the backend also rejects a repeat payment, including another attempt later in the same month.

### Zero-EMI (bullet) loan behavior

Gold and Agriculture loans may be entered with zero EMI. The current page exposes a `Settle / Renew` button, but its payment request uses the default settlement mode; renewal is not currently selectable in the UI.

- **Settlement:** records the remaining principal and term interest, sets the balance to zero, and closes the loan.
- The backend has a renewal mode that would add term interest and keep the loan open, but the browser interface does not currently offer that choice.

Legacy loan records with paid EMIs but no history rows may be backfilled into `EMI_History`. The loan statement marks these entries as backfilled; their payment dates may be estimated from saved loan data.

### Other loan actions

- Add, edit, delete, and filter loans.
- Filter by loan type and status.
- Sort the loan table by clicking any data-column header; click again to reverse the sort. Numeric and date columns sort by their values, and action buttons are not sortable.
- Select a loan year and month to filter the table, loan totals, and charts by `Date Loan Taken`; All Years and All Months restore the full register.
- When a specific year/month is selected, the new-loan date defaults to the first day of that period and remains editable. A year-only selection defaults to January 1; a month-only selection uses the current year.
- Filtered principal and charts describe loans originated in that period. Remaining principal is their current balance, and interest paid is lifetime interest for those loans—not interest paid during the selected month.
- Review loan category distribution.
- Review EMI progress.

## 4.5 Land Details

**Route:** `/lands`  
**Template:** `templates/lands.html`  
**Backend API:** `/api/lands`  
**Master file:** `Land_Details.xlsx`

### Land types

- Agricultural Land
- Commercial Land
- Residential Land
- Other

### Acquisition types

- Purchased (New)
- Inherited

### Entry fields

- Land ID
- Land type
- Acquisition type
- Seller/old owner
- Buyer/new owner
- Area in acres
- Account numbers
- Survey number
- Registration date
- Registration office
- Witness
- Land cost alone
- Government value
- Registration percentage
- Registration charges
- Other expenses

### Calculations

- One acre is treated as 100 cents.
- Cost per cent is calculated as land cost alone divided by total cents.
- Registration charge is entered directly or calculated from government value × registration percentage.
- Total cost is land cost + registration charges + other expenses.

### Actions

- Add and edit land records.
- Delete land records.
- Filter by land type.
- Review investment by category.
- Review total cost by property.
- Automatically migrate legacy yellow-column headers into the current standardized schema.

## 4.6 Property Taxes

**Route:** `/taxes`  
**Template:** `templates/taxes.html`  
**Backend API:** `/api/taxes`  
**Master file:** `Property_Taxes.xlsx`

### Property types

- Agricultural Land
- Commercial Land
- Residential / House
- Vacant Plot
- Other

### Entry fields

- Record number
- Property type
- Property/survey/door/name
- Area
- From date
- To date
- Location
- Amount paid
- Date paid
- Comments

### Actions

- Add tax records.
- Edit while preserving existing optional values when the request leaves them blank.
- Delete records.
- Filter by property type.
- Review tax paid by type.
- Review year-wise tax totals.
- Accept amount expressions containing `+`, such as `860+140`, when normalizing imported/legacy values.
- Automatically migrate legacy headers.

## 4.7 Investments and Protection

**Route:** `/investments`  
**Template:** `templates/investments.html`  
**Frontend:** `static/js/investments.js`

This module is currently a **UI model preview**, not a saved Excel-backed ledger.

### Supported preview categories

1. **Emergency Liquid Fund**
   - Bank Savings
2. **Health & Medical Insurance**
   - Family Floater / Medical Card
3. **Bank Fixed Deposit**
   - Cumulative (On Maturity)
   - Monthly Payout
   - Quarterly Payout
   - Yearly Payout

### Preview behavior

- Dynamically renders category-specific fields.
- Masks account, policy, and receipt numbers in the visual card.
- Calculates emergency-fund progress.
- Calculates insurance remaining cover, claimed amount, and inflation-adjusted cover.
- Calculates cumulative FD maturity or payout value.
- Supports MYR and INR display labels.
- Shows status, renewal/maturity timing, and progress bars.

The preview has no save, edit, or delete API and does not persist records to Excel.

## 4.8 FX Exchange Rate

**API:** `/api/fx-rate`

### Behavior

- `GET` retrieves a live or cached MYR-to-INR rate.
- `POST` saves a positive manual override.
- Live providers use:
  - Frankfurter v2
  - ExchangeRate-API
- Manual override is marked `Manual Override`.
- Successful live rates and the latest cached rate are stored separately for Frankfurter and ExchangeRate-API. Each provider has its own daily observations in `fx_rate_cache.json`, keyed by the local date the app checked the rate; the provider's reported rate date is kept separately. Rechecking on the same local date updates that day's observation without overwriting the other provider's value.
- Opening the dashboard collects the selected provider and the other provider at most once per local calendar day. The displayed provider still controls the current rate; background collection of the other provider does not change it. The **Live** button and changing providers explicitly request a fresh rate.
- When a Frankfurter trend range is opened, missing observations for that range are backfilled from Frankfurter's historical endpoint once per range per day. Only dates actually returned by the provider are saved. ExchangeRate-API's open endpoint provides latest rates only, so missing prior dates for that provider remain blank.
- Opening the dashboard records live provider rates even while a manual override remains the displayed rate. Applying a manual override records it in its own history. Collection depends on the dashboard being opened; the application does not synthesize rates for dates the providers do not return.
- The dashboard's **Check the trends** popup graphs only the currently selected provider's saved MYR-to-INR observations by local check date with 7-day, 30-day, 3-month, 1-year, and custom date ranges. It shows that provider's latest rate, period change, and number of recorded days; a chart tooltip identifies the provider rate date when it differs from the local check date.
- Existing observations are attributed to a provider only when their saved source identifies it; unlabelled legacy observations are retained but not mixed into either provider's trend. No historical observations are invented.
- If a provider is unavailable, the application uses that provider's cached rate rather than a rate from the other provider.
- If no cache exists, it uses a fallback of 19.20.
- Inverse INR-to-MYR rate is recalculated.
- Live refresh requires an internet connection; the selected provider preference is stored in the browser.

The dashboard JavaScript defaults to 22.54 while rates are loading.

## 4.9 PDF/Print Statements

**Route:** `/statement`  
**Template:** `templates/statement.html`  
**Backend:** `get_statement_report_data()`

The dashboard statement bar supports:

- Daily Expenses
- Incomes
- Loans
- Land and Property Taxes
- Executive Summary

All five statement modules are implemented:

- **Daily Expenses (MYR):** category totals and expense activity.
- **Incomes (MYR & INR):** separate currency totals, source breakdown, transaction activity, and an FX-equivalent reference.
- **Loans & EMIs (INR):** current loan-position snapshot plus repayments recorded during the selected range, split into principal and interest.
- **Land & Property Taxes (INR):** current land portfolio and all-time tax snapshot, plus land registrations and tax payments in the selected range.
- **Executive Summary:** high-level range activity and current-position snapshot, with MYR and INR shown separately.

### Statement periods and layout

- Selected month
- Last 2 months
- Last 3 months
- Quarter containing the selected month
- Full selected year
- Custom inclusive date range, including ranges across years

The custom range picker uses separate year and month selectors and a calendar grid for the selected month. A day must be selected for both the From and To dates. If the From date is later than the To date, the server normalizes their order.

This custom picker is limited to the dashboard statement range. Date fields on the expense, income, loan, land, and tax screens continue to use the browser's native date controls.

For expense, income, loan, and land/tax statements:

- Ranges covering one or two months show detailed activity rows.
- Ranges covering more than two months use monthly rollups; multi-year ranges also show yearly rollups where supported.

Module-specific notes:

- Loan payment activity comes from `EMI_History`; the current loan snapshot is independent of the selected activity range. Backfilled history is labelled and can contain estimated dates.
- Land activity is filtered by registration date; tax activity is filtered by payment date. Records without valid dates are excluded from period activity and reported separately. Current portfolio snapshots include all records.
- Executive Summary period activity shows MYR income, expenses and net, then INR income, loan payments, property taxes and recorded land cost. Its current-position section shows original loan amount (including closed loans), outstanding principal, and land record count, area, recorded cost, and government value. It does not combine the two currencies into a single total.

Preview opens the statement in a new tab. “Save as PDF” opens the browser print dialog, where the user can choose Save as PDF. Statements use an A4 print layout.

## 4.10 Savings Goals and Loan Reminders

**Route:** `/savings-goals`  
**Backend:** `savings_goals_service.py`, `loan_reminder_service.py`  
**Frontend:** `static/js/savings_goals.js`

### Savings goals

- Create and delete goals with a name, MYR or INR target, and optional target date.
- Edit a goal's name, target amount, currency, or target date inline; currency is locked after credits or debits have been recorded.
- Browse goals one at a time in the order returned by storage using the Previous and Next arrows; the buttons disable at the ends of the list.
- Delete, Edit, and Show/Hide Details actions are shared controls that apply to the currently selected goal.
- Each goal's transaction form and activity-history control stay collapsed until Show details is opened. Expand View full activity to display the history table.
- Reaching the target exactly displays a congratulatory message; exceeding it displays the surplus. Progress is capped at 100%, with distinct completion colors and a target-end marker. Hovering over a completed goal shows its named 3D-style celebration; opening its details hides the celebration, and hiding details brings it back for a completed goal. Moving away from the goal card or shared action toolbar dismisses it.
- Use one transaction form to record either a Credit or Debit; enter the amount as positive in both cases.
- Credits require a source and can include an optional note. Debits require a reason and are stored as separate adjustments, preserving original contributions; a debit cannot reduce the total below zero.
- Expand the full activity history to see every contribution and adjustment, date, Credit/Debit action, amount, source or reason, and note. Legacy contributions without a source display as “Not specified.”
- Confetti is limited to completed goals, stays within the goal card, and respects reduced-motion preferences.
- Goal, contribution, and adjustment data is stored in `Savings_Goals.db`; it does not create or alter income/expense records.
- Goal amounts use decimal arithmetic in the service and are returned as numeric values to the UI.

### Loan due reminders

- Reads `Loans.xlsx` in read-only mode; it does not update loan rows or EMI history.
- Includes open loans with a valid `Last_Paid` date. Monthly EMI next due date is one month after `Last_Paid`; a zero-EMI bullet/renewal loan uses its manually entered `Next_Due` date when set, or `Tenure_Mos` months after `Last_Paid` as a fallback.
- The Loans table shows Next Due beside Last Paid. A manual Next Due field is available only while editing an existing bullet loan; new loan creation is unchanged. Bullet renewals advance Next Due from the renewal date by the loan tenure, while settlements set it to the final payment date. Closed loans are excluded from reminders.
- Shows overdue payments and payments due within seven days. Closed loans are excluded.
- Loans missing a valid `Last_Paid` date (or a valid bullet-loan tenure) are listed as needing attention rather than assigned a guessed date.
- Browser notifications can be enabled by the user from this page and are shown while the browser page is open.
- Windows desktop notifications can be scheduled with `Register_Loan_Reminder_Task.ps1`. The task runs daily at 9:00 AM for the signed-in user and reads the workbook independently of the Flask app. Remove it with `Unregister_Loan_Reminder_Task.ps1`.
- The scheduled task requires the user to be signed in for an interactive Windows notification. Worker errors are written to `loan_reminder_worker.log`.

## 4.11 Agriculture

**Route:** `/agriculture`  
**Backend:** `agriculture_service.py`  
**Frontend:** `static/js/agriculture.js`

- The first section shows current-season status and separate Year and Season selectors.
- Agriculture seasons are Kharif (Monsoon), Rabi (Winter), and Zaid (Summer).
- The yearly overview shows annual expenses, gross earnings, and net earnings on the page. Its dialog contains annual totals, season-by-season comparisons, a chart, and an expandable per-land table. It follows the selected year and includes all three seasons.
- The collapsible second section manages agriculture's own lands and is hidden by default. Each land has a generated `AGR-####` ID, a unique name, an acquisition type (Inherited or Purchased by me), area in acres, and optional location; lands can be added, edited, and deleted. Older rows without this field display “Not specified” until classified.
- The collapsible third section opens by default and records a dated Expense or Earning against an agriculture land, with details and a direct INR amount. The selected Year and Season determine which season receives the record and which records appear in the table.
- Sections 2, 3, and 4 use matching chevron icons to show their expanded or collapsed state. The fourth section opens by default and records crop sales by land, crop, date, sale unit, quantity, unit weight (75 kg default per bag), and INR rate per unit. It calculates each sale's gross amount as quantity × rate.
- The selected season summary includes expenses from Section 3, harvest gross, other Section 3 earnings, gross earnings, and net earnings. Per-land totals and totals across all lands use `gross = harvest gross + other earnings` and `net = gross - expenses`.
- Land, activity, and harvest-sale data is stored in `Agriculture.db`; it does not read or modify the existing Lands module or household income/expense ledgers.
- Harvest sales are entered in Section 4 rather than again as a Section 3 Earning, preventing duplicate counting. A land with saved season records cannot be deleted.

## 5. API Reference

| Method | Endpoint | Function |
|---|---|---|
| GET/POST | `/api/fx-rate` | Retrieve live/cached rate or save a manual rate |
| GET/POST/PUT | `/api/expenses` | Read, create, or update expense entries |
| DELETE | `/api/expenses/<date>` | Clear an expense date row |
| GET/POST | `/api/incomes` | Read or create income entries |
| PUT/DELETE | `/api/incomes/<id>` | Update or delete an income entry |
| GET/POST/PUT | `/api/loans` | Read, create, or update loan records |
| POST | `/api/loans/pay` | Record an EMI or bullet settlement (renewal mode is not exposed in the UI) |
| DELETE | `/api/loans/<record_no>` | Delete a loan |
| GET | `/api/dashboard` | Master dashboard data |
| GET/POST | `/api/savings-goals` | List or create savings goals |
| PUT/DELETE | `/api/savings-goals/<goal_id>` | Update or delete a goal |
| POST | `/api/savings-goals/<goal_id>/contributions` | Add a sourced goal contribution |
| POST | `/api/savings-goals/<goal_id>/adjustments` | Record a signed saved-amount adjustment with its reason |
| GET/POST | `/api/agriculture/lands` | List or create agriculture-owned lands |
| PUT/DELETE | `/api/agriculture/lands/<land_id>` | Update or delete an agriculture-owned land |
| GET/POST | `/api/agriculture/activities` | List or save records for a selected season |
| GET | `/api/agriculture/settlement` | Read harvest entries and per-land/season totals |
| GET | `/api/agriculture/year-summary` | Read annual totals across all agriculture seasons and lands |
| POST | `/api/agriculture/harvest-sales` | Save a harvest sale and calculate its gross amount |
| GET | `/api/loan-reminders` | Read upcoming/overdue loan reminders |
| GET/POST/PUT | `/api/lands` | Read, create, or update land records |
| DELETE | `/api/lands/<id>` | Delete a land record |
| GET/POST/PUT | `/api/taxes` | Read, create, or update tax records |
| DELETE | `/api/taxes/<record_no>` | Delete a tax record |
| GET | `/statement` | Render the selected statement |
| POST | `/api/heartbeat` | Reset browser inactivity timer |
| POST | `/api/shutdown` | Request accelerated shutdown when leaving |

## 6. Validation and Error Handling

- Expense, income, loan, land, tax, agriculture-land, activity, and harvest-sale forms validate required fields in the browser and backend.
- Positive amounts are required for financial-entry creation.
- Loan and land/tax identifiers must exist before update/delete.
- A second loan payment for the same loan in the same calendar month is rejected by the backend with HTTP 409.
- `PermissionError` is handled as HTTP 423 when an Excel workbook is open or being synchronized.
- Other backend exceptions are returned as HTTP 500 with an error message.
- Invalid request values commonly return HTTP 400.
- Missing records commonly return HTTP 404.
- Frontend modules display success/error feedback beside forms.

## 7. Startup and Shutdown

`Launch_Finance_Tracker.bat`:

1. Changes to `D:\Personal_Softwares\finance-tracker`.
2. Starts `app.py` quietly using `pythonw`.
3. Opens `http://finance-tracker.local:5000/dashboard`.

The server starts a heartbeat monitor 15 seconds after startup. It checks every five seconds and exits when no heartbeat has been received for 180 seconds. The base template sends heartbeat requests every 30 seconds and immediately when a tab becomes visible.

The `pagehide` beacon requests accelerated shutdown. When multiple tabs remain open, heartbeat traffic keeps the server alive.

## 8. Debugging and Maintenance

`Debug_Guides.txt` documents five diagnostic patterns:

1. Check application imports using the project virtual environment.
2. Inspect raw Excel data with `openpyxl`.
3. Test isolated Excel-service functions.
4. Use `inspect.getsource()` to verify the loaded function body.
5. Restart the server from its console and refresh the browser.

Important maintenance considerations:

- Close an Excel workbook before adding or editing records to avoid permission locks.
- Avoid simultaneous edits in the browser and Excel.
- Back up the configured data directory before schema or code migrations.
- Existing Excel workbooks are migrated in place for land and tax headers.
- The data directory is configurable in `excel_service.py`; installation steps are in `SETUP_GUIDE.md`.
- New monthly workbooks are initialized as needed.

## 9. User Interface Structure

The shared layout is `templates/base.html`. It provides:

- Application title
- Navigation to dashboard, expenses, incomes, loans, lands, taxes, investments, savings goals/reminders, and agriculture
- Shared stylesheet
- Heartbeat/shutdown JavaScript
- Page-specific scripts and styles

Navigation module order:

1. Master Overview
2. Daily Expenses
3. Incomes
4. Loans
5. Land Details
6. Property Taxes
7. Investments
8. Savings & Reminders
9. Agriculture

The investments link is disabled in the shared navigation even though a direct `/investments` route exists.

The custom statement date picker has a mobile layout. A narrow-screen check showed horizontal overflow on the dashboard and main modules, so the application as a whole is not fully mobile-optimized.

## 10. Source and Asset Inventory

### Backend

- `app.py`: Flask routes, FX API, page routes, heartbeat, server startup
- `excel_service.py`: workbook initialization, Excel CRUD, calculations, dashboard, statement data
- `savings_goals_service.py`: separate SQLite storage and calculations for savings goals/contributions
- `agriculture_service.py`: separate SQLite storage and calculations for agriculture-owned lands, season activities, and harvest sales
- `loan_reminder_service.py`: read-only loan due-date calculation
- `loan_reminder_worker.py`: Windows desktop notification worker for Task Scheduler
- `Register_Loan_Reminder_Task.ps1`, `Unregister_Loan_Reminder_Task.ps1`: scheduled-task setup and removal
- `requirements.txt`: pinned Python dependencies
- `SETUP_GUIDE.md`: installation, data-directory configuration, and startup instructions

### Templates

- `templates/base.html`
- `templates/dashboard.html`
- `templates/index.html`
- `templates/incomes.html`
- `templates/loans.html`
- `templates/lands.html`
- `templates/taxes.html`
- `templates/investments.html`
- `templates/savings_goals.html`
- `templates/agriculture.html`
- `templates/statement.html`

### JavaScript

- `static/js/chart.min.js`: bundled chart rendering implementation
- `static/js/dashboard.js`
- `static/js/expenses.js`
- `static/js/incomes.js`
- `static/js/loans.js`
- `static/js/lands.js`
- `static/js/taxes.js`
- `static/js/investments.js`
- `static/js/savings_goals.js`
- `static/js/agriculture.js`

### CSS

- `static/css/style.css`: shared application layout and forms
- `static/css/dashboard.css`: dashboard layouts and KPI styling
- `static/css/loans.css`: loan, land, and tax table/detail layout
- `static/css/investments.css`: investment preview layout
- `static/css/savings_goals.css`: savings and reminder page styling
- `static/css/agriculture.css`: agriculture season, farm land, and records layout
- `static/css/statement.css`: A4 statement/print layout

### Launcher and Diagnostics

- `Launch_Finance_Tracker.bat`
- `Debug_Guides.txt`
- `static/app_icon.ico`

## 11. Current Functional Status

### Implemented end to end

- Expenses
- Incomes
- Loans
- Land details
- Property taxes
- Master dashboard
- Manual/live/cached FX rate
- All five PDF/print statement modules
- Custom multi-year statement date picker
- Browser heartbeat/server shutdown
- Savings goals and contributions, stored separately from existing ledgers
- Agriculture-owned land details, season Expense/Earning records, harvest sales, and season financial totals, stored separately from the Lands module and household ledgers
- Read-only loan due reminders, browser notifications, and Windows scheduled-task support

### Partially implemented

- Investments: dynamic UI preview only; no persistence or API
- Bullet-loan renewal: backend mode exists, but the current UI only submits the settlement mode
- Mobile layout: statement date picker adapts, but other application screens are not fully mobile-optimized
