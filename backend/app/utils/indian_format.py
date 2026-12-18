"""Indian financial formatting, financial year, and date arithmetic helpers."""

import calendar
from datetime import date, timedelta
from decimal import Decimal


def add_months_with_due_day(base_date: date, months: int, due_day: int | None = None) -> date:
    """Advance a date by `months`, clamping to month-end (e.g., 28/29 Feb or 30th)."""
    total_months = (base_date.year * 12 + (base_date.month - 1)) + months
    target_year, zero_based_month = divmod(total_months, 12)
    target_month = zero_based_month + 1
    max_day = calendar.monthrange(target_year, target_month)[1]
    desired_day = due_day if due_day is not None else base_date.day
    return date(target_year, target_month, min(desired_day, max_day))


def advance_bill_due_date(
    current_due: date,
    recurrence_type: str,
    interval_days: int | None = None,
    anchor_day: int | None = None,
) -> date | None:
    """Calculate the next due date for a recurring bill, or None for one-time bills."""
    if recurrence_type == "one_time":
        return None
    if recurrence_type == "monthly":
        return add_months_with_due_day(current_due, 1, anchor_day or current_due.day)
    if recurrence_type == "quarterly":
        return add_months_with_due_day(current_due, 3, anchor_day or current_due.day)
    if recurrence_type == "yearly":
        return add_months_with_due_day(current_due, 12, anchor_day or current_due.day)
    if recurrence_type == "custom" and interval_days and interval_days > 0:
        return current_due + timedelta(days=interval_days)
    return None


def get_indian_fy(d: date) -> str:
    """Return Indian Financial Year string (April to March), e.g., FY 2026-27."""
    start_year = d.year if d.month >= 4 else d.year - 1
    end_short = str(start_year + 1)[-2:]
    return f"FY {start_year}-{end_short}"


def to_decimal_str(value: Decimal | int | float | None) -> str:
    if value is None:
        return "0.00"
    return f"{Decimal(str(value)):.2f}"
