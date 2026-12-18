"""Government Benefits Finder endpoints."""

from flask import Blueprint, g, request

from app.extensions import db
from app.models import EligibilityAssessment, GovernmentScheme
from app.services.schemes_service import run_and_save_assessment
from app.utils.responses import err, ok
from app.utils.security import login_required, sanitize_text

schemes_bp = Blueprint("schemes", __name__, url_prefix="/api/v1/schemes")


@schemes_bp.get("")
@login_required
def list_schemes():
    q = GovernmentScheme.query.filter_by(is_active=True)
    category = sanitize_text(request.args.get("category"), max_len=80)
    level = sanitize_text(request.args.get("level"), max_len=16).lower()
    search = sanitize_text(request.args.get("q"), max_len=120)

    if category:
        q = q.filter(GovernmentScheme.category == category)
    if level in {"central", "state"}:
        q = q.filter(GovernmentScheme.level == level)
    if search:
        like_term = f"%{search}%"
        q = q.filter(
            db.or_(
                GovernmentScheme.name.ilike(like_term),
                GovernmentScheme.description.ilike(like_term),
                GovernmentScheme.category.ilike(like_term),
            )
        )

    page = max(1, request.args.get("page", 1, type=int))
    per_page = max(1, min(50, request.args.get("per_page", 20, type=int)))
    pagination = q.order_by(GovernmentScheme.name.asc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    categories = [
        row[0]
        for row in db.session.query(GovernmentScheme.category)
        .filter_by(is_active=True)
        .distinct()
        .order_by(GovernmentScheme.category.asc())
        .all()
    ]

    return ok(
        {
            "schemes": [s.to_dict(include_details=True) for s in pagination.items],
            "available_categories": categories,
            "disclaimer": "This is not an official eligibility decision. Final approval rests with the concerned government department.",
        },
        meta={"page": page, "per_page": per_page, "total": pagination.total},
    )


@schemes_bp.get("/<int:scheme_id>")
@login_required
def get_scheme(scheme_id: int):
    scheme = GovernmentScheme.query.filter_by(id=scheme_id, is_active=True).first()
    if not scheme:
        return err("NOT_FOUND", "Government scheme not found.", 404)
    return ok({"scheme": scheme.to_dict(include_details=True)})


def _clean_profile(raw: dict) -> tuple[dict, dict[str, str]]:
    fields: dict[str, str] = {}
    profile: dict = {}

    if raw.get("state"):
        profile["state"] = sanitize_text(raw.get("state"), max_len=80)

    if raw.get("age") not in (None, ""):
        try:
            age = int(raw["age"])
            if age < 0 or age > 120:
                fields["age"] = "Age must be between 0 and 120."
            else:
                profile["age"] = age
        except (TypeError, ValueError):
            fields["age"] = "Age must be a valid integer."

    if raw.get("annual_income") not in (None, ""):
        try:
            inc = float(raw["annual_income"])
            if inc < 0:
                fields["annual_income"] = "Annual income cannot be negative."
            else:
                profile["annual_income"] = inc
        except (TypeError, ValueError):
            fields["annual_income"] = "Annual income must be numeric."

    for str_key in ("gender", "social_category", "occupation", "rural_urban", "marital_status"):
        val = raw.get(str_key)
        if val not in (None, ""):
            profile[str_key] = sanitize_text(val, max_len=60).lower()

    if raw.get("dependants_count") not in (None, ""):
        try:
            dep = int(raw["dependants_count"])
            if dep < 0 or dep > 30:
                fields["dependants_count"] = "Dependants count must be between 0 and 30."
            else:
                profile["dependants_count"] = dep
        except (TypeError, ValueError):
            fields["dependants_count"] = "Dependants count must be an integer."

    for bool_key in (
        "has_disability",
        "is_student",
        "is_bpl_or_secc",
        "owns_agricultural_land",
        "is_income_tax_payer",
        "has_girl_child_under_10",
    ):
        if bool_key in raw and raw[bool_key] not in (None, ""):
            val = raw[bool_key]
            if isinstance(val, bool):
                profile[bool_key] = val
            elif str(val).strip().lower() in {"true", "1", "yes"}:
                profile[bool_key] = True
            elif str(val).strip().lower() in {"false", "0", "no"}:
                profile[bool_key] = False

    return profile, fields


@schemes_bp.post("/assess")
@login_required
def assess_eligibility():
    data = request.get_json(silent=True) or {}
    raw_profile = data.get("profile") if isinstance(data.get("profile"), dict) else data
    profile, fields = _clean_profile(raw_profile)
    if fields:
        return err("VALIDATION_ERROR", "Please fix eligibility profile values.", 400, fields)

    category = sanitize_text(data.get("category"), max_len=80) or None
    level = sanitize_text(data.get("level"), max_len=16).lower() or None

    result = run_and_save_assessment(
        user_id=g.current_user.id,
        profile=profile,
        category=category,
        level=level,
    )
    return ok(result, 201)


@schemes_bp.get("/assessments")
@login_required
def list_assessments():
    page = max(1, request.args.get("page", 1, type=int))
    per_page = max(1, min(50, request.args.get("per_page", 10, type=int)))
    pagination = (
        EligibilityAssessment.query.filter_by(user_id=g.current_user.id)
        .order_by(EligibilityAssessment.assessed_at.desc())
        .paginate(page=page, per_page=per_page, error_out=False)
    )

    items = []
    for a in pagination.items:
        counts = {"Potentially Eligible": 0, "Not Eligible": 0, "Insufficient Information": 0}
        for r in a.results:
            counts[r.status] = counts.get(r.status, 0) + 1
        items.append({
            "id": a.id,
            "assessed_at": a.assessed_at.isoformat(),
            "profile": a.profile_json,
            "counts": counts,
        })

    return ok(
        {"assessments": items},
        meta={"page": page, "per_page": per_page, "total": pagination.total},
    )


@schemes_bp.get("/assessments/<int:assessment_id>")
@login_required
def get_assessment(assessment_id: int):
    assessment = EligibilityAssessment.query.filter_by(
        id=assessment_id, user_id=g.current_user.id
    ).first()
    if not assessment:
        return err("NOT_FOUND", "Assessment not found.", 404)

    results = [
        {
            "scheme": r.scheme.to_dict(include_details=True) if r.scheme else None,
            "status": r.status,
            "failing_criteria": r.failing_criteria or [],
            "missing_fields": r.missing_fields or [],
        }
        for r in assessment.results
    ]
    return ok({
        "assessment": {
            "id": assessment.id,
            "assessed_at": assessment.assessed_at.isoformat(),
            "profile": assessment.profile_json,
            "results": results,
        }
    })
