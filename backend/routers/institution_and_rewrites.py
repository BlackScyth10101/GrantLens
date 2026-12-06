"""
GrantLens Week 5 Router: Multi-Tenant Institution OSP Workflow,
Proposal Lifecycle State Machine, Stateful AI Rewrite Persistence,
and Granular Section SHA-256 Cache Invalidation.
"""

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import flag_modified

from auth import get_current_user, require_role
from database import get_db
from models import (
    AIPanelRecommendation,
    AIReview,
    AuditReport,
    AuditStatus,
    DECISION_TO_SUBMISSION_STATUS,
    DocumentType,
    FindingSeverity,
    GrantSubmission,
    Institution,
    InstitutionalReview,
    InvalidStatusTransitionError,
    ReviewDecision,
    SubmissionStatus,
    User,
)
from services.budget_service import BudgetReconciliationService
from services.section_cache import (
    build_section_cache_key,
    compute_text_sha256,
    section_cache,
)

router = APIRouter(
    prefix="/api/v1",
    tags=["Week 5 Institution, OSP & Rewrites"],
)

_NUMBER_PATTERN = re.compile(r"\b\d+(?:[.,]\d+)?%?\b")
_RIGOR_KEYWORDS = (
    "partnership",
    "alliance",
    "metric",
    "milestone",
    "doi",
    "zenodo",
    "fair",
    "benchmark",
    "reproducible",
    "protocol",
    "underrepresented",
    "evaluation",
    "curriculum",
    "cohort",
    "deliverable",
    "variance",
    "baseline",
    "quantitative",
    "repository",
    "license",
)


# ==============================================================================
# Pydantic v2 Schemas
# ==============================================================================


class SubmitToOSPRequest(BaseModel):
    """Optional payload supplied when submitting a draft proposal to OSP."""

    indirect_cost_rate: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Proposed institutional F&A (indirect cost) rate percentage.",
    )
    researcher_notes: Optional[str] = Field(
        default=None,
        max_length=2000,
        description="Optional cover notes from the Principal Investigator to OSP.",
    )


class OSPExecutiveBriefSchema(BaseModel):
    """Automated executive readiness brief generated upon submit-to-osp."""

    submission_id: uuid.UUID
    title: str
    funding_agency: str
    institution_name: str
    max_indirect_cost_rate: float
    proposed_indirect_cost_rate: Optional[float] = None
    fa_rate_compliant: bool
    total_requested_budget: float
    heuristic_audit_score: Optional[float] = None
    heuristic_audit_status: Optional[str] = None
    ai_composite_score: Optional[float] = None
    ai_panel_recommendation: Optional[str] = None
    risk_flags: list[str]
    recommendation_summary: str
    researcher_notes: Optional[str] = None
    generated_at: str


class SubmitToOSPResponse(BaseModel):
    """Response returned after transitioning a submission to SUBMITTED_TO_OSP."""

    submission_id: uuid.UUID
    status: str
    submitted_to_osp_at: datetime
    osp_executive_brief: OSPExecutiveBriefSchema


class InstitutionalReviewSummary(BaseModel):
    """Serialized InstitutionalReview record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    submission_id: uuid.UUID
    reviewer_id: uuid.UUID
    decision: str
    osp_comments: str
    fa_rate_verified: bool
    reviewed_at: datetime


class InstitutionSubmissionItem(BaseModel):
    """Tenant-scoped grant submission summary for OSP review queues."""

    id: uuid.UUID
    title: str
    funding_agency: str
    solicitation_id: Optional[str] = None
    status: str
    institution_id: Optional[uuid.UUID] = None
    researcher_id: uuid.UUID
    researcher_name: str
    researcher_email: str
    indirect_cost_rate: Optional[float] = None
    audit_score: Optional[float] = None
    ai_composite_score: Optional[float] = None
    osp_executive_brief: Optional[dict[str, Any]] = None
    latest_review: Optional[InstitutionalReviewSummary] = None
    submitted_to_osp_at: Optional[datetime] = None
    created_at: datetime


class InstitutionSubmissionListResponse(BaseModel):
    """Paginated/scoped list of submissions belonging strictly to the admin's institution."""

    institution_id: uuid.UUID
    institution_name: str
    max_indirect_cost_rate: float
    total_count: int
    submissions: list[InstitutionSubmissionItem]


