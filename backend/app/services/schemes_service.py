"""Rule-based Government Benefits eligibility engine using stored scheme criteria."""

from decimal import Decimal
from typing import Any

from app.extensions import db
from app.models import EligibilityAssessment, EligibilityAssessmentResult, GovernmentScheme

FIELD_LABELS = {
    "state": "State / UT",
    "age": "Age",
    "gender": "Gender",
    "annual_income": "Annual Household Income (INR)",
    "social_category": "Social Category (General/OBC/SC/ST)",
    "occupation": "Occupation",
    "rural_urban": "Residence Area (Rural/Urban)",
    "marital_status": "Marital Status",
    "has_disability": "Disability Status",
    "is_student": "Student Status",
    "is_bpl_or_secc": "BPL / SECC Status",
    "dependants_count": "Number of Dependants",
    "owns_agricultural_land": "Agricultural Land Ownership",
    "is_income_tax_payer": "Income Tax Payer Status",
    "has_girl_child_under_10": "Girl Child (<= 10 years) in Household",
}


def _evaluate_criterion(criterion, profile: dict[str, Any]) -> tuple[str, str | None]:
    """Return ('pass', None), ('fail', reason), or ('missing', field_name)."""
    field = criterion.field_name
    raw_val = profile.get(field)

    if raw_val is None or raw_val == "":
        if criterion.is_required:
            return "missing", FIELD_LABELS.get(field, field)
        return "pass", None

    op = criterion.operator
    expected = criterion.expected_value

    if op == "bool_true":
        passed = raw_val is True or str(raw_val).strip().lower() in {"true", "1", "yes"}
        return ("pass", None) if passed else ("fail", criterion.criterion_label)

    if op == "bool_false":
        passed = raw_val is False or str(raw_val).strip().lower() in {"false", "0", "no"}
        return ("pass", None) if passed else ("fail", criterion.criterion_label)

    if op in {"lte", "gte"}:
        try:
            actual_num = Decimal(str(raw_val))
            exp_num = Decimal(str(expected))
        except Exception:
            return "missing", FIELD_LABELS.get(field, field)
        passed = actual_num <= exp_num if op == "lte" else actual_num >= exp_num
        return ("pass", None) if passed else ("fail", criterion.criterion_label)

    if op == "eq":
        passed = str(raw_val).strip().lower() == str(expected).strip().lower()
        return ("pass", None) if passed else ("fail", criterion.criterion_label)

    if op == "neq":
        passed = str(raw_val).strip().lower() != str(expected).strip().lower()
        return ("pass", None) if passed else ("fail", criterion.criterion_label)

    if op == "in":
        allowed = {item.strip().lower() for item in str(expected).split(",") if item.strip()}
        passed = str(raw_val).strip().lower() in allowed
        return ("pass", None) if passed else ("fail", criterion.criterion_label)

    return "pass", None


def evaluate_scheme(scheme: GovernmentScheme, profile: dict[str, Any]) -> dict[str, Any]:
    failing: list[str] = []
    missing: list[str] = []

    if scheme.level == "state" and scheme.state_name:
        user_state = profile.get("state")
        if not user_state:
            missing.append(FIELD_LABELS["state"])
        elif str(user_state).strip().lower() != scheme.state_name.strip().lower():
            failing.append(f"Scheme is specific to {scheme.state_name}.")

    for crit in scheme.criteria:
        outcome, detail = _evaluate_criterion(crit, profile)
        if outcome == "fail" and detail:
            failing.append(detail)
        elif outcome == "missing" and detail and detail not in missing:
            missing.append(detail)

    if failing:
        status = "Not Eligible"
    elif missing:
        status = "Insufficient Information"
    else:
        status = "Potentially Eligible"

    return {
        "scheme": scheme.to_dict(include_details=True),
        "status": status,
        "failing_criteria": failing,
        "missing_fields": missing,
        "disclaimer": "This is not an official eligibility decision. Final approval rests with the concerned government department.",
    }


def run_and_save_assessment(
    user_id: int,
    profile: dict[str, Any],
    category: str | None = None,
    level: str | None = None,
) -> dict[str, Any]:
    query = GovernmentScheme.query.filter_by(is_active=True)
    if category:
        query = query.filter(GovernmentScheme.category == category)
    if level in {"central", "state"}:
        query = query.filter(GovernmentScheme.level == level)

    schemes = query.order_by(GovernmentScheme.name.asc()).all()

    assessment = EligibilityAssessment(user_id=user_id, profile_json=profile)
    db.session.add(assessment)
    db.session.flush()

    evaluated_results = []
    summary_counts = {
        "Potentially Eligible": 0,
        "Not Eligible": 0,
        "Insufficient Information": 0,
    }

    for scheme in schemes:
        ev = evaluate_scheme(scheme, profile)
        summary_counts[ev["status"]] += 1
        db.session.add(
            EligibilityAssessmentResult(
                assessment_id=assessment.id,
                user_id=user_id,
                scheme_id=scheme.id,
                status=ev["status"],
                failing_criteria=ev["failing_criteria"],
                missing_fields=ev["missing_fields"],
            )
        )
        evaluated_results.append(ev)

    db.session.commit()

    # Sort with Potentially Eligible first, then Insufficient Information, then Not Eligible
    order_rank = {"Potentially Eligible": 0, "Insufficient Information": 1, "Not Eligible": 2}
    evaluated_results.sort(key=lambda item: (order_rank.get(item["status"], 9), item["scheme"]["name"]))

    return {
        "assessment_id": assessment.id,
        "assessed_at": assessment.assessed_at.isoformat(),
        "profile": profile,
        "counts": summary_counts,
        "results": evaluated_results,
        "disclaimer": "This is not an official eligibility decision. Final approval rests with the concerned government department.",
    }
