"""Smart Salary Planner and Financial Goals endpoints."""

from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, g, request

from app.extensions import db
from app.models import FinancialGoal, SalaryPlan, SalaryPlanItem
from app.services.finance_service import (
    CATEGORY_TO_BUCKET_MAP,
    PLANNER_BUCKETS,
    get_monthly_obligations_summary,
    get_salary_planned_vs_actual,
    round_money,
)
from app.utils.responses import err, ok
from app.utils.security import login_required, sanitize_text

salary_bp = Blueprint("salary", __name__, url_prefix="/api/v1/salary")


@salary_bp.get("/recommended")
@login_required
def recommended_split():
    return ok({
        "label": "Suggested starting point, adjustable",
        "disclaimer": "Suggestions are for planning only and are not guaranteed financial outcomes.",
        "buckets": [
            {
                "bucket_key": b["bucket_key"],
                "bucket_label": b["bucket_label"],
                "suggested_pct": f"{b['suggested_pct']:.2f}",
                "description": b["description"],
            }
            for b in PLANNER_BUCKETS
        ],
        "category_mapping": CATEGORY_TO_BUCKET_MAP,
    })


@salary_bp.get("/plans")
@login_required
def list_plans():
    page = max(1, request.args.get("page", 1, type=int))
    per_page = max(1, min(50, request.args.get("per_page", 12, type=int)))
    pagination = (
        SalaryPlan.query.filter_by(user_id=g.current_user.id)
        .order_by(SalaryPlan.plan_year.desc(), SalaryPlan.plan_month.desc())
        .paginate(page=page, per_page=per_page, error_out=False)
    )
    return ok(
        {"plans": [p.to_dict() for p in pagination.items]},
        meta={"page": page, "per_page": per_page, "total": pagination.total},
    )


@salary_bp.get("/plans/<int:year>/<int:month>")
@login_required
def get_plan(year: int, month: int):
    if not (1 <= month <= 12) or not (2000 <= year <= 2100):
        return err("VALIDATION_ERROR", "Invalid month or year.", 400)
    uid = g.current_user.id
    comparison = get_salary_planned_vs_actual(uid, month, year)
    obligations = get_monthly_obligations_summary(uid, month, year)
    goals = FinancialGoal.query.filter_by(user_id=uid).order_by(FinancialGoal.created_at.desc()).all()
    return ok({
        **comparison,
        "obligations_summary": obligations,
        "goals": [goal.to_dict() for goal in goals],
    })


@salary_bp.put("/plans/<int:year>/<int:month>")
@login_required
def upsert_plan(year: int, month: int):
    if not (1 <= month <= 12) or not (2000 <= year <= 2100):
        return err("VALIDATION_ERROR", "Invalid month or year.", 400)

    data = request.get_json(silent=True) or {}
    fields: dict[str, str] = {}

    try:
        salary = Decimal(str(data.get("monthly_salary", "")))
        if salary < 0 or salary > Decimal("999999999.99"):
            fields["monthly_salary"] = "Monthly salary must be between 0 and 99,99,99,999.99."
    except (InvalidOperation, ValueError):
        fields["monthly_salary"] = "Please enter a valid numeric monthly salary."
        salary = Decimal("0.00")

    allocations = data.get("allocations")
    if not isinstance(allocations, dict):
        fields["allocations"] = "Bucket allocations map is required."

    if fields:
        return err("VALIDATION_ERROR", "Invalid salary plan input.", 400, fields)

    parsed_pcts: dict[str, Decimal] = {}
    total_pct = Decimal("0.00")
    for b in PLANNER_BUCKETS:
        key = b["bucket_key"]
        raw = allocations.get(key)
        try:
            pct = Decimal(str(raw))
        except (InvalidOperation, ValueError, TypeError):
            fields[key] = f"Invalid percentage for {b['bucket_label']}."
            continue
        if pct < 0 or pct > 100:
            fields[key] = f"Percentage for {b['bucket_label']} must be between 0 and 100."
            continue
        parsed_pcts[key] = pct.quantize(Decimal("0.01"))
        total_pct += parsed_pcts[key]

    if fields:
        return err("VALIDATION_ERROR", "Please fix allocation percentages.", 400, fields)

    if total_pct != Decimal("100.00"):
        return err(
            "ALLOCATION_SUM_ERROR",
            f"Allocation percentages must sum to exactly 100%. Current total: {total_pct}%.",
            400,
            {"allocations": f"Total is {total_pct}%; remaining to allocate: {Decimal('100.00') - total_pct}%."},
        )

    uid = g.current_user.id
    notes = sanitize_text(data.get("notes"), max_len=500) or None

    plan = SalaryPlan.query.filter_by(user_id=uid, plan_month=month, plan_year=year).first()
    if not plan:
        plan = SalaryPlan(
            user_id=uid,
            plan_month=month,
            plan_year=year,
            monthly_salary=round_money(salary),
            notes=notes,
        )
        db.session.add(plan)
        db.session.flush()
    else:
        plan.monthly_salary = round_money(salary)
        plan.notes = notes
        SalaryPlanItem.query.filter_by(plan_id=plan.id, user_id=uid).delete()

    running_allocated = Decimal("0.00")
    for idx, b in enumerate(PLANNER_BUCKETS):
        key = b["bucket_key"]
        pct = parsed_pcts[key]
        if idx == len(PLANNER_BUCKETS) - 1 and salary > 0:
            amt = max(Decimal("0.00"), round_money(salary) - running_allocated)
        else:
            amt = round_money(salary * pct / Decimal("100.00"))
            running_allocated += amt

        db.session.add(
            SalaryPlanItem(
                plan_id=plan.id,
                user_id=uid,
                bucket_key=key,
                bucket_label=b["bucket_label"],
                percentage=pct,
                allocated_amount=amt,
            )
        )

    db.session.commit()
    db.session.refresh(plan)
    return ok(get_salary_planned_vs_actual(uid, month, year))


