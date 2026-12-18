"""Family Budget Manager: income, expenses, categories, and monthly budgets."""

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, g, request

from app.extensions import db
from app.models import BudgetAllocation, ExpenseCategory, ExpenseRecord, IncomeRecord
from app.services.finance_service import get_monthly_budget_and_actuals, round_money
from app.utils.responses import err, ok
from app.utils.security import login_required, sanitize_text

budget_bp = Blueprint("budget", __name__, url_prefix="/api/v1/budget")

VALID_PAYMENT_MODES = {"UPI", "Cash", "Debit Card", "Credit Card", "NetBanking", "Auto-Debit", "Other"}
VALID_BUCKETS = {
    "essential_expenses",
    "household_expenses",
    "savings",
    "investments_goals",
    "emergency_fund",
    "personal_expenses",
}


# --- Categories ---

@budget_bp.get("/categories")
@login_required
def list_categories():
    uid = g.current_user.id
    cats = (
        ExpenseCategory.query.filter(
            db.or_(ExpenseCategory.user_id.is_(None), ExpenseCategory.user_id == uid)
        )
        .order_by(ExpenseCategory.is_default.desc(), ExpenseCategory.name.asc())
        .all()
    )
    return ok({"categories": [c.to_dict() for c in cats]})


@budget_bp.post("/categories")
@login_required
def create_category():
    data = request.get_json(silent=True) or {}
    name = sanitize_text(data.get("name"), max_len=80)
    bucket = data.get("planner_bucket", "household_expenses")

    fields: dict[str, str] = {}
    if len(name) < 2:
        fields["name"] = "Category name must be at least 2 characters."
    if bucket not in VALID_BUCKETS:
        fields["planner_bucket"] = "Invalid Salary Planner bucket."
    if fields:
        return err("VALIDATION_ERROR", "Invalid category details.", 400, fields)

    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "custom"
    uid = g.current_user.id
    existing = ExpenseCategory.query.filter(
        db.or_(ExpenseCategory.user_id.is_(None), ExpenseCategory.user_id == uid),
        ExpenseCategory.slug == slug,
    ).first()
    if existing:
        return err("DUPLICATE_CATEGORY", "A category with this name already exists.", 409)

    cat = ExpenseCategory(
        user_id=uid,
        name=name,
        slug=slug,
        planner_bucket=bucket,
        is_default=False,
    )
    db.session.add(cat)
    db.session.commit()
    return ok({"category": cat.to_dict()}, 201)


@budget_bp.delete("/categories/<int:cat_id>")
@login_required
def delete_category(cat_id: int):
    cat = ExpenseCategory.query.filter_by(id=cat_id, user_id=g.current_user.id).first()
    if not cat:
        return err("NOT_FOUND", "Custom category not found or cannot delete default category.", 404)
    in_use = ExpenseRecord.query.filter_by(user_id=g.current_user.id, category_id=cat.id).first()
    if in_use:
        return err("CATEGORY_IN_USE", "Cannot delete category that has existing expense records.", 409)
    db.session.delete(cat)
    db.session.commit()
    return ok({"deleted_id": cat_id})


# --- Income CRUD ---

def _validate_income(data: dict) -> tuple[dict, dict[str, str]]:
    fields: dict[str, str] = {}
    source = sanitize_text(data.get("source"), max_len=120)
    if len(source) < 2:
        fields["source"] = "Income source must be at least 2 characters."

    try:
        amount = round_money(Decimal(str(data.get("amount", ""))))
        if amount <= 0:
            fields["amount"] = "Amount must be greater than zero."
    except (InvalidOperation, ValueError, TypeError):
        fields["amount"] = "Please enter a valid positive amount."
        amount = Decimal("0.00")

    try:
        income_date = date.fromisoformat(str(data.get("income_date", "")))
    except ValueError:
        fields["income_date"] = "Valid date (YYYY-MM-DD) is required."
        income_date = date.today()

    notes = sanitize_text(data.get("notes"), max_len=500) or None
    return {"source": source, "amount": amount, "income_date": income_date, "notes": notes}, fields


@budget_bp.get("/income")
@login_required
def list_income():
    uid = g.current_user.id
    q = IncomeRecord.query.filter_by(user_id=uid)

    search = sanitize_text(request.args.get("search"), max_len=100)
    if search:
        like_term = f"%{search}%"
        q = q.filter(db.or_(IncomeRecord.source.ilike(like_term), IncomeRecord.notes.ilike(like_term)))

    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    if start_date:
        try:
            q = q.filter(IncomeRecord.income_date >= date.fromisoformat(start_date))
        except ValueError:
            return err("VALIDATION_ERROR", "Invalid start_date format.", 400)
    if end_date:
        try:
            q = q.filter(IncomeRecord.income_date <= date.fromisoformat(end_date))
        except ValueError:
            return err("VALIDATION_ERROR", "Invalid end_date format.", 400)

    sort_by = request.args.get("sort_by", "date_desc")
    sort_map = {
        "date_desc": IncomeRecord.income_date.desc(),
        "date_asc": IncomeRecord.income_date.asc(),
        "amount_desc": IncomeRecord.amount.desc(),
        "amount_asc": IncomeRecord.amount.asc(),
    }
    q = q.order_by(sort_map.get(sort_by, IncomeRecord.income_date.desc()), IncomeRecord.id.desc())

    page = max(1, request.args.get("page", 1, type=int))
    per_page = max(1, min(100, request.args.get("per_page", 20, type=int)))
    pagination = q.paginate(page=page, per_page=per_page, error_out=False)

    return ok(
        {"items": [r.to_dict() for r in pagination.items]},
        meta={"page": page, "per_page": per_page, "total": pagination.total},
    )


