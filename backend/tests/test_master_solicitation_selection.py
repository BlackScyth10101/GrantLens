"""
End-to-End Contract Tests: Direct Selection of Admin-Published Master Solicitations.

Verifies that:
1. A SUPER_ADMIN can publish a Master Solicitation via POST /api/v1/admin/solicitations/master.
2. A RESEARCHER can list published solicitations via GET /api/v1/admin/solicitations/master.
3. A RESEARCHER can submit a proposal via POST /api/v1/submissions/upload using ONLY
   `master_solicitation_id` + `proposal_file` (without uploading `solicitation_file`),
   receive full heuristic compliance + budget results (202), and run AI audit (200).
4. An INSTITUTION_ADMIN can view the resulting dossier via
   GET /api/v1/institution/submissions/{id}/dossier with the inherited `solicitation_id`.
5. Missing solicitation input returns 400, unknown `master_solicitation_id` returns 404,
   and uploading a custom `solicitation_file` remains backward compatible (202).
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

import routers.admin_router as admin_router_mod
import routes as routes_mod
from auth import get_password_hash
from database import Base, get_db
from main import app
from models import User, UserRole
from scripts.seed_institution import seed_nsu_institution
from scripts.seed_master_solicitations import seed_default_master_solicitations
from services.chroma_service import (
    ChromaRAGService,
    DeterministicHashEmbeddingFunction,
)
from services.section_cache import section_cache

SAMPLES_DIR = PROJECT_ROOT / "frontend" / "public" / "samples"


@pytest_asyncio.fixture
async def master_select_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolated async FastAPI + SQLite + ChromaDB environment."""
    section_cache.clear()
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(routes_mod, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setattr(admin_router_mod, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("MOCK_GEMINI_FALLBACK", "true")

    suffix = uuid.uuid4().hex[:8]
    isolated_chroma = ChromaRAGService(
        chroma_client=chromadb.EphemeralClient(),
        collection_name=f"master_sol_{suffix}",
        rules_collection_name=f"master_rules_{suffix}",
        embedding_function=DeterministicHashEmbeddingFunction(),
    )
    monkeypatch.setattr(routes_mod, "chroma_rag_service", isolated_chroma)
    monkeypatch.setattr(admin_router_mod, "chroma_rag_service", isolated_chroma)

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
        client._test_ctx = (session_factory, str(upload_dir), isolated_chroma)  # type: ignore[attr-defined]
        yield client

    app.dependency_overrides.clear()
    section_cache.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


async def _login_headers(client: httpx.AsyncClient, email: str, password: str) -> dict[str, str]:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.mark.asyncio
async def test_researcher_selects_admin_master_solicitation_directly(
    master_select_env: httpx.AsyncClient,
):
    client = master_select_env

    admin_headers = await _login_headers(
        client,
        os.getenv("SEED_SUPER_ADMIN_EMAIL", "superadmin@grantlens.dev"),
        os.getenv("SEED_SUPER_ADMIN_PASSWORD", "GrantLens_Super_2026!"),
    )
    researcher_headers = await _login_headers(
        client,
        "dr.rahman@northsouth.edu",
        os.getenv("SEED_FACULTY_PASSWORD", "NSU_Faculty_2026!"),
    )
    osp_headers = await _login_headers(
        client,
        "osp@grantlens.dev",
        os.getenv("SEED_OSP_ADMIN_PASSWORD", "NSU_OSP_Admin_2026!"),
    )

    sol_bytes = (SAMPLES_DIR / "NSF_24-500_Solicitation_Guidelines.pdf").read_bytes()
    prop_bytes = (SAMPLES_DIR / "NSF_24-500_Compliant_Proposal_Sample.pdf").read_bytes()

    # 1. Admin publishes Master Solicitation
    publish_res = await client.post(
        "/api/v1/admin/solicitations/master",
        headers=admin_headers,
        data={
            "title": "NSF 24-500 CISE Core Programs Guidelines",
            "funding_agency": "NSF",
            "solicitation_code": "NSF 24-500",
        },
        files={
            "solicitation_file": (
                "NSF_24-500_Solicitation_Guidelines.pdf",
                sol_bytes,
                "application/pdf",
            )
        },
    )
    assert publish_res.status_code == 201, publish_res.text
    master_id = publish_res.json()["solicitation_id"]

    # 2. Researcher fetches available Admin Master Solicitations
    lib_res = await client.get("/api/v1/admin/solicitations/master", headers=researcher_headers)
    assert lib_res.status_code == 200, lib_res.text
    library = lib_res.json()
    match = next((m for m in library if m["solicitation_id"] == master_id), None)
    assert match is not None
    assert match["solicitation_code"] == "NSF 24-500"
    assert match["page_count"] == 2

    # 3. Researcher submits ONLY master_solicitation_id + proposal_file (no solicitation_file)
    submit_res = await client.post(
        "/api/v1/submissions/upload",
        headers=researcher_headers,
        data={
            "title": "Quantum Error Correction via Admin Master Solicitation",
            "funding_agency": "NSF 24-500 (NSF)",
            "master_solicitation_id": master_id,
        },
        files={
            "proposal_file": (
                "NSF_24-500_Compliant_Proposal_Sample.pdf",
                prop_bytes,
                "application/pdf",
            )
        },
    )
    assert submit_res.status_code == 202, submit_res.text
    upload_data = submit_res.json()
    submission_id = upload_data["submission_id"]
    assert upload_data["solicitation_pages"] == 2
    assert upload_data["proposal_pages"] == 2
    assert float(upload_data["total_budget_extracted"]) == 248500.0
    assert upload_data["audit_score"] == 100.0
    assert upload_data["institutional_signoff_ready"] is True

    # 4. Researcher triggers AI Audit on the master-backed submission
    ai_res = await client.post(
        f"/api/v1/submissions/{submission_id}/ai-audit",
        headers=researcher_headers,
    )
    assert ai_res.status_code == 200, ai_res.text
    ai_data = ai_res.json()
    assert ai_data["submission_id"] == submission_id
    assert len(ai_data["section_critiques"]) >= 1

    # 5. OSP Admin sees the inherited solicitation_id in the live dossier
    dossier_res = await client.get(
        f"/api/v1/institution/submissions/{submission_id}/dossier",
        headers=osp_headers,
    )
    assert dossier_res.status_code == 200, dossier_res.text
    dossier = dossier_res.json()
    assert dossier["solicitation_id"] == "NSF 24-500"
    assert dossier["solicitation_pages"] == 2
    assert float(dossier["total_budget_extracted"]) == 248500.0


@pytest.mark.asyncio
async def test_submission_upload_solicitation_validation_and_backward_compat(
    master_select_env: httpx.AsyncClient,
):
    client = master_select_env
    researcher_headers = await _login_headers(
        client,
        "dr.rahman@northsouth.edu",
        os.getenv("SEED_FACULTY_PASSWORD", "NSU_Faculty_2026!"),
    )

    sol_bytes = (SAMPLES_DIR / "NSF_24-500_Solicitation_Guidelines.pdf").read_bytes()
    prop_bytes = (SAMPLES_DIR / "NSF_24-500_Compliant_Proposal_Sample.pdf").read_bytes()

    # Neither solicitation_file nor master_solicitation_id -> 400
    missing_res = await client.post(
        "/api/v1/submissions/upload",
        headers=researcher_headers,
        data={
            "title": "Missing Solicitation Case",
            "funding_agency": "NSF 24-500",
        },
        files={
            "proposal_file": (
                "NSF_24-500_Compliant_Proposal_Sample.pdf",
                prop_bytes,
                "application/pdf",
            )
        },
    )
    assert missing_res.status_code == 400

    # Unknown master_solicitation_id UUID -> 404
    unknown_id = str(uuid.uuid4())
    not_found_res = await client.post(
        "/api/v1/submissions/upload",
        headers=researcher_headers,
        data={
            "title": "Unknown Master Solicitation Case",
            "funding_agency": "NSF 24-500",
            "master_solicitation_id": unknown_id,
        },
        files={
            "proposal_file": (
                "NSF_24-500_Compliant_Proposal_Sample.pdf",
                prop_bytes,
                "application/pdf",
            )
        },
    )
    assert not_found_res.status_code == 404

    # Custom uploaded solicitation_file remains 100% compatible -> 202
    custom_res = await client.post(
        "/api/v1/submissions/upload",
        headers=researcher_headers,
        data={
            "title": "Custom Solicitation PDF Case",
            "funding_agency": "NSF 24-500 (National Science Foundation)",
        },
        files={
            "solicitation_file": (
                "NSF_24-500_Solicitation_Guidelines.pdf",
                sol_bytes,
                "application/pdf",
            ),
            "proposal_file": (
                "NSF_24-500_Compliant_Proposal_Sample.pdf",
                prop_bytes,
                "application/pdf",
            ),
        },
    )
    assert custom_res.status_code == 202, custom_res.text
    assert custom_res.json()["solicitation_pages"] == 2


@pytest.mark.asyncio
async def test_seed_default_master_solicitations_populates_all_four_agencies(
    master_select_env: httpx.AsyncClient,
):
    """Idempotent startup seeding populates NSF, NIH R01, DOE ECRP, and Horizon Europe."""
    client = master_select_env
    session_factory, upload_dir, isolated_chroma = client._test_ctx  # type: ignore[attr-defined]

    async with session_factory() as session:
        first_run = await seed_default_master_solicitations(
            session, upload_dir=upload_dir, chroma_service=isolated_chroma
        )
    assert first_run["seeded"] == 4
    assert first_run["total_masters"] == 4

    async with session_factory() as session:
        second_run = await seed_default_master_solicitations(
            session, upload_dir=upload_dir, chroma_service=isolated_chroma
        )
    assert second_run["seeded"] == 0
    assert second_run["total_masters"] == 4

    researcher_headers = await _login_headers(
        client,
        "dr.rahman@northsouth.edu",
        os.getenv("SEED_FACULTY_PASSWORD", "NSU_Faculty_2026!"),
    )
    lib_res = await client.get("/api/v1/admin/solicitations/master", headers=researcher_headers)
    assert lib_res.status_code == 200, lib_res.text
    items = lib_res.json()
    codes = {m["solicitation_code"] for m in items}
    assert codes == {
        "NSF 24-500",
        "NIH PA-25-301",
        "DOE DE-FOA-0003450",
        "HORIZON-CL4-2026",
    }
    assert all(m["page_count"] == 2 for m in items)

    prop_bytes = (SAMPLES_DIR / "NSF_24-500_Compliant_Proposal_Sample.pdf").read_bytes()
    for code, label in (
        ("NIH PA-25-301", "NIH R01 Research Project Grant"),
        ("DOE DE-FOA-0003450", "DOE Early Career Research Program"),
    ):
        master = next(m for m in items if m["solicitation_code"] == code)
        up_res = await client.post(
            "/api/v1/submissions/upload",
            headers=researcher_headers,
            data={
                "title": f"Test Submission for {code}",
                "funding_agency": label,
                "master_solicitation_id": master["solicitation_id"],
            },
            files={
                "proposal_file": (
                    "NSF_24-500_Compliant_Proposal_Sample.pdf",
                    prop_bytes,
                    "application/pdf",
                )
            },
        )
        assert up_res.status_code == 202, up_res.text
        assert up_res.json()["solicitation_pages"] == 2
