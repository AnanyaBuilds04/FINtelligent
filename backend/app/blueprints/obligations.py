"""Smart Bill and EMI Reminder endpoints."""

from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, g, request

from app.extensions import db
from app.models import Bill, EmiRecord, PaymentHistory
from app.services.finance_service import round_money
from app.services.obligations_service import (
    get_calendar_events,
    get_obligations_overview,
    mark_bill_paid,
    mark_emi_paid,
)
from app.utils.indian_format import add_months_with_due_day
from app.utils.responses import err, ok
from app.utils.security import login_required, sanitize_text

obligations_bp = Blueprint("obligations", __name__, url_prefix="/api/v1/obligations")

VALID_BILL_TYPES = {"electricity", "water", "internet", "gas", "rent", "subscription", "insurance", "other"}
VALID_RECURRENCES = {"one_time", "monthly", "quarterly", "yearly", "custom"}


@obligations_bp.get("/overview")
@login_required
def overview():
    return ok(get_obligations_overview(g.current_user.id))


def _validate_bill(data: dict) -> tuple[dict, dict[str, str]]:
    fields: dict[str, str] = {}
    title = sanitize_text(data.get("title"), max_len=140)
    if len(title) < 2:
        fields["title"] = "Bill title must be at least 2 characters."

    bill_type = data.get("bill_type", "other")
    if bill_type not in VALID_BILL_TYPES:
        fields["bill_type"] = "Invalid bill type."

    try:
        amount = round_money(Decimal(str(data.get("amount", ""))))
        if amount <= 0:
            fields["amount"] = "Bill amount must be greater than zero."
    except (InvalidOperation, ValueError, TypeError):
        fields["amount"] = "Enter a valid positive amount."
        amount = Decimal("0.00")

    try:
        due_date = date.fromisoformat(str(data.get("due_date", "")))
    except ValueError:
        fields["due_date"] = "Valid due date (YYYY-MM-DD) is required."
        due_date = date.today()

    recurrence_type = data.get("recurrence_type", "monthly")
    if recurrence_type not in VALID_RECURRENCES:
        fields["recurrence_type"] = "Invalid recurrence frequency."

    interval_days = None
    if recurrence_type == "custom":
        try:
            interval_days = int(data.get("recurrence_interval_days"))
            if interval_days < 1 or interval_days > 3650:
                fields["recurrence_interval_days"] = "Custom interval must be between 1 and 3650 days."
        except (TypeError, ValueError):
            fields["recurrence_interval_days"] = "Custom interval days required for custom recurrence."

    notes = sanitize_text(data.get("notes"), max_len=400) or None
    return {
        "title": title,
        "bill_type": bill_type,
        "amount": amount,
        "due_date": due_date,
        "recurrence_type": recurrence_type,
        "recurrence_interval_days": interval_days,
        "notes": notes,
    }, fields


@obligations_bp.get("/bills")
@login_required
def list_bills():
    bills = Bill.query.filter_by(user_id=g.current_user.id).order_by(Bill.due_date.asc()).all()
    return ok({"bills": [b.to_dict() for b in bills]})


@obligations_bp.post("/bills")
@login_required
def create_bill():
    cleaned, fields = _validate_bill(request.get_json(silent=True) or {})
    if fields:
        return err("VALIDATION_ERROR", "Please fix bill details.", 400, fields)
    bill = Bill(user_id=g.current_user.id, status="pending", **cleaned)
    db.session.add(bill)
    db.session.commit()
    return ok({"bill": bill.to_dict()}, 201)


@obligations_bp.put("/bills/<int:bill_id>")
@login_required
def update_bill(bill_id: int):
    bill = Bill.query.filter_by(id=bill_id, user_id=g.current_user.id).first()
    if not bill:
        return err("NOT_FOUND", "Bill not found.", 404)
    cleaned, fields = _validate_bill(request.get_json(silent=True) or {})
    if fields:
        return err("VALIDATION_ERROR", "Please fix bill details.", 400, fields)
    for k, v in cleaned.items():
        setattr(bill, k, v)
    db.session.commit()
    return ok({"bill": bill.to_dict()})


@obligations_bp.delete("/bills/<int:bill_id>")
@login_required
def delete_bill(bill_id: int):
    bill = Bill.query.filter_by(id=bill_id, user_id=g.current_user.id).first()
    if not bill:
        return err("NOT_FOUND", "Bill not found.", 404)
    db.session.delete(bill)
    db.session.commit()
    return ok({"deleted_id": bill_id})


