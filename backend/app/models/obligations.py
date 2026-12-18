"""Bills, Loan EMIs, and Payment History models."""

from datetime import date
from app.extensions import db
from app.models.user import PKType, utcnow
from app.utils.indian_format import to_decimal_str


class Bill(db.Model):
    __tablename__ = "bills"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(140), nullable=False)
    bill_type = db.Column(db.String(32), nullable=False, default="other")
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    due_date = db.Column(db.Date, nullable=False, index=True)
    recurrence_type = db.Column(db.String(20), nullable=False, default="monthly")
    recurrence_interval_days = db.Column(db.Integer, nullable=True)
    status = db.Column(db.String(20), nullable=False, default="pending")
    notes = db.Column(db.String(400), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    def effective_status(self, today: date | None = None) -> str:
        ref = today or date.today()
        if self.status == "paid":
            return "Paid"
        if self.due_date < ref:
            return "Overdue"
        return "Pending"

    def to_dict(self, today: date | None = None) -> dict:
        ref = today or date.today()
        eff = self.effective_status(ref)
        days_delta = (self.due_date - ref).days
        return {
            "id": self.id,
            "title": self.title,
            "bill_type": self.bill_type,
            "amount": to_decimal_str(self.amount),
            "due_date": self.due_date.isoformat(),
            "recurrence_type": self.recurrence_type,
            "recurrence_interval_days": self.recurrence_interval_days,
            "stored_status": self.status,
            "status": eff,
            "days_until_due": days_delta,
            "due_soon": eff == "Pending" and 0 <= days_delta <= 7,
            "urgent_due": eff == "Pending" and 0 <= days_delta <= 3,
            "notes": self.notes,
        }


class EmiRecord(db.Model):
    __tablename__ = "emi_records"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    lender_name = db.Column(db.String(140), nullable=False)
    loan_name = db.Column(db.String(140), nullable=True)
    principal_amount = db.Column(db.Numeric(12, 2), nullable=False)
    interest_rate = db.Column(db.Numeric(5, 2), nullable=False)
    tenure_months = db.Column(db.Integer, nullable=False)
    emi_amount = db.Column(db.Numeric(12, 2), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    due_day = db.Column(db.Integer, nullable=False)
    next_due_date = db.Column(db.Date, nullable=False, index=True)
    remaining_instalments = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="active")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    def effective_status(self, today: date | None = None) -> str:
        ref = today or date.today()
        if self.status == "completed" or self.remaining_instalments <= 0:
            return "Paid"
        if self.next_due_date < ref:
            return "Overdue"
        return "Pending"

    def to_dict(self, today: date | None = None) -> dict:
        ref = today or date.today()
        eff = self.effective_status(ref)
        days_delta = (self.next_due_date - ref).days
        return {
            "id": self.id,
            "lender_name": self.lender_name,
            "loan_name": self.loan_name,
            "principal_amount": to_decimal_str(self.principal_amount),
            "interest_rate": to_decimal_str(self.interest_rate),
            "tenure_months": self.tenure_months,
            "emi_amount": to_decimal_str(self.emi_amount),
            "start_date": self.start_date.isoformat(),
            "due_day": self.due_day,
            "next_due_date": self.next_due_date.isoformat(),
            "remaining_instalments": self.remaining_instalments,
            "stored_status": self.status,
            "status": eff,
            "days_until_due": days_delta,
            "due_soon": eff == "Pending" and 0 <= days_delta <= 7,
            "urgent_due": eff == "Pending" and 0 <= days_delta <= 3,
        }


class PaymentHistory(db.Model):
    __tablename__ = "payment_history"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    obligation_type = db.Column(db.String(16), nullable=False)
    bill_id = db.Column(PKType, db.ForeignKey("bills.id", ondelete="SET NULL"), nullable=True)
    emi_id = db.Column(PKType, db.ForeignKey("emi_records.id", ondelete="SET NULL"), nullable=True)
    title = db.Column(db.String(160), nullable=False)
    paid_amount = db.Column(db.Numeric(12, 2), nullable=False)
    paid_date = db.Column(db.Date, nullable=False, index=True)
    due_date_covered = db.Column(db.Date, nullable=True)
    linked_expense_id = db.Column(PKType, db.ForeignKey("expense_records.id", ondelete="SET NULL"), nullable=True)
    notes = db.Column(db.String(400), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "obligation_type": self.obligation_type,
            "bill_id": self.bill_id,
            "emi_id": self.emi_id,
            "title": self.title,
            "paid_amount": to_decimal_str(self.paid_amount),
            "paid_date": self.paid_date.isoformat(),
            "due_date_covered": self.due_date_covered.isoformat() if self.due_date_covered else None,
            "linked_expense_id": self.linked_expense_id,
            "notes": self.notes,
        }
