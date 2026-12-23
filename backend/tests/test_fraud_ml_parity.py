"""Fraud Guardian ML parity, error-handling, validation, and privacy tests."""

import importlib.util
import os
from pathlib import Path
from tests.conftest import register_user


def _load_original_guardian():
    ml_dir = Path(__file__).resolve().parents[2] / "ml"
    spec = importlib.util.spec_from_file_location("orig_fraud_guardian", str(ml_dir / "fraud_guardian.py"))
    mod = importlib.util.module_from_spec(spec)
    prev = Path.cwd()
    os.chdir(ml_dir)
    try:
        spec.loader.exec_module(mod)
    finally:
        os.chdir(prev)
    return mod


def test_api_matches_original_model_output_exactly(client):
    _, csrf = register_user(client)
    orig = _load_original_guardian()

    samples = [
        "URGENT! Your SBI account will be blocked within 24 hours. Update KYC with OTP at http://bit.ly/fake",
        "Hi mom, I will reach home by 7 pm today.",
        "Congratulations! You won a lottery reward of Rs 50000. Click http://tinyurl.com/claim",
        "Your A/c XX1234 is debited by INR 500.00 on 18-Dec-26 via UPI.",
    ]

    for msg in samples:
        direct = orig.check_message(msg)
        direct_label = int(orig.model.predict([msg.lower().strip()])[0])

        api_resp = client.post(
            "/api/v1/fraud/analyze",
            json={"message": msg, "store_message_text": False},
            headers={"X-CSRF-Token": csrf},
        )
        assert api_resp.status_code == 200
        data = api_resp.get_json()["data"]

        assert data["model_result"]["raw_label"] == direct_label
        assert data["model_result"]["fraud_probability"] == direct["fraud_probability"]
        assert data["rule_based_analysis"]["risk_level"] == direct["risk_level"]
        assert data["rule_based_analysis"]["red_flags"] == direct["red_flags"]


def test_fraud_validation_privacy_and_model_unavailable(app):
    client = app.test_client()
    _, csrf = register_user(client)

    # Empty and oversized rejected
    assert client.post("/api/v1/fraud/analyze", json={"message": "   "}, headers={"X-CSRF-Token": csrf}).status_code == 400
    assert client.post("/api/v1/fraud/analyze", json={"message": "x" * 2001}, headers={"X-CSRF-Token": csrf}).status_code == 400

    # Privacy: opt-out stores hash only; opt-in stores text
    client.post(
        "/api/v1/fraud/analyze",
        json={"message": "Secret bank alert without saving text", "store_message_text": False},
        headers={"X-CSRF-Token": csrf},
    )
    client.post(
        "/api/v1/fraud/analyze",
        json={"message": "Saved text opt-in test message", "store_message_text": True},
        headers={"X-CSRF-Token": csrf},
    )
    hist = client.get("/api/v1/fraud/history").get_json()["data"]["history"]
    assert len(hist) == 2
    by_opt_in = {h["store_text_opt_in"]: h for h in hist}
    assert by_opt_in[True]["stored_message"] == "Saved text opt-in test message"
    assert by_opt_in[False]["stored_message"] is None
    assert len(by_opt_in[False]["message_hash"]) == 64

    # Delete history record
    assert client.delete(f"/api/v1/fraud/history/{hist[0]['id']}", headers={"X-CSRF-Token": csrf}).status_code == 200

    # Model unavailable returns clear 503 (never a fake prediction)
    orig_path = app.config["FRAUD_MODEL_PATH"]
    try:
        app.config["FRAUD_MODEL_PATH"] = "nonexistent/missing_model.pkl"
        unavail = client.post(
            "/api/v1/fraud/analyze",
            json={"message": "Test unavailable model"},
            headers={"X-CSRF-Token": csrf},
        )
        assert unavail.status_code == 503
        assert unavail.get_json()["error"]["code"] == "FRAUD_MODEL_UNAVAILABLE"
    finally:
        app.config["FRAUD_MODEL_PATH"] = orig_path


def test_relative_model_paths_work_from_backend_cwd():
    from app.services.fraud_service import get_model_info

    backend_dir = Path(__file__).resolve().parents[1]
    prev = Path.cwd()
    os.chdir(backend_dir)
    try:
        info = get_model_info("ml/fraud_model.pkl", "ml/fraud_guardian.py", "sms-spam-logreg-v1")
        assert info["available"] is True
        assert info["classes"] == [0, 1]
    finally:
        os.chdir(prev)
