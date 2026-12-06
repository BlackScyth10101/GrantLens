"""
Idempotent Master Solicitation Library Seeder for GrantLens.

Ensures the 4 standard agency funding calls offered in the Researcher Submission
Portal ("Target Funding Agency / Solicitation Call") are pre-published in the
Admin Master Solicitation Library out-of-the-box with valid 2-page PDF
guidelines stored on disk and indexed into ChromaDB:

1. NSF 24-500 (National Science Foundation) — NSF 24-500
2. NIH R01 Research Project Grant — NIH PA-25-301
3. DOE Early Career Research Program — DOE DE-FOA-0003450
4. Horizon Europe Pillar II — HORIZON-CL4-2026
"""

from __future__ import annotations

import hashlib
import os
import sys
import uuid
from pathlib import Path
from typing import Any, Optional, Sequence, Tuple

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz  # type: ignore

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from auth import get_password_hash
from ingestion_service import DocumentIngestionService
from models import (
    Document,
    DocumentType,
    GrantSubmission,
    SubmissionStatus,
    User,
    UserRole,
)
from services.chroma_service import ChromaRAGService, chroma_rag_service

PAGE_W = 612.0  # US Letter width (8.5 in * 72 pt/in)
PAGE_H = 792.0  # US Letter height (11.0 in * 72 pt/in)

