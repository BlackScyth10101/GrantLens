"""
GrantLens SQLAlchemy 2.0 ORM Models Package.

Exports core domain models, Week 5 multi-tenant Institution & InstitutionalReview
models, and submission lifecycle state-machine utilities.
"""

from models.core import (
    AIPanelRecommendation,
    AIReview,
    AuditFinding,
    AuditReport,
    AuditStatus,
    BudgetLineItem,
    Document,
    DocumentType,
    FindingCategory,
    FindingSeverity,
    GrantSubmission,
    User,
    UserRole,
)
from models.institution import (
    DECISION_TO_SUBMISSION_STATUS,
    VALID_STATUS_TRANSITIONS,
    Institution,
    InstitutionalReview,
    InvalidStatusTransitionError,
    ReviewDecision,
    SubmissionStatus,
    validate_status_transition,
)

__all__ = [
    "AIPanelRecommendation",
    "AIReview",
    "AuditFinding",
    "AuditReport",
    "AuditStatus",
    "BudgetLineItem",
    "DECISION_TO_SUBMISSION_STATUS",
    "Document",
    "DocumentType",
    "FindingCategory",
    "FindingSeverity",
    "GrantSubmission",
    "Institution",
    "InstitutionalReview",
    "InvalidStatusTransitionError",
    "ReviewDecision",
    "SubmissionStatus",
    "User",
    "UserRole",
    "VALID_STATUS_TRANSITIONS",
    "validate_status_transition",
]
