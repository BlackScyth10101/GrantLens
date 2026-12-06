"""
GrantLens Compliance Certificate Export Router.

Exposes GET /api/v1/submissions/{submission_id}/export-certificate supporting
JSON (including self-contained certificate_html + canonical SHA-256 payload),
print-ready HTML, and binary PDF output with tenant-safe RBAC enforcement.
"""

from __future__ import annotations

import uuid
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from auth import get_current_user
from database import get_db
from models import (
    AuditReport,
    GrantSubmission,
    InstitutionalReview,
    User,
    UserRole,
)
from services.certificate_exporter import ComplianceCertificateExporter

router = APIRouter(
    prefix="/api/v1",
    tags=["Compliance Certificate Export"],
)


def _authorize_certificate_export(submission: GrantSubmission, user: User) -> None:
    role = (
        user.role.value
        if isinstance(user.role, UserRole)
        else str(user.role or "").strip().upper()
    )
    if role == UserRole.SUPER_ADMIN.value:
        return
    if submission.user_id == user.id:
        return
    if (
        role == UserRole.INSTITUTION_ADMIN.value
        and user.institution_id is not None
        and submission.institution_id == user.institution_id
    ):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Forbidden: You are not authorized to export this submission's compliance certificate.",
    )


@router.get(
    "/submissions/{submission_id}/export-certificate",
    summary="Export Official GrantLens Compliance Certificate & Audit Dossier",
)
async def export_compliance_certificate(
    submission_id: uuid.UUID,
    request: Request,
    format: Optional[Literal["json", "html", "pdf"]] = Query(
        default=None,
        description="Output format: json (default, includes self-contained HTML), html, or pdf",
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Generate and return the Official GrantLens Compliance Certificate & Audit
    Dossier with cryptographic SHA-256 verification hash in JSON, HTML, or PDF.
    """
    query = (
        select(GrantSubmission)
        .where(GrantSubmission.id == submission_id)
        .options(
            selectinload(GrantSubmission.user),
            selectinload(GrantSubmission.institution),
            selectinload(GrantSubmission.documents),
            selectinload(GrantSubmission.audit_reports).selectinload(
                AuditReport.findings
            ),
            selectinload(GrantSubmission.budget_items),
            selectinload(GrantSubmission.ai_reviews),
            selectinload(GrantSubmission.institutional_reviews).selectinload(
                InstitutionalReview.reviewer
            ),
        )
    )
    res = await db.execute(query)
    submission = res.scalar_one_or_none()
    if submission is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Grant submission not found.",
        )

    _authorize_certificate_export(submission, current_user)

    # Resolve format via query param or Accept header content negotiation
    resolved_format = format
    if resolved_format is None:
        accept = (request.headers.get("accept") or "").lower()
        if "application/pdf" in accept:
            resolved_format = "pdf"
        elif "text/html" in accept and "application/json" not in accept:
            resolved_format = "html"
        else:
            resolved_format = "json"

    dossier = ComplianceCertificateExporter.build_dossier(submission)
    html_doc = ComplianceCertificateExporter.render_html(dossier)
    headers = {"X-Certificate-SHA256": dossier.verification_hash}

    if resolved_format == "html":
        headers["Content-Disposition"] = (
            f'inline; filename="{dossier.certificate_id}.html"'
        )
        return HTMLResponse(content=html_doc, headers=headers)

    if resolved_format == "pdf":
        pdf_bytes = ComplianceCertificateExporter.render_pdf(dossier)
        headers["Content-Disposition"] = (
            f'attachment; filename="{dossier.certificate_id}.pdf"'
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers=headers,
        )

    payload = dossier.model_dump(mode="json") | {"certificate_html": html_doc}
    return JSONResponse(content=payload, headers=headers)
