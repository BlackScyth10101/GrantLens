"""
================================================================================
GrantLens Compliance & Audit Engine - API Schemas (Pydantic Models)
================================================================================
Project: GrantLens (CSE299 Section 3, Group 2)
Milestone: Week 3 - Gemini AI API Integration & Full-Stack Portal
Author: Hasin Anzum Inan, Anas Ibne Majbha, Tazreen Alam, Israt Jahan Susmi
================================================================================
Defines strict Pydantic v2 data transfer objects (DTOs) for incoming request
payloads and outgoing JSON responses. Ensures deterministic serialization,
boundary validation, and OpenAPI Swagger documentation generation.
================================================================================
"""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator


# ==============================================================================
# 1. AUTHENTICATION & RESEARCHER SCHEMAS
# ==============================================================================

class UserRegisterRequest(BaseModel):
    """
    Validates institutional user registration requests.
    Requires minimum password complexity and academic metadata.
    """
    email: EmailStr = Field(
        ...,
        description="Institutional academic email address",
        example="researcher@university.edu"
    )
    password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="Password must contain at least 8 characters",
    )
    full_name: str = Field(
        ...,
        min_length=2,
        max_length=255,
        description="Full academic legal name of researcher"
    )
    institution: str = Field(
        ...,
        min_length=2,
        max_length=255,
        description="University or Research Laboratory name"
    )
    department: Optional[str] = Field(
        None,
        max_length=255,
        description="Academic department or faculty division"
    )
    institution_id: Optional[uuid.UUID] = Field(
        None,
        description="Optional UUID of an existing registered Institution tenant"
    )


class UserLoginRequest(BaseModel):
    """
    Payload for researcher session login.
    """
    email: EmailStr = Field(..., description="Registered institutional email")
    password: str = Field(..., description="Plaintext password for Bcrypt verification")


class UserResponse(BaseModel):
    """
    Public researcher profile returned upon login or /auth/me session probe.
    (Hashed passwords are never leaked in API responses).
    """
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    institution: str
    institution_id: Optional[uuid.UUID] = None
    role: str = "RESEARCHER"
    department: Optional[str] = None
    created_at: datetime


class TokenResponse(BaseModel):
    """
    RFC 6749 compliant JWT bearer token response.
    Includes access token (60m) and refresh token (7d).
    """
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserResponse


# ==============================================================================
# 2. HEURISTIC AUDIT SCHEMAS (Week 2 Rule Engine)
# ==============================================================================

class FindingResponse(BaseModel):
    """
    Represents an individual formatting finding detected by PyMuPDF or pdfplumber.
    """
    id: uuid.UUID
    severity: str = Field(..., description="RED | YELLOW | GREEN")
    category: str = Field(..., description="PAGE_LIMIT | FONT_MARGIN | BUDGET | MANDATORY_SECTION")
    message: str = Field(..., description="Detailed diagnostic description of violation")
    remediation_advice: str = Field(..., description="Actionable step to fix violation")


class SubmissionUploadResponse(BaseModel):
    """
    Immediate response returned when a dual-document grant package is uploaded.
    Contains ingestion statistics and preliminary heuristic compliance scores.
    """
    submission_id: uuid.UUID
    title: str
    funding_agency: str
    solicitation_pages: int
    proposal_pages: int
    total_budget_extracted: Decimal
    audit_score: float
    audit_status: str
    institutional_signoff_ready: bool
    findings_count: int
    findings: List[FindingResponse]


# ==============================================================================
# 3. [NEW WEEK 3] GEMINI AI NARRATIVE REVIEW SCHEMAS
# ==============================================================================

class RubricScoresSchema(BaseModel):
    """
    Granular 0-100 rubric scores evaluated by Gemini according to NSF/NIH guidelines.
    """
    intellectual_merit: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description="Scientific rigor, innovation, and soundness of methodology"
    )
    broader_impacts: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description="Societal benefit, STEM education reach, and diversity integration"
    )
    solicitation_alignment: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description="Direct adherence to specific call requirements and constraints"
    )
    budget_feasibility: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description="Clarity of resource allocation and budget narrative alignment"
    )


class SectionCritiqueSchema(BaseModel):
    """
    Detailed section-level critique identifying weaknesses and providing
    a concrete publication-grade suggested rewrite.
    """
    section_name: str = Field(..., description="Name of proposal section, e.g. 'Broader Impacts'")
    status: str = Field(..., description="NEEDS_IMPROVEMENT | COMPLIANT | DEFICIENT")
    severity: str = Field(..., description="RED | YELLOW | GREEN")
    score: float = Field(..., ge=0.0, le=100.0, description="Section sub-score")
    identified_weakness: str = Field(..., description="Concise analysis of what is missing or weak")
    original_excerpt: str = Field(..., description="Problematic excerpt from proposal manuscript")
    suggested_rewrite: str = Field(..., description="Publication-ready rewritten text suggested by Gemini")
    remediation_rationale: str = Field(..., description="Why this revision satisfies the agency guideline")


class AIReviewResponse(BaseModel):
    """
    Full response model for an AI narrative audit returned to the React frontend.
    """
    id: uuid.UUID
    submission_id: uuid.UUID
    model_version: str
    overall_composite_score: float
    panel_recommendation: str
    rubric_scores: RubricScoresSchema
    executive_summary: str
    section_critiques: List[SectionCritiqueSchema]
    created_at: datetime

    class Config:
        from_attributes = True