@obligations_bp.post("/bills/<int:bill_id>/pay")
@login_required
def pay_bill(bill_id: int):
    uid = g.current_user.id
    bill = Bill.query.filter_by(id=bill_id, user_id=uid).first()
    if not bill:
        return err("NOT_FOUND", "Bill not found.", 404)
    if bill.status == "paid":
        return err("ALREADY_PAID", "This bill occurrence is already marked as paid.", 409)

    data = request.get_json(silent=True) or {}
    try:
        paid_date = date.fromisoformat(str(data.get("paid_date", date.today().isoformat())))
    except ValueError:
        return err("VALIDATION_ERROR", "Invalid paid_date.", 400, {"paid_date": "Use YYYY-MM-DD."})

    try:
        paid_amount = round_money(Decimal(str(data.get("paid_amount", bill.amount))))
        if paid_amount <= 0:
            raise ValueError
    except (InvalidOperation, ValueError, TypeError):
        return err("VALIDATION_ERROR", "Invalid paid_amount.", 400, {"paid_amount": "Must be positive."})

    create_expense = bool(data.get("create_expense", False))
    category_id = data.get("category_id")
    notes = sanitize_text(data.get("notes"), max_len=400) or None

    result = mark_bill_paid(
        bill=bill,
        user_id=uid,
        paid_date=paid_date,
        paid_amount=paid_amount,
        create_expense=create_expense,
        category_id=int(category_id) if category_id else None,
        notes=notes,
    )
    return ok(result)


# --- EMIs ---

def _validate_emi(data: dict) -> tuple[dict, dict[str, str]]:
    fields: dict[str, str] = {}
    lender_name = sanitize_text(data.get("lender_name"), max_len=140)
    if len(lender_name) < 2:
        fields["lender_name"] = "Lender name must be at least 2 characters."
    loan_name = sanitize_text(data.get("loan_name"), max_len=140) or None

    def _dec(key: str, allow_zero: bool = False) -> Decimal:
        try:
            v = Decimal(str(data.get(key, "")))
            if (allow_zero and v < 0) or (not allow_zero and v <= 0):
                fields[key] = f"Invalid {key.replace('_', ' ')}."
            return round_money(v)
        except (InvalidOperation, ValueError, TypeError):
            fields[key] = f"Enter a valid number for {key.replace('_', ' ')}."
            return Decimal("0.00")

    principal = _dec("principal_amount")
    rate = _dec("interest_rate", allow_zero=True)
    emi_amount = _dec("emi_amount")

    try:
        tenure_months = int(data.get("tenure_months"))
        if tenure_months <= 0:
            raise ValueError
    except (TypeError, ValueError):
        tenure_months = 1
        fields["tenure_months"] = "Tenure must be a positive integer."

    try:
        remaining = int(data.get("remaining_instalments", tenure_months))
        if remaining < 0 or remaining > tenure_months:
            fields["remaining_instalments"] = "Remaining instalments must be between 0 and tenure."
    except (TypeError, ValueError):
        remaining = tenure_months
        fields["remaining_instalments"] = "Invalid remaining instalments."

    try:
        start_date = date.fromisoformat(str(data.get("start_date", "")))
    except ValueError:
        start_date = date.today()
        fields["start_date"] = "Valid start date (YYYY-MM-DD) is required."

    try:
        due_day = int(data.get("due_day", start_date.day))
        if not (1 <= due_day <= 31):
            raise ValueError
    except (TypeError, ValueError):
        due_day = 5
        fields["due_day"] = "Due day must be between 1 and 31."

    next_due_date = None
    if data.get("next_due_date"):
        try:
            next_due_date = date.fromisoformat(str(data["next_due_date"]))
        except ValueError:
            fields["next_due_date"] = "Invalid next_due_date."
    if next_due_date is None and "start_date" not in fields:
        next_due_date = add_months_with_due_day(date(start_date.year, start_date.month, 1), 0, due_day)
        if next_due_date < start_date:
            next_due_date = add_months_with_due_day(next_due_date, 1, due_day)

    return {
        "lender_name": lender_name,
        "loan_name": loan_name,
        "principal_amount": principal,
        "interest_rate": rate,
        "tenure_months": tenure_months,
        "emi_amount": emi_amount,
        "start_date": start_date,
        "due_day": due_day,
        "next_due_date": next_due_date or start_date,
        "remaining_instalments": remaining,
        "status": "completed" if remaining == 0 else "active",
    }, fields