@salary_bp.delete("/plans/<int:plan_id>")
@login_required
def delete_plan(plan_id: int):
    plan = SalaryPlan.query.filter_by(id=plan_id, user_id=g.current_user.id).first()
    if not plan:
        return err("NOT_FOUND", "Salary plan not found.", 404)
    db.session.delete(plan)
    db.session.commit()
    return ok({"deleted_id": plan_id})


@salary_bp.get("/planned-vs-actual")
@login_required
def planned_vs_actual():
    today = date.today()
    try:
        month = int(request.args.get("month", today.month))
        year = int(request.args.get("year", today.year))
    except (TypeError, ValueError):
        return err("VALIDATION_ERROR", "Invalid month or year.", 400)
    if not (1 <= month <= 12) or not (2000 <= year <= 2100):
        return err("VALIDATION_ERROR", "Invalid month or year.", 400)
    return ok(get_salary_planned_vs_actual(g.current_user.id, month, year))


# --- Financial Goals CRUD ---

def _validate_goal_payload(data: dict) -> tuple[dict, dict[str, str]]:
    fields: dict[str, str] = {}
    name = sanitize_text(data.get("name"), max_len=140)
    if len(name) < 2:
        fields["name"] = "Goal name must be at least 2 characters."

    def _dec(key: str, allow_zero: bool = True) -> Decimal:
        try:
            v = Decimal(str(data.get(key, "0")))
            if (allow_zero and v < 0) or (not allow_zero and v <= 0):
                fields[key] = f"{key.replace('_', ' ').title()} must be {'non-negative' if allow_zero else 'greater than 0'}."
            return round_money(v)
        except (InvalidOperation, ValueError, TypeError):
            fields[key] = f"Invalid numeric value for {key}."
            return Decimal("0.00")

    target_amount = _dec("target_amount", allow_zero=False)
    saved_amount = _dec("saved_amount", allow_zero=True)
    monthly_contribution = _dec("monthly_contribution", allow_zero=True)

    target_date = None
    raw_date = data.get("target_date")
    if raw_date:
        try:
            target_date = date.fromisoformat(str(raw_date))
        except ValueError:
            fields["target_date"] = "Target date must be YYYY-MM-DD."

    bucket_key = data.get("bucket_key", "investments_goals")
    if bucket_key not in {"savings", "investments_goals", "emergency_fund"}:
        fields["bucket_key"] = "Goal bucket must be savings, investments_goals, or emergency_fund."

    status = data.get("status", "active")
    if status not in {"active", "completed", "paused"}:
        fields["status"] = "Invalid goal status."

    return {
        "name": name,
        "target_amount": target_amount,
        "saved_amount": saved_amount,
        "monthly_contribution": monthly_contribution,
        "target_date": target_date,
        "bucket_key": bucket_key,
        "status": status,
    }, fields


@salary_bp.get("/goals")
@login_required
def list_goals():
    goals = (
        FinancialGoal.query.filter_by(user_id=g.current_user.id)
        .order_by(FinancialGoal.created_at.desc())
        .all()
    )
    return ok({"goals": [goal.to_dict() for goal in goals]})


@salary_bp.post("/goals")
@login_required
def create_goal():
    data = request.get_json(silent=True) or {}
    cleaned, fields = _validate_goal_payload(data)
    if fields:
        return err("VALIDATION_ERROR", "Please fix goal details.", 400, fields)

    goal = FinancialGoal(user_id=g.current_user.id, **cleaned)
    db.session.add(goal)
    db.session.commit()
    return ok({"goal": goal.to_dict()}, 201)


@salary_bp.put("/goals/<int:goal_id>")
@login_required
def update_goal(goal_id: int):
    goal = FinancialGoal.query.filter_by(id=goal_id, user_id=g.current_user.id).first()
    if not goal:
        return err("NOT_FOUND", "Financial goal not found.", 404)

    data = request.get_json(silent=True) or {}
    cleaned, fields = _validate_goal_payload(data)
    if fields:
        return err("VALIDATION_ERROR", "Please fix goal details.", 400, fields)

    for k, v in cleaned.items():
        setattr(goal, k, v)
    db.session.commit()
    return ok({"goal": goal.to_dict()})


@salary_bp.delete("/goals/<int:goal_id>")
@login_required
def delete_goal(goal_id: int):
    goal = FinancialGoal.query.filter_by(id=goal_id, user_id=g.current_user.id).first()
    if not goal:
        return err("NOT_FOUND", "Financial goal not found.", 404)
    db.session.delete(goal)
    db.session.commit()
    return ok({"deleted_id": goal_id})
