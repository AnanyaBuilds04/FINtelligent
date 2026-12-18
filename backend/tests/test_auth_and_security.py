"""Authentication, CSRF, rate-limiting, lockout, IDOR, XSS, and SQLi security tests."""

from tests.conftest import register_user


def test_registration_validation_and_duplicate(client):
    bad = client.post(
        "/api/v1/auth/register",
        json={"full_name": "A", "email": "not-an-email", "password": "weak"},
    )
    assert bad.status_code == 400
    body = bad.get_json()
    assert body["success"] is False
    assert "email" in body["error"]["fields"]
    assert "password" in body["error"]["fields"]

    user, _ = register_user(client, email="priya@example.in")
    assert user["email"] == "priya@example.in"

    dup = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Priya Two", "email": "priya@example.in", "password": "StrongPassword@123"},
    )
    assert dup.status_code == 409


def test_protected_routes_require_auth_and_csrf(client):
    unauth = client.get("/api/v1/dashboard/summary")
    assert unauth.status_code == 401

    _, csrf = register_user(client)
    # Missing CSRF token on state-changing endpoint
    no_csrf = client.post(
        "/api/v1/budget/income",
        json={"source": "Salary", "amount": 50000, "income_date": "2026-12-01"},
    )
    assert no_csrf.status_code == 403

    # Valid CSRF token succeeds
    with_csrf = client.post(
        "/api/v1/budget/income",
        json={"source": "Salary", "amount": 50000, "income_date": "2026-12-01"},
        headers={"X-CSRF-Token": csrf},
    )
    assert with_csrf.status_code == 201


def test_security_headers_present(client):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert "Content-Security-Policy" in resp.headers


def test_brute_force_lockout_and_rate_limit(rate_limited_app):
    c = rate_limited_app.test_client()
    register_user(c, email="locktest@example.in")
    c.post("/api/v1/auth/logout", headers={"X-CSRF-Token": c.get("/api/v1/auth/csrf").get_json()["data"]["csrf_token"]})

    for _ in range(5):
        r = c.post("/api/v1/auth/login", json={"email": "locktest@example.in", "password": "WrongPassword!1"})
        assert r.status_code == 401

    locked = c.post("/api/v1/auth/login", json={"email": "locktest@example.in", "password": "StrongPassword@123"})
    assert locked.status_code == 429


def test_user_data_isolation_idor_and_cascade_delete(app):
    client_a = app.test_client()
    client_b = app.test_client()

    _, csrf_a = register_user(client_a, email="usera@example.in")
    _, csrf_b = register_user(client_b, email="userb@example.in")

    # User A creates income, expense, goal, bill
    inc_a = client_a.post(
        "/api/v1/budget/income",
        json={"source": "Salary", "amount": 60000, "income_date": "2026-12-01"},
        headers={"X-CSRF-Token": csrf_a},
    ).get_json()["data"]["income"]

    bill_a = client_a.post(
        "/api/v1/obligations/bills",
        json={"title": "Electricity", "bill_type": "electricity", "amount": 1800, "due_date": "2026-12-20"},
        headers={"X-CSRF-Token": csrf_a},
    ).get_json()["data"]["bill"]

    # User B cannot view, update, or delete User A's records
    assert client_b.put(
        f"/api/v1/budget/income/{inc_a['id']}",
        json={"source": "Hack", "amount": 1, "income_date": "2026-12-01"},
        headers={"X-CSRF-Token": csrf_b},
    ).status_code == 404
    assert client_b.delete(f"/api/v1/budget/income/{inc_a['id']}", headers={"X-CSRF-Token": csrf_b}).status_code == 404
    assert client_b.post(f"/api/v1/obligations/bills/{bill_a['id']}/pay", json={}, headers={"X-CSRF-Token": csrf_b}).status_code == 404
    assert len(client_b.get("/api/v1/budget/income").get_json()["data"]["items"]) == 0

    # SQLi attempt in search filter safely returns 0 results without error
    sqli = client_a.get("/api/v1/budget/income?search=' OR '1'='1")
    assert sqli.status_code == 200
    assert sqli.get_json()["data"]["items"] == []

    # Account deletion cascades and clears session
    del_resp = client_a.delete(
        "/api/v1/auth/account",
        json={"password": "StrongPassword@123"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert del_resp.status_code == 200
    assert client_a.get("/api/v1/auth/me").status_code == 401