class InstitutionalDecisionRequest(BaseModel):
    """OSP reviewer verdict payload."""

    decision: ReviewDecision
    osp_comments: str = Field(..., min_length=1, max_length=4000)
    fa_rate_verified: bool


class InstitutionalDecisionResponse(BaseModel):
    """Response returned after recording an OSP decision."""

    submission_id: uuid.UUID
    status: str
    review: InstitutionalReviewSummary


class ApplyRewriteRequest(BaseModel):
    """Payload to persist an accepted AI section rewrite and invalidate section cache."""

    section_name: str = Field(..., min_length=1, max_length=255)
    rewritten_text: str = Field(..., min_length=1)
    original_text: Optional[str] = None
    solicitation_id: Optional[str] = None
    section_score_override: Optional[float] = Field(default=None, ge=0.0, le=100.0)


class RubricScoresSummary(BaseModel):
    """Recalculated four-pillar NSF/NIH rubric scores."""

    intellectual_merit: float
    broader_impacts: float
    solicitation_alignment: float
    budget_feasibility: float


class ApplyRewriteResponse(BaseModel):
    """Response returned after persisting an accepted rewrite and updating scores."""

    submission_id: uuid.UUID
    section_name: str
    solicitation_id: str
    persisted_text: str
    previous_cache_key: Optional[str] = None
    invalidated_cache_keys: list[str]
    new_cache_key: str
    section_score: float
    previous_composite_score: Optional[float] = None
    recalculated_composite_score: float
    panel_recommendation: str
    rubric_scores: RubricScoresSummary


# ==============================================================================
# Internal Helpers
# ==============================================================================


def _sort_dt(dt: Optional[datetime]) -> datetime:
    """Normalize naive/aware datetimes for safe chronological comparisons."""
    if dt is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _latest_item(items: list[Any], attr: str = "created_at") -> Optional[Any]:
    if not items:
        return None
    return max(items, key=lambda item: _sort_dt(getattr(item, attr, None)))


def _map_section_to_rubric_field(section_name: str) -> str:
    norm = section_name.strip().lower()
    if any(tok in norm for tok in ("broader", "impact", "outreach", "stem", "education")):
        return "broader_impacts_score"
    if any(tok in norm for tok in ("budget", "cost", "financial", "indirect")):
        return "budget_feasibility_score"
    if any(
        tok in norm
        for tok in ("alignment", "solicitation", "compliance", "data management", "dmp", "summary")
    ):
        return "solicitation_alignment_score"
    return "intellectual_merit_score"


def _evaluate_rewritten_section(
    section_name: str,
    rewritten_text: str,
    previous_text: Optional[str],
    previous_section_score: Optional[float],
    override_score: Optional[float],
) -> tuple[float, dict[str, Any]]:
    """Compute deterministic section quality score and evaluation metadata."""
    if override_score is not None:
        final_score = round(max(0.0, min(100.0, float(override_score))), 2)
        return final_score, {
            "section_name": section_name,
            "score": final_score,
            "source": "override",
        }

    words = rewritten_text.split()
    lowered = rewritten_text.lower()
    number_hits = len(_NUMBER_PATTERN.findall(rewritten_text))
    keyword_hits = sum(1 for kw in _RIGOR_KEYWORDS if kw in lowered)

    length_bonus = min(len(words) / 4.0, 12.0)
    metric_bonus = min(number_hits * 2.5, 10.0)
    keyword_bonus = min(keyword_hits * 2.5, 10.0)
    raw_score = 68.0 + length_bonus + metric_bonus + keyword_bonus

    if (
        previous_section_score is not None
        and previous_text is not None
        and rewritten_text.strip() != previous_text.strip()
        and (number_hits > 0 or keyword_hits > 0)
    ):
        raw_score = max(raw_score, min(98.0, float(previous_section_score) + 6.0))

    final_score = round(max(0.0, min(100.0, raw_score)), 2)
    return final_score, {
        "section_name": section_name,
        "score": final_score,
        "word_count": len(words),
        "quantitative_signals": number_hits,
        "rigor_keywords": keyword_hits,
        "source": "deterministic_rubric_evaluator",
    }