@budget_bp.post("/income")
@login_required
def create_income():
    cleaned, fields = _validate_income(request.get_json(silent=True) or {})
    if fields:
        return err("VALIDATION_ERROR", "Please fix income fields.", 400, fields)
    rec = IncomeRecord(user_id=g.current_user.id, **cleaned)
    db.session.add(rec)
    db.session.commit()
    return ok({"income": rec.to_dict()}, 201)


@budget_bp.put("/income/<int:income_id>")
@login_required
def update_income(income_id: int):
    rec = IncomeRecord.query.filter_by(id=income_id, user_id=g.current_user.id).first()
    if not rec:
        return err("NOT_FOUND", "Income record not found.", 404)
    cleaned, fields = _validate_income(request.get_json(silent=True) or {})
    if fields:
        return err("VALIDATION_ERROR", "Please fix income fields.", 400, fields)
    for k, v in cleaned.items():
        setattr(rec, k, v)
    db.session.commit()
    return ok({"income": rec.to_dict()})


@budget_bp.delete("/income/<int:income_id>")
@login_required
def delete_income(income_id: int):
    rec = IncomeRecord.query.filter_by(id=income_id, user_id=g.current_user.id).first()
    if not rec:
        return err("NOT_FOUND", "Income record not found.", 404)
    db.session.delete(rec)
    db.session.commit()
    return ok({"deleted_id": income_id})


# --- Expenses CRUD ---

def _validate_expense(user_id: int, data: dict) -> tuple[dict, dict[str, str]]:
    fields: dict[str, str] = {}
    try:
        cat_id = int(data.get("category_id"))
        cat = ExpenseCategory.query.filter(
            ExpenseCategory.id == cat_id,
            db.or_(ExpenseCategory.user_id.is_(None), ExpenseCategory.user_id == user_id),
        ).first()
        if not cat:
            fields["category_id"] = "Selected category does not exist."
    except (TypeError, ValueError):
        cat_id = 0
        fields["category_id"] = "Category is required."

    try:
        amount = round_money(Decimal(str(data.get("amount", ""))))
        if amount <= 0:
            fields["amount"] = "Amount must be greater than zero."
    except (InvalidOperation, ValueError, TypeError):
        fields["amount"] = "Please enter a valid positive amount."
        amount = Decimal("0.00")

    try:
        expense_date = date.fromisoformat(str(data.get("expense_date", "")))
    except ValueError:
        fields["expense_date"] = "Valid date (YYYY-MM-DD) is required."
        expense_date = date.today()

    payment_mode = data.get("payment_mode", "UPI")
    if payment_mode not in VALID_PAYMENT_MODES:
        fields["payment_mode"] = "Invalid payment mode."

    description = sanitize_text(data.get("description"), max_len=300) or None
    return {
        "category_id": cat_id,
        "amount": amount,
        "expense_date": expense_date,
        "description": description,
        "payment_mode": payment_mode,
    }, fields


@budget_bp.get("/expenses")
@login_required
def list_expenses():
    uid = g.current_user.id
    q = ExpenseRecord.query.filter_by(user_id=uid)

    search = sanitize_text(request.args.get("search"), max_len=100)
    if search:
        q = q.filter(ExpenseRecord.description.ilike(f"%{search}%"))

    category_id = request.args.get("category_id", type=int)
    if category_id:
        q = q.filter(ExpenseRecord.category_id == category_id)

    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    if start_date:
        try:
            q = q.filter(ExpenseRecord.expense_date >= date.fromisoformat(start_date))
        except ValueError:
            return err("VALIDATION_ERROR", "Invalid start_date format.", 400)
    if end_date:
        try:
            q = q.filter(ExpenseRecord.expense_date <= date.fromisoformat(end_date))
        except ValueError:
            return err("VALIDATION_ERROR", "Invalid end_date format.", 400)

    sort_by = request.args.get("sort_by", "date_desc")
    sort_map = {
        "date_desc": ExpenseRecord.expense_date.desc(),
        "date_asc": ExpenseRecord.expense_date.asc(),
        "amount_desc": ExpenseRecord.amount.desc(),
        "amount_asc": ExpenseRecord.amount.asc(),
    }
    q = q.order_by(sort_map.get(sort_by, ExpenseRecord.expense_date.desc()), ExpenseRecord.id.desc())

    page = max(1, request.args.get("page", 1, type=int))
    per_page = max(1, min(100, request.args.get("per_page", 20, type=int)))
    pagination = q.paginate(page=page, per_page=per_page, error_out=False)

    return ok(
        {"items": [r.to_dict() for r in pagination.items]},
        meta={"page": page, "per_page": per_page, "total": pagination.total},
    )


