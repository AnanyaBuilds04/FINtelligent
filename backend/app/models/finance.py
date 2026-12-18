"""Salary planner, budget, income, expense, and financial goal models."""

from app.extensions import db
from app.models.user import PKType, utcnow
from app.utils.indian_format import to_decimal_str


class ExpenseCategory(db.Model):
    __tablename__ = "expense_categories"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    name = db.Column(db.String(80), nullable=False)
    slug = db.Column(db.String(80), nullable=False)
    planner_bucket = db.Column(db.String(32), nullable=False, default="household_expenses")
    is_default = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    __table_args__ = (
        db.UniqueConstraint("user_id", "slug", name="uq_exp_cat_user_slug"),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "name": self.name,
            "slug": self.slug,
            "planner_bucket": self.planner_bucket,
            "is_default": bool(self.is_default),
        }


class IncomeRecord(db.Model):
    __tablename__ = "income_records"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    source = db.Column(db.String(120), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    income_date = db.Column(db.Date, nullable=False, index=True)
    notes = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "source": self.source,
            "amount": to_decimal_str(self.amount),
            "income_date": self.income_date.isoformat(),
            "notes": self.notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ExpenseRecord(db.Model):
    __tablename__ = "expense_records"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category_id = db.Column(PKType, db.ForeignKey("expense_categories.id", ondelete="RESTRICT"), nullable=False, index=True)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    expense_date = db.Column(db.Date, nullable=False, index=True)
    description = db.Column(db.String(300), nullable=True)
    payment_mode = db.Column(db.String(32), nullable=False, default="UPI")
    source_payment_id = db.Column(PKType, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    category = db.relationship("ExpenseCategory", lazy="joined")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "category_id": self.category_id,
            "category_name": self.category.name if self.category else None,
            "planner_bucket": self.category.planner_bucket if self.category else None,
            "amount": to_decimal_str(self.amount),
            "expense_date": self.expense_date.isoformat(),
            "description": self.description,
            "payment_mode": self.payment_mode,
            "source_payment_id": self.source_payment_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class BudgetAllocation(db.Model):
    __tablename__ = "budget_allocations"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category_id = db.Column(PKType, db.ForeignKey("expense_categories.id", ondelete="CASCADE"), nullable=False)
    budget_month = db.Column(db.Integer, nullable=False)
    budget_year = db.Column(db.Integer, nullable=False)
    allocated_amount = db.Column(db.Numeric(12, 2), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    category = db.relationship("ExpenseCategory", lazy="joined")

    __table_args__ = (
        db.UniqueConstraint("user_id", "category_id", "budget_year", "budget_month", name="uq_budget_user_cat_period"),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "category_id": self.category_id,
            "category_name": self.category.name if self.category else None,
            "budget_month": self.budget_month,
            "budget_year": self.budget_year,
            "allocated_amount": to_decimal_str(self.allocated_amount),
        }


class SalaryPlan(db.Model):
    __tablename__ = "salary_plans"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    plan_month = db.Column(db.Integer, nullable=False)
    plan_year = db.Column(db.Integer, nullable=False)
    monthly_salary = db.Column(db.Numeric(12, 2), nullable=False)
    notes = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    items = db.relationship(
        "SalaryPlanItem",
        backref="plan",
        cascade="all, delete-orphan",
        lazy="joined",
    )

    __table_args__ = (
        db.UniqueConstraint("user_id", "plan_year", "plan_month", name="uq_salary_user_period"),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "plan_month": self.plan_month,
            "plan_year": self.plan_year,
            "monthly_salary": to_decimal_str(self.monthly_salary),
            "notes": self.notes,
            "items": [item.to_dict() for item in self.items],
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class SalaryPlanItem(db.Model):
    __tablename__ = "salary_plan_items"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    plan_id = db.Column(PKType, db.ForeignKey("salary_plans.id", ondelete="CASCADE"), nullable=False)
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    bucket_key = db.Column(db.String(32), nullable=False)
    bucket_label = db.Column(db.String(80), nullable=False)
    percentage = db.Column(db.Numeric(5, 2), nullable=False)
    allocated_amount = db.Column(db.Numeric(12, 2), nullable=False)

    __table_args__ = (
        db.UniqueConstraint("plan_id", "bucket_key", name="uq_plan_bucket"),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "bucket_key": self.bucket_key,
            "bucket_label": self.bucket_label,
            "percentage": to_decimal_str(self.percentage),
            "allocated_amount": to_decimal_str(self.allocated_amount),
        }


class FinancialGoal(db.Model):
    __tablename__ = "financial_goals"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(140), nullable=False)
    target_amount = db.Column(db.Numeric(12, 2), nullable=False)
    saved_amount = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    monthly_contribution = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    target_date = db.Column(db.Date, nullable=True)
    bucket_key = db.Column(db.String(32), nullable=False, default="investments_goals")
    status = db.Column(db.String(20), nullable=False, default="active")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    def to_dict(self) -> dict:
        target = float(self.target_amount or 0)
        saved = float(self.saved_amount or 0)
        progress = round(min(100.0, (saved / target) * 100.0), 2) if target > 0 else 0.0
        return {
            "id": self.id,
            "name": self.name,
            "target_amount": to_decimal_str(self.target_amount),
            "saved_amount": to_decimal_str(self.saved_amount),
            "monthly_contribution": to_decimal_str(self.monthly_contribution),
            "target_date": self.target_date.isoformat() if self.target_date else None,
            "bucket_key": self.bucket_key,
            "status": self.status,
            "progress_pct": progress,
        }
