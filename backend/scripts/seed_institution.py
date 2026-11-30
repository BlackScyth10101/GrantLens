"""
Idempotent Asynchronous Institution Database Seeder for GrantLens (Week 5).

Creates:
- Institution: "North South University — Office of Sponsored Projects" (max F&A = 52.0%)
- INSTITUTION_ADMIN user: "osp@grantlens.dev"
- Two NSU faculty researcher accounts and two faculty GrantSubmissions
  in the SUBMITTED_TO_OSP state with AuditReports, AIReviews, BudgetLineItems,
  and OSP Executive Briefs.

Usage:
    python backend/scripts/seed_institution.py
"""

import asyncio
import os
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

# Ensure backend/ is on sys.path whether invoked from repo root or backend/
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import get_password_hash
from database import AsyncSessionLocal, init_db
from models import (
    AIPanelRecommendation,
    AIReview,
    AuditReport,
    AuditStatus,
    BudgetLineItem,
    GrantSubmission,
    Institution,
    SubmissionStatus,
    User,
    UserRole,
)

NSU_INSTITUTION_NAME = "North South University — Office of Sponsored Projects"
NSU_INSTITUTION_DOMAIN = "northsouth.edu"
NSU_MAX_FA_RATE = 52.0
OSP_ADMIN_EMAIL = "osp@grantlens.dev"


async def _get_or_create_institution(
    session: AsyncSession,
) -> tuple[Institution, bool]:
    res = await session.execute(
        select(Institution).where(Institution.domain == NSU_INSTITUTION_DOMAIN)
    )
    existing = res.scalar_one_or_none()
    if existing is not None:
        return existing, False

    inst = Institution(
        name=NSU_INSTITUTION_NAME,
        domain=NSU_INSTITUTION_DOMAIN,
        max_indirect_cost_rate=NSU_MAX_FA_RATE,
    )
    session.add(inst)
    await session.flush()
    return inst, True


async def _get_or_create_user(
    session: AsyncSession,
    *,
    email: str,
    full_name: str,
    password: str,
    role: UserRole,
    institution: Institution,
    department: str,
) -> tuple[User, bool]:
    res = await session.execute(select(User).where(User.email == email))
    existing = res.scalar_one_or_none()
    if existing is not None:
        if existing.institution_id is None:
            existing.institution_id = institution.id
        if existing.role != role.value:
            existing.role = role.value
        return existing, False

    user = User(
        email=email,
        hashed_password=get_password_hash(password),
        full_name=full_name,
        institution=institution.name,
        institution_id=institution.id,
        role=role.value,
        department=department,
        is_active=True,
    )
    session.add(user)
    await session.flush()
    return user, True


