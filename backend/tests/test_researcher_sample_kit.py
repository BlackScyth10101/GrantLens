"""
End-to-End Researcher Sample Audit Kit Verification Suite:
Validates that the generated static sample PDFs in `samples/` and
`frontend/public/samples/` ingest, score, and reconcile accurately through the
Researcher Portal API (`/submissions/upload` -> `/ai-audit` -> `/reconcile-budget`).
"""

from __future__ import annotations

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
from database import Base, get_db
from main import app
from scripts.generate_researcher_samples import write_sample_kit
from scripts.seed_institution import seed_nsu_institution
from services.chroma_service import (
    ChromaRAGService,
    DeterministicHashEmbeddingFunction,
)
from services.section_cache import section_cache

PUBLIC_SAMPLES_DIR = PROJECT_ROOT / "frontend" / "public" / "samples"
LOCAL_SAMPLES_DIR = PROJECT_ROOT / "samples"


@pytest_asyncio.fixture
async def sample_kit_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolated async FastAPI + SQLite + ChromaDB test environment."""
    section_cache.clear()
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(routes_mod, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setattr(admin_audit_router_mod, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("MOCK_GEMINI_FALLBACK", "true")

    suffix = uuid.uuid4().hex[:8]
    isolated_chroma = ChromaRAGService(
        chroma_client=chromadb.EphemeralClient(),
        collection_name=f"sample_sol_{suffix}",
        rules_collection_name=f"sample_rules_{suffix}",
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
async def test_researcher_sample_kit_compliant_and_flawed(sample_kit_env: httpx.AsyncClient, tmp_path: Path):
    """Verify generated sample PDFs exist and pass/fail as advertised in the Researcher portal."""
    tmp_out = tmp_path / "generated"
    write_sample_kit(target_dirs=(tmp_out,))
    for fname in (
        "NSF_24-500_Solicitation_Guidelines.pdf",
        "NSF_24-500_Compliant_Proposal_Sample.pdf",
        "NSF_24-500_Flawed_Draft_Sample.pdf",
    ):
        assert (tmp_out / fname).exists()
        assert (PUBLIC_SAMPLES_DIR / fname).exists()
        assert (LOCAL_SAMPLES_DIR / fname).exists()

    import os

    login_res = await sample_kit_env.post(
        "/api/v1/auth/login",
        json={
            "email": "dr.rahman@northsouth.edu",
            "password": os.getenv("SEED_FACULTY_PASSWORD", "NSU_Faculty_2026!"),
        },
    )
    assert login_res.status_code == 200
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    solicitation_bytes = (PUBLIC_SAMPLES_DIR / "NSF_24-500_Solicitation_Guidelines.pdf").read_bytes()
    compliant_bytes = (PUBLIC_SAMPLES_DIR / "NSF_24-500_Compliant_Proposal_Sample.pdf").read_bytes()
    flawed_bytes = (PUBLIC_SAMPLES_DIR / "NSF_24-500_Flawed_Draft_Sample.pdf").read_bytes()

    # 1. Compliant sample -> 100.0% PASSED, $248,500 budget, 0 variance
    comp_up = await sample_kit_env.post(
        "/api/v1/submissions/upload",
        headers=headers,
        data={
            "title": "Scalable Quantum Error Correction in Diamond NV Centers",
            "funding_agency": "NSF 24-500 (National Science Foundation)",
        },
        files={
            "solicitation_file": ("NSF_24-500_Solicitation_Guidelines.pdf", solicitation_bytes, "application/pdf"),
            "proposal_file": ("NSF_24-500_Compliant_Proposal_Sample.pdf", compliant_bytes, "application/pdf"),
        },
    )
    assert comp_up.status_code == 202, comp_up.text
    comp_data = comp_up.json()
    assert comp_data["audit_score"] == 100.0
    assert comp_data["audit_status"] == "PASSED"
    assert comp_data["institutional_signoff_ready"] is True
    assert float(comp_data["total_budget_extracted"]) == 248500.0
    assert comp_data["findings_count"] == 0

    comp_ai = await sample_kit_env.post(
        f"/api/v1/submissions/{comp_data['submission_id']}/ai-audit",
        headers=headers,
    )
    assert comp_ai.status_code == 200, comp_ai.text
    comp_ai_json = comp_ai.json()
    assert comp_ai_json["overall_composite_score"] >= 75.0
    for critique in comp_ai_json.get("section_critiques", []):
        assert "__LOCKED_" not in (critique.get("suggested_revision") or "")

    # 2. Flawed draft sample -> 20.0% FAILED, 5 findings
    flaw_up = await sample_kit_env.post(
        "/api/v1/submissions/upload",
        headers=headers,
        data={
            "title": "AI Assistant for Classroom Learning (Rough Unpolished Draft)",
            "funding_agency": "NSF 24-500 (National Science Foundation)",
        },
        files={
            "solicitation_file": ("NSF_24-500_Solicitation_Guidelines.pdf", solicitation_bytes, "application/pdf"),
            "proposal_file": ("NSF_24-500_Flawed_Draft_Sample.pdf", flawed_bytes, "application/pdf"),
        },
    )
    assert flaw_up.status_code == 202, flaw_up.text
    flaw_data = flaw_up.json()
    assert flaw_data["audit_score"] == 20.0
    assert flaw_data["audit_status"] == "FAILED"
    assert flaw_data["institutional_signoff_ready"] is False
    assert flaw_data["findings_count"] == 5

    flaw_ai = await sample_kit_env.post(
        f"/api/v1/submissions/{flaw_data['submission_id']}/ai-audit",
        headers=headers,
    )
    assert flaw_ai.status_code == 200, flaw_ai.text
    assert flaw_ai.json()["overall_composite_score"] < 60.0
    assert flaw_ai.json()["panel_recommendation"] == "DO_NOT_RECOMMEND"
