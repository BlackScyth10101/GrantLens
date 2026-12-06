"""
OSP Draft Reviewer Dashboard & Cross-Tenant Isolation Tests:
Verifies that:
1. Same-institution OSP officer (`INSTITUTION_ADMIN`) can fetch `/dossier` and
   execute/read `/ai-audit` on every faculty submission including `DRAFT`s.
2. External institution admins are strictly denied (`404`) from viewing another
   university's drafts or dossiers.
"""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

import chromadb
import httpx
import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import routers.admin_and_audit as admin_audit_router_mod
import routes as routes_mod
from auth import get_password_hash
from database import Base, get_db
from main import app
from models import Institution, User, UserRole
from scripts.seed_institution import seed_nsu_institution
from services.chroma_service import (
    ChromaRAGService,
    DeterministicHashEmbeddingFunction,
)
from services.section_cache import section_cache

SAMPLES_DIR = PROJECT_ROOT / "frontend" / "public" / "samples"


@pytest_asyncio.fixture
async def osp_dossier_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolated async FastAPI + SQLite environment for OSP dossier testing."""
    section_cache.clear()
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(routes_mod, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setattr(admin_audit_router_mod, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("MOCK_GEMINI_FALLBACK", "true")

    suffix = uuid.uuid4().hex[:8]
    isolated_chroma = ChromaRAGService(
        chroma_client=chromadb.EphemeralClient(),
        collection_name=f"osp_sol_{suffix}",
        rules_collection_name=f"osp_rules_{suffix}",
        embedding_function=DeterministicHashEmbeddingFunction(),
    )
    monkeypatch.setattr(routes_mod, "chroma_rag_service", isolated_chroma)
    monkeypatch.setattr(admin_audit_router_mod, "chroma_rag_service", isolated_chroma)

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

    async with session_factory() as session:
        await seed_nsu_institution(session)
        other_inst = Institution(
            name="Other Research University",
            domain="other.edu",
            max_indirect_cost_rate=50.0,
        )
        session.add(other_inst)
        await session.flush()
        session.add(
            User(
                email="osp@other.edu",
                hashed_password=get_password_hash("OtherOSP_2026!"),
                full_name="Other OSP Officer",
                institution=other_inst.name,
                institution_id=other_inst.id,
                role=UserRole.INSTITUTION_ADMIN.value,
            )
        )
        await session.commit()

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
        yield client

    app.dependency_overrides.clear()
    section_cache.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.mark.asyncio
async def test_osp_can_view_draft_reviewer_dossier_and_run_ai_audit(
    osp_dossier_env: httpx.AsyncClient,
):
    """OSP officer can inspect every draft's full Reviewer Dashboard dossier and run AI audit."""
    client = osp_dossier_env

    # 1. Researcher uploads a DRAFT proposal (without running AI review yet)
    res_login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "dr.rahman@northsouth.edu",
            "password": os.getenv("SEED_FACULTY_PASSWORD", "NSU_Faculty_2026!"),
        },
    )
    assert res_login.status_code == 200
    res_headers = {"Authorization": f"Bearer {res_login.json()['access_token']}"}

    sol_bytes = (SAMPLES_DIR / "NSF_24-500_Solicitation_Guidelines.pdf").read_bytes()
    prop_bytes = (SAMPLES_DIR / "NSF_24-500_Compliant_Proposal_Sample.pdf").read_bytes()

    up_res = await client.post(
        "/api/v1/submissions/upload",
        headers=res_headers,
        data={
            "title": "Draft For OSP Reviewer Dashboard",
            "funding_agency": "NSF 24-500",
        },
        files={
            "solicitation_file": ("sol.pdf", sol_bytes, "application/pdf"),
            "proposal_file": ("prop.pdf", prop_bytes, "application/pdf"),
        },
    )
    assert up_res.status_code == 202
    draft_id = up_res.json()["submission_id"]

    # 2. Same-institution OSP officer logs in and lists all submissions (including DRAFT)
    osp_login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "osp@grantlens.dev",
            "password": os.getenv("SEED_OSP_ADMIN_PASSWORD", "NSU_OSP_Admin_2026!"),
        },
    )
    assert osp_login.status_code == 200
    osp_headers = {"Authorization": f"Bearer {osp_login.json()['access_token']}"}

    queue_res = await client.get("/api/v1/institution/submissions", headers=osp_headers)
    assert queue_res.status_code == 200
    draft_items = [s for s in queue_res.json()["submissions"] if s["id"] == draft_id]
    assert len(draft_items) == 1
    assert draft_items[0]["status"] == "DRAFT"

    # 3. Same-institution OSP officer opens the draft's full Reviewer Dashboard dossier
    dossier_res = await client.get(
        f"/api/v1/institution/submissions/{draft_id}/dossier",
        headers=osp_headers,
    )
    assert dossier_res.status_code == 200, dossier_res.text
    dossier = dossier_res.json()
    assert dossier["status"] == "DRAFT"
    assert dossier["audit_score"] == 100.0
    assert dossier["pi_name"] == "Dr. Tariq Rahman"
    assert len(dossier["budget_items"]) == 5
    assert dossier["budget_reconciliation"]["delta_amount"] == 0.0
    assert dossier["document_metadata"]["extracted_text_by_page"]
    assert dossier["ai_review"] is None

    # 4. OSP officer runs AI audit directly on that unscored draft -> 200 OK
    ai_res = await client.post(
        f"/api/v1/submissions/{draft_id}/ai-audit",
        headers=osp_headers,
    )
    assert ai_res.status_code == 200, ai_res.text
    assert ai_res.json()["overall_composite_score"] >= 75.0

    # Dossier now reflects persisted AI review
    dossier_after = await client.get(
        f"/api/v1/institution/submissions/{draft_id}/dossier",
        headers=osp_headers,
    )
    assert dossier_after.status_code == 200
    assert dossier_after.json()["ai_review"] is not None

    # 5. Cross-tenant OSP officer is strictly blocked from both dossier & ai-audit -> 404
    other_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "osp@other.edu", "password": "OtherOSP_2026!"},
    )
    assert other_login.status_code == 200
    other_headers = {"Authorization": f"Bearer {other_login.json()['access_token']}"}

    assert (
        await client.get(
            f"/api/v1/institution/submissions/{draft_id}/dossier",
            headers=other_headers,
        )
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/submissions/{draft_id}/ai-audit",
            headers=other_headers,
        )
    ).status_code == 404
