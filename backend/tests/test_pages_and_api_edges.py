"""Frontend page serving, goals CRUD, custom categories, calendar, and XSS tests."""

from datetime import date
from tests.conftest import register_user


def test_all_pages_and_static_assets_serve(client):
    pages = [
        "/",
        "/register",
        "/login",
        "/dashboard",
        "/salary-planner",
        "/budget-manager",
        "/bills-emi",
        "/benefits-finder",
        "/fraud-guardian",
        "/profile",
        "/css/tokens.css",
        "/css/components.css",
        "/css/pages.css",
        "/js/api.js",
        "/js/ui.js",
        "/js/shell.js",
    ]
    for path in pages:
        resp = client.get(path)
        assert resp.status_code == 200, f"Failed serving {path}"


def test_ml_files_not_exposed_over_http(client):
    # Ensure ML pickle/module are outside web root and never served statically
    for path in ("/ml/fraud_model.pkl", "/fraud_model.pkl", "/ml/fraud_guardian.py"):
        resp = client.get(path)
        assert resp.status_code == 404


def test_goals_custom_categories_calendar_and_profile(client):
    _, csrf = register_user(client)
    today = date.today()

    # Goal CRUD
    g_resp = client.post(
        "/api/v1/salary/goals",
        json={
            "name": "<script>alert(1)</script> House Fund",
            "target_amount": 500000,
            "saved_amount": 100000,
            "monthly_contribution": 15000,
            "target_date": "2028-03-31",
            "bucket_key": "investments_goals",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert g_resp.status_code == 201
    goal = g_resp.get_json()["data"]["goal"]
    assert goal["progress_pct"] == 20.0
    assert g_resp.headers["Content-Type"].startswith("application/json")

    upd_g = client.put(
        f"/api/v1/salary/goals/{goal['id']}",
        json={
            "name": "House Downpayment",
            "target_amount": 500000,
            "saved_amount": 250000,
            "monthly_contribution": 15000,
            "bucket_key": "investments_goals",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert upd_g.status_code == 200
    assert upd_g.get_json()["data"]["goal"]["progress_pct"] == 50.0

    assert client.delete(f"/api/v1/salary/goals/{goal['id']}", headers={"X-CSRF-Token": csrf}).status_code == 200

    # Custom category CRUD
    cat_resp = client.post(
        "/api/v1/budget/categories",
        json={"name": "Pet Care", "planner_bucket": "household_expenses"},
        headers={"X-CSRF-Token": csrf},
    )
    assert cat_resp.status_code == 201
    cat_id = cat_resp.get_json()["data"]["category"]["id"]
    assert client.delete(f"/api/v1/budget/categories/{cat_id}", headers={"X-CSRF-Token": csrf}).status_code == 200

    # Calendar endpoint
    client.post(
        "/api/v1/obligations/bills",
        json={"title": "Water Bill", "bill_type": "water", "amount": 450, "due_date": today.isoformat()},
        headers={"X-CSRF-Token": csrf},
    )
    cal = client.get(f"/api/v1/obligations/calendar?month={today.month}&year={today.year}")
    assert cal.status_code == 200
    assert len(cal.get_json()["data"]["events"]) == 1

    # Profile & password update
    prof = client.put(
        "/api/v1/auth/profile",
        json={"full_name": "Aarav K. Sharma", "state": "Maharashtra"},
        headers={"X-CSRF-Token": csrf},
    )
    assert prof.status_code == 200
    assert prof.get_json()["data"]["user"]["state"] == "Maharashtra"

    pw = client.put(
        "/api/v1/auth/password",
        json={"current_password": "StrongPassword@123", "new_password": "NewStrongPassword@456"},
        headers={"X-CSRF-Token": csrf},
    )
    assert pw.status_code == 200
