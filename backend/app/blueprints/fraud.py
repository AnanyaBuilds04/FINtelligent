"""Financial Fraud Guardian endpoints backed by the supplied trained ML model."""

import hashlib
from decimal import Decimal

from flask import Blueprint, current_app, g, request
from flask_limiter.util import get_remote_address

from app.extensions import db, limiter
from app.models import FraudAnalysisHistory
from app.services.fraud_service import (
    FraudModelUnavailableError,
    analyze_message,
    get_model_info,
    sanitize_message_for_model,
)
from app.utils.responses import err, ok
from app.utils.security import login_required

fraud_bp = Blueprint("fraud", __name__, url_prefix="/api/v1/fraud")

MAX_MESSAGE_LENGTH = 2000


@fraud_bp.get("/model-info")
@login_required
def model_info():
    info = get_model_info(
        current_app.config["FRAUD_MODEL_PATH"],
        current_app.config["FRAUD_GUARDIAN_MODULE"],
        current_app.config["FRAUD_MODEL_VERSION"],
    )
    return ok(info)


@fraud_bp.post("/analyze")
@login_required
@limiter.limit("20 per minute", key_func=get_remote_address)
def analyze():
    data = request.get_json(silent=True) or {}
    raw_message = data.get("message")

    if not isinstance(raw_message, str):
        return err(
            "VALIDATION_ERROR",
            "Message must be a text string.",
            400,
            {"message": "Please paste a valid SMS or message string."},
        )

    cleaned = sanitize_message_for_model(raw_message)
    if not cleaned:
        return err(
            "VALIDATION_ERROR",
            "Message cannot be empty.",
            400,
            {"message": "Please enter a financial message to analyse."},
        )

    if len(cleaned) > MAX_MESSAGE_LENGTH:
        return err(
            "VALIDATION_ERROR",
            f"Message exceeds maximum allowed length of {MAX_MESSAGE_LENGTH} characters.",
            400,
            {"message": f"Maximum {MAX_MESSAGE_LENGTH} characters allowed."},
        )

    store_opt_in = bool(data.get("store_message_text", False))

    try:
        result = analyze_message(
            cleaned,
            current_app.config["FRAUD_MODEL_PATH"],
            current_app.config["FRAUD_GUARDIAN_MODULE"],
            current_app.config["FRAUD_MODEL_VERSION"],
        )
    except FraudModelUnavailableError as exc:
        return err("FRAUD_MODEL_UNAVAILABLE", f"Fraud model unavailable: {exc}", 503)

    msg_hash = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()
    prob = result["model_result"]["fraud_probability"]

    history_row = FraudAnalysisHistory(
        user_id=g.current_user.id,
        message_hash=msg_hash,
        message_length=len(cleaned),
        stored_message=cleaned if store_opt_in else None,
        store_text_opt_in=store_opt_in,
        model_label=result["model_result"]["label"],
        model_probability=Decimal(str(prob)) if prob is not None else None,
        risk_level=result["rule_based_analysis"]["risk_level"],
        model_version=result["model_result"]["model_version"],
        red_flags_json=result["rule_based_analysis"]["red_flags"],
        advice_json=result["safety_recommendations"],
    )
    db.session.add(history_row)
    db.session.commit()

    return ok({
        "analysis_id": history_row.id,
        "message_hash": msg_hash,
        **result,
    })


@fraud_bp.get("/history")
@login_required
def list_history():
    page = max(1, request.args.get("page", 1, type=int))
    per_page = max(1, min(50, request.args.get("per_page", 15, type=int)))
    pagination = (
        FraudAnalysisHistory.query.filter_by(user_id=g.current_user.id)
        .order_by(FraudAnalysisHistory.analyzed_at.desc())
        .paginate(page=page, per_page=per_page, error_out=False)
    )
    return ok(
        {"history": [h.to_dict() for h in pagination.items]},
        meta={"page": page, "per_page": per_page, "total": pagination.total},
    )


@fraud_bp.delete("/history/<int:item_id>")
@login_required
def delete_history_item(item_id: int):
    item = FraudAnalysisHistory.query.filter_by(
        id=item_id, user_id=g.current_user.id
    ).first()
    if not item:
        return err("NOT_FOUND", "Analysis history record not found.", 404)
    db.session.delete(item)
    db.session.commit()
    return ok({"deleted_id": item_id})
