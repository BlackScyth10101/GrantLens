"""
================================================================================
GrantLens Compliance & Audit Engine - Core Relational ORM Models
================================================================================
Project: GrantLens (CSE299 Section 3, Group 2)
Milestone: Week 3-5 - Dual Compliance Evaluation, RBAC & Multi-Tenant Institutions
================================================================================
This module defines the core relational schema using SQLAlchemy 2.0 Declarative
Mapped columns. It supports both PostgreSQL 16 (containerized production) and
SQLite (with aiosqlite for local development and test fixtures).
================================================================================
"""

import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates
from sqlalchemy.types import JSON, UUID

from database import Base
from models.institution import (
    InvalidStatusTransitionError,
    SubmissionStatus,
    validate_status_transition,
)

if TYPE_CHECKING:
    from models.institution import Institution, InstitutionalReview


# ==============================================================================
# ENUMERATIONS (Type safety for database columns)
# ==============================================================================


class UserRole(str, enum.Enum):
    """
    Platform-wide RBAC role assignments:
    - RESEARCHER: Academic faculty member owning personal grant submissions.
    - INSTITUTION_ADMIN: University OSP officer reviewing tenant submissions.
    - SUPER_ADMIN: Global platform administrator.
    """

    RESEARCHER = "RESEARCHER"
    INSTITUTION_ADMIN = "INSTITUTION_ADMIN"
    SUPER_ADMIN = "SUPER_ADMIN"


class DocumentType(str, enum.Enum):
    """
    Distinguishes the document classification for ingested PDFs:
    - SOLICITATION: The agency call/guideline (e.g. NSF 24-500, NIH R01, DOE)
    - DRAFT_PROPOSAL: The researcher's manuscript being submitted for pre-flight audit.
    """

    SOLICITATION = "SOLICITATION"
    DRAFT_PROPOSAL = "DRAFT_PROPOSAL"


class AuditStatus(str, enum.Enum):
    """
    Overall compliance verdict for an audited grant submission:
    - PASSED: Zero fatal errors or critical warnings; eligible for institutional signoff.
    - WARNINGS: Minor formatting or advisory issues that should be corrected.
    - FAILED: Fatal violations (desk-rejection risks like undersized fonts or missing sections).
    """

    PASSED = "PASSED"
    WARNINGS = "WARNINGS"
    FAILED = "FAILED"


class FindingSeverity(str, enum.Enum):
    """
    Risk severity assigned to individual audit findings:
    - RED: Fatal desk-rejection violation (e.g. font < 10pt, margins < 0.75in).
    - YELLOW: High discrepancy or administrative warning (e.g. unclear budget row).
    - GREEN: Verified compliant metric passing institutional thresholds.
    """

    RED = "RED"
    YELLOW = "YELLOW"
    GREEN = "GREEN"


class FindingCategory(str, enum.Enum):
    """
    Functional compliance category for heuristic audit findings:
    - PAGE_LIMIT: Page count enforcement according to agency guidelines.
    - FONT_MARGIN: Sub-millimeter bounding box & font size distribution checks.
    - BUDGET: Financial line-item reconciliation against narrative claims.
    - MANDATORY_SECTION: Presence of required headers (References, Budget Justification).
    """

    PAGE_LIMIT = "PAGE_LIMIT"
    FONT_MARGIN = "FONT_MARGIN"
    BUDGET = "BUDGET"
    MANDATORY_SECTION = "MANDATORY_SECTION"


class AIPanelRecommendation(str, enum.Enum):
    """
    [Week 3] Simulated federal grant peer review panel recommendation:
    - FUND_WITH_DISTINCTION: Exceptional score (>= 90%) across all NSF/NIH criteria.
    - REVISE_AND_RESUBMIT: Viable proposal with minor narrative or impact deficits.
    - DO_NOT_RECOMMEND: Major structural or scientific deficiencies identified.
    """

    FUND_WITH_DISTINCTION = "FUND_WITH_DISTINCTION"
    REVISE_AND_RESUBMIT = "REVISE_AND_RESUBMIT"
    DO_NOT_RECOMMEND = "DO_NOT_RECOMMEND"


