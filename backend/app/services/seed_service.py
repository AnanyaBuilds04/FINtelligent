"""Database seeding service for default categories and verified government schemes."""

import json
from datetime import date
from pathlib import Path

from app.extensions import db
from app.models import ExpenseCategory, GovernmentScheme, SchemeCriterion, SchemeDocument

BASE_DIR = Path(__file__).resolve().parents[3]

DEFAULT_CATEGORIES = [
    ("Food and groceries", "food-and-groceries", "household_expenses"),
    ("Rent", "rent", "essential_expenses"),
    ("Education", "education", "essential_expenses"),
    ("Healthcare", "healthcare", "essential_expenses"),
    ("Transportation", "transportation", "essential_expenses"),
    ("Utilities", "utilities", "essential_expenses"),
    ("Entertainment", "entertainment", "personal_expenses"),
    ("Household requirements", "household-requirements", "household_expenses"),
    ("Other", "other", "personal_expenses"),
]


def seed_default_categories() -> int:
    created = 0
    for name, slug, bucket in DEFAULT_CATEGORIES:
        exists = ExpenseCategory.query.filter(
            ExpenseCategory.user_id.is_(None),
            ExpenseCategory.slug == slug,
        ).first()
        if not exists:
            db.session.add(
                ExpenseCategory(
                    user_id=None,
                    name=name,
                    slug=slug,
                    planner_bucket=bucket,
                    is_default=True,
                )
            )
            created += 1
    if created:
        db.session.commit()
    return created


def seed_government_schemes(seeds_path: Path | None = None) -> int:
    path = seeds_path or (BASE_DIR / "database" / "seeds" / "schemes.json")
    if not path.exists():
        return 0

    with path.open("r", encoding="utf-8") as f:
        items = json.load(f)

    created_or_updated = 0
    for item in items:
        existing = GovernmentScheme.query.filter_by(scheme_code=item["scheme_code"]).first()
        if existing:
            continue

        scheme = GovernmentScheme(
            scheme_code=item["scheme_code"],
            name=item["name"],
            category=item["category"],
            level=item.get("level", "central"),
            state_name=item.get("state_name"),
            ministry_or_dept=item.get("ministry_or_dept"),
            description=item["description"],
            benefits_summary=item.get("benefits_summary"),
            eligibility_summary=item.get("eligibility_summary"),
            application_procedure=item.get("application_procedure"),
            official_url=item.get("official_url"),
            source_url=item["source_url"],
            last_verified=date.fromisoformat(item["last_verified"]),
            is_active=True,
        )
        for crit in item.get("criteria", []):
            scheme.criteria.append(
                SchemeCriterion(
                    field_name=crit["field_name"],
                    operator=crit["operator"],
                    expected_value=str(crit["expected_value"]),
                    criterion_label=crit["criterion_label"],
                    is_required=bool(crit.get("is_required", True)),
                )
            )
        for doc in item.get("documents", []):
            scheme.documents.append(
                SchemeDocument(
                    document_name=doc["document_name"],
                    is_mandatory=bool(doc.get("is_mandatory", True)),
                    notes=doc.get("notes"),
                )
            )
        db.session.add(scheme)
        created_or_updated += 1

    if created_or_updated:
        db.session.commit()
    return created_or_updated


def seed_all() -> dict[str, int]:
    return {
        "categories_seeded": seed_default_categories(),
        "schemes_seeded": seed_government_schemes(),
    }
