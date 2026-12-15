"""Automated test suite for the Personal Finance Management System."""

from __future__ import annotations

from datetime import date
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import create_app
from database import get_connection, rupees_to_paise


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_finance.db"
    app = create_app(db_path=str(db_file), seed_sample=False)
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client, str(db_file)


@pytest.fixture()
def seeded_client(tmp_path):
    db_file = tmp_path / "seeded_finance.db"
    app = create_app(db_path=str(db_file), seed_sample=True)
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client, str(db_file)


def _cat_id(client, name: str) -> int:
    res = client.get("/api/categories")
    assert res.status_code == 200
    for cat in res.get_json()["categories"]:
        if cat["name"] == name:
            return cat["id"]
    raise AssertionError(f"Category {name} not found")


def test_paise_conversion_precision():
    assert rupees_to_paise("19.99") == 1999
    assert rupees_to_paise(100) == 10000
    assert rupees_to_paise("1,250.50") == 125050
    for bad in ("0", "-50", "12.345", "abc", "", None):
        with pytest.raises(ValueError):
            rupees_to_paise(bad)


def test_pages_render(seeded_client):
    client, _ = seeded_client
    for route in ("/", "/transactions", "/add-transaction", "/budget", "/reports"):
        res = client.get(route)
        assert res.status_code == 200
        assert b"FinFlow" in res.data


def test_seeded_sample_data_and_categories(seeded_client):
    client, _ = seeded_client
    cats = client.get("/api/categories").get_json()["categories"]
    names = {c["name"] for c in cats}
    expected = {
        "Salary",
        "Business Income",
        "Food",
        "Transportation",
        "Shopping",
        "Education",
        "Healthcare",
        "Entertainment",
        "Electricity and Bills",
        "Other",
    }
    assert expected.issubset(names)

    txs = client.get("/api/transactions").get_json()["transactions"]
    assert len(txs) > 0
    assert all(tx["is_sample"] is True for tx in txs)


def test_transaction_crud_and_calculations(client):
    c, db_file = client
    salary_id = _cat_id(c, "Salary")
    food_id = _cat_id(c, "Food")
    today = date.today()
    ym_date = f"{today.year:04d}-{today.month:02d}-10"

    # Create Income
    res_inc = c.post(
        "/api/transactions",
        json={
            "type": "Income",
            "amount": "50000.25",
            "category_id": salary_id,
            "description": "Monthly Salary",
            "transaction_date": ym_date,
        },
    )
    assert res_inc.status_code == 201
    inc_tx = res_inc.get_json()["transaction"]
    assert inc_tx["amount_paise"] == 5000025
    assert inc_tx["is_sample"] is False

    # Create Expense
    res_exp = c.post(
        "/api/transactions",
        json={
            "type": "Expense",
            "amount": "1250.75",
            "category_id": food_id,
            "description": "Groceries",
            "transaction_date": ym_date,
        },
    )
    assert res_exp.status_code == 201
    exp_id = res_exp.get_json()["transaction"]["id"]

    # Verify summary calculations
    summary = c.get(f"/api/summary?year={today.year}&month={today.month}").get_json()
    assert summary["all_time"]["total_income_paise"] == 5000025
    assert summary["all_time"]["total_expenses_paise"] == 125075
    assert summary["all_time"]["available_balance_paise"] == 5000025 - 125075
    assert summary["monthly"]["income_paise"] == 5000025
    assert summary["monthly"]["expenses_paise"] == 125075

    # Edit Expense
    res_upd = c.put(
        f"/api/transactions/{exp_id}",
        json={
            "type": "Expense",
            "amount": "1500.00",
            "category_id": food_id,
            "description": "Groceries & Snacks",
            "transaction_date": ym_date,
        },
    )
    assert res_upd.status_code == 200
    assert res_upd.get_json()["transaction"]["amount_paise"] == 150000

    # Persistence check across new app instance
    app2 = create_app(db_path=db_file, seed_sample=True)
    with app2.test_client() as c2:
        summary2 = c2.get(f"/api/summary?year={today.year}&month={today.month}").get_json()
        assert summary2["all_time"]["total_expenses_paise"] == 150000
        # Should NOT re-seed sample transactions over existing user data
        assert summary2["all_time"]["transaction_count"] == 2

    # Delete Expense
    res_del = c.delete(f"/api/transactions/{exp_id}")
    assert res_del.status_code == 200
    assert c.get(f"/api/transactions/{exp_id}").status_code == 404


