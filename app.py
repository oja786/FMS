"""Flask backend and REST API for the Personal Finance Management System."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from typing import Any

from flask import Flask, jsonify, render_template, request

from database import (
    get_connection,
    init_db,
    paise_to_rupees,
    rupees_to_paise,
)

MONTH_NAMES = [
    "",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
MONTH_SHORT = [
    "",
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]


def create_app(db_path: str | None = None, seed_sample: bool = True) -> Flask:
    """Application factory creating and configuring the Flask app."""
    app = Flask(__name__)
    app.config["JSON_SORT_KEYS"] = False
    if db_path:
        app.config["DB_PATH"] = db_path
    else:
        app.config["DB_PATH"] = None

    init_db(app.config["DB_PATH"], seed_sample=seed_sample)

    def db() -> sqlite3.Connection:
        return get_connection(app.config["DB_PATH"])

    # ------------------------------------------------------------------
    # Helper validators & serializers
    # ------------------------------------------------------------------
    def parse_year_month(
        year_raw: Any, month_raw: Any, allow_all_month: bool = False
    ) -> tuple[int, int]:
        today = date.today()
        try:
            year = int(year_raw) if year_raw not in (None, "") else today.year
        except (TypeError, ValueError) as exc:
            raise ValueError("Year must be a valid integer.") from exc
        if year < 2000 or year > 2100:
            raise ValueError("Year must be between 2000 and 2100.")

        if allow_all_month and str(month_raw).lower() in ("all", "0"):
            return year, 0

        try:
            month = int(month_raw) if month_raw not in (None, "") else today.month
        except (TypeError, ValueError) as exc:
            raise ValueError("Month must be a valid integer.") from exc
        if month < 1 or month > 12:
            raise ValueError("Month must be between 1 and 12.")
        return year, month

    def validate_transaction_payload(
        data: dict[str, Any], conn: sqlite3.Connection
    ) -> dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("Request body must be a JSON object.")

        tx_type = str(data.get("type", "")).strip()
        if tx_type not in ("Income", "Expense"):
            raise ValueError("Transaction type must be 'Income' or 'Expense'.")

        amount_paise = rupees_to_paise(data.get("amount"))

        raw_cat_id = data.get("category_id")
        try:
            category_id = int(raw_cat_id)
        except (TypeError, ValueError) as exc:
            raise ValueError("Please select a valid category.") from exc

        cat_row = conn.execute(
            "SELECT id, name, type FROM categories WHERE id = ?", (category_id,)
        ).fetchone()
        if not cat_row:
            raise ValueError("Selected category does not exist.")
        if cat_row["type"] not in (tx_type, "Both"):
            raise ValueError(
                f"Category '{cat_row['name']}' cannot be used for {tx_type} transactions."
            )

        description = str(data.get("description", "")).strip()
        if not description:
            raise ValueError("Description is required.")
        if len(description) > 200:
            raise ValueError("Description must be 200 characters or fewer.")

        date_str = str(data.get("transaction_date", "")).strip()
        if not date_str:
            raise ValueError("Transaction date is required.")
        try:
            parsed_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError as exc:
            raise ValueError("Transaction date must use YYYY-MM-DD format.") from exc

        if parsed_date.year < 2000 or parsed_date.year > 2100:
            raise ValueError("Transaction year must be between 2000 and 2100.")

        return {
            "type": tx_type,
            "amount_paise": amount_paise,
            "category_id": category_id,
            "description": description,
            "transaction_date": parsed_date.isoformat(),
        }

    def serialize_transaction(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "type": row["type"],
            "amount_paise": row["amount_paise"],
            "amount": paise_to_rupees(row["amount_paise"]),
            "category_id": row["category_id"],
            "category_name": row["category_name"],
            "category_color": row["category_color"],
            "description": row["description"],
            "transaction_date": row["transaction_date"],
            "is_sample": bool(row["is_sample"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def compute_budget_overview(
        conn: sqlite3.Connection, year: int, month: int
    ) -> dict[str, Any]:
        month_prefix = f"{year:04d}-{month:02d}-%"

        total_spent_row = conn.execute(
            """
            SELECT COALESCE(SUM(amount_paise), 0) AS total_spent
            FROM transactions
            WHERE type = 'Expense' AND transaction_date LIKE ?
            """,
            (month_prefix,),
        ).fetchone()
        total_spent_paise = int(total_spent_row["total_spent"])

        cat_spent_rows = conn.execute(
            """
            SELECT category_id, COALESCE(SUM(amount_paise), 0) AS spent_paise
            FROM transactions
            WHERE type = 'Expense' AND transaction_date LIKE ?
            GROUP BY category_id
            """,
            (month_prefix,),
        ).fetchall()
        spent_by_cat = {r["category_id"]: int(r["spent_paise"]) for r in cat_spent_rows}

        budget_rows = conn.execute(
            """
            SELECT b.id, b.year, b.month, b.category_id, b.amount_paise, b.is_sample,
                   b.updated_at, c.name AS category_name, c.color AS category_color
            FROM budgets b
            LEFT JOIN categories c ON b.category_id = c.id
            WHERE b.year = ? AND b.month = ?
            ORDER BY (b.category_id IS NOT NULL), c.name ASC
            """,
            (year, month),
        ).fetchall()

        overall_budget = None
        category_budgets: list[dict[str, Any]] = []
        alerts: list[dict[str, Any]] = []

        def build_budget_entry(row: sqlite3.Row, spent_paise: int) -> dict[str, Any]:
            limit_paise = int(row["amount_paise"])
            remaining_paise = limit_paise - spent_paise
            pct = round((spent_paise / limit_paise) * 100, 1) if limit_paise > 0 else 0.0
            if pct >= 100:
                status = "exceeded"
            elif pct >= 80:
                status = "warning"
            else:
                status = "safe"

            label = row["category_name"] if row["category_id"] else "Overall Monthly Budget"
            entry = {
                "id": row["id"],
                "year": row["year"],
                "month": row["month"],
                "category_id": row["category_id"],
                "category_name": label,
                "category_color": row["category_color"] or "#2563eb",
                "amount_paise": limit_paise,
                "amount": paise_to_rupees(limit_paise),
                "spent_paise": spent_paise,
                "spent": paise_to_rupees(spent_paise),
                "remaining_paise": remaining_paise,
                "remaining": paise_to_rupees(remaining_paise),
                "percent_used": pct,
                "status": status,
                "is_sample": bool(row["is_sample"]),
                "updated_at": row["updated_at"],
            }
            if status in ("warning", "exceeded"):
                if status == "exceeded":
                    msg = (
                        f"{label} budget exceeded ({pct:.1f}% used: "
                        f"spent ₹{entry['spent']:,.2f} of ₹{entry['amount']:,.2f})."
                    )
                else:
                    msg = (
                        f"{label} budget is approaching limit ({pct:.1f}% used: "
                        f"spent ₹{entry['spent']:,.2f} of ₹{entry['amount']:,.2f})."
                    )
                alerts.append(
                    {
                        "budget_id": row["id"],
                        "category_id": row["category_id"],
                        "label": label,
                        "status": status,
                        "percent_used": pct,
                        "message": msg,
                    }
                )
            return entry

        budgeted_cat_ids: set[int] = set()
        for row in budget_rows:
            if row["category_id"] is None:
                overall_budget = build_budget_entry(row, total_spent_paise)
            else:
                budgeted_cat_ids.add(row["category_id"])
                spent = spent_by_cat.get(row["category_id"], 0)
                category_budgets.append(build_budget_entry(row, spent))

        # Include unbudgeted categories that had spending this month for visibility
        unbudgeted_spending: list[dict[str, Any]] = []
        if spent_by_cat:
            cats = conn.execute("SELECT id, name, color FROM categories").fetchall()
            cat_lookup = {c["id"]: c for c in cats}
            for cat_id, spent_paise in spent_by_cat.items():
                if cat_id not in budgeted_cat_ids and spent_paise > 0:
                    cat_info = cat_lookup.get(cat_id)
                    if cat_info:
                        unbudgeted_spending.append(
                            {
                                "category_id": cat_id,
                                "category_name": cat_info["name"],
                                "category_color": cat_info["color"],
                                "spent_paise": spent_paise,
                                "spent": paise_to_rupees(spent_paise),
                            }
                        )
            unbudgeted_spending.sort(key=lambda x: x["spent_paise"], reverse=True)

        allocated_category_paise = sum(b["amount_paise"] for b in category_budgets)

        return {
            "year": year,
            "month": month,
            "month_label": f"{MONTH_NAMES[month]} {year}",
            "overall_budget": overall_budget,
            "category_budgets": category_budgets,
            "unbudgeted_spending": unbudgeted_spending,
            "total_spent_paise": total_spent_paise,
            "total_spent": paise_to_rupees(total_spent_paise),
            "allocated_category_paise": allocated_category_paise,
            "allocated_category": paise_to_rupees(allocated_category_paise),
            "alerts": alerts,
        }

    def generate_insights(
        conn: sqlite3.Connection,
        year: int,
        month: int,
        monthly_income_paise: int,
        monthly_expense_paise: int,
        category_breakdown: list[dict[str, Any]],
        budget_overview: dict[str, Any],
    ) -> list[dict[str, str]]:
        insights: list[dict[str, str]] = []

        if month == 0:
            # Yearly insights mode
            if category_breakdown:
                top = category_breakdown[0]
                insights.append(
                    {
                        "level": "info",
                        "title": "Highest Spending Category (Annual)",
                        "detail": (
                            f"{top['category_name']} accounts for {top['percentage']:.1f}% "
                            f"of your {year} expenses (₹{top['amount']:,.2f})."
                        ),
                    }
                )
            if monthly_income_paise > 0:
                savings_rate = (
                    (monthly_income_paise - monthly_expense_paise) / monthly_income_paise
                ) * 100
                level = "success" if savings_rate >= 20 else ("warning" if savings_rate >= 0 else "danger")
                insights.append(
                    {
                        "level": level,
                        "title": "Annual Savings Rate",
                        "detail": (
                            f"You saved {savings_rate:.1f}% of your income in {year} "
                            f"(net ₹{paise_to_rupees(monthly_income_paise - monthly_expense_paise):,.2f})."
                        ),
                    }
                )
            if not insights:
                insights.append(
                    {
                        "level": "info",
                        "title": "No Annual Activity Yet",
                        "detail": f"Add transactions in {year} to unlock spending insights.",
                    }
                )
            return insights

        # Monthly insights
        if monthly_expense_paise == 0 and monthly_income_paise == 0:
            insights.append(
                {
                    "level": "info",
                    "title": "No Transactions Recorded",
                    "detail": (
                        f"There are no saved transactions for {MONTH_NAMES[month]} {year}. "
                        "Add income or expenses to generate personalized insights."
                    ),
                }
            )
            return insights

        if category_breakdown:
            top = category_breakdown[0]
            insights.append(
                {
                    "level": "info" if top["percentage"] < 40 else "warning",
                    "title": "Top Expense Driver",
                    "detail": (
                        f"{top['category_name']} is your highest spending category in "
                        f"{MONTH_NAMES[month]} {year} at ₹{top['amount']:,.2f} "
                        f"({top['percentage']:.1f}% of monthly expenses)."
                    ),
                }
            )

        # Previous month comparison
        prev_year, prev_month = (year - 1, 12) if month == 1 else (year, month - 1)
        prev_prefix = f"{prev_year:04d}-{prev_month:02d}-%"
        prev_exp_paise = int(
            conn.execute(
                """
                SELECT COALESCE(SUM(amount_paise), 0)
                FROM transactions
                WHERE type = 'Expense' AND transaction_date LIKE ?
                """,
                (prev_prefix,),
            ).fetchone()[0]
        )
        if prev_exp_paise > 0 and monthly_expense_paise > 0:
            diff_pct = ((monthly_expense_paise - prev_exp_paise) / prev_exp_paise) * 100
            if diff_pct > 5:
                insights.append(
                    {
                        "level": "warning",
                        "title": "Spending Increased vs Last Month",
                        "detail": (
                            f"Expenses are up {diff_pct:.1f}% compared to "
                            f"{MONTH_NAMES[prev_month]} {prev_year} "
                            f"(₹{paise_to_rupees(monthly_expense_paise):,.2f} vs "
                            f"₹{paise_to_rupees(prev_exp_paise):,.2f})."
                        ),
                    }
                )
            elif diff_pct < -5:
                insights.append(
                    {
                        "level": "success",
                        "title": "Spending Reduced vs Last Month",
                        "detail": (
                            f"Great job! Expenses are down {abs(diff_pct):.1f}% compared to "
                            f"{MONTH_NAMES[prev_month]} {prev_year}."
                        ),
                    }
                )

        # Savings rate insight
        if monthly_income_paise > 0:
            net_paise = monthly_income_paise - monthly_expense_paise
            savings_rate = (net_paise / monthly_income_paise) * 100
            if savings_rate < 0:
                insights.append(
                    {
                        "level": "danger",
                        "title": "Monthly Deficit Alert",
                        "detail": (
                            f"Your expenses exceed income by "
                            f"₹{paise_to_rupees(abs(net_paise)):,.2f} this month."
                        ),
                    }
                )
            elif savings_rate >= 25:
                insights.append(
                    {
                        "level": "success",
                        "title": "Healthy Savings Rate",
                        "detail": (
                            f"You are saving {savings_rate:.1f}% of your income in "
                            f"{MONTH_NAMES[month]} {year} (₹{paise_to_rupees(net_paise):,.2f})."
                        ),
                    }
                )
            else:
                insights.append(
                    {
                        "level": "info",
                        "title": "Moderate Savings Rate",
                        "detail": (
                            f"Your current savings rate is {savings_rate:.1f}% "
                            f"(₹{paise_to_rupees(net_paise):,.2f}). Aiming for 20%+ builds a strong buffer."
                        ),
                    }
                )

        # Budget alerts summary
        for alert in budget_overview["alerts"][:2]:
            insights.append(
                {
                    "level": "danger" if alert["status"] == "exceeded" else "warning",
                    "title": f"Budget Alert: {alert['label']}",
                    "detail": alert["message"],
                }
            )

        return insights

    # ------------------------------------------------------------------
    # Page routes
    # ------------------------------------------------------------------
    @app.route("/")
    def index_page() -> str:
        return render_template("index.html", active_page="dashboard")

    @app.route("/transactions")
    def transactions_page() -> str:
        return render_template("transactions.html", active_page="transactions")

    @app.route("/add-transaction")
    def add_transaction_page() -> str:
        return render_template("add_transaction.html", active_page="add_transaction")

    @app.route("/budget")
    def budget_page() -> str:
        return render_template("budget.html", active_page="budget")

    @app.route("/reports")
    def reports_page() -> str:
        return render_template("reports.html", active_page="reports")

    # ------------------------------------------------------------------
    # REST API: Categories
    # ------------------------------------------------------------------
    @app.route("/api/categories", methods=["GET"])
    def api_get_categories():
        tx_type = request.args.get("type", "").strip()
        conn = db()
        try:
            if tx_type in ("Income", "Expense"):
                rows = conn.execute(
                    """
                    SELECT id, name, type, color, icon
                    FROM categories
                    WHERE type = ? OR type = 'Both'
                    ORDER BY CASE WHEN name = 'Other' THEN 1 ELSE 0 END, name ASC
                    """,
                    (tx_type,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, name, type, color, icon
                    FROM categories
                    ORDER BY type ASC, CASE WHEN name = 'Other' THEN 1 ELSE 0 END, name ASC
                    """
                ).fetchall()
            return jsonify({"categories": [dict(r) for r in rows]}), 200
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # REST API: Transactions (CRUD)
    # ------------------------------------------------------------------
    @app.route("/api/transactions", methods=["GET"])
    def api_list_transactions():
        tx_type = request.args.get("type", "").strip()
        category_id_raw = request.args.get("category_id", "").strip()
        month_raw = request.args.get("month", "").strip()
        year_raw = request.args.get("year", "").strip()
        search = request.args.get("search", "").strip()
        limit_raw = request.args.get("limit", "").strip()

        clauses: list[str] = []
        params: list[Any] = []

        if tx_type:
            if tx_type not in ("Income", "Expense"):
                return jsonify({"error": "Invalid transaction type filter."}), 400
            clauses.append("t.type = ?")
            params.append(tx_type)

        if category_id_raw:
            try:
                cat_id = int(category_id_raw)
            except ValueError:
                return jsonify({"error": "Invalid category_id filter."}), 400
            clauses.append("t.category_id = ?")
            params.append(cat_id)

        if year_raw and month_raw:
            try:
                yr, mo = parse_year_month(year_raw, month_raw)
            except ValueError as exc:
                return jsonify({"error": str(exc)}), 400
            clauses.append("t.transaction_date LIKE ?")
            params.append(f"{yr:04d}-{mo:02d}-%")
        elif year_raw:
            try:
                yr, _ = parse_year_month(year_raw, 1)
            except ValueError as exc:
                return jsonify({"error": str(exc)}), 400
            clauses.append("t.transaction_date LIKE ?")
            params.append(f"{yr:04d}-%")
        elif month_raw:
            try:
                _, mo = parse_year_month(date.today().year, month_raw)
            except ValueError as exc:
                return jsonify({"error": str(exc)}), 400
            clauses.append("substr(t.transaction_date, 6, 2) = ?")
            params.append(f"{mo:02d}")

        if search:
            clauses.append("(t.description LIKE ? OR c.name LIKE ?)")
            like = f"%{search}%"
            params.extend([like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        limit_sql = ""
        limit_params: list[Any] = []
        if limit_raw:
            try:
                limit_val = int(limit_raw)
                if limit_val < 1 or limit_val > 500:
                    raise ValueError()
            except ValueError:
                return jsonify({"error": "Limit must be an integer between 1 and 500."}), 400
            limit_sql = "LIMIT ?"
            limit_params.append(limit_val)

        conn = db()
        try:
            rows = conn.execute(
                f"""
                SELECT t.*, c.name AS category_name, c.color AS category_color
                FROM transactions t
                JOIN categories c ON t.category_id = c.id
                {where_sql}
                ORDER BY t.transaction_date DESC, t.id DESC
                {limit_sql}
                """,
                params + limit_params,
            ).fetchall()

            totals_row = conn.execute(
                f"""
                SELECT
                    COALESCE(SUM(CASE WHEN t.type = 'Income' THEN t.amount_paise ELSE 0 END), 0) AS income_paise,
                    COALESCE(SUM(CASE WHEN t.type = 'Expense' THEN t.amount_paise ELSE 0 END), 0) AS expense_paise
                FROM transactions t
                JOIN categories c ON t.category_id = c.id
                {where_sql}
                """,
                params,
            ).fetchone()

            income_paise = int(totals_row["income_paise"])
            expense_paise = int(totals_row["expense_paise"])
            net_paise = income_paise - expense_paise

            return (
                jsonify(
                    {
                        "transactions": [serialize_transaction(r) for r in rows],
                        "count": len(rows),
                        "totals": {
                            "income_paise": income_paise,
                            "income": paise_to_rupees(income_paise),
                            "expense_paise": expense_paise,
                            "expense": paise_to_rupees(expense_paise),
                            "net_paise": net_paise,
                            "net": paise_to_rupees(net_paise),
                        },
                    }
                ),
                200,
            )
        finally:
            conn.close()

    @app.route("/api/transactions/<int:tx_id>", methods=["GET"])
    def api_get_transaction(tx_id: int):
        conn = db()
        try:
            row = conn.execute(
                """
                SELECT t.*, c.name AS category_name, c.color AS category_color
                FROM transactions t
                JOIN categories c ON t.category_id = c.id
                WHERE t.id = ?
                """,
                (tx_id,),
            ).fetchone()
            if not row:
                return jsonify({"error": "Transaction not found."}), 404
            return jsonify({"transaction": serialize_transaction(row)}), 200
        finally:
            conn.close()

    @app.route("/api/transactions", methods=["POST"])
    def api_create_transaction():
        payload = request.get_json(silent=True)
        if payload is None:
            return jsonify({"error": "Invalid or missing JSON payload."}), 400

        conn = db()
        try:
            clean = validate_transaction_payload(payload, conn)
            cursor = conn.execute(
                """
                INSERT INTO transactions (type, amount_paise, category_id, description, transaction_date, is_sample)
                VALUES (?, ?, ?, ?, ?, 0)
                """,
                (
                    clean["type"],
                    clean["amount_paise"],
                    clean["category_id"],
                    clean["description"],
                    clean["transaction_date"],
                ),
            )
            conn.commit()
            created = conn.execute(
                """
                SELECT t.*, c.name AS category_name, c.color AS category_color
                FROM transactions t
                JOIN categories c ON t.category_id = c.id
                WHERE t.id = ?
                """,
                (cursor.lastrowid,),
            ).fetchone()
            return (
                jsonify(
                    {
                        "message": "Transaction added successfully.",
                        "transaction": serialize_transaction(created),
                    }
                ),
                201,
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        finally:
            conn.close()

    @app.route("/api/transactions/<int:tx_id>", methods=["PUT"])
    def api_update_transaction(tx_id: int):
        payload = request.get_json(silent=True)
        if payload is None:
            return jsonify({"error": "Invalid or missing JSON payload."}), 400

        conn = db()
        try:
            existing = conn.execute(
                "SELECT id FROM transactions WHERE id = ?", (tx_id,)
            ).fetchone()
            if not existing:
                return jsonify({"error": "Transaction not found."}), 404

            clean = validate_transaction_payload(payload, conn)
            conn.execute(
                """
                UPDATE transactions
                SET type = ?, amount_paise = ?, category_id = ?, description = ?,
                    transaction_date = ?, is_sample = 0, updated_at = datetime('now')
                WHERE id = ?
                """,
                (
                    clean["type"],
                    clean["amount_paise"],
                    clean["category_id"],
                    clean["description"],
                    clean["transaction_date"],
                    tx_id,
                ),
            )
            conn.commit()
            updated = conn.execute(
                """
                SELECT t.*, c.name AS category_name, c.color AS category_color
                FROM transactions t
                JOIN categories c ON t.category_id = c.id
                WHERE t.id = ?
                """,
                (tx_id,),
            ).fetchone()
            return (
                jsonify(
                    {
                        "message": "Transaction updated successfully.",
                        "transaction": serialize_transaction(updated),
                    }
                ),
                200,
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        finally:
            conn.close()

    @app.route("/api/transactions/<int:tx_id>", methods=["DELETE"])
    def api_delete_transaction(tx_id: int):
        conn = db()
        try:
            existing = conn.execute(
                "SELECT id FROM transactions WHERE id = ?", (tx_id,)
            ).fetchone()
            if not existing:
                return jsonify({"error": "Transaction not found."}), 404
            conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
            conn.commit()
            return (
                jsonify(
                    {
                        "message": "Transaction deleted successfully.",
                        "deleted_id": tx_id,
                    }
                ),
                200,
            )
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # REST API: Budgets
    # ------------------------------------------------------------------
    @app.route("/api/budgets", methods=["GET"])
    def api_get_budgets():
        try:
            year, month = parse_year_month(
                request.args.get("year"), request.args.get("month")
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        conn = db()
        try:
            overview = compute_budget_overview(conn, year, month)
            return jsonify(overview), 200
        finally:
            conn.close()

    @app.route("/api/budgets", methods=["POST"])
    def api_upsert_budget():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Invalid or missing JSON payload."}), 400

        conn = db()
        try:
            year, month = parse_year_month(payload.get("year"), payload.get("month"))
            amount_paise = rupees_to_paise(payload.get("amount"))

            raw_cat = payload.get("category_id")
            if raw_cat in (None, "", "overall"):
                category_id = None
            else:
                try:
                    category_id = int(raw_cat)
                except (TypeError, ValueError) as exc:
                    raise ValueError("Invalid category selection.") from exc
                cat_row = conn.execute(
                    "SELECT id, name, type FROM categories WHERE id = ?",
                    (category_id,),
                ).fetchone()
                if not cat_row:
                    raise ValueError("Selected category does not exist.")
                if cat_row["type"] not in ("Expense", "Both"):
                    raise ValueError(
                        f"Budgets can only be set for Expense categories, not '{cat_row['name']}'."
                    )

            if category_id is None:
                existing = conn.execute(
                    "SELECT id FROM budgets WHERE year = ? AND month = ? AND category_id IS NULL",
                    (year, month),
                ).fetchone()
            else:
                existing = conn.execute(
                    "SELECT id FROM budgets WHERE year = ? AND month = ? AND category_id = ?",
                    (year, month, category_id),
                ).fetchone()

            if existing:
                conn.execute(
                    """
                    UPDATE budgets
                    SET amount_paise = ?, is_sample = 0, updated_at = datetime('now')
                    WHERE id = ?
                    """,
                    (amount_paise, existing["id"]),
                )
                status_code = 200
                message = "Budget updated successfully."
            else:
                conn.execute(
                    """
                    INSERT INTO budgets (year, month, category_id, amount_paise, is_sample)
                    VALUES (?, ?, ?, ?, 0)
                    """,
                    (year, month, category_id, amount_paise),
                )
                status_code = 201
                message = "Budget saved successfully."

            conn.commit()
            overview = compute_budget_overview(conn, year, month)
            overview["message"] = message
            return jsonify(overview), status_code
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        finally:
            conn.close()

    @app.route("/api/budgets/<int:budget_id>", methods=["DELETE"])
    def api_delete_budget(budget_id: int):
        conn = db()
        try:
            existing = conn.execute(
                "SELECT id FROM budgets WHERE id = ?", (budget_id,)
            ).fetchone()
            if not existing:
                return jsonify({"error": "Budget not found."}), 404
            conn.execute("DELETE FROM budgets WHERE id = ?", (budget_id,))
            conn.commit()
            return (
                jsonify(
                    {
                        "message": "Budget deleted successfully.",
                        "deleted_id": budget_id,
                    }
                ),
                200,
            )
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # REST API: Dashboard Summary
    # ------------------------------------------------------------------
    @app.route("/api/summary", methods=["GET"])
    def api_summary():
        try:
            year, month = parse_year_month(
                request.args.get("year"), request.args.get("month")
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        month_prefix = f"{year:04d}-{month:02d}-%"
        conn = db()
        try:
            all_time = conn.execute(
                """
                SELECT
                    COALESCE(SUM(CASE WHEN type = 'Income' THEN amount_paise ELSE 0 END), 0) AS income_paise,
                    COALESCE(SUM(CASE WHEN type = 'Expense' THEN amount_paise ELSE 0 END), 0) AS expense_paise,
                    COUNT(*) AS total_count
                FROM transactions
                """
            ).fetchone()

            monthly = conn.execute(
                """
                SELECT
                    COALESCE(SUM(CASE WHEN type = 'Income' THEN amount_paise ELSE 0 END), 0) AS income_paise,
                    COALESCE(SUM(CASE WHEN type = 'Expense' THEN amount_paise ELSE 0 END), 0) AS expense_paise,
                    COUNT(*) AS month_count
                FROM transactions
                WHERE transaction_date LIKE ?
                """,
                (month_prefix,),
            ).fetchone()

            total_income_paise = int(all_time["income_paise"])
            total_expenses_paise = int(all_time["expense_paise"])
            available_balance_paise = total_income_paise - total_expenses_paise

            monthly_income_paise = int(monthly["income_paise"])
            monthly_expenses_paise = int(monthly["expense_paise"])
            monthly_net_paise = monthly_income_paise - monthly_expenses_paise
            savings_rate = (
                round((monthly_net_paise / monthly_income_paise) * 100, 1)
                if monthly_income_paise > 0
                else 0.0
            )

            budget_overview = compute_budget_overview(conn, year, month)
            overall = budget_overview["overall_budget"]
            monthly_budget_paise = overall["amount_paise"] if overall else 0
            remaining_budget_paise = (
                overall["remaining_paise"] if overall else -monthly_expenses_paise
            )

            recent_rows = conn.execute(
                """
                SELECT t.*, c.name AS category_name, c.color AS category_color
                FROM transactions t
                JOIN categories c ON t.category_id = c.id
                ORDER BY t.transaction_date DESC, t.id DESC
                LIMIT 8
                """
            ).fetchall()

            cat_rows = conn.execute(
                """
                SELECT c.id AS category_id, c.name AS category_name, c.color AS category_color,
                       COALESCE(SUM(t.amount_paise), 0) AS amount_paise,
                       COUNT(t.id) AS tx_count
                FROM transactions t
                JOIN categories c ON t.category_id = c.id
                WHERE t.type = 'Expense' AND t.transaction_date LIKE ?
                GROUP BY c.id
                ORDER BY amount_paise DESC
                """,
                (month_prefix,),
            ).fetchall()

            category_breakdown = []
            for row in cat_rows:
                amt_paise = int(row["amount_paise"])
                pct = (
                    round((amt_paise / monthly_expenses_paise) * 100, 1)
                    if monthly_expenses_paise > 0
                    else 0.0
                )
                category_breakdown.append(
                    {
                        "category_id": row["category_id"],
                        "category_name": row["category_name"],
                        "category_color": row["category_color"],
                        "amount_paise": amt_paise,
                        "amount": paise_to_rupees(amt_paise),
                        "percentage": pct,
                        "tx_count": row["tx_count"],
                    }
                )

            insights = generate_insights(
                conn,
                year,
                month,
                monthly_income_paise,
                monthly_expenses_paise,
                category_breakdown,
                budget_overview,
            )

            return (
                jsonify(
                    {
                        "period": {
                            "year": year,
                            "month": month,
                            "month_label": f"{MONTH_NAMES[month]} {year}",
                        },
                        "all_time": {
                            "total_income_paise": total_income_paise,
                            "total_income": paise_to_rupees(total_income_paise),
                            "total_expenses_paise": total_expenses_paise,
                            "total_expenses": paise_to_rupees(total_expenses_paise),
                            "available_balance_paise": available_balance_paise,
                            "available_balance": paise_to_rupees(available_balance_paise),
                            "transaction_count": all_time["total_count"],
                        },
                        "monthly": {
                            "income_paise": monthly_income_paise,
                            "income": paise_to_rupees(monthly_income_paise),
                            "expenses_paise": monthly_expenses_paise,
                            "expenses": paise_to_rupees(monthly_expenses_paise),
                            "net_savings_paise": monthly_net_paise,
                            "net_savings": paise_to_rupees(monthly_net_paise),
                            "savings_rate": savings_rate,
                            "transaction_count": monthly["month_count"],
                            "has_budget": overall is not None,
                            "budget_paise": monthly_budget_paise,
                            "budget": paise_to_rupees(monthly_budget_paise),
                            "remaining_budget_paise": remaining_budget_paise,
                            "remaining_budget": paise_to_rupees(remaining_budget_paise),
                            "budget_percent_used": overall["percent_used"] if overall else 0.0,
                            "budget_status": overall["status"] if overall else "unset",
                        },
                        "recent_transactions": [
                            serialize_transaction(r) for r in recent_rows
                        ],
                        "budget_overview": budget_overview,
                        "category_breakdown": category_breakdown,
                        "insights": insights,
                    }
                ),
                200,
            )
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # REST API: Reports & Analytics
    # ------------------------------------------------------------------
    @app.route("/api/reports", methods=["GET"])
    def api_reports():
        try:
            year, month = parse_year_month(
                request.args.get("year"),
                request.args.get("month"),
                allow_all_month=True,
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        period_like = f"{year:04d}-%" if month == 0 else f"{year:04d}-{month:02d}-%"
        year_like = f"{year:04d}-%"

        conn = db()
        try:
            # 12-month trend for the selected year
            monthly_rows = conn.execute(
                """
                SELECT
                    CAST(substr(transaction_date, 6, 2) AS INTEGER) AS mo,
                    COALESCE(SUM(CASE WHEN type = 'Income' THEN amount_paise ELSE 0 END), 0) AS income_paise,
                    COALESCE(SUM(CASE WHEN type = 'Expense' THEN amount_paise ELSE 0 END), 0) AS expense_paise
                FROM transactions
                WHERE transaction_date LIKE ?
                GROUP BY mo
                ORDER BY mo ASC
                """,
                (year_like,),
            ).fetchall()
            trend_map = {
                int(r["mo"]): (int(r["income_paise"]), int(r["expense_paise"]))
                for r in monthly_rows
            }

            monthly_trend = []
            for m in range(1, 13):
                inc_p, exp_p = trend_map.get(m, (0, 0))
                monthly_trend.append(
                    {
                        "month": m,
                        "label": MONTH_SHORT[m],
                        "month_name": MONTH_NAMES[m],
                        "income_paise": inc_p,
                        "income": paise_to_rupees(inc_p),
                        "expenses_paise": exp_p,
                        "expenses": paise_to_rupees(exp_p),
                        "net_paise": inc_p - exp_p,
                        "net": paise_to_rupees(inc_p - exp_p),
                    }
                )

            # Period totals
            totals = conn.execute(
                """
                SELECT
                    COALESCE(SUM(CASE WHEN type = 'Income' THEN amount_paise ELSE 0 END), 0) AS income_paise,
                    COALESCE(SUM(CASE WHEN type = 'Expense' THEN amount_paise ELSE 0 END), 0) AS expense_paise,
                    COUNT(*) AS tx_count
                FROM transactions
                WHERE transaction_date LIKE ?
                """,
                (period_like,),
            ).fetchone()
            income_paise = int(totals["income_paise"])
            expense_paise = int(totals["expense_paise"])
            net_paise = income_paise - expense_paise

            # Expense category breakdown
            exp_cats = conn.execute(
                """
                SELECT c.id AS category_id, c.name AS category_name, c.color AS category_color,
                       COALESCE(SUM(t.amount_paise), 0) AS amount_paise,
                       COUNT(t.id) AS tx_count
                FROM transactions t
                JOIN categories c ON t.category_id = c.id
                WHERE t.type = 'Expense' AND t.transaction_date LIKE ?
                GROUP BY c.id
                ORDER BY amount_paise DESC
                """,
                (period_like,),
            ).fetchall()

            category_breakdown = []
            for row in exp_cats:
                amt_p = int(row["amount_paise"])
                pct = round((amt_p / expense_paise) * 100, 1) if expense_paise > 0 else 0.0
                category_breakdown.append(
                    {
                        "category_id": row["category_id"],
                        "category_name": row["category_name"],
                        "category_color": row["category_color"],
                        "amount_paise": amt_p,
                        "amount": paise_to_rupees(amt_p),
                        "percentage": pct,
                        "tx_count": row["tx_count"],
                    }
                )

            # Income category breakdown
            inc_cats = conn.execute(
                """
                SELECT c.id AS category_id, c.name AS category_name, c.color AS category_color,
                       COALESCE(SUM(t.amount_paise), 0) AS amount_paise,
                       COUNT(t.id) AS tx_count
                FROM transactions t
                JOIN categories c ON t.category_id = c.id
                WHERE t.type = 'Income' AND t.transaction_date LIKE ?
                GROUP BY c.id
                ORDER BY amount_paise DESC
                """,
                (period_like,),
            ).fetchall()

            income_breakdown = []
            for row in inc_cats:
                amt_p = int(row["amount_paise"])
                pct = round((amt_p / income_paise) * 100, 1) if income_paise > 0 else 0.0
                income_breakdown.append(
                    {
                        "category_id": row["category_id"],
                        "category_name": row["category_name"],
                        "category_color": row["category_color"],
                        "amount_paise": amt_p,
                        "amount": paise_to_rupees(amt_p),
                        "percentage": pct,
                        "tx_count": row["tx_count"],
                    }
                )

            budget_overview = (
                compute_budget_overview(conn, year, month)
                if month > 0
                else {"alerts": [], "overall_budget": None, "category_budgets": []}
            )
            insights = generate_insights(
                conn,
                year,
                month,
                income_paise,
                expense_paise,
                category_breakdown,
                budget_overview,
            )

            period_label = (
                f"Full Year {year}" if month == 0 else f"{MONTH_NAMES[month]} {year}"
            )

            return (
                jsonify(
                    {
                        "period": {
                            "year": year,
                            "month": month,
                            "label": period_label,
                        },
                        "summary": {
                            "income_paise": income_paise,
                            "income": paise_to_rupees(income_paise),
                            "expenses_paise": expense_paise,
                            "expenses": paise_to_rupees(expense_paise),
                            "net_paise": net_paise,
                            "net": paise_to_rupees(net_paise),
                            "savings_rate": (
                                round((net_paise / income_paise) * 100, 1)
                                if income_paise > 0
                                else 0.0
                            ),
                            "transaction_count": totals["tx_count"],
                        },
                        "monthly_trend": monthly_trend,
                        "category_breakdown": category_breakdown,
                        "income_breakdown": income_breakdown,
                        "highest_categories": category_breakdown[:5],
                        "insights": insights,
                    }
                ),
                200,
            )
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # Global JSON error handlers for API routes
    # ------------------------------------------------------------------
    @app.errorhandler(404)
    def handle_404(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "API endpoint not found."}), 404
        return render_template("index.html", active_page="dashboard"), 404

    @app.errorhandler(405)
    def handle_405(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "HTTP method not allowed."}), 405
        return err

    @app.errorhandler(500)
    def handle_500(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "An unexpected internal server error occurred."}), 500
        return err

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