# ==============================================================================
# 1. USER ENTITY (Academic Researchers, Institution Admins & Super Admins)
# ==============================================================================


class User(Base):
    """
    Represents an authenticated academic faculty member, OSP institutional admin,
    or platform super-admin. Protected with salted Bcrypt hashing and JWT tokens.
    """

    __tablename__ = "users"

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("role", UserRole.RESEARCHER.value)
        super().__init__(**kwargs)

    # Universally unique identifier primary key
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )

    # Institutional email address (e.g. researcher@grantlens.dev)
    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
    )

    # Salted Bcrypt password hash string
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)

    # Full institutional name of researcher
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)

    # University or Research Organization display label (preserved for compatibility)
    institution: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    # Multi-tenant link to Institution
    institution_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("institutions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # RBAC role: RESEARCHER | INSTITUTION_ADMIN | SUPER_ADMIN
    role: Mapped[str] = mapped_column(
        String(50),
        default=UserRole.RESEARCHER.value,
        server_default=UserRole.RESEARCHER.value,
        nullable=False,
        index=True,
    )

    # Academic Department (e.g. Department of Computer Science)
    department: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Account status flag
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Timestamp of researcher account creation
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "role IN ('RESEARCHER', 'INSTITUTION_ADMIN', 'SUPER_ADMIN')",
            name="ck_users_role",
        ),
    )

    # Relationships
    institution_rel: Mapped[Optional["Institution"]] = relationship(
        "Institution",
        back_populates="users",
        foreign_keys=[institution_id],
    )

    submissions: Mapped[List["GrantSubmission"]] = relationship(
        "GrantSubmission",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    institutional_reviews: Mapped[List["InstitutionalReview"]] = relationship(
        "InstitutionalReview",
        back_populates="reviewer",
        foreign_keys="InstitutionalReview.reviewer_id",
    )

    @validates("role")
    def _validate_role(self, _key: str, value: UserRole | str) -> str:
        """Ensure assigned role is a supported UserRole."""
        if isinstance(value, UserRole):
            return value.value
        if not isinstance(value, str):
            raise ValueError("User role must be a string or UserRole enum.")
        return UserRole(value.strip().upper()).value


# ==============================================================================
# 2. GRANT SUBMISSION ENTITY
# ==============================================================================


class GrantSubmission(Base):
    """
    Central container entity for an uploaded grant pre-flight package.
    Links the solicitation guidelines, proposal manuscript, deterministic audit,
    Gemini AI narrative review, and OSP institutional review lifecycle.
    """

    __tablename__ = "grant_submissions"

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("status", SubmissionStatus.DRAFT.value)
        kwargs.setdefault("section_texts", {})
        kwargs.setdefault("is_master_template", False)
        super().__init__(**kwargs)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )

    # Foreign key referencing the submitting researcher
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Multi-tenant university/institution foreign key
    institution_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("institutions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Title of the grant proposal manuscript
    title: Mapped[str] = mapped_column(String(500), nullable=False)

    # Target funding agency solicitation identifier (e.g. NSF 24-500)
    funding_agency: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    # Canonical solicitation identifier used in granular section cache keys
    solicitation_id: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        index=True,
    )

    # Enforced OSP lifecycle status: DRAFT -> SUBMITTED_TO_OSP -> INSTITUTION_APPROVED | REVISION_REQUIRED
    status: Mapped[str] = mapped_column(
        String(50),
        default=SubmissionStatus.DRAFT.value,
        server_default=SubmissionStatus.DRAFT.value,
        nullable=False,
    )

    # Global master solicitation template flag published by SUPER_ADMIN into ChromaDB
    is_master_template: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="0",
        nullable=False,
        index=True,
    )

    # Proposed indirect cost (F&A) rate percentage (checked against institution ceiling)
    indirect_cost_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Persisted proposal section narratives keyed by section name (updated on accepted AI rewrites)
    section_texts: Mapped[dict[str, str]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    # Generated OSP Executive Brief payload attached upon submit-to-osp
    osp_executive_brief: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
    )

    submitted_to_osp_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Submission timestamp
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED_TO_OSP', 'INSTITUTION_APPROVED', 'REVISION_REQUIRED')",
            name="ck_grant_submission_status",
        ),
        Index(
            "ix_grant_submissions_institution_status",
            "institution_id",
            "status",
        ),
    )

    # Bidirectional ORM relationships
    user: Mapped["User"] = relationship("User", back_populates="submissions")

    institution: Mapped[Optional["Institution"]] = relationship(
        "Institution",
        back_populates="submissions",
        foreign_keys=[institution_id],
    )

    documents: Mapped[List["Document"]] = relationship(
        "Document",
        back_populates="submission",
        cascade="all, delete-orphan",
    )

    audit_reports: Mapped[List["AuditReport"]] = relationship(
        "AuditReport",
        back_populates="submission",
        cascade="all, delete-orphan",
    )

    budget_items: Mapped[List["BudgetLineItem"]] = relationship(
        "BudgetLineItem",
        back_populates="submission",
        cascade="all, delete-orphan",
    )

    ai_reviews: Mapped[List["AIReview"]] = relationship(
        "AIReview",
        back_populates="submission",
        cascade="all, delete-orphan",
    )

    institutional_reviews: Mapped[List["InstitutionalReview"]] = relationship(
        "InstitutionalReview",
        back_populates="submission",
        cascade="all, delete-orphan",
        order_by="InstitutionalReview.reviewed_at.desc()",
    )

    @validates("status")
    def _validate_status_assignment(
        self, _key: str, value: SubmissionStatus | str
    ) -> str:
        """
        Enforce valid SubmissionStatus values and valid lifecycle transitions
        whenever GrantSubmission.status is mutated.
        """
        try:
            if isinstance(value, SubmissionStatus):
                normalized = value
            elif isinstance(value, str):
                normalized = SubmissionStatus(value.strip().upper())
            else:
                raise ValueError(f"Unsupported status type: {type(value).__name__}")
        except ValueError as exc:
            current = self.__dict__.get("status") or "UNSET"
            raise InvalidStatusTransitionError(
                str(current),
                str(value),
                f"Invalid submission status '{value}'.",
            ) from exc

        current = self.__dict__.get("status")
        if current is not None and normalized.value != current:
            validate_status_transition(current, normalized)

        return normalized.value

    def transition_status(
        self, target_status: SubmissionStatus | str
    ) -> SubmissionStatus:
        """
        Explicitly transition this submission to target_status, rejecting invalid
        and no-op self transitions with InvalidStatusTransitionError.
        """
        validated = validate_status_transition(self.status, target_status)
        self.status = validated.value
        return validated


