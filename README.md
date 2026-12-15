# FinFlow — Personal Finance Management System

A full-stack **Personal Finance Management System** built with **HTML, CSS, JavaScript, Chart.js, Python Flask, and SQLite**. It enables users to record income and expenses, categorize transactions, configure monthly and category-wise budgets with spending alerts, and analyze financial trends through interactive reports.

> **Sample Data Notice:** On initial startup with an empty database, the application seeds **synthetic sample records** (clearly labeled with `[Sample]` and a `Sample` badge in the UI) so dashboards, charts, and budget alerts can be explored immediately. No real banking credentials or payment services are used.

---

## Features

- **Dashboard:** Displays Total Income, Total Expenses, Available Balance, Monthly Budget, Remaining Budget, Recent Transactions, Monthly Financial Summary chart, Category Expense chart, Budget Alerts, and Spending Insights.
- **Income & Expense Management (CRUD):** Add income/expenses, edit existing transactions in a modal dialog, delete transactions, and search/filter transaction history by type, category, month, and year.
- **Categories:** Supports `Salary`, `Business Income`, `Food`, `Transportation`, `Shopping`, `Education`, `Healthcare`, `Entertainment`, `Electricity and Bills`, and `Other`.
- **Monthly Budget Management:** Set an overall monthly budget and category-wise monthly budgets, track actual spending with color-coded progress bars, and view alerts when spending approaches (`>= 80%`) or exceeds (`>= 100%`) limits.
- **Reports & Analytics:** Interactive Chart.js visualizations (Monthly Income vs Expenses, Category-wise Expense Pie Chart, Monthly Spending Bar Chart), Highest Spending Categories table, Monthly Financial Summaries, and Month/Year filtering (including Full Year view).
- **Decimal-Safe Storage:** All monetary amounts are stored in SQLite as integer **paise** (`1 INR = 100 paise`) to prevent floating-point rounding errors.

---

## Project Structure

```text
Personal-Finance-Management/
├── app.py                     # Flask application, page routes, and REST API endpoints
├── database.py                # SQLite schema, decimal-safe paise helpers, sample seeding
├── finance_management.db      # SQLite database file (auto-created on first run)
├── requirements.txt           # Python dependencies
├── README.md                  # Setup and usage instructions
├── templates/
│   ├── base.html              # Shared sidebar layout
│   ├── index.html             # Dashboard page
│   ├── transactions.html      # Transaction history, filters, edit modal, delete
│   ├── add_transaction.html   # Add income/expense form
│   ├── budget.html            # Monthly & category budget management
│   └── reports.html           # Reports, Chart.js analytics, and insights
├── static/
│   ├── css/style.css          # Responsive blue/white/green theme styles
│   ├── js/
│   │   ├── chart.umd.min.js   # Chart.js library
│   │   └── script.js          # Fetch API integration and chart rendering
│   └── images/
└── tests/
    └── test_app.py            # Automated backend, API, DB, and validation tests
```

---

## Database Schema (`finance_management.db`)

1. **`categories`** — `id` (PK), `name` (UNIQUE), `type` (`Income` | `Expense` | `Both`), `color`, `icon`, `created_at`
2. **`transactions`** — `id` (PK), `type` (`Income` | `Expense`), `amount_paise` (`INTEGER > 0`), `category_id` (FK -> `categories.id`), `description`, `transaction_date` (`YYYY-MM-DD`), `is_sample`, `created_at`, `updated_at`
3. **`budgets`** — `id` (PK), `year`, `month`, `category_id` (`NULL` for overall monthly budget, or FK -> `categories.id`), `amount_paise` (`INTEGER > 0`), `is_sample`, `created_at`, `updated_at`

---

## REST API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/categories` | List categories (optional `?type=Income\|Expense`) |
| `GET` | `/api/transactions` | List/filter transactions (`?type=&category_id=&month=&year=&search=&limit=`) |
| `GET` | `/api/transactions/<id>` | Get a single transaction |
| `POST` | `/api/transactions` | Create a new transaction |
| `PUT` | `/api/transactions/<id>` | Update an existing transaction |
| `DELETE` | `/api/transactions/<id>` | Delete a transaction |
| `GET` | `/api/budgets` | Get overall & category budgets with actual spending & alerts (`?year=&month=`) |
| `POST` | `/api/budgets` | Create or update an overall or category budget |
| `DELETE` | `/api/budgets/<id>` | Delete a budget |
| `GET` | `/api/summary` | Dashboard totals, monthly budget status, recent transactions, insights |
| `GET` | `/api/reports` | Chart datasets, category breakdown, monthly summaries, insights (`?year=&month=`) |

---

## Setup & Running in Visual Studio Code

1. **Open the Project in VS Code:**
   - Open Visual Studio Code -> **File > Open Folder...** -> select `Personal-Finance-Management`.

2. **Open the Integrated Terminal** (`Ctrl + `` `):
   Create and activate a virtual environment (if not already created):

   **Windows (PowerShell):**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

   **macOS / Linux:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Run the Flask Application:**
   ```powershell
   python app.py
   ```

4. **Open in Browser:**
   Visit `http://127.0.0.1:5000` in your browser.

---

## Running Automated Tests

```powershell
pytest -v
```