def _generate_osp_executive_brief(
    submission: GrantSubmission,
    institution: Institution,
    latest_audit: Optional[AuditReport],
    latest_ai_review: Optional[AIReview],
    researcher_notes: Optional[str] = None,
) -> dict[str, Any]:
    """Synthesize an OSP Executive Brief summarizing compliance, AI readiness, and F&A checks."""
    total_budget = round(
        sum(float(item.requested_amount) for item in (submission.budget_items or [])),
        2,
    )
    proposed_fa = submission.indirect_cost_rate
    fa_rate_compliant = (
        proposed_fa is None or proposed_fa <= institution.max_indirect_cost_rate
    )

    risk_flags: list[str] = []
    if not fa_rate_compliant:
        risk_flags.append(
            f"Proposed F&A rate ({proposed_fa:.2f}%) exceeds {institution.name} "
            f"ceiling ({institution.max_indirect_cost_rate:.2f}%)."
        )

    if latest_audit is None:
        risk_flags.append("Pre-flight heuristic formatting audit has not yet been completed.")
    else:
        red_count = sum(
            1 for f in (latest_audit.findings or []) if f.severity == FindingSeverity.RED
        )
        if red_count > 0:
            risk_flags.append(f"{red_count} fatal RED formatting infraction(s) detected.")
        if latest_audit.status == AuditStatus.FAILED:
            risk_flags.append("Deterministic pre-flight audit verdict is FAILED.")

    if latest_ai_review is not None and latest_ai_review.overall_composite_score < 80.0:
        risk_flags.append(
            f"AI narrative composite score ({latest_ai_review.overall_composite_score:.1f}/100) "
            "is below the 80.0 institutional target."
        )

    recommendation_summary = (
        "Ready for OSP institutional sign-off verification."
        if not risk_flags
        else f"Requires OSP officer verification ({len(risk_flags)} risk flag(s) identified)."
    )

    return {
        "submission_id": str(submission.id),
        "title": submission.title,
        "funding_agency": submission.funding_agency,
        "institution_name": institution.name,
        "max_indirect_cost_rate": institution.max_indirect_cost_rate,
        "proposed_indirect_cost_rate": proposed_fa,
        "fa_rate_compliant": fa_rate_compliant,
        "total_requested_budget": total_budget,
        "heuristic_audit_score": latest_audit.total_score if latest_audit else None,
        "heuristic_audit_status": latest_audit.status.value if latest_audit else None,
        "ai_composite_score": (
            latest_ai_review.overall_composite_score if latest_ai_review else None
        ),
        "ai_panel_recommendation": (
            latest_ai_review.panel_recommendation if latest_ai_review else None
        ),
        "risk_flags": risk_flags,
        "recommendation_summary": recommendation_summary,
        "researcher_notes": researcher_notes,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _derive_panel_recommendation(composite_score: float) -> str:
    if composite_score >= 90.0:
        return AIPanelRecommendation.FUND_WITH_DISTINCTION.value
    if composite_score >= 70.0:
        return AIPanelRecommendation.REVISE_AND_RESUBMIT.value
    return AIPanelRecommendation.DO_NOT_RECOMMEND.value


# ==============================================================================
# 1. RESEARCHER -> OSP SUBMISSION WORKFLOW
# ==============================================================================


@router.post(
    "/submissions/{submission_id}/submit-to-osp",
    response_model=SubmitToOSPResponse,
)
async def submit_proposal_to_osp(
    submission_id: uuid.UUID,
    payload: Optional[SubmitToOSPRequest] = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Transition a researcher's DRAFT (or REVISION_REQUIRED) proposal to SUBMITTED_TO_OSP
    and generate a structured OSP Executive Brief for institutional review.
    """
    query = (
        select(GrantSubmission)
        .where(GrantSubmission.id == submission_id)
        .options(
            selectinload(GrantSubmission.institution),
            selectinload(GrantSubmission.audit_reports).selectinload(
                AuditReport.findings
            ),
            selectinload(GrantSubmission.ai_reviews),
            selectinload(GrantSubmission.budget_items),
        )
    )
    result = await db.execute(query)
    submission = result.scalar_one_or_none()

    if submission is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Grant submission not found.",
        )

    if submission.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the owning researcher may submit this proposal to OSP.",
        )

    if submission.institution_id is None:
        if current_user.institution_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Submission is not associated with an institution tenant.",
            )
        submission.institution_id = current_user.institution_id

    inst_res = await db.execute(
        select(Institution).where(Institution.id == submission.institution_id)
    )
    institution = inst_res.scalar_one_or_none()
    if institution is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Associated institution tenant could not be resolved.",
        )

    if payload is not None and payload.indirect_cost_rate is not None:
        submission.indirect_cost_rate = payload.indirect_cost_rate

    try:
        submission.transition_status(SubmissionStatus.SUBMITTED_TO_OSP)
    except InvalidStatusTransitionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    latest_audit = _latest_item(submission.audit_reports)
    latest_ai_review = _latest_item(submission.ai_reviews)
    brief_dict = _generate_osp_executive_brief(
        submission=submission,
        institution=institution,
        latest_audit=latest_audit,
        latest_ai_review=latest_ai_review,
        researcher_notes=payload.researcher_notes if payload else None,
    )

    now = datetime.now(timezone.utc)
    submission.osp_executive_brief = brief_dict
    submission.submitted_to_osp_at = now
    flag_modified(submission, "osp_executive_brief")

    await db.commit()
    await db.refresh(submission)

    return SubmitToOSPResponse(
        submission_id=submission.id,
        status=submission.status,
        submitted_to_osp_at=submission.submitted_to_osp_at or now,
        osp_executive_brief=OSPExecutiveBriefSchema(**brief_dict),
    )


# ==============================================================================
# 2. MULTI-TENANT INSTITUTION OSP PORTAL ENDPOINTS
# ==============================================================================


@router.get(
    "/institution/submissions",
    response_model=InstitutionSubmissionListResponse,
)
async def list_institution_submissions(
    status_filter: Optional[SubmissionStatus] = Query(default=None, alias="status"),
    current_user: User = Depends(require_role("INSTITUTION_ADMIN")),
    db: AsyncSession = Depends(get_db),
):
    """
    List all grant submissions strictly scoped to the authenticated
    INSTITUTION_ADMIN's university tenant (`current_user.institution_id`).
    """
    if current_user.institution_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Institution admin account is not assigned to an institution tenant.",
        )

    inst_res = await db.execute(
        select(Institution).where(Institution.id == current_user.institution_id)
    )
    institution = inst_res.scalar_one_or_none()
    if institution is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Assigned institution tenant does not exist.",
        )

    query = (
        select(GrantSubmission)
        .where(GrantSubmission.institution_id == current_user.institution_id)
        .options(
            selectinload(GrantSubmission.user),
            selectinload(GrantSubmission.audit_reports),
            selectinload(GrantSubmission.ai_reviews),
            selectinload(GrantSubmission.institutional_reviews),
        )
        .order_by(GrantSubmission.created_at.desc())
    )
    if status_filter is not None:
        query = query.where(GrantSubmission.status == status_filter.value)

    res = await db.execute(query)
    submissions = res.scalars().all()

    items: list[InstitutionSubmissionItem] = []
    for sub in submissions:
        latest_audit = _latest_item(sub.audit_reports)
        latest_ai = _latest_item(sub.ai_reviews)
        latest_rev = _latest_item(sub.institutional_reviews, attr="reviewed_at")
        items.append(
            InstitutionSubmissionItem(
                id=sub.id,
                title=sub.title,
                funding_agency=sub.funding_agency,
                solicitation_id=sub.solicitation_id,
                status=sub.status,
                institution_id=sub.institution_id,
                researcher_id=sub.user_id,
                researcher_name=sub.user.full_name if sub.user else "Unknown Researcher",
                researcher_email=sub.user.email if sub.user else "",
                indirect_cost_rate=sub.indirect_cost_rate,
                audit_score=latest_audit.total_score if latest_audit else None,
                ai_composite_score=(
                    latest_ai.overall_composite_score if latest_ai else None
                ),
                osp_executive_brief=sub.osp_executive_brief,
                latest_review=(
                    InstitutionalReviewSummary.model_validate(latest_rev)
                    if latest_rev
                    else None
                ),
                submitted_to_osp_at=sub.submitted_to_osp_at,
                created_at=sub.created_at,
            )
        )

    return InstitutionSubmissionListResponse(
        institution_id=institution.id,
        institution_name=institution.name,
        max_indirect_cost_rate=institution.max_indirect_cost_rate,
        total_count=len(items),
        submissions=items,
    )


@router.get("/institution/submissions/{submission_id}/dossier")
async def get_institution_submission_dossier(
    submission_id: uuid.UUID,
    current_user: User = Depends(require_role("INSTITUTION_ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Return the full Reviewer Dashboard dossier (heuristic formatting findings,
    extracted PDF page geometry/text, budget line items & reconciliation, and
    saved AI review) for any submission or draft in the OSP officer's institution.
    """
    if current_user.institution_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Institution admin account is not assigned to an institution tenant.",
        )

    inst_res = await db.execute(
        select(Institution).where(Institution.id == current_user.institution_id)
    )
    institution = inst_res.scalar_one_or_none()
    if institution is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Assigned institution tenant does not exist.",
        )

    query = (
        select(GrantSubmission)
        .where(
            GrantSubmission.id == submission_id,
            GrantSubmission.institution_id == current_user.institution_id,
        )
        .options(
            selectinload(GrantSubmission.user),
            selectinload(GrantSubmission.documents),
            selectinload(GrantSubmission.audit_reports).selectinload(AuditReport.findings),
            selectinload(GrantSubmission.ai_reviews),
            selectinload(GrantSubmission.budget_items),
            selectinload(GrantSubmission.institutional_reviews),
        )
    )
    res = await db.execute(query)
    submission = res.scalar_one_or_none()
    if submission is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Grant submission not found within your institution.",
        )

    latest_audit = _latest_item(submission.audit_reports)
    latest_ai = _latest_item(submission.ai_reviews)
    latest_rev = _latest_item(submission.institutional_reviews, attr="reviewed_at")

    sol_doc = next(
        (d for d in submission.documents if d.doc_type == DocumentType.SOLICITATION),
        None,
    )
    prop_doc = next(
        (d for d in submission.documents if d.doc_type == DocumentType.DRAFT_PROPOSAL),
        None,
    )
    prop_meta = dict(prop_doc.extracted_metadata or {}) if prop_doc else {}

    raw_page_map = prop_meta.get("extracted_text_by_page") or {}
    page_text_map: dict[int, str] = {}
    for page_key, page_val in raw_page_map.items():
        try:
            page_text_map[int(page_key)] = str(page_val)
        except (TypeError, ValueError):
            continue

    budget_items_payload = [
        {
            "id": str(b.id),
            "category": b.category,
            "requested_amount": float(b.requested_amount),
            "currency": b.currency or "USD",
            "variance": float(b.variance) if b.variance is not None else 0.0,
            "notes": b.notes or "",
        }
        for b in submission.budget_items
    ]
    total_budget = float(
        BudgetReconciliationService.calculate_tabular_total(list(submission.budget_items))
    )
    if total_budget == 0.0 and submission.osp_executive_brief:
        total_budget = float(submission.osp_executive_brief.get("total_requested_budget", 0.0) or 0.0)

    budget_reconciliation = None
    if submission.budget_items and page_text_map:
        rec = BudgetReconciliationService.reconcile_submission_items(
            budget_items=list(submission.budget_items),
            page_text_map=page_text_map,
        )
        budget_reconciliation = {
            "status": rec["status"],
            "variance_display": rec["variance_display"],
            "executive_summary": rec["executive_summary"],
            "total_tabular_amount": float(rec["total_tabular_amount"]),
            "total_narrative_amount": float(rec["total_narrative_amount"]),
            "delta_amount": float(rec["delta_amount"]),
            "items": [
                {
                    "category": row["category"],
                    "tabular_amount": float(row["tabular_amount"]),
                    "narrative_amount": float(row["narrative_amount"]),
                    "delta_amount": float(row["delta_amount"]),
                    "status": row["status"],
                    "narrative_quote": row["narrative_quote"],
                    "page_number": row["page_number"],
                    "remediation_note": row["remediation_note"],
                }
                for row in rec["items"]
            ],
        }

    findings_payload = (
        [
            {
                "id": str(f.id),
                "severity": f.severity.value if hasattr(f.severity, "value") else str(f.severity),
                "category": f.category.value if hasattr(f.category, "value") else str(f.category),
                "message": f.message,
                "remediation_advice": f.remediation_advice,
            }
            for f in latest_audit.findings
        ]
        if latest_audit
        else []
    )

    ai_review_payload = None
    if latest_ai is not None:
        ai_review_payload = {
            "id": str(latest_ai.id),
            "submission_id": str(submission.id),
            "model_version": latest_ai.model_version,
            "overall_composite_score": latest_ai.overall_composite_score,
            "panel_recommendation": latest_ai.panel_recommendation,
            "rubric_scores": {
                "intellectual_merit": latest_ai.intellectual_merit_score,
                "broader_impacts": latest_ai.broader_impacts_score,
                "solicitation_alignment": latest_ai.solicitation_alignment_score,
                "budget_feasibility": latest_ai.budget_feasibility_score,
            },
            "executive_summary": latest_ai.executive_summary,
            "section_critiques": list(latest_ai.section_critiques or []),
            "created_at": latest_ai.created_at.isoformat() if latest_ai.created_at else None,
        }

    return {
        "submission_id": str(submission.id),
        "title": submission.title,
        "funding_agency": submission.funding_agency,
        "solicitation_id": submission.solicitation_id,
        "status": submission.status,
        "pi_name": submission.user.full_name if submission.user else "Unknown Researcher",
        "pi_email": submission.user.email if submission.user else "",
        "department": (submission.user.department if submission.user else None) or "",
        "institution_name": institution.name,
        "indirect_cost_rate": submission.indirect_cost_rate,
        "max_indirect_cost_rate": institution.max_indirect_cost_rate,
        "solicitation_pages": sol_doc.page_count if sol_doc else 1,
        "proposal_pages": prop_doc.page_count if prop_doc else 1,
        "total_budget_extracted": total_budget,
        "audit_score": latest_audit.total_score if latest_audit else None,
        "audit_status": (
            latest_audit.status.value
            if latest_audit and hasattr(latest_audit.status, "value")
            else (str(latest_audit.status) if latest_audit else None)
        ),
        "institutional_signoff_ready": (
            bool(latest_audit.institutional_signoff_ready) if latest_audit else False
        ),
        "findings_count": len(findings_payload),
        "findings": findings_payload,
        "budget_items": budget_items_payload,
        "budget_reconciliation": budget_reconciliation,
        "document_metadata": {
            "dominant_font_name": prop_meta.get("dominant_font_name", "Times-Roman"),
            "dominant_font_size": prop_meta.get("dominant_font_size", 11.0),
            "min_font_size": prop_meta.get("min_font_size", 11.0),
            "min_margins": prop_meta.get("min_margins")
            or {"top_in": 1.0, "bottom_in": 1.0, "left_in": 1.0, "right_in": 1.0},
            "sections_detected": prop_meta.get("sections_detected") or [],
            "extracted_text_by_page": prop_meta.get("extracted_text_by_page") or {},
            "section_texts": submission.section_texts or {},
        },
        "ai_review": ai_review_payload,
        "osp_executive_brief": submission.osp_executive_brief,
        "latest_review": (
            InstitutionalReviewSummary.model_validate(latest_rev).model_dump(mode="json")
            if latest_rev
            else None
        ),
    }