# ==============================================================================
# 3. DOCUMENT ARTIFACT ENTITY
# ==============================================================================


class Document(Base):
    """
    Stores physical file paths, SHA-256 verification hashes, and extracted
    metadata for both the agency solicitation and the proposal manuscript.
    """

    __tablename__ = "documents"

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

    doc_type: Mapped[DocumentType] = mapped_column(
        Enum(DocumentType, name="document_type_enum"),
        nullable=False,
    )

    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False)

    # JSON dictionary storing PyMuPDF font statistics, margins, and section trees
    extracted_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    # Marks official master agency guideline PDFs indexed into ChromaDB
    is_master_template: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="0",
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    submission: Mapped["GrantSubmission"] = relationship(
        "GrantSubmission",
        back_populates="documents",
    )

    __table_args__ = (
        Index("ix_documents_submission_doc_type", "submission_id", "doc_type"),
    )


# ==============================================================================
# 4. HEURISTIC AUDIT REPORT & FINDINGS (Week 2 Rule Engine)
# ==============================================================================


class AuditReport(Base):
    """
    Deterministic pre-flight compliance report compiled by PyMuPDF and pdfplumber.
    """

    __tablename__ = "audit_reports"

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

    # Heuristic formatting compliance score (0.0 to 100.0)
    total_score: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)

    status: Mapped[AuditStatus] = mapped_column(
        Enum(AuditStatus, name="audit_status_enum"),
        default=AuditStatus.PASSED,
        nullable=False,
    )

    institutional_signoff_ready: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    submission: Mapped["GrantSubmission"] = relationship(
        "GrantSubmission",
        back_populates="audit_reports",
    )

    findings: Mapped[List["AuditFinding"]] = relationship(
        "AuditFinding",
        back_populates="audit_report",
        cascade="all, delete-orphan",
    )


