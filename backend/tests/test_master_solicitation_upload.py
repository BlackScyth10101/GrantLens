"""
Integration tests verifying that researchers can EITHER upload their own
solicitation PDF OR pick an Admin-published Master Solicitation template.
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
from sqlalchemy import event, select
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
from models import User, UserRole
from scripts.seed_institution import seed_nsu_institution
from services.chroma_service import (
    ChromaRAGService,
    DeterministicHashEmbeddingFunction,
)
from services.section_cache import section_cache

SAMPLES_DIR = PROJECT_ROOT / "frontend" / "public" / "samples"


@pytest_asyncio.fixture
async def master_choice_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolated async FastAPI + SQLite + ChromaDB environment."""
    section_cache.clear()
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(routes_mod, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setattr(admin_audit_router_mod, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("MOCK_GEMINI_FALLBACK", "true")

    suffix = uuid.uuid4().hex[:8]
    isolated_chroma = ChromaRAGService(
        chroma_client=chromadb.EphemeralClient(),
        collection_name=f"choice_sol_{suffix}",
        rules_collection_name=f"choice_rules_{suffix}",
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
        super_email = os.getenv("SEED_SUPER_ADMIN_EMAIL", "superadmin@grantlens.dev")
        super_password = os.getenv("SEED_SUPER_ADMIN_PASSWORD", "GrantLens_Super_2026!")
        existing_super = (
            await session.execute(select(User).where(User.email == super_email))
        ).scalar_one_or_none()
        if existing_super is None:
            session.add(
                User(
                    email=super_email,
                    hashed_password=get_password_hash(super_password),
                    full_name="Prof. Hasin Anzum Inan (System Super Admin)",
                    institution="GrantLens Central Administration",
                    role=UserRole.SUPER_ADMIN.value,
                    department="Platform Governance",
                    is_active=True,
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
async def test_researcher_can_pick_master_solicitation_or_upload_own_pdf(
    master_choice_env: httpx.AsyncClient,
):
    client = master_choice_env
    sol_pdf = (SAMPLES_DIR / "NSF_24-500_Solicitation_Guidelines.pdf").read_bytes()
    prop_pdf = (SAMPLES_DIR / "NSF_24-500_Compliant_Proposal_Sample.pdf").read_bytes()

    # 1. Super Admin publishes an official Master Solicitation
    admin_login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": os.getenv("SEED_SUPER_ADMIN_EMAIL", "superadmin@grantlens.dev"),
            "password": os.getenv("SEED_SUPER_ADMIN_PASSWORD", "GrantLens_Super_2026!"),
        },
    )
    assert admin_login.status_code == 200, admin_login.text
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    pub_res = await client.post(
        "/api/v1/admin/solicitations/master",
        headers=admin_headers,
        data={
            "title": "NSF 24-500 Master Solicitation",
            "funding_agency": "NSF 24-500 (National Science Foundation)",
            "solicitation_code": "NSF 24-500",
        },
        files={
            "solicitation_file": (
                "NSF_24-500_Solicitation_Guidelines.pdf",
                sol_pdf,
                "application/pdf",
            )
        },
    )
    assert pub_res.status_code == 201, pub_res.text
    master_data = pub_res.json()
    master_id = master_data["solicitation_id"]
    master_pages = master_data["page_count"]

    # 2. Researcher signs in and fetches the published Master Solicitation list
    res_login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "dr.rahman@northsouth.edu",
            "password": "NSU_Faculty_2026!",
        },
    )
    assert res_login.status_code == 200, res_login.text
    res_headers = {"Authorization": f"Bearer {res_login.json()['access_token']}"}

    masters_list = await client.get(
        "/api/v1/admin/solicitations/master",
        headers=res_headers,
    )
    assert masters_list.status_code == 200, masters_list.text
    assert any(m["solicitation_id"] == master_id for m in masters_list.json())

    # 3. Path A: Researcher picks Admin Master Solicitation (no solicitation_file)
    pick_upload = await client.post(
        "/api/v1/submissions/upload",
        headers=res_headers,
        data={
            "title": "Proposal Using Admin Master Rules",
            "funding_agency": "NSF 24-500 (National Science Foundation)",
            "master_solicitation_id": master_id,
        },
        files={
            "proposal_file": (
                "NSF_24-500_Compliant_Proposal_Sample.pdf",
                prop_pdf,
                "application/pdf",
            )
        },
    )
    assert pick_upload.status_code == 202, pick_upload.text
    picked_payload = pick_upload.json()
    assert picked_payload["solicitation_pages"] == master_pages
    picked_sub_id = picked_payload["submission_id"]

    # Linked master solicitation supports downstream AI Audit & Section Scoring
    ai_res = await client.post(
        f"/api/v1/submissions/{picked_sub_id}/ai-audit",
        headers=res_headers,
    )
    assert ai_res.status_code == 200, ai_res.text

    score_res = await client.post(
        f"/api/v1/submissions/{picked_sub_id}/score-sections",
        headers=res_headers,
    )
    assert score_res.status_code == 200, score_res.text

    # 4. Path B: Researcher uploads their own Solicitation PDF directly
    direct_upload = await client.post(
        "/api/v1/submissions/upload",
        headers=res_headers,
        data={
            "title": "Proposal With Custom Solicitation PDF",
            "funding_agency": "Custom Agency Solicitation",
        },
        files={
            "solicitation_file": (
                "NSF_24-500_Solicitation_Guidelines.pdf",
                sol_pdf,
                "application/pdf",
            ),
            "proposal_file": (
                "NSF_24-500_Compliant_Proposal_Sample.pdf",
                prop_pdf,
                "application/pdf",
            ),
        },
    )
    assert direct_upload.status_code == 202, direct_upload.text
    assert direct_upload.json()["solicitation_pages"] == master_pages

    # 5. Error guards: neither supplied -> 400; invalid UUID -> 400; unknown UUID -> 404
    missing_both = await client.post(
        "/api/v1/submissions/upload",
        headers=res_headers,
        data={
            "title": "Missing Solicitation Source",
            "funding_agency": "NSF 24-500",
        },
        files={
            "proposal_file": (
                "NSF_24-500_Compliant_Proposal_Sample.pdf",
                prop_pdf,
                "application/pdf",
            )
        },
    )
    assert missing_both.status_code == 400

    bad_uuid = await client.post(
        "/api/v1/submissions/upload",
        headers=res_headers,
        data={
            "title": "Malformed Master UUID",
            "funding_agency": "NSF 24-500",
            "master_solicitation_id": "not-a-uuid",
        },
        files={
            "proposal_file": (
                "NSF_24-500_Compliant_Proposal_Sample.pdf",
                prop_pdf,
                "application/pdf",
            )
        },
    )
    assert bad_uuid.status_code == 400

    unknown_uuid = await client.post(
        "/api/v1/submissions/upload",
        headers=res_headers,
        data={
            "title": "Unknown Master UUID",
            "funding_agency": "NSF 24-500",
            "master_solicitation_id": str(uuid.uuid4()),
        },
        files={
            "proposal_file": (
                "NSF_24-500_Compliant_Proposal_Sample.pdf",
                prop_pdf,
                "application/pdf",
            )
        },
    )
    assert unknown_uuid.status_code == 404