class AIRewriteRequest(BaseModel):
    """
    Payload for on-demand paragraph rewriting in the interactive playground.
    """
    section_name: str = Field(..., description="Section title, e.g. 'Project Summary'")
    draft_text: str = Field(..., min_length=1, description="Raw text excerpt to polish")
    target_guideline: Optional[str] = Field(
        "NSF 24-500",
        description="Target agency solicitation standard"
    )
    custom_instructions: Optional[str] = Field(
        "Make it more compelling and quantitatively rigorous for the panel",
        description="Specific guidance for the LLM"
    )
    target_trim_percent: Optional[float] = Field(
        default=-15.0,
        ge=-45.0,
        le=25.0,
        description="Desired word-count delta percentage (e.g. -15.0)"
    )
    lock_citations: bool = Field(
        default=True,
        description="Preserve inline citations and metrics verbatim"
    )
    locked_citations: List[str] = Field(
        default_factory=list,
        description="Optional explicit citation tokens detected by the UI"
    )


class AIRewriteResponse(BaseModel):
    """
    Response model for an interactive on-demand section rewrite.
    """
    section_name: str
    original_text: str
    rewritten_text: str
    key_improvements: List[str]
    model_used: str


# ==============================================================================
# 4. ADMIN GOVERNANCE, CHROMADB RAG, BUDGET RECONCILIATION & DEMO SCHEMAS
# ==============================================================================

UserRoleLiteral = Literal["RESEARCHER", "INSTITUTION_ADMIN", "SUPER_ADMIN"]
BudgetStatusLiteral = Literal["PASSED", "WARNING", "FATAL_ERROR"]


class AdminUserRowSchema(BaseModel):
    """User governance row displayed in the System Admin Panel."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    user_id: uuid.UUID
    email: str
    full_name: str
    role: UserRoleLiteral
    is_active: bool
    submissions_count: int = 0
    institution: Optional[str] = None
    department: Optional[str] = None
    created_at: Optional[datetime] = None

    @model_validator(mode="before")
    @classmethod
    def resolve_user_id(cls, data: Any) -> Any:
        if isinstance(data, dict) and "user_id" not in data and "id" in data:
            data["user_id"] = data["id"]
        return data


class AdminRoleUpdateRequest(BaseModel):
    """Payload for updating a user's RBAC role or active status."""

    model_config = ConfigDict(from_attributes=True, extra="allow")

    user_id: Optional[uuid.UUID] = None
    email: Optional[str] = None
    full_name: Optional[str] = None
    role: Optional[UserRoleLiteral] = None
    is_active: Optional[bool] = None


class AdminTelemetryResponse(BaseModel):
    """System-wide KPIs for the System Admin Dashboard."""

    model_config = ConfigDict(from_attributes=True)

    total_users: int
    total_submissions: int
    master_solicitations_count: int
    chroma_chunks_indexed: int
    cache_hit_rate_pct: float
    avg_gemini_latency_ms: float
    total_tokens_used: int
    active_users_count: Optional[int] = None
    system_status: Optional[str] = "HEALTHY"
    timestamp: Optional[datetime] = Field(default_factory=lambda: datetime.now(timezone.utc))


class CitationNodeSchema(BaseModel):
    """Traceable citation node retrieved from ChromaDB agency solicitation chunks."""

    model_config = ConfigDict(from_attributes=True)

    source_document: str
    page_number: int
    chunk_text: str
    section: Optional[str] = None
    relevance_score: Optional[float] = None


class RAGQueryRequest(BaseModel):
    """Natural-language compliance question targeted at an indexed solicitation."""

    model_config = ConfigDict(from_attributes=True)

    solicitation_id: uuid.UUID
    question: str = Field(..., min_length=3, max_length=1000)
    top_k: int = Field(5, ge=1, le=20)


class RAGQueryResponse(BaseModel):
    """Synthesized RAG compliance answer supported by ChromaDB citation nodes."""

    model_config = ConfigDict(from_attributes=True)

    solicitation_id: uuid.UUID
    question: str
    answer: str
    citations: List[CitationNodeSchema] = Field(default_factory=list)
    confidence_score: Optional[float] = 0.95
    model_used: Optional[str] = "gemini-1.5-flash"


class BudgetDiscrepancyItemSchema(BaseModel):
    """Line-item reconciliation between tabular budget and narrative justification."""

    model_config = ConfigDict(from_attributes=True)

    category: str
    tabular_amount: Decimal
    narrative_amount: Decimal
    delta_amount: Decimal
    status: BudgetStatusLiteral
    narrative_quote: str
    page_number: int
    remediation_note: Optional[str] = None


class BudgetReconciliationResponse(BaseModel):
    """Comprehensive financial reconciliation report returned by SRO financial engine."""

    model_config = ConfigDict(from_attributes=True)

    submission_id: uuid.UUID
    status: BudgetStatusLiteral
    items: List[BudgetDiscrepancyItemSchema] = Field(default_factory=list)
    total_tabular_amount: Decimal
    total_narrative_amount: Decimal
    delta_amount: Decimal
    discrepancies_count: int = 0
    variance_display: str = "$0.00 Variance"
    executive_summary: str
    reconciliation_timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ContextRewriteAPIRequest(BaseModel):
    """Payload for citation-locked, trim-window context-preserving AI rewrite."""

    section_name: str = Field(..., min_length=1, max_length=255)
    original_text: str = Field(..., min_length=1)
    weakness_context: str = Field(default="", max_length=2000)
    target_trim_pct: float = Field(default=-15.0, ge=-45.0, le=25.0)
    lock_citations: bool = Field(default=True)


class DemoSessionRequest(BaseModel):
    """Role selection payload for Capstone Demo Bar session switching."""

    role: UserRoleLiteral


class DemoSessionResponse(BaseModel):
    """Authenticated persona session payload for live capstone demonstrations."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserResponse
    recommended_view: str
    showcase_submission_id: Optional[uuid.UUID] = None