@router.post(
    "/institution/submissions/{submission_id}/decision",
    response_model=InstitutionalDecisionResponse,
)
async def record_institutional_decision(
    submission_id: uuid.UUID,
    payload: InstitutionalDecisionRequest,
    current_user: User = Depends(require_role("INSTITUTION_ADMIN")),
    db: AsyncSession = Depends(get_db),
):
    """
    Record an OSP InstitutionalReview verdict (`APPROVED` or `REVISION_REQUIRED`)
    for a submission strictly belonging to `current_user.institution_id`, and enforce
    the submission lifecycle state transition.
    """
    if current_user.institution_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Institution admin account is not assigned to an institution tenant.",
        )

    query = (
        select(GrantSubmission)
        .where(
            GrantSubmission.id == submission_id,
            GrantSubmission.institution_id == current_user.institution_id,
        )
        .options(selectinload(GrantSubmission.audit_reports))
    )
    result = await db.execute(query)
    submission = result.scalar_one_or_none()

    if submission is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Grant submission not found within your institution.",
        )

    target_status = DECISION_TO_SUBMISSION_STATUS[payload.decision]
    try:
        submission.transition_status(target_status)
    except InvalidStatusTransitionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    review = InstitutionalReview(
        submission_id=submission.id,
        reviewer_id=current_user.id,
        decision=payload.decision.value,
        osp_comments=payload.osp_comments.strip(),
        fa_rate_verified=payload.fa_rate_verified,
    )
    db.add(review)

    if payload.decision == ReviewDecision.APPROVED and submission.audit_reports:
        latest_audit = _latest_item(submission.audit_reports)
        if latest_audit is not None:
            latest_audit.institutional_signoff_ready = True

    await db.commit()
    await db.refresh(review)
    await db.refresh(submission)

    return InstitutionalDecisionResponse(
        submission_id=submission.id,
        status=submission.status,
        review=InstitutionalReviewSummary.model_validate(review),
    )


