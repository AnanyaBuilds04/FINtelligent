"""Government Benefits Finder schema, source metadata, and rule-based engine tests."""

from tests.conftest import register_user


def test_schemes_have_verified_sources_and_three_result_statuses(client):
    _, csrf = register_user(client)

    list_resp = client.get("/api/v1/schemes").get_json()["data"]
    schemes = list_resp["schemes"]
    assert len(schemes) >= 8
    for s in schemes:
        assert s["source_url"].startswith("https://")
        assert s["last_verified"] is not None

    # Profile designed to produce all 3 statuses across seeded schemes:
    # - Age 28, female, annual_income 150000, is_income_tax_payer False, is_bpl_or_secc True,
    #   owns_agricultural_land False, is_student False
    #   -> Potentially Eligible for APY, PMUY, AB-PMJAY-SECC
    #   -> Not Eligible for PM-KISAN (no agricultural land), SCSS (age < 60), PM-USP-CSSS (not student)
    #   -> Insufficient Information for SSY (has_girl_child_under_10 omitted), PMAY-U (rural_urban omitted)
    assess = client.post(
        "/api/v1/schemes/assess",
        json={
            "profile": {
                "age": 28,
                "gender": "female",
                "annual_income": 150000,
                "is_income_tax_payer": False,
                "is_bpl_or_secc": True,
                "owns_agricultural_land": False,
                "is_student": False,
            }
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert assess.status_code == 201
    counts = assess.get_json()["data"]["counts"]
    assert counts["Potentially Eligible"] >= 1
    assert counts["Not Eligible"] >= 1
    assert counts["Insufficient Information"] >= 1

    # Assessment saved in history
    hist = client.get("/api/v1/schemes/assessments").get_json()["data"]["assessments"]
    assert len(hist) == 1
