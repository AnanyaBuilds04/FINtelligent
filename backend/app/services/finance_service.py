"""Single-source-of-truth financial calculations across Dashboard, Salary Planner, and Budget Manager."""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import extract, func

from app.extensions import db
from app.models import (
    Bill,
    BudgetAllocation,
    EmiRecord,
    ExpenseCategory,
    ExpenseRecord,
    FinancialGoal,
    IncomeRecord,
    SalaryPlan,
)
from app.utils.indian_format import add_months_with_due_day, get_indian_fy, to_decimal_str

# Explicit Salary Planner buckets and suggested 50/30/20-style starting point
PLANNER_BUCKETS = [
    {
        "bucket_key": "essential_expenses",
        "bucket_label": "Essential Expenses",
        "suggested_pct": Decimal("30.00"),
        "description": "Rent, utilities, healthcare, transportation, and education.",
    },
    {
        "bucket_key": "household_expenses",
        "bucket_label": "Household Expenses",
        "suggested_pct": Decimal("20.00"),
        "description": "Food, groceries, and recurring household requirements.",
    },
    {
        "bucket_key": "savings",
        "bucket_label": "Savings",
        "suggested_pct": Decimal("15.00"),
        "description": "Short- and medium-term liquid family savings.",
    },
    {
        "bucket_key": "investments_goals",
        "bucket_label": "Investments & Financial Goals",
        "suggested_pct": Decimal("15.00"),
        "description": "Long-term wealth building and goal contributions.",
    },
    {
        "bucket_key": "emergency_fund",
        "bucket_label": "Emergency Fund",
        "suggested_pct": Decimal("10.00"),
        "description": "Buffer for medical or income emergencies.",
    },
    {
        "bucket_key": "personal_expenses",
        "bucket_label": "Personal Expenses",
        "suggested_pct": Decimal("10.00"),
        "description": "Entertainment, discretionary, and personal lifestyle.",
    },
]

# Documented mapping from expense category slugs -> Salary Planner bucket keys
CATEGORY_TO_BUCKET_MAP = {
    "rent": "essential_expenses",
    "education": "essential_expenses",
    "healthcare": "essential_expenses",
    "transportation": "essential_expenses",
    "utilities": "essential_expenses",
    "food-and-groceries": "household_expenses",
    "household-requirements": "household_expenses",
    "entertainment": "personal_expenses",
    "other": "personal_expenses",
}


