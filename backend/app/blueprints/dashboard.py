"""Dashboard summary and trend endpoints (single source of truth)."""

from datetime import date
from flask import Blueprint, g, request

from app.models import FinancialGoal, SalaryPlan
from app.services.finance_service import (
    get_monthly_budget_and_actuals,
    get_monthly_obligations_summary,
    get_spending_trends,
)
from app.services.obligations_service import get_obligations_overview
from app.utils.responses import err, ok
from app.utils.security import login_required

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api/v1/dashboard")


def _parse_month_year() -> tuple[int, int] | None:
    today = date.today()
    try:
        month = int(request.args.get("month", today.month))
        year = int(request.args.get("year", today.year))
    except (TypeError, ValueError):
        return None
    if not (1 <= month <= 12) or not (2000 <= year <= 2100):
        return None
    return month, year


@dashboard_bp.get("/summary")
@login_required
def summary():
    parsed = _parse_month_year()
    if not parsed:
        return err("VALIDATION_ERROR", "Invalid month or year.", 400)
    month, year = parsed
    uid = g.current_user.id

    budget_data = get_monthly_budget_and_actuals(uid, month, year)
    obligations_data = get_obligations_overview(uid)
    obligations_month = get_monthly_obligations_summary(uid, month, year)
    trends = get_spending_trends(uid, month, year, months=6)

    plan = SalaryPlan.query.filter_by(user_id=uid, plan_month=month, plan_year=year).first()
    savings_planned = "0.00"
    if plan:
        savings_total = sum(
            float(i.allocated_amount)
            for i in plan.items
            if i.bucket_key in {"savings", "investments_goals", "emergency_fund"}
        )
        savings_planned = f"{savings_total:.2f}"

    goals = FinancialGoal.query.filter_by(user_id=uid).order_by(FinancialGoal.created_at.desc()).all()

    return ok({
        "period": {
            "month": month,
            "year": year,
            "financial_year": budget_data["financial_year"],
        },
        "totals": {
            "monthly_income": budget_data["total_income"],
            "total_expenses": budget_data["total_expenses"],
            "remaining_balance": budget_data["remaining_balance"],
            "total_budgeted": budget_data["total_budgeted"],
            "overall_budget_utilisation_pct": budget_data["overall_utilisation_pct"],
            "planned_savings_allocation": savings_planned,
            "total_monthly_obligations": obligations_month["total_committed_obligations"],
        },
        "budget_alerts": budget_data["alerts"],
        "categories": budget_data["categories"],
        "goals": [goal.to_dict() for goal in goals[:5]],
        "goals_count": len(goals),
        "obligations": {
            "overdue": obligations_data["overdue"][:5],
            "upcoming": obligations_data["upcoming"][:5],
            "counts": obligations_data["counts"],
            "notifications": obligations_data["notifications"][:10],
        },
        "trends": trends,
    })


@dashboard_bp.get("/trends")
@login_required
def trends():
    parsed = _parse_month_year()
    if not parsed:
        return err("VALIDATION_ERROR", "Invalid month or year.", 400)
    month, year = parsed
    try:
        months = max(1, min(24, int(request.args.get("months", 6))))
    except (TypeError, ValueError):
        months = 6
    data = get_spending_trends(g.current_user.id, month, year, months=months)
    return ok({"trends": data})