async def seed_nsu_institution(session: AsyncSession) -> dict[str, Any]:
    """
    Idempotently seed North South University OSP tenant, admin, faculty, and
    2 sample faculty submissions in SUBMITTED_TO_OSP state.
    """
    created_counts = {
        "institutions": 0,
        "users": 0,
        "submissions": 0,
    }

    institution, inst_created = await _get_or_create_institution(session)
    if inst_created:
        created_counts["institutions"] += 1

    osp_password = os.getenv("SEED_OSP_ADMIN_PASSWORD", "NSU_OSP_Admin_2026!")
    faculty_password = os.getenv("SEED_FACULTY_PASSWORD", "NSU_Faculty_2026!")

    osp_admin, osp_created = await _get_or_create_user(
        session,
        email=OSP_ADMIN_EMAIL,
        full_name="NSU Office of Sponsored Projects Administrator",
        password=osp_password,
        role=UserRole.INSTITUTION_ADMIN,
        institution=institution,
        department="Office of Sponsored Projects",
    )
    if osp_created:
        created_counts["users"] += 1

    faculty_1, f1_created = await _get_or_create_user(
        session,
        email="dr.rahman@northsouth.edu",
        full_name="Dr. Tariq Rahman",
        password=faculty_password,
        role=UserRole.RESEARCHER,
        institution=institution,
        department="Electrical & Computer Engineering",
    )
    if f1_created:
        created_counts["users"] += 1

    faculty_2, f2_created = await _get_or_create_user(
        session,
        email="dr.chowdhury@northsouth.edu",
        full_name="Dr. Nadia Chowdhury",
        password=faculty_password,
        role=UserRole.RESEARCHER,
        institution=institution,
        department="Biochemistry & Microbiology",
    )
    if f2_created:
        created_counts["users"] += 1

    sample_specs = [
        {
            "owner": faculty_1,
            "title": "Federated Edge AI for Flood Early Warning in the Bengal Delta",
            "funding_agency": "NSF 24-500",
            "solicitation_id": "NSF-24-500",
            "indirect_cost_rate": 48.5,
            "audit_score": 96.0,
            "audit_status": AuditStatus.PASSED,
            "im_score": 91.0,
            "bi_score": 86.0,
            "sa_score": 90.0,
            "bf_score": 88.0,
            "budget_items": [
                ("Personnel - PI & Co-PI Summer Salary", Decimal("140000.00")),
                ("Edge Hydrological Sensor Network Hardware", Decimal("95000.00")),
                ("Graduate Research Assistants (2 PhD)", Decimal("112000.00")),
            ],
            "sections": {
                "Intellectual Merit": (
                    "We deploy quantization-aware federated graph neural networks across 45 solar-powered "
                    "river-stage telemetry nodes, reducing flood-crest RMSE by 34% with <15 mW inference overhead."
                ),
                "Broader Impacts": (
                    "Over 36 months, this project trains 40 undergraduate engineers at North South University and "
                    "publishes open hydrological benchmark datasets with permanent Zenodo DOIs for municipal planners."
                ),
            },
        },
        {
            "owner": faculty_2,
            "title": "Bacteriophage Cocktail Therapeutics Against Multidrug-Resistant Klebsiella",
            "funding_agency": "NIH R01-AI-2026",
            "solicitation_id": "NIH-R01-AI-2026",
            "indirect_cost_rate": 51.0,
            "audit_score": 92.5,
            "audit_status": AuditStatus.PASSED,
            "im_score": 89.5,
            "bi_score": 82.0,
            "sa_score": 87.5,
            "bf_score": 85.0,
            "budget_items": [
                ("Wet-Lab Genomics & Sequencing Reagents", Decimal("185000.00")),
                ("Postdoctoral Microbiology Fellow", Decimal("130000.00")),
                ("Biosafety Level-2 Assay Consumables", Decimal("68000.00")),
            ],
            "sections": {
                "Specific Aims": (
                    "Aim 1 isolates and characterizes 24 lytic phages targeting carbapenem-resistant Klebsiella pneumoniae; "
                    "Aim 2 validates synergistic phage-antibiotic clearance in murine pneumonia models (n=60)."
                ),
                "Data Management Plan": (
                    "Annotated phage genomes and antimicrobial resistance matrices will be deposited in NCBI GenBank "
                    "and Zenodo under CC-BY 4.0 licenses within 60 days of QC verification."
                ),
            },
        },
    ]

    submission_ids = []
    now = datetime.now(timezone.utc)

    for spec in sample_specs:
        existing_sub_res = await session.execute(
            select(GrantSubmission).where(
                GrantSubmission.title == spec["title"],
                GrantSubmission.institution_id == institution.id,
            )
        )
        existing_sub = existing_sub_res.scalar_one_or_none()
        if existing_sub is not None:
            submission_ids.append(existing_sub.id)
            continue

        composite = round(
            (spec["im_score"] + spec["bi_score"] + spec["sa_score"] + spec["bf_score"]) / 4.0,
            2,
        )
        total_budget = float(sum(amount for _, amount in spec["budget_items"]))

        sub = GrantSubmission(
            user_id=spec["owner"].id,
            institution_id=institution.id,
            title=spec["title"],
            funding_agency=spec["funding_agency"],
            solicitation_id=spec["solicitation_id"],
            status=SubmissionStatus.SUBMITTED_TO_OSP.value,
            indirect_cost_rate=spec["indirect_cost_rate"],
            section_texts=spec["sections"],
            submitted_to_osp_at=now,
        )
        session.add(sub)
        await session.flush()

        sub.osp_executive_brief = {
            "submission_id": str(sub.id),
            "title": sub.title,
            "funding_agency": sub.funding_agency,
            "institution_name": institution.name,
            "max_indirect_cost_rate": institution.max_indirect_cost_rate,
            "proposed_indirect_cost_rate": sub.indirect_cost_rate,
            "fa_rate_compliant": sub.indirect_cost_rate <= institution.max_indirect_cost_rate,
            "total_requested_budget": total_budget,
            "heuristic_audit_score": spec["audit_score"],
            "heuristic_audit_status": spec["audit_status"].value,
            "ai_composite_score": composite,
            "ai_panel_recommendation": AIPanelRecommendation.REVISE_AND_RESUBMIT.value,
            "risk_flags": [],
            "recommendation_summary": "Ready for OSP institutional sign-off verification.",
            "researcher_notes": "Seeded faculty proposal awaiting OSP sign-off.",
            "generated_at": now.isoformat(),
        }

        session.add(
            AuditReport(
                submission_id=sub.id,
                total_score=spec["audit_score"],
                status=spec["audit_status"],
                institutional_signoff_ready=False,
            )
        )

        for cat, amount in spec["budget_items"]:
            session.add(
                BudgetLineItem(
                    submission_id=sub.id,
                    category=cat,
                    requested_amount=amount,
                    currency="USD",
                )
            )

        critiques = [
            {
                "section_name": sec_name,
                "status": "COMPLIANT",
                "severity": "GREEN",
                "score": spec["im_score"],
                "identified_weakness": "Minor quantitative clarification recommended.",
                "original_excerpt": sec_text,
                "suggested_rewrite": sec_text,
                "remediation_rationale": "Meets solicitation merit expectations.",
            }
            for sec_name, sec_text in spec["sections"].items()
        ]
        session.add(
            AIReview(
                submission_id=sub.id,
                model_version="gemini-1.5-flash",
                intellectual_merit_score=spec["im_score"],
                broader_impacts_score=spec["bi_score"],
                solicitation_alignment_score=spec["sa_score"],
                budget_feasibility_score=spec["bf_score"],
                overall_composite_score=composite,
                panel_recommendation=AIPanelRecommendation.REVISE_AND_RESUBMIT.value,
                executive_summary=f"Pre-flight SRO evaluation for '{sub.title}'.",
                section_critiques=critiques,
                raw_response={},
            )
        )

        created_counts["submissions"] += 1
        submission_ids.append(sub.id)

    await session.commit()
    return {
        "institution_id": institution.id,
        "institution_name": institution.name,
        "max_indirect_cost_rate": institution.max_indirect_cost_rate,
        "osp_admin_id": osp_admin.id,
        "osp_admin_email": osp_admin.email,
        "submission_ids": submission_ids,
        "created_counts": created_counts,
    }


async def main() -> None:
    await init_db()
    async with AsyncSessionLocal() as session:
        summary = await seed_nsu_institution(session)
    safe_name = summary["institution_name"].encode("ascii", "replace").decode("ascii")
    print(
        f"[GrantLens Seeder] Institution={safe_name} (max F&A={summary['max_indirect_cost_rate']}%), "
        f"OSP Admin={summary['osp_admin_email']}, "
        f"Created={summary['created_counts']}, "
        f"TotalSeededSubmissions={len(summary['submission_ids'])}"
    )


if __name__ == "__main__":
    asyncio.run(main())