class AuditFinding(Base):
    """
    Individual formatting infraction or advisory finding flagged during pre-flight.
    """

    __tablename__ = "audit_findings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )

    audit_report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audit_reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    severity: Mapped[FindingSeverity] = mapped_column(
        Enum(FindingSeverity, name="finding_severity_enum"),
        nullable=False,
        index=True,
    )

    category: Mapped[FindingCategory] = mapped_column(
        Enum(FindingCategory, name="finding_category_enum"),
        nullable=False,
        index=True,
    )

    message: Mapped[str] = mapped_column(Text, nullable=False)
    remediation_advice: Mapped[str] = mapped_column(Text, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    audit_report: Mapped["AuditReport"] = relationship(
        "AuditReport",
        back_populates="findings",
    )


class BudgetLineItem(Base):
    """
    Financial line item parsed directly from tabular proposal budget spreadsheets.
    """

    __tablename__ = "budget_line_items"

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

    category: Mapped[str] = mapped_column(String(255), nullable=False)
    requested_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    allowed_cap: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), nullable=True)
    variance: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    submission: Mapped["GrantSubmission"] = relationship(
        "GrantSubmission",
        back_populates="budget_items",
    )


# ==============================================================================
# 5. [NEW WEEK 3] GEMINI AI NARRATIVE REVIEW ENTITY
# ==============================================================================


class AIReview(Base):
    """
    Represents an intelligent qualitative peer-review generated by Google Gemini.
    Evaluates the academic manuscript against federal solicitation rubrics:
    - Intellectual Merit Score (0.0 - 100.0)
    - Broader Impacts Score (0.0 - 100.0)
    - Solicitation Alignment Score (0.0 - 100.0)
    - Budget Feasibility Score (0.0 - 100.0)
    - Composite Overall Quality Score (0.0 - 100.0)
    - Qualitative SRO Consensus Executive Summary
    - Granular Section Critiques with side-by-side suggested revisions.
    """

    __tablename__ = "ai_reviews"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )

    # Foreign key referencing parent grant submission
    submission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("grant_submissions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Exact Gemini model identifier employed (e.g. "gemini-1.5-flash")
    model_version: Mapped[str] = mapped_column(
        String(50),
        default="gemini-1.5-flash",
        nullable=False,
    )

    # --------------------------------------------------------------------------
    # NSF / NIH Rubric Sub-Scores
    # --------------------------------------------------------------------------
    intellectual_merit_score: Mapped[float] = mapped_column(
        Float,
        default=0.0,
        nullable=False,
    )

    broader_impacts_score: Mapped[float] = mapped_column(
        Float,
        default=0.0,
        nullable=False,
    )

    solicitation_alignment_score: Mapped[float] = mapped_column(
        Float,
        default=0.0,
        nullable=False,
    )

    budget_feasibility_score: Mapped[float] = mapped_column(
        Float,
        default=0.0,
        nullable=False,
    )

    # Weighted composite score
    overall_composite_score: Mapped[float] = mapped_column(
        Float,
        default=0.0,
        nullable=False,
    )

    # Simulated panel verdict: FUND_WITH_DISTINCTION | REVISE_AND_RESUBMIT | DO_NOT_RECOMMEND
    panel_recommendation: Mapped[str] = mapped_column(
        String(50),
        default="REVISE_AND_RESUBMIT",
        nullable=False,
    )

    # Formal executive summary written from the perspective of an SRO Panel Chair
    executive_summary: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # Structured JSON containing section diagnoses and side-by-side rewrites
    section_critiques: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    # Raw structured payload received from Gemini for auditing and reproduction
    raw_response: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationship back to GrantSubmission
    submission: Mapped["GrantSubmission"] = relationship(
        "GrantSubmission",
        back_populates="ai_reviews",
    )