DEFAULT_MASTER_SOLICITATIONS: Tuple[dict[str, Any], ...] = (
    {
        "match_tokens": ("nsf 24-500", "nsf-24-500"),
        "solicitation_code": "NSF 24-500",
        "funding_agency": "NSF 24-500 (National Science Foundation)",
        "title": "NSF 24-500 CISE Core Programs Solicitation Guidelines",
        "filename": "NSF_24-500_Solicitation_Guidelines.pdf",
        "page1": (
            "NATIONAL SCIENCE FOUNDATION (NSF 24-500)",
            "Program Solicitation: Directorate for Computer and Information Science "
            "and Engineering (CISE) — Advanced Cyberinfrastructure & Core Research",
            "1. Typography: All narrative body text, figure captions, table entries, "
            "and footnotes must use at least 10.0 pt Helvetica, Arial, or 11.0 pt Times Roman. "
            "Any text span below 10.0 pt triggers automatic administrative return without review.",
            "2. Page Margins & Pagination: Margins on top, bottom, left, and right sides must "
            "be at least 0.75 inches (recommended 1.0 inch) across a 15-page Project Description cap.",
            "3. Required Sections: Submissions must include Abstract (Project Summary), Specific Aims, "
            "Research Methodology, Broader Impacts, Budget Justification, and References Cited.",
        ),
        "page2": (
            "II. NSF Merit Review & Budget Reconciliation Standards",
            "Intellectual Merit: Proposals must formulate falsifiable hypotheses, specify "
            "quantitative baseline metrics and statistical power targets, cite peer-reviewed "
            "literature, and define quarterly milestones with risk mitigation.",
            "Broader Impacts: Must include measurable workforce or STEM education partnerships, "
            "participant recruitment targets, and FAIR open-data archival with persistent DOIs "
            "(e.g., Zenodo or Dataverse) under an open license.",
            "Financial Controls: Tabular budget line items must reconcile to $0.00 variance "
            "against Budget Justification prose, adhere to institutional F&A indirect cost "
            "caps, and clearly report Total Direct and Indirect Costs.",
        ),
    },
    {
        "match_tokens": ("nih r01", "pa-25-301", "nih-r01"),
        "solicitation_code": "NIH PA-25-301",
        "funding_agency": "NIH R01 Research Project Grant",
        "title": "NIH PA-25-301 R01 Research Project Grant Guidelines",
        "filename": "NIH_PA-25-301_R01_Guidelines.pdf",
        "page1": (
            "NATIONAL INSTITUTES OF HEALTH (NIH PA-25-301 / R01)",
            "Parent Funding Opportunity Announcement: Research Project Grant (Parent R01 "
            "Clinical Trial Not Allowed) — SF424 (R&R) Application Guide",
            "1. Typography: Body narrative must use at least 11.0 pt Arial, Helvetica, Palatino "
            "Linotype, or Georgia; table/figure labels may not fall below 10.0 pt.",
            "2. Page Margins & Caps: At least 0.75 in margins on all sides (1.0 in recommended). "
            "Specific Aims is limited to 1 page and Research Strategy to 12 pages.",
            "3. Required Sections: Project Summary / Abstract, Specific Aims, Research Strategy "
            "(Significance, Innovation, Approach / Methodology), Broader Health Impact, Budget Justification, and References Cited.",
        ),
        "page2": (
            "II. NIH Peer Review Criteria & Modular / Detailed Budget Rules",
            "Core Scored Criteria: Reviewers evaluate Significance, Investigator(s), Innovation, "
            "Approach (quantitative statistical power, biological variables, and validation), and Environment.",
            "Human Subjects & Data Sharing: Must comply with NIH Data Management and Sharing "
            "(DMS) Policy with FAIR repositories, persistent DOIs, and IRB assurance documentation.",
            "Financial Controls: Direct cost requests ($250k modular or detailed SF424 R&R itemization) "
            "must match Budget Justification personnel effort and negotiated MTDC indirect cost rates with $0.00 variance.",
        ),
    },
    {
        "match_tokens": ("doe early career", "de-foa-0003450", "doe-ecrp"),
        "solicitation_code": "DOE DE-FOA-0003450",
        "funding_agency": "DOE Early Career Research Program",
        "title": "DOE Early Career Research Program (ECRP) FOA Guidelines",
        "filename": "DOE_DE-FOA-0003450_Early_Career_Guidelines.pdf",
        "page1": (
            "U.S. DEPARTMENT OF ENERGY — OFFICE OF SCIENCE (DE-FOA-0003450)",
            "Funding Opportunity Announcement: Early Career Research Program (ECRP) — "
            "Fundamental Physical, Computational & Energy Sciences",
            "1. Typography: All text including captions and budget notes must maintain a "
            "minimum 11.0 pt standard body font (10.0 pt absolute floor for dense tables).",
            "2. Page Margins & Structure: Uniform 1.0 in margins (minimum 0.75 in) with "
            "sequential pagination across Project Narrative, Biographical Sketch, and Budget.",
            "3. Required Sections: Project Summary / Abstract, Specific Aims, Research Methodology, "
            "Broader Impacts & Workforce Development, Budget Justification, and References Cited.",
        ),
        "page2": (
            "II. DOE Office of Science Merit Review & Budget Controls",
            "Scientific & Technical Merit: Applications are judged on originality, experimental/computational "
            "feasibility, quantitative verification baselines, and alignment with Office of Science mission goals.",
            "Data Management & National Lab Collaboration: Proposals must detail open software/data archival "
            "and STEM career training impact for graduate researchers and early-career personnel.",
            "Budget Reconciliation: Multi-year university awards (up to 5 years) must reconcile direct salaries, "
            "equipment, and university F&A overhead calculations between budget tables and narrative with zero discrepancy.",
        ),
    },
    {
        "match_tokens": ("horizon europe", "horizon-cl4", "pillar ii"),
        "solicitation_code": "HORIZON-CL4-2026",
        "funding_agency": "Horizon Europe Pillar II",
        "title": "Horizon Europe Pillar II Research & Innovation Action Guidelines",
        "filename": "HORIZON_CL4_2026_Pillar_II_Guidelines.pdf",
        "page1": (
            "EUROPEAN COMMISSION — HORIZON EUROPE PILLAR II (HORIZON-CL4-2026)",
            "Work Programme: Digital, Industry and Space — Research and Innovation Actions (RIA) "
            "Standard Technical Annex Part B Template",
            "1. Typography: Standard Part B narrative must use at least 11.0 pt Times New Roman, "
            "Arial, or Helvetica (10.0 pt minimum inside tables and schematic annotations).",
            "2. Page Margins & Formatting: Page margins must measure at least 0.75 in (1.0 in "
            "standard) on top, bottom, left, and right edges throughout Part B.",
            "3. Required Sections: Abstract, Specific Objectives / Aims, Research Methodology, "
            "Societal & Broader Impacts, Budget Justification & Work Packages, and References Cited.",
        ),
        "page2": (
            "II. Horizon Europe Evaluation Criteria & Financial Governance",
            "Excellence & Implementation: Evaluates scientific clarity, methodology beyond state-of-the-art, "
            "Technology Readiness Level (TRL) progression, KPI milestones, and risk management.",
            "Impact & Open Science: Requires FAIR data management under Creative Commons / CC-BY open access, "
            "exploitation pathways, and quantifiable training and societal outreach commitments.",
            "Financial Controls: Personnel, equipment, subcontracting, and flat 25% indirect cost calculations "
            "in the Work Package financial table must reconcile exactly against Budget Justification prose.",
        ),
    },
)


