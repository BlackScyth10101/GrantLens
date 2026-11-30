"""
GrantLens Multi-Tenant Institution, OSP Review & Lifecycle State Machine Models.

Defines:
- SubmissionStatus: Validated proposal lifecycle states.
- ReviewDecision: Institutional OSP review verdicts.
- VALID_STATUS_TRANSITIONS & validate_status_transition: State machine guard.
- Institution: University/organization tenant configuration (including F&A cap).
- InstitutionalReview: Persistent OSP sign-off / revision audit record.
"""

import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates
from sqlalchemy.types import UUID

from database import Base

if TYPE_CHECKING:
    from models.core import GrantSubmission, User


class SubmissionStatus(str, enum.Enum):
    """
    Canonical GrantSubmission lifecycle states enforced by the OSP state machine:
    - DRAFT: Researcher is authoring/auditing locally; rewrites permitted.
    - SUBMITTED_TO_OSP: Frozen for Office of Sponsored Projects review.
    - INSTITUTION_APPROVED: Terminal sign-off granted by Institution Admin.
    - REVISION_REQUIRED: Returned to researcher by OSP for edits & resubmission.
    """

    DRAFT = "DRAFT"
    SUBMITTED_TO_OSP = "SUBMITTED_TO_OSP"
    INSTITUTION_APPROVED = "INSTITUTION_APPROVED"
    REVISION_REQUIRED = "REVISION_REQUIRED"


class ReviewDecision(str, enum.Enum):
    """Official OSP decision recorded on an InstitutionalReview."""

    APPROVED = "APPROVED"
    REVISION_REQUIRED = "REVISION_REQUIRED"


VALID_STATUS_TRANSITIONS: dict[SubmissionStatus, frozenset[SubmissionStatus]] = {
    SubmissionStatus.DRAFT: frozenset({SubmissionStatus.SUBMITTED_TO_OSP}),
    SubmissionStatus.SUBMITTED_TO_OSP: frozenset(
        {
            SubmissionStatus.INSTITUTION_APPROVED,
            SubmissionStatus.REVISION_REQUIRED,
        }
    ),
    SubmissionStatus.REVISION_REQUIRED: frozenset({SubmissionStatus.SUBMITTED_TO_OSP}),
    SubmissionStatus.INSTITUTION_APPROVED: frozenset(),
}

DECISION_TO_SUBMISSION_STATUS: dict[ReviewDecision, SubmissionStatus] = {
    ReviewDecision.APPROVED: SubmissionStatus.INSTITUTION_APPROVED,
    ReviewDecision.REVISION_REQUIRED: SubmissionStatus.REVISION_REQUIRED,
}


class InvalidStatusTransitionError(ValueError):
    """Raised when a GrantSubmission attempts an illegal lifecycle transition."""

    def __init__(
        self,
        current_status: str,
        target_status: str,
        message: Optional[str] = None,
    ) -> None:
        self.current_status = current_status
        self.target_status = target_status
        if message is None:
            allowed = []
            try:
                cur_enum = SubmissionStatus(current_status)
                allowed = sorted(s.value for s in VALID_STATUS_TRANSITIONS[cur_enum])
            except ValueError:
                pass
            allowed_str = ", ".join(allowed) if allowed else "none (terminal state)"
            message = (
                f"Invalid submission status transition from '{current_status}' to "
                f"'{target_status}'. Allowed next states: [{allowed_str}]."
            )
        super().__init__(message)


def _coerce_submission_status(value: SubmissionStatus | str) -> SubmissionStatus:
    """Coerce a raw string or SubmissionStatus enum into a validated SubmissionStatus."""
    if isinstance(value, SubmissionStatus):
        return value
    if not isinstance(value, str):
        raise ValueError(f"Unsupported status value type: {type(value).__name__}")
    return SubmissionStatus(value.strip().upper())


def validate_status_transition(
    current_status: SubmissionStatus | str,
    target_status: SubmissionStatus | str,
) -> SubmissionStatus:
    """
    Validate a GrantSubmission lifecycle state transition.

    Allowed transitions:
    - DRAFT -> SUBMITTED_TO_OSP
    - SUBMITTED_TO_OSP -> INSTITUTION_APPROVED | REVISION_REQUIRED
    - REVISION_REQUIRED -> SUBMITTED_TO_OSP
    - INSTITUTION_APPROVED -> (terminal)
    """
    try:
        current_enum = _coerce_submission_status(current_status)
    except ValueError as exc:
        raise InvalidStatusTransitionError(
            str(current_status),
            str(target_status),
            f"Unknown current submission status: '{current_status}'.",
        ) from exc

    try:
        target_enum = _coerce_submission_status(target_status)
    except ValueError as exc:
        raise InvalidStatusTransitionError(
            current_enum.value,
            str(target_status),
            f"Unknown target submission status: '{target_status}'.",
        ) from exc

    allowed_targets = VALID_STATUS_TRANSITIONS[current_enum]
    if target_enum not in allowed_targets:
        raise InvalidStatusTransitionError(current_enum.value, target_enum.value)

    return target_enum


class Institution(Base):
    """
    Multi-tenant university or research institution entity.
    Isolates faculty grant submissions and enforces institutional F&A (indirect cost) ceilings.
    """

    __tablename__ = "institutions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
    )

    domain: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
    )

    max_indirect_cost_rate: Mapped[float] = mapped_column(
        Float,
        default=52.0,
        server_default="52.0",
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "max_indirect_cost_rate >= 0.0 AND max_indirect_cost_rate <= 100.0",
            name="ck_institution_fa_rate_bounds",
        ),
    )

    users: Mapped[List["User"]] = relationship(
        "User",
        back_populates="institution_rel",
        foreign_keys="User.institution_id",
    )

    submissions: Mapped[List["GrantSubmission"]] = relationship(
        "GrantSubmission",
        back_populates="institution",
        foreign_keys="GrantSubmission.institution_id",
    )


class InstitutionalReview(Base):
    """
    Immutable OSP administrative review decision recorded against a GrantSubmission.
    Captures reviewer identity, decision verdict, commentary, and F&A rate verification.
    """

    __tablename__ = "institutional_reviews"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )

    submission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("grant_submissions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    decision: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    osp_comments: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    fa_rate_verified: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "decision IN ('APPROVED', 'REVISION_REQUIRED')",
            name="ck_institutional_review_decision",
        ),
        Index(
            "ix_institutional_reviews_submission_reviewed_at",
            "submission_id",
            "reviewed_at",
        ),
    )

    submission: Mapped["GrantSubmission"] = relationship(
        "GrantSubmission",
        back_populates="institutional_reviews",
    )

    reviewer: Mapped["User"] = relationship(
        "User",
        back_populates="institutional_reviews",
        foreign_keys=[reviewer_id],
    )

    @validates("decision")
    def _validate_decision(self, _key: str, value: ReviewDecision | str) -> str:
        """Ensure decision is strictly APPROVED or REVISION_REQUIRED."""
        if isinstance(value, ReviewDecision):
            return value.value
        if not isinstance(value, str):
            raise ValueError("Review decision must be a string or ReviewDecision enum.")
        return ReviewDecision(value.strip().upper()).value