def test_validation_rejects_bad_inputs(client):
    c, _ = client
    salary_id = _cat_id(c, "Salary")
    food_id = _cat_id(c, "Food")

    # Negative amount
    r1 = c.post(
        "/api/transactions",
        json={
            "type": "Expense",
            "amount": -100,
            "category_id": food_id,
            "description": "Invalid",
            "transaction_date": "2026-12-10",
        },
    )
    assert r1.status_code == 400

    # Category type mismatch (Salary used for Expense)
    r2 = c.post(
        "/api/transactions",
        json={
            "type": "Expense",
            "amount": 100,
            "category_id": salary_id,
            "description": "Mismatch",
            "transaction_date": "2026-12-10",
        },
    )
    assert r2.status_code == 400

    # Invalid date
    r3 = c.post(
        "/api/transactions",
        json={
            "type": "Expense",
            "amount": 100,
            "category_id": food_id,
            "description": "Bad date",
            "transaction_date": "2026-02-30",
        },
    )
    assert r3.status_code == 400

    # Empty description
    r4 = c.post(
        "/api/transactions",
        json={
            "type": "Expense",
            "amount": 100,
            "category_id": food_id,
            "description": "   ",
            "transaction_date": "2026-12-10",
        },
    )
    assert r4.status_code == 400


def test_budgets_alerts_and_reports(client):
    c, _ = client
    food_id = _cat_id(c, "Food")
    bills_id = _cat_id(c, "Electricity and Bills")
    salary_id = _cat_id(c, "Salary")

    # Add income and expenses for 2026-11
    c.post(
        "/api/transactions",
        json={
            "type": "Income",
            "amount": "60000",
            "category_id": salary_id,
            "description": "Nov Salary",
            "transaction_date": "2026-11-01",
        },
    )
    c.post(
        "/api/transactions",
        json={
            "type": "Expense",
            "amount": "4500",
            "category_id": food_id,
            "description": "Nov Food",
            "transaction_date": "2026-11-05",
        },
    )
    c.post(
        "/api/transactions",
        json={
            "type": "Expense",
            "amount": "3500",
            "category_id": bills_id,
            "description": "Nov Power",
            "transaction_date": "2026-11-06",
        },
    )

    # Set overall monthly budget: 10000 (8000 spent -> 80% -> warning!)
    b_overall = c.post(
        "/api/budgets",
        json={"year": 2026, "month": 11, "category_id": None, "amount": "10000"},
    )
    assert b_overall.status_code == 201

    # Set Food budget: 4000 (4500 spent -> 112.5% -> exceeded!)
    b_food = c.post(
        "/api/budgets",
        json={"year": 2026, "month": 11, "category_id": food_id, "amount": "4000"},
    )
    assert b_food.status_code == 201
    budget_data = b_food.get_json()

    assert budget_data["overall_budget"]["status"] == "warning"
    assert budget_data["overall_budget"]["remaining"] == 2000.0
    assert budget_data["category_budgets"][0]["status"] == "exceeded"
    assert len(budget_data["alerts"]) == 2

    # Update Food budget to 6000 -> safe
    b_food_upd = c.post(
        "/api/budgets",
        json={"year": 2026, "month": 11, "category_id": food_id, "amount": "6000"},
    )
    assert b_food_upd.status_code == 200
    assert b_food_upd.get_json()["category_budgets"][0]["status"] == "safe"

    # Reports check
    rep = c.get("/api/reports?year=2026&month=11").get_json()
    assert rep["summary"]["income"] == 60000.0
    assert rep["summary"]["expenses"] == 8000.0
    assert rep["highest_categories"][0]["category_name"] == "Food"
    assert len(rep["monthly_trend"]) == 12
    assert len(rep["insights"]) > 0

    # Delete Food budget
    food_budget_id = b_food_upd.get_json()["category_budgets"][0]["id"]
    assert c.delete(f"/api/budgets/{food_budget_id}").status_code == 200