@obligations_bp.get("/emis")
@login_required
def list_emis():
    emis = EmiRecord.query.filter_by(user_id=g.current_user.id).order_by(EmiRecord.next_due_date.asc()).all()
    return ok({"emis": [e.to_dict() for e in emis]})


@obligations_bp.post("/emis")
@login_required
def create_emi():
    cleaned, fields = _validate_emi(request.get_json(silent=True) or {})
    if fields:
        return err("VALIDATION_ERROR", "Please fix EMI details.", 400, fields)
    emi = EmiRecord(user_id=g.current_user.id, **cleaned)
    db.session.add(emi)
    db.session.commit()
    return ok({"emi": emi.to_dict()}, 201)


@obligations_bp.put("/emis/<int:emi_id>")
@login_required
def update_emi(emi_id: int):
    emi = EmiRecord.query.filter_by(id=emi_id, user_id=g.current_user.id).first()
    if not emi:
        return err("NOT_FOUND", "EMI record not found.", 404)
    cleaned, fields = _validate_emi(request.get_json(silent=True) or {})
    if fields:
        return err("VALIDATION_ERROR", "Please fix EMI details.", 400, fields)
    for k, v in cleaned.items():
        setattr(emi, k, v)
    db.session.commit()
    return ok({"emi": emi.to_dict()})


@obligations_bp.delete("/emis/<int:emi_id>")
@login_required
def delete_emi(emi_id: int):
    emi = EmiRecord.query.filter_by(id=emi_id, user_id=g.current_user.id).first()
    if not emi:
        return err("NOT_FOUND", "EMI record not found.", 404)
    db.session.delete(emi)
    db.session.commit()
    return ok({"deleted_id": emi_id})


@obligations_bp.post("/emis/<int:emi_id>/pay")
@login_required
def pay_emi(emi_id: int):
    uid = g.current_user.id
    emi = EmiRecord.query.filter_by(id=emi_id, user_id=uid).first()
    if not emi:
        return err("NOT_FOUND", "EMI record not found.", 404)
    if emi.status == "completed" or emi.remaining_instalments <= 0:
        return err("ALREADY_COMPLETED", "All instalments for this EMI are already completed.", 409)

    data = request.get_json(silent=True) or {}
    try:
        paid_date = date.fromisoformat(str(data.get("paid_date", date.today().isoformat())))
    except ValueError:
        return err("VALIDATION_ERROR", "Invalid paid_date.", 400, {"paid_date": "Use YYYY-MM-DD."})

    try:
        paid_amount = round_money(Decimal(str(data.get("paid_amount", emi.emi_amount))))
        if paid_amount <= 0:
            raise ValueError
    except (InvalidOperation, ValueError, TypeError):
        return err("VALIDATION_ERROR", "Invalid paid_amount.", 400, {"paid_amount": "Must be positive."})

    create_expense = bool(data.get("create_expense", False))
    category_id = data.get("category_id")
    notes = sanitize_text(data.get("notes"), max_len=400) or None

    result = mark_emi_paid(
        emi=emi,
        user_id=uid,
        paid_date=paid_date,
        paid_amount=paid_amount,
        create_expense=create_expense,
        category_id=int(category_id) if category_id else None,
        notes=notes,
    )
    return ok(result)


@obligations_bp.get("/calendar")
@login_required
def calendar_view():
    today = date.today()
    try:
        month = int(request.args.get("month", today.month))
        year = int(request.args.get("year", today.year))
    except (TypeError, ValueError):
        return err("VALIDATION_ERROR", "Invalid month or year.", 400)
    if not (1 <= month <= 12) or not (2000 <= year <= 2100):
        return err("VALIDATION_ERROR", "Invalid month or year.", 400)

    events = get_calendar_events(g.current_user.id, month, year)
    return ok({"month": month, "year": year, "events": events})


@obligations_bp.get("/history")
@login_required
def history():
    page = max(1, request.args.get("page", 1, type=int))
    per_page = max(1, min(100, request.args.get("per_page", 20, type=int)))
    pagination = (
        PaymentHistory.query.filter_by(user_id=g.current_user.id)
        .order_by(PaymentHistory.paid_date.desc(), PaymentHistory.id.desc())
        .paginate(page=page, per_page=per_page, error_out=False)
    )
    return ok(
        {"history": [p.to_dict() for p in pagination.items]},
        meta={"page": page, "per_page": per_page, "total": pagination.total},
    )
