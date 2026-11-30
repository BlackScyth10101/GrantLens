"""
Automated Integration & Unit Tests for GrantLens Week 5 Deliverables:
- Multi-Tenant University Isolation (Institution A vs Institution B)
- RBAC Role Enforcement (`require_role("INSTITUTION_ADMIN")`)
- OSP Proposal Approval State Machine (`DRAFT -> SUBMITTED_TO_OSP -> INSTITUTION_APPROVED | REVISION_REQUIRED`)
- Stateful AI Rewrite Persistence & Granular SHA-256 Section Cache Invalidation
- Idempotent Async Institution Seeder (`seed_institution.py`)
"""

import os
import sys
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

# Ensure backend/ is importable whether pytest runs from repo root or backend/
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from auth import create_access_token, get_password_hash
from database import Base, get_db
from main import app
from models import (
    AIPanelRecommendation,
    AIReview,
    AuditReport,
    AuditStatus,
    BudgetLineItem,
    Document,
    DocumentType,
    GrantSubmission,
    Institution,
    InstitutionalReview,
    InvalidStatusTransitionError,
    SubmissionStatus,
    User,
    UserRole,
)
from scripts.seed_institution import (
    NSU_INSTITUTION_NAME,
    OSP_ADMIN_EMAIL,
    seed_nsu_institution,
)
from services.section_cache import build_section_cache_key, section_cache


