"""Government welfare schemes, eligibility assessments, and fraud analysis history models."""

from app.extensions import db
from app.models.user import PKType, utcnow


class GovernmentScheme(db.Model):
    __tablename__ = "government_schemes"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    scheme_code = db.Column(db.String(80), nullable=False, unique=True)
    name = db.Column(db.String(220), nullable=False)
    category = db.Column(db.String(80), nullable=False, index=True)
    level = db.Column(db.String(16), nullable=False, default="central", index=True)
    state_name = db.Column(db.String(80), nullable=True)
    ministry_or_dept = db.Column(db.String(200), nullable=True)
    description = db.Column(db.Text, nullable=False)
    benefits_summary = db.Column(db.Text, nullable=True)
    eligibility_summary = db.Column(db.Text, nullable=True)
    application_procedure = db.Column(db.Text, nullable=True)
    official_url = db.Column(db.String(500), nullable=True)
    source_url = db.Column(db.String(500), nullable=False)
    last_verified = db.Column(db.Date, nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    criteria = db.relationship("SchemeCriterion", backref="scheme", cascade="all, delete-orphan", lazy="joined")
    documents = db.relationship("SchemeDocument", backref="scheme", cascade="all, delete-orphan", lazy="joined")

    def to_dict(self, include_details: bool = True) -> dict:
        data = {
            "id": self.id,
            "scheme_code": self.scheme_code,
            "name": self.name,
            "category": self.category,
            "level": self.level,
            "state_name": self.state_name,
            "ministry_or_dept": self.ministry_or_dept,
            "description": self.description,
            "benefits_summary": self.benefits_summary,
            "official_url": self.official_url,
            "source_url": self.source_url,
            "last_verified": self.last_verified.isoformat() if self.last_verified else None,
        }
        if include_details:
            data.update({
                "eligibility_summary": self.eligibility_summary,
                "application_procedure": self.application_procedure,
                "criteria": [c.to_dict() for c in self.criteria],
                "documents": [d.to_dict() for d in self.documents],
            })
        return data


class SchemeCriterion(db.Model):
    __tablename__ = "scheme_criteria"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    scheme_id = db.Column(PKType, db.ForeignKey("government_schemes.id", ondelete="CASCADE"), nullable=False, index=True)
    field_name = db.Column(db.String(64), nullable=False)
    operator = db.Column(db.String(20), nullable=False)
    expected_value = db.Column(db.String(500), nullable=False)
    criterion_label = db.Column(db.String(255), nullable=False)
    is_required = db.Column(db.Boolean, nullable=False, default=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "field_name": self.field_name,
            "operator": self.operator,
            "expected_value": self.expected_value,
            "criterion_label": self.criterion_label,
            "is_required": bool(self.is_required),
        }


class SchemeDocument(db.Model):
    __tablename__ = "scheme_documents"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    scheme_id = db.Column(PKType, db.ForeignKey("government_schemes.id", ondelete="CASCADE"), nullable=False, index=True)
    document_name = db.Column(db.String(200), nullable=False)
    is_mandatory = db.Column(db.Boolean, nullable=False, default=True)
    notes = db.Column(db.String(255), nullable=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "document_name": self.document_name,
            "is_mandatory": bool(self.is_mandatory),
            "notes": self.notes,
        }


class EligibilityAssessment(db.Model):
    __tablename__ = "eligibility_assessments"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    profile_json = db.Column(db.JSON, nullable=False)
    assessed_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    results = db.relationship("EligibilityAssessmentResult", backref="assessment", cascade="all, delete-orphan", lazy="joined")


class EligibilityAssessmentResult(db.Model):
    __tablename__ = "eligibility_assessment_results"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    assessment_id = db.Column(PKType, db.ForeignKey("eligibility_assessments.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    scheme_id = db.Column(PKType, db.ForeignKey("government_schemes.id", ondelete="CASCADE"), nullable=False)
    status = db.Column(db.String(40), nullable=False)
    failing_criteria = db.Column(db.JSON, nullable=True)
    missing_fields = db.Column(db.JSON, nullable=True)

    scheme = db.relationship("GovernmentScheme", lazy="joined")


class FraudAnalysisHistory(db.Model):
    __tablename__ = "fraud_analysis_history"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    message_hash = db.Column(db.String(64), nullable=False)
    message_length = db.Column(db.Integer, nullable=False)
    stored_message = db.Column(db.Text, nullable=True)
    store_text_opt_in = db.Column(db.Boolean, nullable=False, default=False)
    model_label = db.Column(db.String(80), nullable=False)
    model_probability = db.Column(db.Numeric(6, 4), nullable=True)
    risk_level = db.Column(db.String(40), nullable=False)
    model_version = db.Column(db.String(80), nullable=False)
    red_flags_json = db.Column(db.JSON, nullable=False)
    advice_json = db.Column(db.JSON, nullable=False)
    analyzed_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "message_hash": self.message_hash,
            "message_length": self.message_length,
            "stored_message": self.stored_message if self.store_text_opt_in else None,
            "store_text_opt_in": bool(self.store_text_opt_in),
            "model_label": self.model_label,
            "model_probability": float(self.model_probability) if self.model_probability is not None else None,
            "risk_level": self.risk_level,
            "model_version": self.model_version,
            "red_flags": self.red_flags_json or [],
            "advice": self.advice_json or [],
            "analyzed_at": self.analyzed_at.isoformat() if self.analyzed_at else None,
        }
