"""Bills, EMIs, overdue computation, leap-year/month-end recurrence, and linked expenses."""

from datetime import date, timedelta
from app.utils.indian_format import add_months_with_due_day, advance_bill_due_date
from tests.conftest import register_user


def test_date_recurrence_month_end_and_leap_year():
    # Month-end clamping
    assert add_months_with_due_day(date(2026, 1, 31), 1, 31) == date(2026, 2, 28)
    assert add_months_with_due_day(date(2024, 1, 31), 1, 31) == date(2024, 2, 29)
    # Yearly leap day clamping
    assert advance_bill_due_date(date(2024, 2, 29), "yearly") == date(2025, 2, 28)
    # Custom days
    assert advance_bill_due_date(date(2026, 12, 1), "custom", interval_days=14) == date(2026, 12, 15)


def test_bill_overdue_and_mark_paid_with_linked_expense(client):
    _, csrf = register_user(client)
    yesterday = (date.today() - timedelta(days=2)).isoformat()

    bill = client.post(
        "/api/v1/obligations/bills",
        json={
            "title": "Fiber Internet",
            "bill_type": "internet",
            "amount": 999,
            "due_date": yesterday,
            "recurrence_type": "monthly",
        },
        headers={"X-CSRF-Token": csrf},
    ).get_json()["data"]["bill"]
    assert bill["status"] == "Overdue"

    pay_resp = client.post(
        f"/api/v1/obligations/bills/{bill['id']}/pay",
        json={"paid_date": date.today().isoformat(), "paid_amount": 999, "create_expense": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert pay_resp.status_code == 200
    pdata = pay_resp.get_json()["data"]
    assert pdata["paid_bill"]["status"] == "Paid"
    assert pdata["next_bill"] is not None
    assert pdata["next_bill"]["status"] == "Pending"
    assert pdata["linked_expense"] is not None
    assert pdata["payment"]["linked_expense_id"] == pdata["linked_expense"]["id"]

    # Paying the same occurrence twice is rejected
    dup_pay = client.post(
        f"/api/v1/obligations/bills/{bill['id']}/pay",
        json={"paid_date": date.today().isoformat(), "paid_amount": 999},
        headers={"X-CSRF-Token": csrf},
    )
    assert dup_pay.status_code == 409


def test_emi_lifecycle(client):
    _, csrf = register_user(client)
    emi = client.post(
        "/api/v1/obligations/emis",
        json={
            "lender_name": "HDFC Bank",
            "loan_name": "Two-Wheeler Loan",
            "principal_amount": 100000,
            "interest_rate": 9.5,
            "tenure_months": 12,
            "emi_amount": 8768,
            "start_date": "2026-01-05",
            "due_day": 5,
            "remaining_instalments": 1,
        },
        headers={"X-CSRF-Token": csrf},
    ).get_json()["data"]["emi"]

    pay = client.post(
        f"/api/v1/obligations/emis/{emi['id']}/pay",
        json={"paid_date": date.today().isoformat(), "paid_amount": 8768, "create_expense": False},
        headers={"X-CSRF-Token": csrf},
    ).get_json()["data"]

    assert pay["emi"]["remaining_instalments"] == 0
    assert pay["emi"]["status"] == "Paid"
    assert pay["linked_expense"] is None
