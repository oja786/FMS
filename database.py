"""Database initialization, schema management, and synthetic sample seeding.

All monetary values are stored as integer paise (1 INR = 100 paise) to avoid
floating-point precision issues.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "finance_management.db"

DEFAULT_CATEGORIES: list[dict[str, str]] = [
    {"name": "Salary", "type": "Income", "color": "#10b981", "icon": "briefcase"},
    {"name": "Business Income", "type": "Income", "color": "#059669", "icon": "trending-up"},
    {"name": "Food", "type": "Expense", "color": "#2563eb", "icon": "utensils"},
    {"name": "Transportation", "type": "Expense", "color": "#0284c7", "icon": "car"},
    {"name": "Shopping", "type": "Expense", "color": "#7c3aed", "icon": "shopping-bag"},
    {"name": "Education", "type": "Expense", "color": "#0d9488", "icon": "book-open"},
    {"name": "Healthcare", "type": "Expense", "color": "#dc2626", "icon": "heart-pulse"},
    {"name": "Entertainment", "type": "Expense", "color": "#d97706", "icon": "film"},
    {"name": "Electricity and Bills", "type": "Expense", "color": "#4f46e5", "icon": "zap"},
    {"name": "Other", "type": "Both", "color": "#64748b", "icon": "layers"},
]


def get_db_path() -> Path:
    """Return the configured SQLite database path."""
    env_path = os.environ.get("FINANCE_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys and Row factory enabled."""
    target = Path(db_path) if db_path else get_db_path()
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def rupees_to_paise(amount: Any) -> int:
    """Convert a rupee amount (str, int, float, Decimal) safely to integer paise.

    Raises ValueError for invalid, negative, zero, NaN/Inf, or >2 decimal values.
    """
    if amount is None or isinstance(amount, bool):
        raise ValueError("Amount is required.")

    try:
        raw_str = str(amount).strip().replace(",", "")
        if not raw_str:
            raise ValueError("Amount is required.")
        dec = Decimal(raw_str)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Amount must be a valid number.") from exc

    if not dec.is_finite():
        raise ValueError("Amount must be a finite number.")
    if dec <= 0:
        raise ValueError("Amount must be greater than zero.")

    # Enforce at most 2 decimal places so paise conversion is exact.
    exponent = dec.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        raise ValueError("Amount cannot have more than 2 decimal places.")

    paise = int((dec * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if paise <= 0:
        raise ValueError("Amount must be at least 0.01.")
    if paise > 10_000_000_000_00:  # 1,000 crore cap for sanity
        raise ValueError("Amount exceeds the maximum allowed limit.")
    return paise


def paise_to_rupees(paise: int) -> float:
    """Convert integer paise to a 2-decimal rupee value for JSON serialization."""
    return float((Decimal(paise) / Decimal("100")).quantize(Decimal("0.01")))


def paise_to_decimal_str(paise: int) -> str:
    """Format integer paise as an exact decimal string without currency symbol."""
    return f"{(Decimal(paise) / Decimal('100')).quantize(Decimal('0.01'))}"


def _shift_month(ref: date, months_back: int) -> tuple[int, int]:
    """Return (year, month) shifted backwards by `months_back` months."""
    total_months = ref.year * 12 + (ref.month - 1) - months_back
    year = total_months // 12
    month = (total_months % 12) + 1
    return year, month


def init_db(db_path: Path | str | None = None, seed_sample: bool = True) -> None:
    """Create database tables, indexes, default categories, and optional sample data."""
    conn = get_connection(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                type TEXT NOT NULL CHECK(type IN ('Income', 'Expense', 'Both')),
                color TEXT NOT NULL DEFAULT '#2563eb',
                icon TEXT NOT NULL DEFAULT 'layers',
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT NOT NULL CHECK(type IN ('Income', 'Expense')),
                amount_paise INTEGER NOT NULL CHECK(amount_paise > 0),
                category_id INTEGER NOT NULL,
                description TEXT NOT NULL,
                transaction_date TEXT NOT NULL,
                is_sample INTEGER NOT NULL DEFAULT 0 CHECK(is_sample IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE RESTRICT
            );

            CREATE INDEX IF NOT EXISTS idx_transactions_date
                ON transactions(transaction_date DESC);
            CREATE INDEX IF NOT EXISTS idx_transactions_category
                ON transactions(category_id);
            CREATE INDEX IF NOT EXISTS idx_transactions_type
                ON transactions(type);

            CREATE TABLE IF NOT EXISTS budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                year INTEGER NOT NULL CHECK(year >= 2000 AND year <= 2100),
                month INTEGER NOT NULL CHECK(month >= 1 AND month <= 12),
                category_id INTEGER,
                amount_paise INTEGER NOT NULL CHECK(amount_paise > 0),
                is_sample INTEGER NOT NULL DEFAULT 0 CHECK(is_sample IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE
            );

            CREATE UNIQUE INDEX IF NOT EXISTS idx_budgets_overall_unique
                ON budgets(year, month) WHERE category_id IS NULL;
            CREATE UNIQUE INDEX IF NOT EXISTS idx_budgets_category_unique
                ON budgets(year, month, category_id) WHERE category_id IS NOT NULL;
            """
        )

        # Ensure all standard categories exist.
        for cat in DEFAULT_CATEGORIES:
            conn.execute(
                """
                INSERT OR IGNORE INTO categories (name, type, color, icon)
                VALUES (?, ?, ?, ?)
                """,
                (cat["name"], cat["type"], cat["color"], cat["icon"]),
            )

        if seed_sample:
            tx_count = conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
            budget_count = conn.execute("SELECT COUNT(*) FROM budgets").fetchone()[0]
            if tx_count == 0 and budget_count == 0:
                _seed_sample_records(conn)

        conn.commit()
    finally:
        conn.close()


def _seed_sample_records(conn: sqlite3.Connection) -> None:
    """Populate synthetic sample transactions and budgets relative to today's date."""
    today = date.today()
    cat_rows = conn.execute("SELECT id, name FROM categories").fetchall()
    cat_map = {row["name"]: row["id"] for row in cat_rows}

    def clamped_date(months_back: int, day: int) -> str:
        yr, mo = _shift_month(today, months_back)
        if months_back == 0:
            safe_day = min(day, today.day)
        else:
            safe_day = min(day, 28)
        return f"{yr:04d}-{mo:02d}-{safe_day:02d}"

    # Synthetic sample transactions across the current and past 5 months.
    sample_transactions: list[tuple[str, int, str, str, str]] = [
        # Current month (month 0)
        ("Income", 75000_00, "Salary", "[Sample] Monthly Tech Salary", clamped_date(0, 1)),
        ("Income", 12500_00, "Business Income", "[Sample] Freelance UI Consulting", clamped_date(0, 5)),
        ("Expense", 4200_00, "Electricity and Bills", "[Sample] Electricity & Fiber Internet Bill", clamped_date(0, 3)),
        ("Expense", 6850_50, "Food", "[Sample] Monthly Groceries & Produce", clamped_date(0, 4)),
        ("Expense", 2450_00, "Transportation", "[Sample] Metro Pass & Fuel", clamped_date(0, 6)),
        ("Expense", 3890_00, "Shopping", "[Sample] Winter Jacket & Essentials", clamped_date(0, 7)),
        ("Expense", 2200_00, "Education", "[Sample] Python & Cloud Course Subscription", clamped_date(0, 8)),
        ("Expense", 1650_00, "Healthcare", "[Sample] Dental Checkup & Vitamins", clamped_date(0, 9)),
        ("Expense", 1480_00, "Entertainment", "[Sample] Weekend Cinema & Dining", clamped_date(0, 11)),
        ("Expense", 1920_75, "Food", "[Sample] Office Lunches & Coffee", clamped_date(0, 12)),
        # 1 month ago
        ("Income", 75000_00, "Salary", "[Sample] Monthly Tech Salary", clamped_date(1, 1)),
        ("Income", 9500_00, "Business Income", "[Sample] API Integration Workshop", clamped_date(1, 14)),
        ("Expense", 4450_00, "Electricity and Bills", "[Sample] Power, Gas & Mobile Plan", clamped_date(1, 4)),
        ("Expense", 7400_00, "Food", "[Sample] Supermart & Fresh Market", clamped_date(1, 7)),
        ("Expense", 3100_00, "Transportation", "[Sample] Cab Rides & Highway Toll", clamped_date(1, 10)),
        ("Expense", 5600_00, "Shopping", "[Sample] Home Kitchen Appliances", clamped_date(1, 15)),
        ("Expense", 1800_00, "Entertainment", "[Sample] Concert & Streaming Renewals", clamped_date(1, 19)),
        ("Expense", 1250_00, "Other", "[Sample] Family Gift & Stationery", clamped_date(1, 22)),
        # 2 months ago
        ("Income", 72000_00, "Salary", "[Sample] Monthly Tech Salary", clamped_date(2, 1)),
        ("Expense", 3980_00, "Electricity and Bills", "[Sample] Utility & Broadband Bills", clamped_date(2, 5)),
        ("Expense", 6200_00, "Food", "[Sample] Monthly Food & Pantry", clamped_date(2, 9)),
        ("Expense", 4500_00, "Education", "[Sample] Technical Certification Exam Fee", clamped_date(2, 12)),
        ("Expense", 2750_00, "Transportation", "[Sample] Train Tickets & Commute", clamped_date(2, 16)),
        ("Expense", 2900_00, "Healthcare", "[Sample] Annual Health Screening", clamped_date(2, 20)),
        # 3 months ago
        ("Income", 72000_00, "Salary", "[Sample] Monthly Tech Salary", clamped_date(3, 1)),
        ("Income", 14000_00, "Business Income", "[Sample] Web Dashboard Prototype", clamped_date(3, 18)),
        ("Expense", 4100_00, "Electricity and Bills", "[Sample] Electricity & Water Charges", clamped_date(3, 4)),
        ("Expense", 6500_00, "Food", "[Sample] Groceries & Meal Delivery", clamped_date(3, 11)),
        ("Expense", 4900_00, "Shopping", "[Sample] Office Desk Accessories", clamped_date(3, 17)),
        ("Expense", 2100_00, "Entertainment", "[Sample] Book Fair & Museum Visit", clamped_date(3, 24)),
        # 4 months ago
        ("Income", 72000_00, "Salary", "[Sample] Monthly Tech Salary", clamped_date(4, 1)),
        ("Expense", 3850_00, "Electricity and Bills", "[Sample] Monthly Utilities", clamped_date(4, 5)),
        ("Expense", 5900_00, "Food", "[Sample] Household Groceries", clamped_date(4, 10)),
        ("Expense", 2300_00, "Transportation", "[Sample] Fuel & Bike Service", clamped_date(4, 14)),
        ("Expense", 1950_00, "Education", "[Sample] Reference Books", clamped_date(4, 21)),
        # 5 months ago
        ("Income", 70000_00, "Salary", "[Sample] Monthly Tech Salary", clamped_date(5, 1)),
        ("Income", 8000_00, "Other", "[Sample] Annual Cashback & Refund", clamped_date(5, 12)),
        ("Expense", 4300_00, "Electricity and Bills", "[Sample] Summer AC & Utility Bill", clamped_date(5, 6)),
        ("Expense", 6100_00, "Food", "[Sample] Groceries & Dining Out", clamped_date(5, 13)),
        ("Expense", 3400_00, "Shopping", "[Sample] Footwear & Apparel", clamped_date(5, 20)),
        ("Expense", 2200_00, "Transportation", "[Sample] Commute & Metro Card", clamped_date(5, 25)),
    ]

    for tx_type, amount_paise, cat_name, desc, tx_date in sample_transactions:
        conn.execute(
            """
            INSERT INTO transactions (type, amount_paise, category_id, description, transaction_date, is_sample)
            VALUES (?, ?, ?, ?, ?, 1)
            """,
            (tx_type, amount_paise, cat_map[cat_name], desc, tx_date),
        )

    # Seed overall and category-wise budgets for current month and previous month.
    curr_year, curr_month = today.year, today.month
    prev_year, prev_month = _shift_month(today, 1)

    sample_budgets: list[tuple[int, int, str | None, int]] = [
        # Current month budgets
        (curr_year, curr_month, None, 35000_00),
        (curr_year, curr_month, "Food", 9500_00),  # ~92% used -> triggers "approaching" alert!
        (curr_year, curr_month, "Electricity and Bills", 4000_00),  # 105% used -> triggers "exceeded" alert!
        (curr_year, curr_month, "Transportation", 4000_00),
        (curr_year, curr_month, "Shopping", 5000_00),
        (curr_year, curr_month, "Entertainment", 2500_00),
        (curr_year, curr_month, "Education", 3000_00),
        (curr_year, curr_month, "Healthcare", 3000_00),
        # Previous month budgets
        (prev_year, prev_month, None, 32000_00),
        (prev_year, prev_month, "Food", 8000_00),
        (prev_year, prev_month, "Shopping", 5000_00),
        (prev_year, prev_month, "Electricity and Bills", 4500_00),
    ]

    for yr, mo, cat_name, amount_paise in sample_budgets:
        cat_id = cat_map[cat_name] if cat_name else None
        conn.execute(
            """
            INSERT INTO budgets (year, month, category_id, amount_paise, is_sample)
            VALUES (?, ?, ?, ?, 1)
            """,
            (yr, mo, cat_id, amount_paise),
        )
