"""Bill & EMI status calculation, notifications, recurrence, and payment recording."""

from datetime import date, timedelta
from decimal import Decimal

from app.extensions import db
from app.models import Bill, EmiRecord, ExpenseCategory, ExpenseRecord, PaymentHistory
from app.utils.indian_format import add_months_with_due_day, advance_bill_due_date, to_decimal_str


def get_obligations_overview(user_id: int, today: date | None = None) -> dict:
    ref = today or date.today()
    bills = Bill.query.filter_by(user_id=user_id).order_by(Bill.due_date.asc()).all()
    emis = EmiRecord.query.filter_by(user_id=user_id).order_by(EmiRecord.next_due_date.asc()).all()

    bill_dicts = [b.to_dict(ref) for b in bills]
    emi_dicts = [e.to_dict(ref) for e in emis]

    overdue_items = []
    upcoming_items = []
    due_within_3_days = 0
    due_within_7_days = 0
    total_monthly_obligations = Decimal("0.00")

    for b in bill_dicts:
        if b["status"] == "Overdue":
            overdue_items.append({"obligation_type": "bill", **b})
            total_monthly_obligations += Decimal(b["amount"])
        elif b["status"] == "Pending":
            if 0 <= b["days_until_due"] <= 30:
                upcoming_items.append({"obligation_type": "bill", **b})
            if b["due_date"].startswith(ref.strftime("%Y-%m")):
                total_monthly_obligations += Decimal(b["amount"])
            if b["urgent_due"]:
                due_within_3_days += 1
            if b["due_soon"]:
                due_within_7_days += 1

    for e in emi_dicts:
        if e["status"] == "Overdue":
            overdue_items.append({"obligation_type": "emi", **e})
            total_monthly_obligations += Decimal(e["emi_amount"])
        elif e["status"] == "Pending":
            if 0 <= e["days_until_due"] <= 30:
                upcoming_items.append({"obligation_type": "emi", **e})
            total_monthly_obligations += Decimal(e["emi_amount"])
            if e["urgent_due"]:
                due_within_3_days += 1
            if e["due_soon"]:
                due_within_7_days += 1

    upcoming_items.sort(key=lambda x: x.get("due_date") or x.get("next_due_date"))
    overdue_items.sort(key=lambda x: x.get("due_date") or x.get("next_due_date"))

    notifications = []
    for item in overdue_items:
        label = item.get("title") or item.get("lender_name")
        due = item.get("due_date") or item.get("next_due_date")
        amt = item.get("amount") or item.get("emi_amount")
        notifications.append({
            "severity": "overdue",
            "obligation_type": item["obligation_type"],
            "id": item["id"],
            "title": label,
            "due_date": due,
            "amount": amt,
            "message": f"Overdue since {due}: {label} (INR {amt})",
        })
    for item in upcoming_items:
        if item.get("due_soon"):
            label = item.get("title") or item.get("lender_name")
            due = item.get("due_date") or item.get("next_due_date")
            amt = item.get("amount") or item.get("emi_amount")
            days = item["days_until_due"]
            notifications.append({
                "severity": "urgent" if item.get("urgent_due") else "upcoming",
                "obligation_type": item["obligation_type"],
                "id": item["id"],
                "title": label,
                "due_date": due,
                "amount": amt,
                "message": f"Due in {days} day(s) on {due}: {label} (INR {amt})",
            })

    return {
        "reference_date": ref.isoformat(),
        "bills": bill_dicts,
        "emis": emi_dicts,
        "overdue": overdue_items,
        "upcoming": upcoming_items,
        "total_monthly_obligations": to_decimal_str(total_monthly_obligations),
        "counts": {
            "overdue": len(overdue_items),
            "due_within_3_days": due_within_3_days,
            "due_within_7_days": due_within_7_days,
            "notifications": len(notifications),
        },
        "notifications": notifications,
    }


def _resolve_expense_category_for_obligation(user_id: int, category_id: int | None, bill_type: str | None) -> int | None:
    if category_id:
        cat = ExpenseCategory.query.filter(
            ExpenseCategory.id == category_id,
            db.or_(ExpenseCategory.user_id.is_(None), ExpenseCategory.user_id == user_id),
        ).first()
        if cat:
            return cat.id

    slug_map = {
        "electricity": "utilities",
        "water": "utilities",
        "internet": "utilities",
        "gas": "utilities",
        "rent": "rent",
    }
    target_slug = slug_map.get(bill_type or "", "other")
    cat = ExpenseCategory.query.filter(
        ExpenseCategory.user_id.is_(None),
        ExpenseCategory.slug == target_slug,
    ).first()
    if not cat:
        cat = ExpenseCategory.query.filter(ExpenseCategory.user_id.is_(None)).first()
    return cat.id if cat else None