@pytest_asyncio.fixture
async def api_env():
    """Provide an isolated async HTTP client + in-memory SQLite session factory."""
    section_cache.clear()
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_sqlite_fks(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    async def _override_get_db():
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = _override_get_db

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as client:
        yield client, session_factory

    app.dependency_overrides.clear()
    section_cache.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


def _auth_header(user: User) -> dict[str, str]:
    token = create_access_token(
        {
            "sub": str(user.id),
            "email": user.email,
            "role": user.role,
            "institution_id": str(user.institution_id) if user.institution_id else None,
        }
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_multi_tenant_isolation_between_universities(api_env):
    """
    University A's INSTITUTION_ADMIN must view and act ONLY on University A's
    submissions and never read or decide on University B's submissions.
    """
    client, session_factory = api_env

    async with session_factory() as session:
        univ_a = Institution(
            name="University Alpha",
            domain="alpha.edu",
            max_indirect_cost_rate=52.0,
        )
        univ_b = Institution(
            name="University Beta",
            domain="beta.edu",
            max_indirect_cost_rate=46.0,
        )
        session.add_all([univ_a, univ_b])
        await session.flush()

        admin_a = User(
            email="osp@alpha.edu",
            hashed_password=get_password_hash("AdminAlpha123!"),
            full_name="Alpha OSP Officer",
            institution=univ_a.name,
            institution_id=univ_a.id,
            role=UserRole.INSTITUTION_ADMIN.value,
        )
        admin_b = User(
            email="osp@beta.edu",
            hashed_password=get_password_hash("AdminBeta123!"),
            full_name="Beta OSP Officer",
            institution=univ_b.name,
            institution_id=univ_b.id,
            role=UserRole.INSTITUTION_ADMIN.value,
        )
        researcher_a = User(
            email="pi@alpha.edu",
            hashed_password=get_password_hash("ResearcherA123!"),
            full_name="Dr. Alice Alpha",
            institution=univ_a.name,
            institution_id=univ_a.id,
            role=UserRole.RESEARCHER.value,
        )
        researcher_b = User(
            email="pi@beta.edu",
            hashed_password=get_password_hash("ResearcherB123!"),
            full_name="Dr. Bob Beta",
            institution=univ_b.name,
            institution_id=univ_b.id,
            role=UserRole.RESEARCHER.value,
        )
        session.add_all([admin_a, admin_b, researcher_a, researcher_b])
        await session.flush()

        sub_a_osp = GrantSubmission(
            user_id=researcher_a.id,
            institution_id=univ_a.id,
            title="Alpha Quantum Photonic Network",
            funding_agency="NSF 24-500",
            solicitation_id="NSF-24-500",
            status=SubmissionStatus.SUBMITTED_TO_OSP.value,
        )
        sub_a_draft = GrantSubmission(
            user_id=researcher_a.id,
            institution_id=univ_a.id,
            title="Alpha Draft Proposal",
            funding_agency="NIH R01",
            solicitation_id="NIH-R01",
            status=SubmissionStatus.DRAFT.value,
        )
        sub_b_osp = GrantSubmission(
            user_id=researcher_b.id,
            institution_id=univ_b.id,
            title="Beta Confidential Cryo-EM Facility",
            funding_agency="DOE SC-2026",
            solicitation_id="DOE-SC-2026",
            status=SubmissionStatus.SUBMITTED_TO_OSP.value,
        )
        session.add_all([sub_a_osp, sub_a_draft, sub_b_osp])
        await session.commit()

    # 1. Admin A sees ONLY Alpha submissions
    res_a = await client.get(
        "/api/v1/institution/submissions",
        headers=_auth_header(admin_a),
    )
    assert res_a.status_code == 200
    body_a = res_a.json()
    assert body_a["institution_id"] == str(univ_a.id)
    assert body_a["total_count"] == 2
    returned_titles_a = {item["title"] for item in body_a["submissions"]}
    assert returned_titles_a == {
        "Alpha Quantum Photonic Network",
        "Alpha Draft Proposal",
    }
    assert "Beta Confidential Cryo-EM Facility" not in returned_titles_a

    # Status query filter still enforces tenant boundary
    res_a_filtered = await client.get(
        "/api/v1/institution/submissions?status=SUBMITTED_TO_OSP",
        headers=_auth_header(admin_a),
    )
    assert res_a_filtered.status_code == 200
    assert res_a_filtered.json()["total_count"] == 1
    assert res_a_filtered.json()["submissions"][0]["id"] == str(sub_a_osp.id)

    # 2. Admin B sees ONLY Beta submission
    res_b = await client.get(
        "/api/v1/institution/submissions",
        headers=_auth_header(admin_b),
    )
    assert res_b.status_code == 200
    assert res_b.json()["total_count"] == 1
    assert res_b.json()["submissions"][0]["id"] == str(sub_b_osp.id)

    # 3. Cross-tenant decision attempt by Admin A on University B's grant fails (404)
    cross_res = await client.post(
        f"/api/v1/institution/submissions/{sub_b_osp.id}/decision",
        headers=_auth_header(admin_a),
        json={
            "decision": "APPROVED",
            "osp_comments": "Cross-tenant attempt should be blocked.",
            "fa_rate_verified": True,
        },
    )
    assert cross_res.status_code == 404

    async with session_factory() as verify_session:
        b_row = await verify_session.get(GrantSubmission, sub_b_osp.id)
        assert b_row is not None
        assert b_row.status == SubmissionStatus.SUBMITTED_TO_OSP.value
        rev_count = await verify_session.scalar(
            select(func.count(InstitutionalReview.id)).where(
                InstitutionalReview.submission_id == sub_b_osp.id
            )
        )
        assert rev_count == 0


@pytest.mark.asyncio
async def test_rbac_role_protection_on_institution_endpoints(api_env):
    """Ensure require_role('INSTITUTION_ADMIN') rejects unauthenticated, RESEARCHER, SUPER_ADMIN, and unbound admins."""
    client, session_factory = api_env

    async with session_factory() as session:
        inst = Institution(name="RBAC Univ", domain="rbac.edu")
        session.add(inst)
        await session.flush()

        researcher = User(
            email="faculty@rbac.edu",
            hashed_password=get_password_hash("Pass1234!"),
            full_name="Faculty Researcher",
            institution=inst.name,
            institution_id=inst.id,
            role=UserRole.RESEARCHER.value,
        )
        super_admin = User(
            email="root@grantlens.dev",
            hashed_password=get_password_hash("Pass1234!"),
            full_name="Platform Super Admin",
            institution="GrantLens Core",
            institution_id=None,
            role=UserRole.SUPER_ADMIN.value,
        )
        unbound_admin = User(
            email="unbound_osp@rbac.edu",
            hashed_password=get_password_hash("Pass1234!"),
            full_name="Unbound OSP",
            institution="Unknown",
            institution_id=None,
            role=UserRole.INSTITUTION_ADMIN.value,
        )
        session.add_all([researcher, super_admin, unbound_admin])
        await session.flush()

        sub = GrantSubmission(
            user_id=researcher.id,
            institution_id=inst.id,
            title="RBAC Guarded Proposal",
            funding_agency="NSF 24-500",
            status=SubmissionStatus.SUBMITTED_TO_OSP.value,
        )
        session.add(sub)
        await session.commit()

    # Unauthenticated -> 401
    unauth = await client.get("/api/v1/institution/submissions")
    assert unauth.status_code == 401

    # RESEARCHER -> 403
    res_researcher_list = await client.get(
        "/api/v1/institution/submissions",
        headers=_auth_header(researcher),
    )
    assert res_researcher_list.status_code == 403

    res_researcher_decision = await client.post(
        f"/api/v1/institution/submissions/{sub.id}/decision",
        headers=_auth_header(researcher),
        json={
            "decision": "APPROVED",
            "osp_comments": "Self-approval attempt",
            "fa_rate_verified": True,
        },
    )
    assert res_researcher_decision.status_code == 403

    # SUPER_ADMIN (not INSTITUTION_ADMIN) -> 403
    res_super = await client.get(
        "/api/v1/institution/submissions",
        headers=_auth_header(super_admin),
    )
    assert res_super.status_code == 403

    # Unbound INSTITUTION_ADMIN (institution_id is None) -> 403
    res_unbound = await client.get(
        "/api/v1/institution/submissions",
        headers=_auth_header(unbound_admin),
    )
    assert res_unbound.status_code == 403


@pytest.mark.asyncio
async def test_submission_lifecycle_state_machine_and_osp_decision(api_env):
    """
    Verify valid and invalid GrantSubmission lifecycle transitions across both
    REST endpoints and direct ORM validation.
    """
    client, session_factory = api_env

    async with session_factory() as session:
        inst = Institution(
            name="State Machine University",
            domain="smu.edu",
            max_indirect_cost_rate=52.0,
        )
        session.add(inst)
        await session.flush()

        researcher = User(
            email="pi@smu.edu",
            hashed_password=get_password_hash("Researcher123!"),
            full_name="Dr. Sam Researcher",
            institution=inst.name,
            institution_id=inst.id,
            role=UserRole.RESEARCHER.value,
        )
        osp_admin = User(
            email="osp@smu.edu",
            hashed_password=get_password_hash("Admin123!"),
            full_name="SMU OSP Officer",
            institution=inst.name,
            institution_id=inst.id,
            role=UserRole.INSTITUTION_ADMIN.value,
        )
        session.add_all([researcher, osp_admin])
        await session.flush()

        sub = GrantSubmission(
            user_id=researcher.id,
            institution_id=inst.id,
            title="Adaptive Distributed Ledger Auditing",
            funding_agency="NSF 24-500",
            solicitation_id="NSF-24-500",
            status=SubmissionStatus.DRAFT.value,
            section_texts={"Broader Impacts": "We will share findings locally."},
        )
        session.add(sub)
        await session.flush()

        session.add(
            AuditReport(
                submission_id=sub.id,
                total_score=95.0,
                status=AuditStatus.PASSED,
                institutional_signoff_ready=False,
            )
        )
        session.add(
            BudgetLineItem(
                submission_id=sub.id,
                category="Personnel",
                requested_amount=Decimal("250000.00"),
                currency="USD",
            )
        )
        session.add(
            AIReview(
                submission_id=sub.id,
                intellectual_merit_score=88.0,
                broader_impacts_score=74.0,
                solicitation_alignment_score=90.0,
                budget_feasibility_score=84.0,
                overall_composite_score=84.0,
                panel_recommendation=AIPanelRecommendation.REVISE_AND_RESUBMIT.value,
                executive_summary="Solid methodology; expand Broader Impacts.",
                section_critiques=[],
                raw_response={},
            )
        )
        await session.commit()

    # Direct ORM validation blocks DRAFT -> INSTITUTION_APPROVED
    with pytest.raises(InvalidStatusTransitionError):
        sub.status = SubmissionStatus.INSTITUTION_APPROVED.value

    # API blocks OSP decision while still DRAFT -> 409 Conflict
    premature_decision = await client.post(
        f"/api/v1/institution/submissions/{sub.id}/decision",
        headers=_auth_header(osp_admin),
        json={
            "decision": "APPROVED",
            "osp_comments": "Cannot approve before submission to OSP.",
            "fa_rate_verified": True,
        },
    )
    assert premature_decision.status_code == 409

    # DRAFT -> SUBMITTED_TO_OSP (with F&A rate above 52% cap to verify Executive Brief flags)
    submit_res = await client.post(
        f"/api/v1/submissions/{sub.id}/submit-to-osp",
        headers=_auth_header(researcher),
        json={
            "indirect_cost_rate": 56.0,
            "researcher_notes": "Initial draft submission for OSP review.",
        },
    )
    assert submit_res.status_code == 200
    submit_data = submit_res.json()
    assert submit_data["status"] == "SUBMITTED_TO_OSP"
    brief = submit_data["osp_executive_brief"]
    assert brief["fa_rate_compliant"] is False
    assert brief["total_requested_budget"] == 250000.0
    assert any("56.00%" in flag for flag in brief["risk_flags"])

    # Double submit-to-osp -> 409 Conflict
    double_submit = await client.post(
        f"/api/v1/submissions/{sub.id}/submit-to-osp",
        headers=_auth_header(researcher),
    )
    assert double_submit.status_code == 409

    # Rewrite blocked while frozen in SUBMITTED_TO_OSP -> 409 Conflict
    locked_rewrite = await client.patch(
        f"/api/v1/submissions/{sub.id}/apply-rewrite",
        headers=_auth_header(researcher),
        json={
            "section_name": "Broader Impacts",
            "rewritten_text": "Attempted edit while frozen.",
        },
    )
    assert locked_rewrite.status_code == 409

    # SUBMITTED_TO_OSP -> REVISION_REQUIRED
    rev_res = await client.post(
        f"/api/v1/institution/submissions/{sub.id}/decision",
        headers=_auth_header(osp_admin),
        json={
            "decision": "REVISION_REQUIRED",
            "osp_comments": "Please reduce indirect cost rate to <= 52%.",
            "fa_rate_verified": False,
        },
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["status"] == "REVISION_REQUIRED"
    assert rev_res.json()["review"]["decision"] == "REVISION_REQUIRED"
    assert rev_res.json()["review"]["fa_rate_verified"] is False

    # Researcher can apply rewrite in REVISION_REQUIRED, then resubmit
    rewrite_ok = await client.patch(
        f"/api/v1/submissions/{sub.id}/apply-rewrite",
        headers=_auth_header(researcher),
        json={
            "section_name": "Broader Impacts",
            "rewritten_text": (
                "We partner with 12 regional high schools over 36 months to train 45 STEM teachers "
                "and publish open curriculum benchmarks with permanent Zenodo DOIs."
            ),
        },
    )
    assert rewrite_ok.status_code == 200

    resubmit_res = await client.post(
        f"/api/v1/submissions/{sub.id}/submit-to-osp",
        headers=_auth_header(researcher),
        json={"indirect_cost_rate": 50.0},
    )
    assert resubmit_res.status_code == 200
    assert resubmit_res.json()["status"] == "SUBMITTED_TO_OSP"
    assert resubmit_res.json()["osp_executive_brief"]["fa_rate_compliant"] is True

    # SUBMITTED_TO_OSP -> INSTITUTION_APPROVED
    approve_res = await client.post(
        f"/api/v1/institution/submissions/{sub.id}/decision",
        headers=_auth_header(osp_admin),
        json={
            "decision": "APPROVED",
            "osp_comments": "F&A rate 50% verified compliant. Institutional sign-off granted.",
            "fa_rate_verified": True,
        },
    )
    assert approve_res.status_code == 200
    approve_data = approve_res.json()
    assert approve_data["status"] == "INSTITUTION_APPROVED"
    assert approve_data["review"]["decision"] == "APPROVED"
    assert approve_data["review"]["fa_rate_verified"] is True
    assert approve_data["review"]["reviewer_id"] == str(osp_admin.id)

    # Terminal state rejects subsequent transitions
    terminal_decision = await client.post(
        f"/api/v1/institution/submissions/{sub.id}/decision",
        headers=_auth_header(osp_admin),
        json={
            "decision": "REVISION_REQUIRED",
            "osp_comments": "Post-approval change attempt.",
            "fa_rate_verified": True,
        },
    )
    assert terminal_decision.status_code == 409

    terminal_resubmit = await client.post(
        f"/api/v1/submissions/{sub.id}/submit-to-osp",
        headers=_auth_header(researcher),
    )
    assert terminal_resubmit.status_code == 409

    async with session_factory() as verify_session:
        db_sub = await verify_session.get(GrantSubmission, sub.id)
        assert db_sub is not None
        assert db_sub.status == SubmissionStatus.INSTITUTION_APPROVED.value
        audit_row = (
            await verify_session.execute(
                select(AuditReport).where(AuditReport.submission_id == sub.id)
            )
        ).scalar_one()
        assert audit_row.institutional_signoff_ready is True


@pytest.mark.asyncio
async def test_apply_rewrite_persists_text_invalidates_only_target_section_cache_and_recalculates_score(
    api_env,
):
    """
    Verify PATCH /api/v1/submissions/{id}/apply-rewrite persists rewritten text,
    invalidates ONLY that section's SHA-256 cache key (leaving other sections untouched),
    and returns the recalculated composite score.
    """
    client, session_factory = api_env

    solicitation_id = "NSF-24-500"
    old_bi_text = (
        "We will share our findings with local schools and present at regional conferences."
    )
    dmp_text = (
        "All spectroscopic datasets will be deposited in Zenodo under CC-BY 4.0 with DOIs."
    )
    new_bi_text = (
        "We establish a formal partnership with the Regional STEM K-12 Alliance to co-develop "
        "2 annual quantum curriculum workshops over 36 months, directly training 60 educators "
        "and 1,800 underrepresented high school students with quantitative milestone metrics "
        "archived in an open repository with permanent DOIs."
    )

    async with session_factory() as session:
        inst = Institution(name="Cache Test Univ", domain="cache.edu")
        session.add(inst)
        await session.flush()

        researcher = User(
            email="pi@cache.edu",
            hashed_password=get_password_hash("CachePass123!"),
            full_name="Dr. Cache Tester",
            institution=inst.name,
            institution_id=inst.id,
            role=UserRole.RESEARCHER.value,
        )
        session.add(researcher)
        await session.flush()

        sub = GrantSubmission(
            user_id=researcher.id,
            institution_id=inst.id,
            title="Fault-Tolerant Quantum Sensing",
            funding_agency="NSF 24-500",
            solicitation_id=solicitation_id,
            status=SubmissionStatus.DRAFT.value,
            section_texts={
                "Broader Impacts": old_bi_text,
                "Data Management Plan": dmp_text,
            },
        )
        session.add(sub)
        await session.flush()

        session.add(
            Document(
                submission_id=sub.id,
                doc_type=DocumentType.DRAFT_PROPOSAL,
                file_path="/tmp/mock_proposal.pdf",
                file_hash="a" * 64,
                page_count=12,
                extracted_metadata={"section_texts": dict(sub.section_texts)},
            )
        )
        session.add(
            AIReview(
                submission_id=sub.id,
                intellectual_merit_score=89.0,
                broader_impacts_score=71.5,
                solicitation_alignment_score=92.0,
                budget_feasibility_score=81.5,
                overall_composite_score=83.5,
                panel_recommendation=AIPanelRecommendation.REVISE_AND_RESUBMIT.value,
                executive_summary="Broader Impacts lacks quantifiable milestones.",
                section_critiques=[
                    {
                        "section_name": "Broader Impacts",
                        "status": "NEEDS_IMPROVEMENT",
                        "severity": "YELLOW",
                        "score": 71.5,
                        "identified_weakness": "Unquantified educational claims.",
                        "original_excerpt": old_bi_text,
                        "suggested_rewrite": new_bi_text,
                        "remediation_rationale": "Adds verifiable partners and metrics.",
                    },
                    {
                        "section_name": "Data Management Plan",
                        "status": "COMPLIANT",
                        "severity": "GREEN",
                        "score": 92.0,
                        "identified_weakness": "None.",
                        "original_excerpt": dmp_text,
                        "suggested_rewrite": dmp_text,
                        "remediation_rationale": "Meets FAIR standards.",
                    },
                ],
                raw_response={},
            )
        )
        await session.commit()

    # Pre-populate granular SHA-256 section cache for BOTH sections
    bi_entry = section_cache.set(
        solicitation_id=solicitation_id,
        section_name="Broader Impacts",
        section_text=old_bi_text,
        evaluation={"score": 71.5},
    )
    dmp_entry = section_cache.set(
        solicitation_id=solicitation_id,
        section_name="Data Management Plan",
        section_text=dmp_text,
        evaluation={"score": 92.0},
    )
    expected_old_bi_key = build_section_cache_key(
        solicitation_id, "Broader Impacts", old_bi_text
    )
    expected_dmp_key = build_section_cache_key(
        solicitation_id, "Data Management Plan", dmp_text
    )
    assert bi_entry.cache_key == expected_old_bi_key
    assert dmp_entry.cache_key == expected_dmp_key
    assert section_cache.has_key(expected_old_bi_key)
    assert section_cache.has_key(expected_dmp_key)

    # Apply accepted AI rewrite to Broader Impacts
    res = await client.patch(
        f"/api/v1/submissions/{sub.id}/apply-rewrite",
        headers=_auth_header(researcher),
        json={
            "section_name": "Broader Impacts",
            "rewritten_text": new_bi_text,
        },
    )
    assert res.status_code == 200
    data = res.json()

    expected_new_bi_key = build_section_cache_key(
        solicitation_id, "Broader Impacts", new_bi_text
    )
    assert data["previous_cache_key"] == expected_old_bi_key
    assert expected_old_bi_key in data["invalidated_cache_keys"]
    assert data["new_cache_key"] == expected_new_bi_key
    assert data["persisted_text"] == new_bi_text
    assert data["previous_composite_score"] == 83.5
    assert data["recalculated_composite_score"] > 83.5
    assert data["rubric_scores"]["broader_impacts"] > 71.5

    # Verify ONLY the target section cache key was invalidated; DMP stays untouched
    assert not section_cache.has_key(expected_old_bi_key)
    assert section_cache.has_key(expected_new_bi_key)
    assert section_cache.has_key(expected_dmp_key)
    surviving_dmp = section_cache.get_by_key(expected_dmp_key)
    assert surviving_dmp is not None
    assert surviving_dmp.created_at == dmp_entry.created_at

    # Verify persisted DB state in fresh session
    async with session_factory() as verify_session:
        db_sub = await verify_session.get(GrantSubmission, sub.id)
        assert db_sub is not None
        assert db_sub.section_texts["Broader Impacts"] == new_bi_text
        assert db_sub.section_texts["Data Management Plan"] == dmp_text

        db_doc = (
            await verify_session.execute(
                select(Document).where(Document.submission_id == sub.id)
            )
        ).scalar_one()
        assert db_doc.extracted_metadata["section_texts"]["Broader Impacts"] == new_bi_text

        db_review = (
            await verify_session.execute(
                select(AIReview).where(AIReview.submission_id == sub.id)
            )
        ).scalar_one()
        assert db_review.overall_composite_score == data["recalculated_composite_score"]
        assert db_review.broader_impacts_score == data["section_score"]


@pytest.mark.asyncio
async def test_seed_institution_is_idempotent_and_osp_can_login_and_list(api_env):
    """
    Verify seed_nsu_institution creates NSU (52.0% F&A), osp@grantlens.dev, and
    2 SUBMITTED_TO_OSP faculty submissions idempotently across repeated invocations.
    """
    client, session_factory = api_env

    async with session_factory() as session:
        first_run = await seed_nsu_institution(session)
    assert first_run["created_counts"] == {
        "institutions": 1,
        "users": 3,
        "submissions": 2,
    }

    async with session_factory() as session:
        second_run = await seed_nsu_institution(session)
    assert second_run["created_counts"] == {
        "institutions": 0,
        "users": 0,
        "submissions": 0,
    }
    assert second_run["institution_id"] == first_run["institution_id"]
    assert second_run["submission_ids"] == first_run["submission_ids"]

    async with session_factory() as verify_session:
        inst_count = await verify_session.scalar(select(func.count(Institution.id)))
        assert inst_count == 1

        inst = (await verify_session.execute(select(Institution))).scalar_one()
        assert inst.name == NSU_INSTITUTION_NAME
        assert inst.max_indirect_cost_rate == 52.0

        osp_user = (
            await verify_session.execute(
                select(User).where(User.email == OSP_ADMIN_EMAIL)
            )
        ).scalar_one()
        assert osp_user.role == UserRole.INSTITUTION_ADMIN.value
        assert osp_user.institution_id == inst.id

        subs = (
            await verify_session.execute(select(GrantSubmission))
        ).scalars().all()
        assert len(subs) == 2
        assert all(s.status == SubmissionStatus.SUBMITTED_TO_OSP.value for s in subs)

    # Verify osp@grantlens.dev can log in and query GET /api/v1/institution/submissions
    osp_password = os.getenv("SEED_OSP_ADMIN_PASSWORD", "NSU_OSP_Admin_2026!")
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": OSP_ADMIN_EMAIL, "password": osp_password},
    )
    assert login_res.status_code == 200
    login_data = login_res.json()
    assert login_data["user"]["role"] == "INSTITUTION_ADMIN"
    assert login_data["user"]["institution_id"] == str(inst.id)

    queue_res = await client.get(
        "/api/v1/institution/submissions",
        headers={"Authorization": f"Bearer {login_data['access_token']}"},
    )
    assert queue_res.status_code == 200
    queue_data = queue_res.json()
    assert queue_data["institution_name"] == NSU_INSTITUTION_NAME
    assert queue_data["max_indirect_cost_rate"] == 52.0
    assert queue_data["total_count"] == 2