def _draw_paragraphs(
    page: fitz.Page,
    blocks: Sequence[Tuple[str, float, float, str]],
    margin_pt: float = 72.0,
    start_y: float = 72.0,
) -> float:
    """Draw vertically stacked text blocks and fail fast if any box clips text."""
    y = start_y
    content_width = PAGE_W - (2.0 * margin_pt)
    for text, fontsize, max_height, fontname in blocks:
        rect = fitz.Rect(margin_pt, y, margin_pt + content_width, y + max_height)
        unused_height = page.insert_textbox(rect, text, fontsize=fontsize, fontname=fontname)
        if unused_height < 0:
            raise ValueError(
                f"Text box overflowed ({unused_height:.1f}pt) for block starting with: {text[:45]!r}"
            )
        used_height = max(fontsize * 1.45, max_height - unused_height)
        y += used_height + 12.0
    return y


def build_master_solicitation_pdf(spec: dict[str, Any]) -> bytes:
    """Render a compliant 2-page guideline PDF for a default agency call."""
    doc = fitz.open()
    p1_header, p1_subtitle, p1_rule1, p1_rule2, p1_rule3 = spec["page1"]
    p2_header, p2_crit1, p2_crit2, p2_crit3 = spec["page2"]

    p1 = doc.new_page(width=PAGE_W, height=PAGE_H)
    _draw_paragraphs(
        p1,
        [
            (p1_header, 13.0, 56.0, "hebo"),
            (p1_subtitle, 11.0, 68.0, "helv"),
            ("I. Formatting & Geometry Compliance Mandates", 11.5, 36.0, "hebo"),
            (p1_rule1, 10.5, 96.0, "helv"),
            (p1_rule2, 10.5, 80.0, "helv"),
            (p1_rule3, 10.5, 96.0, "helv"),
        ],
    )

    p2 = doc.new_page(width=PAGE_W, height=PAGE_H)
    _draw_paragraphs(
        p2,
        [
            (p2_header, 11.5, 42.0, "hebo"),
            (p2_crit1, 10.5, 108.0, "helv"),
            (p2_crit2, 10.5, 108.0, "helv"),
            (p2_crit3, 10.5, 108.0, "helv"),
        ],
    )

    data = doc.tobytes()
    doc.close()
    return data