def mark_bill_paid(
    bill: Bill,
    user_id: int,
    paid_date: date,
    paid_amount: Decimal,
    create_expense: bool = False,
    category_id: int | None = None,
    notes: str | None = None,
) -> dict:
    covered_due = bill.due_date
    linked_expense = None

    payment = PaymentHistory(
        user_id=user_id,
        obligation_type="bill",
        bill_id=bill.id,
        title=bill.title,
        paid_amount=paid_amount,
        paid_date=paid_date,
        due_date_covered=covered_due,
        notes=notes,
    )
    db.session.add(payment)
    db.session.flush()

    if create_expense:
        resolved_cat_id = _resolve_expense_category_for_obligation(user_id, category_id, bill.bill_type)
        if resolved_cat_id:
            linked_expense = ExpenseRecord(
                user_id=user_id,
                category_id=resolved_cat_id,
                amount=paid_amount,
                expense_date=paid_date,
                description=f"Bill payment: {bill.title}",
                payment_mode="NetBanking",
                source_payment_id=payment.id,
            )
            db.session.add(linked_expense)
            db.session.flush()
            payment.linked_expense_id = linked_expense.id

    next_bill = None
    bill.status = "paid"
    next_due = advance_bill_due_date(covered_due, bill.recurrence_type, bill.recurrence_interval_days)
    if next_due is not None:
        next_bill = Bill(
            user_id=user_id,
            title=bill.title,
            bill_type=bill.bill_type,
            amount=bill.amount,
            due_date=next_due,
            recurrence_type=bill.recurrence_type,
            recurrence_interval_days=bill.recurrence_interval_days,
            status="pending",
            notes=bill.notes,
        )
        db.session.add(next_bill)

    db.session.commit()
    return {
        "paid_bill": bill.to_dict(),
        "next_bill": next_bill.to_dict() if next_bill else None,
        "payment": payment.to_dict(),
        "linked_expense": linked_expense.to_dict() if linked_expense else None,
    }


def mark_emi_paid(
    emi: EmiRecord,
    user_id: int,
    paid_date: date,
    paid_amount: Decimal,
    create_expense: bool = False,
    category_id: int | None = None,
    notes: str | None = None,
) -> dict:
    covered_due = emi.next_due_date
    linked_expense = None
    title = f"{emi.lender_name}" + (f" - {emi.loan_name}" if emi.loan_name else " EMI")

    payment = PaymentHistory(
        user_id=user_id,
        obligation_type="emi",
        emi_id=emi.id,
        title=title,
        paid_amount=paid_amount,
        paid_date=paid_date,
        due_date_covered=covered_due,
        notes=notes,
    )
    db.session.add(payment)
    db.session.flush()

    if create_expense:
        resolved_cat_id = _resolve_expense_category_for_obligation(user_id, category_id, "other")
        if resolved_cat_id:
            linked_expense = ExpenseRecord(
                user_id=user_id,
                category_id=resolved_cat_id,
                amount=paid_amount,
                expense_date=paid_date,
                description=f"EMI payment: {title}",
                payment_mode="Auto-Debit",
                source_payment_id=payment.id,
            )
            db.session.add(linked_expense)
            db.session.flush()
            payment.linked_expense_id = linked_expense.id

    if emi.remaining_instalments > 0:
        emi.remaining_instalments -= 1
    if emi.remaining_instalments <= 0:
        emi.remaining_instalments = 0
        emi.status = "completed"
    else:
        emi.next_due_date = add_months_with_due_day(covered_due, 1, emi.due_day)

    db.session.commit()
    return {
        "emi": emi.to_dict(),
        "payment": payment.to_dict(),
        "linked_expense": linked_expense.to_dict() if linked_expense else None,
    }


def get_calendar_events(user_id: int, month: int, year: int, today: date | None = None) -> list[dict]:
    ref = today or date.today()
    start = date(year, month, 1)
    end = add_months_with_due_day(start, 1, 1) - timedelta(days=1)

    bills = Bill.query.filter(
        Bill.user_id == user_id,
        Bill.due_date >= start,
        Bill.due_date <= end,
    ).all()
    emis = EmiRecord.query.filter(
        EmiRecord.user_id == user_id,
        EmiRecord.next_due_date >= start,
        EmiRecord.next_due_date <= end,
    ).all()

    events = []
    for b in bills:
        d = b.to_dict(ref)
        events.append({
            "date": d["due_date"],
            "type": "bill",
            "id": d["id"],
            "title": d["title"],
            "amount": d["amount"],
            "status": d["status"],
        })
    for e in emis:
        d = e.to_dict(ref)
        events.append({
            "date": d["next_due_date"],
            "type": "emi",
            "id": d["id"],
            "title": f"{d['lender_name']} EMI",
            "amount": d["emi_amount"],
            "status": d["status"],
        })
    events.sort(key=lambda item: item["date"])
    return events
