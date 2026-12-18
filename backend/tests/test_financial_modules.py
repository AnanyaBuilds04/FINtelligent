"""Salary Planner, Family Budget Manager, Goals, and Cross-Module consistency tests."""

from datetime import date
from tests.conftest import register_user


def test_salary_planner_validation_and_edge_cases(client):
    _, csrf = register_user(client)
    today = date.today()

    # Invalid sum (!= 100%)
    bad_sum = client.put(
        f"/api/v1/salary/plans/{today.year}/{today.month}",
        json={
            "monthly_salary": 100000,
            "allocations": {
                "essential_expenses": 30,
                "household_expenses": 20,
                "savings": 15,
                "investments_goals": 15,
                "emergency_fund": 10,
                "personal_expenses": 5,
            },
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_sum.status_code == 400
    assert bad_sum.get_json()["error"]["code"] == "ALLOCATION_SUM_ERROR"

    # Negative allocation rejected
    neg = client.put(
        f"/api/v1/salary/plans/{today.year}/{today.month}",
        json={
            "monthly_salary": 100000,
            "allocations": {
                "essential_expenses": 40,
                "household_expenses": 20,
                "savings": 15,
                "investments_goals": 15,
                "emergency_fund": 15,
                "personal_expenses": -5,
            },
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert neg.status_code == 400

    # Zero salary edge case with 100% allocation succeeds
    zero_ok = client.put(
        f"/api/v1/salary/plans/{today.year}/{today.month}",
        json={
            "monthly_salary": 0,
            "allocations": {
                "essential_expenses": 30,
                "household_expenses": 20,
                "savings": 15,
                "investments_goals": 15,
                "emergency_fund": 10,
                "personal_expenses": 10,
            },
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert zero_ok.status_code == 200
    assert zero_ok.get_json()["data"]["monthly_salary"] == "0.00"

    # Large decimal salary preserves exact 100% rupee sum
    large_ok = client.put(
        f"/api/v1/salary/plans/{today.year}/{today.month}",
        json={
            "monthly_salary": "123456.78",
            "allocations": {
                "essential_expenses": 33.33,
                "household_expenses": 16.67,
                "savings": 15,
                "investments_goals": 15,
                "emergency_fund": 10,
                "personal_expenses": 10,
            },
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert large_ok.status_code == 200
    items = large_ok.get_json()["data"]["plan"]["items"]
    total_rupees = sum(float(i["allocated_amount"]) for i in items)
    assert round(total_rupees, 2) == 123456.78


def test_budget_overspending_and_cross_module_consistency(client):
    _, csrf = register_user(client)
    today = date.today()
    d_str = today.strftime("%Y-%m-05")

    cats = client.get("/api/v1/budget/categories").get_json()["data"]["categories"]
    food_cat = next(c for c in cats if c["slug"] == "food-and-groceries")
    rent_cat = next(c for c in cats if c["slug"] == "rent")

    # Add income
    client.post(
        "/api/v1/budget/income",
        json={"source": "Primary Salary", "amount": "80000.50", "income_date": d_str},
        headers={"X-CSRF-Token": csrf},
    )

    # Set category budgets: Food 10000, Rent 20000
    client.put(
        "/api/v1/budget/allocations",
        json={
            "month": today.month,
            "year": today.year,
            "allocations": [
                {"category_id": food_cat["id"], "allocated_amount": 10000},
                {"category_id": rent_cat["id"], "allocated_amount": 20000},
            ],
        },
        headers={"X-CSRF-Token": csrf},
    )

    # Expenses: Food 8500 (85% -> warning), Rent 21000 (105% -> alert)
    client.post(
        "/api/v1/budget/expenses",
        json={"category_id": food_cat["id"], "amount": 8500, "expense_date": d_str, "description": "Groceries"},
        headers={"X-CSRF-Token": csrf},
    )
    client.post(
        "/api/v1/budget/expenses",
        json={"category_id": rent_cat["id"], "amount": 21000, "expense_date": d_str, "description": "Flat Rent"},
        headers={"X-CSRF-Token": csrf},
    )

    # Verify Budget Manager summary
    bud = client.get(f"/api/v1/budget/allocations?month={today.month}&year={today.year}").get_json()["data"]
    assert bud["total_income"] == "80000.50"
    assert bud["total_expenses"] == "29500.00"
    assert bud["remaining_balance"] == "50500.50"
    levels = {a["category_name"]: a["level"] for a in bud["alerts"]}
    assert levels["Food and groceries"] == "warning"
    assert levels["Rent"] == "alert"

    # Verify Dashboard totals match Budget Manager totals (single source of truth)
    dash = client.get(f"/api/v1/dashboard/summary?month={today.month}&year={today.year}").get_json()["data"]
    assert dash["totals"]["monthly_income"] == bud["total_income"]
    assert dash["totals"]["total_expenses"] == bud["total_expenses"]
    assert dash["totals"]["remaining_balance"] == bud["remaining_balance"]

    # Verify Salary Planner planned-vs-actual reflects the same actual spending
    pva = client.get(f"/api/v1/salary/planned-vs-actual?month={today.month}&year={today.year}").get_json()["data"]
    assert pva["total_actual_expenses"] == "29500.00"
    by_bucket = {r["bucket_key"]: r["actual_spent"] for r in pva["comparison"]}
    assert by_bucket["household_expenses"] == "8500.00"
    assert by_bucket["essential_expenses"] == "21000.00"