@budget_bp.post("/expenses")
@login_required
def create_expense():
    uid = g.current_user.id
    cleaned, fields = _validate_expense(uid, request.get_json(silent=True) or {})
    if fields:
        return err("VALIDATION_ERROR", "Please fix expense fields.", 400, fields)
    rec = ExpenseRecord(user_id=uid, **cleaned)
    db.session.add(rec)
    db.session.commit()
    return ok({"expense": rec.to_dict()}, 201)


@budget_bp.put("/expenses/<int:expense_id>")
@login_required
def update_expense(expense_id: int):
    uid = g.current_user.id
    rec = ExpenseRecord.query.filter_by(id=expense_id, user_id=uid).first()
    if not rec:
        return err("NOT_FOUND", "Expense record not found.", 404)
    cleaned, fields = _validate_expense(uid, request.get_json(silent=True) or {})
    if fields:
        return err("VALIDATION_ERROR", "Please fix expense fields.", 400, fields)
    for k, v in cleaned.items():
        setattr(rec, k, v)
    db.session.commit()
    return ok({"expense": rec.to_dict()})


@budget_bp.delete("/expenses/<int:expense_id>")
@login_required
def delete_expense(expense_id: int):
    rec = ExpenseRecord.query.filter_by(id=expense_id, user_id=g.current_user.id).first()
    if not rec:
        return err("NOT_FOUND", "Expense record not found.", 404)
    db.session.delete(rec)
    db.session.commit()
    return ok({"deleted_id": expense_id})


# --- Monthly Category Budgets ---

@budget_bp.get("/allocations")
@login_required
def get_allocations():
    today = date.today()
    try:
        month = int(request.args.get("month", today.month))
        year = int(request.args.get("year", today.year))
    except (TypeError, ValueError):
        return err("VALIDATION_ERROR", "Invalid month or year.", 400)
    if not (1 <= month <= 12) or not (2000 <= year <= 2100):
        return err("VALIDATION_ERROR", "Invalid month or year.", 400)

    return ok(get_monthly_budget_and_actuals(g.current_user.id, month, year))


@budget_bp.put("/allocations")
@login_required
def upsert_allocations():
    data = request.get_json(silent=True) or {}
    try:
        month = int(data.get("month"))
        year = int(data.get("year"))
    except (TypeError, ValueError):
        return err("VALIDATION_ERROR", "Month and year are required.", 400)
    if not (1 <= month <= 12) or not (2000 <= year <= 2100):
        return err("VALIDATION_ERROR", "Invalid month or year.", 400)

    items = data.get("allocations")
    if not isinstance(items, list) or not items:
        return err("VALIDATION_ERROR", "Provide a list of category budget allocations.", 400)

    uid = g.current_user.id
    for entry in items:
        try:
            cat_id = int(entry.get("category_id"))
            amt = round_money(Decimal(str(entry.get("allocated_amount", "0"))))
            if amt < 0:
                return err("VALIDATION_ERROR", "Budget amount cannot be negative.", 400)
        except (TypeError, ValueError, InvalidOperation):
            return err("VALIDATION_ERROR", "Invalid category_id or allocated_amount.", 400)

        cat = ExpenseCategory.query.filter(
            ExpenseCategory.id == cat_id,
            db.or_(ExpenseCategory.user_id.is_(None), ExpenseCategory.user_id == uid),
        ).first()
        if not cat:
            return err("VALIDATION_ERROR", f"Category {cat_id} does not exist.", 400)

        alloc = BudgetAllocation.query.filter_by(
            user_id=uid, category_id=cat_id, budget_month=month, budget_year=year
        ).first()
        if not alloc:
            alloc = BudgetAllocation(
                user_id=uid,
                category_id=cat_id,
                budget_month=month,
                budget_year=year,
                allocated_amount=amt,
            )
            db.session.add(alloc)
        else:
            alloc.allocated_amount = amt

    db.session.commit()
    return ok(get_monthly_budget_and_actuals(uid, month, year))


@budget_bp.delete("/allocations/<int:alloc_id>")
@login_required
def delete_allocation(alloc_id: int):
    alloc = BudgetAllocation.query.filter_by(id=alloc_id, user_id=g.current_user.id).first()
    if not alloc:
        return err("NOT_FOUND", "Budget allocation not found.", 404)
    db.session.delete(alloc)
    db.session.commit()
    return ok({"deleted_id": alloc_id})