async def _get_or_create_super_admin(session: AsyncSession) -> User:
    super_email = os.getenv("SEED_SUPER_ADMIN_EMAIL", "superadmin@grantlens.dev").strip()
    super_password = os.getenv("SEED_SUPER_ADMIN_PASSWORD", "GrantLens_Super_2026!")
    existing = (
        await session.execute(select(User).where(User.email == super_email))
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    admin = User(
        email=super_email,
        hashed_password=get_password_hash(super_password),
        full_name="Prof. Hasin Anzum Inan (System Super Admin)",
        institution="GrantLens Central Administration",
        role=UserRole.SUPER_ADMIN.value,
        department="Platform Governance",
        is_active=True,
    )
    session.add(admin)
    await session.flush()
    return admin


def _matches_spec(master: GrantSubmission, tokens: Sequence[str]) -> bool:
    haystack = " ".join(
        [
            str(master.solicitation_id or ""),
            str(master.funding_agency or ""),
            str(master.title or ""),
        ]
    ).lower()
    return any(tok.lower() in haystack for tok in tokens)


async def seed_default_master_solicitations(
    session: AsyncSession,
    *,
    upload_dir: Optional[str] = None,
    chroma_service: Optional[ChromaRAGService] = None,
) -> dict[str, int]:
    """
    Idempotently publish all 4 default federal/international agency calls
    into the Admin Master Solicitation Library + ChromaDB.
    """
    resolved_upload_dir = upload_dir or os.getenv("UPLOAD_DIRECTORY", "./storage/uploads")
    resolved_chroma = chroma_service or chroma_rag_service

    admin = await _get_or_create_super_admin(session)
    existing_masters = (
        (
            await session.execute(
                select(GrantSubmission)
                .where(GrantSubmission.is_master_template == True)  # noqa: E712
                .options(selectinload(GrantSubmission.documents))
            )
        )
        .scalars()
        .all()
    )

    seeded_count = 0
    for spec in DEFAULT_MASTER_SOLICITATIONS:
        if any(_matches_spec(m, spec["match_tokens"]) for m in existing_masters):
            continue

        pdf_bytes = build_master_solicitation_pdf(spec)
        file_hash = hashlib.sha256(pdf_bytes).hexdigest()
        sub_id = uuid.uuid4()
        doc_id = uuid.uuid4()

        target_dir = os.path.join(resolved_upload_dir, "master_templates", str(sub_id))
        os.makedirs(target_dir, exist_ok=True)
        pdf_path = os.path.join(target_dir, "solicitation.pdf")
        with open(pdf_path, "wb") as f:
            f.write(pdf_bytes)

        ingest_result = await DocumentIngestionService.process_pdf(
            pdf_bytes, spec["filename"], "SOLICITATION"
        )
        resolved_chroma.index_pdf_document(
            solicitation_id=sub_id,
            document_id=doc_id,
            pdf_path=pdf_path,
            title=spec["title"],
            funding_agency=spec["funding_agency"],
            solicitation_code=spec["solicitation_code"],
            is_master=True,
        )

        master_submission = GrantSubmission(
            id=sub_id,
            user_id=admin.id,
            institution_id=admin.institution_id,
            title=spec["title"],
            funding_agency=spec["funding_agency"],
            solicitation_id=spec["solicitation_code"],
            status=SubmissionStatus.INSTITUTION_APPROVED.value,
            is_master_template=True,
        )
        master_document = Document(
            id=doc_id,
            submission_id=sub_id,
            doc_type=DocumentType.SOLICITATION,
            file_path=pdf_path,
            file_hash=file_hash,
            page_count=ingest_result.page_count,
            extracted_metadata=ingest_result.model_dump(mode="json"),
            is_master_template=True,
        )
        session.add_all([master_submission, master_document])
        existing_masters.append(master_submission)
        seeded_count += 1

    await session.commit()
    return {
        "seeded": seeded_count,
        "total_masters": len(existing_masters),
    }


async def _main() -> None:  # pragma: no cover
    from database import AsyncSessionLocal, init_db

    await init_db()
    async with AsyncSessionLocal() as session:
        summary = await seed_default_master_solicitations(session)
    print(f"Seeded default master solicitations: {summary}")


if __name__ == "__main__":  # pragma: no cover
    import asyncio

    asyncio.run(_main())