def round_money(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def get_monthly_obligations_summary(user_id: int, month: int, year: int, today: date | None = None) -> dict:
    ref = today or date.today()
    bills = (
        Bill.query.filter(
            Bill.user_id == user_id,
            extract("month", Bill.due_date) == month,
            extract("year", Bill.due_date) == year,
        )
        .order_by(Bill.due_date.asc())
        .all()
    )
    emis = (
        EmiRecord.query.filter(
            EmiRecord.user_id == user_id,
            EmiRecord.status == "active",
            EmiRecord.remaining_instalments > 0,
        )
        .order_by(EmiRecord.next_due_date.asc())
        .all()
    )

    total_bills = sum((Decimal(str(b.amount)) for b in bills if b.status != "paid"), Decimal("0.00"))
    total_bills_all = sum((Decimal(str(b.amount)) for b in bills), Decimal("0.00"))

    # Active EMIs represent monthly committed obligations for the user
    month_emis = [
        e for e in emis
        if (e.next_due_date.year < year or (e.next_due_date.year == year and e.next_due_date.month <= month))
        and e.start_date <= add_months_with_due_day(date(year, month, 1), 1, 1)
    ]
    total_emis = sum((Decimal(str(e.emi_amount)) for e in emis), Decimal("0.00"))

    return {
        "pending_bills_total": to_decimal_str(total_bills),
        "all_bills_total": to_decimal_str(total_bills_all),
        "active_emis_monthly_total": to_decimal_str(total_emis),
        "total_committed_obligations": to_decimal_str(total_bills + total_emis),
        "month_bills_count": len(bills),
        "active_emis_count": len(emis),
        "month_emis_due_count": len(month_emis),
        "reference_date": ref.isoformat(),
    }


def get_monthly_budget_and_actuals(user_id: int, month: int, year: int) -> dict:
    income_sum = (
        db.session.query(func.coalesce(func.sum(IncomeRecord.amount), 0))
        .filter(
            IncomeRecord.user_id == user_id,
            extract("month", IncomeRecord.income_date) == month,
            extract("year", IncomeRecord.income_date) == year,
        )
        .scalar()
    )
    total_income = Decimal(str(income_sum or 0))

    expense_rows = (
        db.session.query(
            ExpenseCategory.id,
            ExpenseCategory.name,
            ExpenseCategory.slug,
            ExpenseCategory.planner_bucket,
            func.coalesce(func.sum(ExpenseRecord.amount), 0).label("spent"),
        )
        .outerjoin(
            ExpenseRecord,
            db.and_(
                ExpenseRecord.category_id == ExpenseCategory.id,
                ExpenseRecord.user_id == user_id,
                extract("month", ExpenseRecord.expense_date) == month,
                extract("year", ExpenseRecord.expense_date) == year,
            ),
        )
        .filter(db.or_(ExpenseCategory.user_id.is_(None), ExpenseCategory.user_id == user_id))
        .group_by(ExpenseCategory.id, ExpenseCategory.name, ExpenseCategory.slug, ExpenseCategory.planner_bucket)
        .order_by(ExpenseCategory.is_default.desc(), ExpenseCategory.name.asc())
        .all()
    )

    allocs = {
        b.category_id: b
        for b in BudgetAllocation.query.filter_by(
            user_id=user_id, budget_month=month, budget_year=year
        ).all()
    }

    categories_breakdown = []
    total_expenses = Decimal("0.00")
    total_budgeted = Decimal("0.00")
    alerts = []

    for row in expense_rows:
        spent = Decimal(str(row.spent or 0))
        alloc_obj = allocs.get(row.id)
        budget_amt = Decimal(str(alloc_obj.allocated_amount)) if alloc_obj else Decimal("0.00")
        total_expenses += spent
        total_budgeted += budget_amt

        utilisation_pct = None
        alert_level = "normal"
        if budget_amt > 0:
            utilisation_pct = float((spent / budget_amt * Decimal("100")).quantize(Decimal("0.01")))
            if utilisation_pct >= 100.0:
                alert_level = "alert"
                alerts.append({
                    "category_id": row.id,
                    "category_name": row.name,
                    "level": "alert",
                    "utilisation_pct": utilisation_pct,
                    "message": f"{row.name} exceeded budget ({utilisation_pct:.1f}%).",
                })
            elif utilisation_pct >= 80.0:
                alert_level = "warning"
                alerts.append({
                    "category_id": row.id,
                    "category_name": row.name,
                    "level": "warning",
                    "utilisation_pct": utilisation_pct,
                    "message": f"{row.name} reached {utilisation_pct:.1f}% of budget.",
                })

        categories_breakdown.append({
            "category_id": row.id,
            "category_name": row.name,
            "slug": row.slug,
            "planner_bucket": row.planner_bucket,
            "allocation_id": alloc_obj.id if alloc_obj else None,
            "budgeted_amount": to_decimal_str(budget_amt),
            "actual_spent": to_decimal_str(spent),
            "remaining_amount": to_decimal_str(budget_amt - spent),
            "utilisation_pct": utilisation_pct,
            "alert_level": alert_level,
        })

    overall_utilisation = (
        float((total_expenses / total_budgeted * Decimal("100")).quantize(Decimal("0.01")))
        if total_budgeted > 0
        else None
    )

    return {
        "month": month,
        "year": year,
        "financial_year": get_indian_fy(date(year, month, 1)),
        "total_income": to_decimal_str(total_income),
        "total_expenses": to_decimal_str(total_expenses),
        "remaining_balance": to_decimal_str(total_income - total_expenses),
        "total_budgeted": to_decimal_str(total_budgeted),
        "overall_utilisation_pct": overall_utilisation,
        "categories": categories_breakdown,
        "alerts": alerts,
    }


def get_salary_planned_vs_actual(user_id: int, month: int, year: int) -> dict:
    plan = SalaryPlan.query.filter_by(user_id=user_id, plan_month=month, plan_year=year).first()
    budget_summary = get_monthly_budget_and_actuals(user_id, month, year)
    obligations = get_monthly_obligations_summary(user_id, month, year)
    goals = FinancialGoal.query.filter_by(user_id=user_id, status="active").all()

    actual_by_bucket: dict[str, Decimal] = {b["bucket_key"]: Decimal("0.00") for b in PLANNER_BUCKETS}
    for cat in budget_summary["categories"]:
        bucket = cat["planner_bucket"] or "other"
        if bucket in actual_by_bucket:
            actual_by_bucket[bucket] += Decimal(cat["actual_spent"])

    goal_contributions_by_bucket: dict[str, Decimal] = {
        "savings": Decimal("0.00"),
        "investments_goals": Decimal("0.00"),
        "emergency_fund": Decimal("0.00"),
    }
    for g in goals:
        if g.bucket_key in goal_contributions_by_bucket:
            goal_contributions_by_bucket[g.bucket_key] += Decimal(str(g.monthly_contribution or 0))

    planned_map = {item.bucket_key: item for item in plan.items} if plan else {}
    rows = []
    for b in PLANNER_BUCKETS:
        key = b["bucket_key"]
        item = planned_map.get(key)
        planned_amt = Decimal(str(item.allocated_amount)) if item else Decimal("0.00")
        planned_pct = Decimal(str(item.percentage)) if item else Decimal("0.00")
        actual_amt = actual_by_bucket.get(key, Decimal("0.00"))
        goal_contrib = goal_contributions_by_bucket.get(key, Decimal("0.00"))
        rows.append({
            "bucket_key": key,
            "bucket_label": b["bucket_label"],
            "planned_percentage": to_decimal_str(planned_pct),
            "planned_amount": to_decimal_str(planned_amt),
            "actual_spent": to_decimal_str(actual_amt),
            "goal_commitments": to_decimal_str(goal_contrib),
            "variance": to_decimal_str(planned_amt - actual_amt),
        })

    salary_val = Decimal(str(plan.monthly_salary)) if plan else Decimal("0.00")
    committed_obligations = Decimal(obligations["total_committed_obligations"])
    return {
        "has_plan": plan is not None,
        "plan": plan.to_dict() if plan else None,
        "monthly_salary": to_decimal_str(salary_val),
        "committed_obligations": to_decimal_str(committed_obligations),
        "available_after_obligations": to_decimal_str(max(Decimal("0.00"), salary_val - committed_obligations)),
        "total_actual_expenses": budget_summary["total_expenses"],
        "comparison": rows,
        "disclaimer": "Suggestions are for planning only and are not guaranteed financial outcomes.",
    }


def get_spending_trends(user_id: int, end_month: int, end_year: int, months: int = 6) -> list[dict]:
    anchor = date(end_year, end_month, 1)
    series = []
    for offset in range(-(months - 1), 1):
        d = add_months_with_due_day(anchor, offset, 1)
        inc = (
            db.session.query(func.coalesce(func.sum(IncomeRecord.amount), 0))
            .filter(
                IncomeRecord.user_id == user_id,
                extract("month", IncomeRecord.income_date) == d.month,
                extract("year", IncomeRecord.income_date) == d.year,
            )
            .scalar()
        )
        exp = (
            db.session.query(func.coalesce(func.sum(ExpenseRecord.amount), 0))
            .filter(
                ExpenseRecord.user_id == user_id,
                extract("month", ExpenseRecord.expense_date) == d.month,
                extract("year", ExpenseRecord.expense_date) == d.year,
            )
            .scalar()
        )
        inc_dec = Decimal(str(inc or 0))
        exp_dec = Decimal(str(exp or 0))
        series.append({
            "month": d.month,
            "year": d.year,
            "label": d.strftime("%b %Y"),
            "income": to_decimal_str(inc_dec),
            "expenses": to_decimal_str(exp_dec),
            "net_savings": to_decimal_str(inc_dec - exp_dec),
        })
    return series