# ==============================================================================
# 3. STATEFUL AI REWRITE PERSISTENCE & GRANULAR SECTION CACHE INVALIDATION
# ==============================================================================


@router.patch(
    "/submissions/{submission_id}/apply-rewrite",
    response_model=ApplyRewriteResponse,
)
async def apply_accepted_rewrite(
    submission_id: uuid.UUID,
    payload: ApplyRewriteRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Persist an accepted AI rewrite into the proposal's section text, invalidate
    ONLY that section's SHA-256 cache entry (`solicitation_id + section_name +
    section_text_hash`), recalculate section & composite rubric scores, and return
    the updated composite score.
    """
    query = (
        select(GrantSubmission)
        .where(GrantSubmission.id == submission_id)
        .options(
            selectinload(GrantSubmission.documents),
            selectinload(GrantSubmission.ai_reviews),
        )
    )
    result = await db.execute(query)
    submission = result.scalar_one_or_none()

    if submission is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Grant submission not found.",
        )

    if submission.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the owning researcher may apply rewrites to this proposal.",
        )

    if submission.status not in {
        SubmissionStatus.DRAFT.value,
        SubmissionStatus.REVISION_REQUIRED.value,
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot modify proposal sections while submission is in "
                f"'{submission.status}' status."
            ),
        )

    solicitation_id = (
        payload.solicitation_id
        or submission.solicitation_id
        or submission.funding_agency
    )
    existing_sections = dict(submission.section_texts or {})
    latest_ai_review = _latest_item(submission.ai_reviews)

    # Resolve canonical section casing if already stored in section_texts or AI critiques
    target_norm = payload.section_name.strip().lower()
    canonical_section = next(
        (k for k in existing_sections if k.strip().lower() == target_norm),
        None,
    )
    matching_critique: Optional[dict[str, Any]] = None
    if latest_ai_review and latest_ai_review.section_critiques:
        for critique in latest_ai_review.section_critiques:
            cname = str(critique.get("section_name", ""))
            if cname.strip().lower() == target_norm:
                matching_critique = critique
                if canonical_section is None:
                    canonical_section = cname
                break

    if canonical_section is None:
        canonical_section = payload.section_name.strip()

    previous_text: Optional[str] = existing_sections.get(canonical_section)
    if previous_text is None and payload.original_text is not None:
        previous_text = payload.original_text
    if previous_text is None and matching_critique is not None:
        previous_text = matching_critique.get("original_excerpt")

    # 1. Invalidate ONLY the target section's SHA-256 cache entry
    previous_cache_key: Optional[str] = None
    if previous_text is not None:
        previous_cache_key = build_section_cache_key(
            solicitation_id=solicitation_id,
            section_name=canonical_section,
            section_text=previous_text,
        )
        invalidated_keys = section_cache.invalidate_section(
            solicitation_id=solicitation_id,
            section_name=canonical_section,
            section_text=previous_text,
        )
    else:
        invalidated_keys = section_cache.invalidate_section(
            solicitation_id=solicitation_id,
            section_name=canonical_section,
        )

    # 2. Persist accepted rewrite into GrantSubmission.section_texts and Draft Document metadata
    existing_sections[canonical_section] = payload.rewritten_text
    submission.section_texts = existing_sections
    flag_modified(submission, "section_texts")

    proposal_doc = next(
        (d for d in (submission.documents or []) if d.doc_type == DocumentType.DRAFT_PROPOSAL),
        None,
    )
    if proposal_doc is not None:
        meta = dict(proposal_doc.extracted_metadata or {})
        doc_sections = dict(meta.get("section_texts") or {})
        doc_sections[canonical_section] = payload.rewritten_text
        meta["section_texts"] = doc_sections
        proposal_doc.extracted_metadata = meta
        flag_modified(proposal_doc, "extracted_metadata")

    # 3. Evaluate/cache the rewritten section and recalculate composite rubric score
    cached_new = section_cache.get(
        solicitation_id=solicitation_id,
        section_name=canonical_section,
        section_text=payload.rewritten_text,
    )
    previous_section_score = (
        float(matching_critique["score"])
        if matching_critique and "score" in matching_critique
        else None
    )

    if cached_new is not None and payload.section_score_override is None:
        new_section_score = float(cached_new.evaluation["score"])
        new_cache_key = cached_new.cache_key
    else:
        new_section_score, eval_payload = _evaluate_rewritten_section(
            section_name=canonical_section,
            rewritten_text=payload.rewritten_text,
            previous_text=previous_text,
            previous_section_score=previous_section_score,
            override_score=payload.section_score_override,
        )
        eval_payload["text_sha256"] = compute_text_sha256(payload.rewritten_text)
        new_entry = section_cache.set(
            solicitation_id=solicitation_id,
            section_name=canonical_section,
            section_text=payload.rewritten_text,
            evaluation=eval_payload,
        )
        new_cache_key = new_entry.cache_key

    rubric_field = _map_section_to_rubric_field(canonical_section)
    previous_composite_score: Optional[float] = None

    if latest_ai_review is None:
        latest_ai_review = AIReview(
            submission_id=submission.id,
            intellectual_merit_score=75.0,
            broader_impacts_score=75.0,
            solicitation_alignment_score=75.0,
            budget_feasibility_score=75.0,
            overall_composite_score=75.0,
            panel_recommendation=AIPanelRecommendation.REVISE_AND_RESUBMIT.value,
            executive_summary="Automated rubric evaluation initialized after section rewrite.",
            section_critiques=[
                {
                    "section_name": canonical_section,
                    "status": "COMPLIANT" if new_section_score >= 85.0 else "NEEDS_IMPROVEMENT",
                    "severity": "GREEN" if new_section_score >= 85.0 else "YELLOW",
                    "score": new_section_score,
                    "identified_weakness": "Updated via accepted AI rewrite.",
                    "original_excerpt": previous_text or "",
                    "suggested_rewrite": payload.rewritten_text,
                    "remediation_rationale": "Persisted rewrite applied by researcher.",
                }
            ],
            raw_response={},
        )
        db.add(latest_ai_review)
    else:
        previous_composite_score = latest_ai_review.overall_composite_score
        updated_critiques: list[dict[str, Any]] = []
        matched = False
        for critique in list(latest_ai_review.section_critiques or []):
            item = dict(critique)
            if str(item.get("section_name", "")).strip().lower() == target_norm:
                item["score"] = new_section_score
                item["status"] = (
                    "COMPLIANT" if new_section_score >= 85.0 else "NEEDS_IMPROVEMENT"
                )
                item["severity"] = "GREEN" if new_section_score >= 85.0 else "YELLOW"
                item["original_excerpt"] = payload.rewritten_text
                item["suggested_rewrite"] = payload.rewritten_text
                matched = True
            updated_critiques.append(item)

        if not matched:
            updated_critiques.append(
                {
                    "section_name": canonical_section,
                    "status": "COMPLIANT" if new_section_score >= 85.0 else "NEEDS_IMPROVEMENT",
                    "severity": "GREEN" if new_section_score >= 85.0 else "YELLOW",
                    "score": new_section_score,
                    "identified_weakness": "Section rewrite applied.",
                    "original_excerpt": payload.rewritten_text,
                    "suggested_rewrite": payload.rewritten_text,
                    "remediation_rationale": "Persisted rewrite applied by researcher.",
                }
            )

        latest_ai_review.section_critiques = updated_critiques
        flag_modified(latest_ai_review, "section_critiques")

    setattr(latest_ai_review, rubric_field, new_section_score)

    composite = round(
        (
            float(latest_ai_review.intellectual_merit_score)
            + float(latest_ai_review.broader_impacts_score)
            + float(latest_ai_review.solicitation_alignment_score)
            + float(latest_ai_review.budget_feasibility_score)
        )
        / 4.0,
        2,
    )
    latest_ai_review.overall_composite_score = composite
    latest_ai_review.panel_recommendation = _derive_panel_recommendation(composite)

    await db.commit()
    await db.refresh(latest_ai_review)

    return ApplyRewriteResponse(
        submission_id=submission.id,
        section_name=canonical_section,
        solicitation_id=solicitation_id,
        persisted_text=submission.section_texts[canonical_section],
        previous_cache_key=previous_cache_key,
        invalidated_cache_keys=invalidated_keys,
        new_cache_key=new_cache_key,
        section_score=new_section_score,
        previous_composite_score=previous_composite_score,
        recalculated_composite_score=composite,
        panel_recommendation=latest_ai_review.panel_recommendation,
        rubric_scores=RubricScoresSummary(
            intellectual_merit=latest_ai_review.intellectual_merit_score,
            broader_impacts=latest_ai_review.broader_impacts_score,
            solicitation_alignment=latest_ai_review.solicitation_alignment_score,
            budget_feasibility=latest_ai_review.budget_feasibility_score,
        ),
    )
