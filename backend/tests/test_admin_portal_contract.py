"""
Admin Portal Contract Tests:
Verifies the exact API request/response schemas consumed by AdminPortal.jsx:
- GET /api/v1/admin/users returns `user_id` (not `id`)
- PATCH /api/v1/admin/users/{user_id} updates `is_active` and `role`, while
  `/admin/users/undefined` fails validation with 422
- POST /api/v1/admin/solicitations/master expects `solicitation_file` &
  `funding_agency` (201, real page_count & chroma_chunks_indexed) and rejects
  legacy `file`/`agency` fields (422)
- GET /api/v1/admin/solicitations/master & /api/v1/admin/telemetry return
  matching live inventory and KPI fields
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
async def admin_contract_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolated async FastAPI + SQLite + ChromaDB test environment for Admin Portal."""
    section_cache.clear()
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(routes_mod, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setattr(admin_audit_router_mod, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("MOCK_GEMINI_FALLBACK", "true")

    suffix = uuid.uuid4().hex[:8]
    isolated_chroma = ChromaRAGService(
        chroma_client=chromadb.EphemeralClient(),
        collection_name=f"admin_sol_{suffix}",
        rules_collection_name=f"admin_rules_{suffix}",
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
async def test_admin_portal_user_upload_and_telemetry_contract(
    admin_contract_env: httpx.AsyncClient,
):
    """Verify user_id schema, user PATCH, master solicitation upload fields, and telemetry keys."""
    client = admin_contract_env

    login_res = await client.post(
        "/api/v1/auth/login",
        json={
            "email": os.getenv("SEED_SUPER_ADMIN_EMAIL", "superadmin@grantlens.dev"),
            "password": os.getenv("SEED_SUPER_ADMIN_PASSWORD", "GrantLens_Super_2026!"),
        },
    )
    assert login_res.status_code == 200, login_res.text
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    # 1. GET /api/v1/admin/users exposes `user_id` and not `id`
    users_res = await client.get("/api/v1/admin/users", headers=headers)
    assert users_res.status_code == 200, users_res.text
    rows = users_res.json()
    assert len(rows) >= 4
    for row in rows:
        assert "user_id" in row and row["user_id"]
        assert "id" not in row

    chowdhury = next(r for r in rows if r["email"] == "dr.chowdhury@northsouth.edu")
    chowdhury_id = chowdhury["user_id"]

    # 2. PATCH /api/v1/admin/users/{user_id} succeeds; `/undefined` fails 422
    toggle_res = await client.patch(
        f"/api/v1/admin/users/{chowdhury_id}",
        headers=headers,
        json={"is_active": False},
    )
    assert toggle_res.status_code == 200, toggle_res.text
    assert toggle_res.json()["is_active"] is False

    role_res = await client.patch(
        f"/api/v1/admin/users/{chowdhury_id}",
        headers=headers,
        json={"role": "INSTITUTION_ADMIN"},
    )
    assert role_res.status_code == 200, role_res.text
    assert role_res.json()["role"] == "INSTITUTION_ADMIN"

    bad_patch = await client.patch(
        "/api/v1/admin/users/undefined",
        headers=headers,
        json={"is_active": False},
    )
    assert bad_patch.status_code == 422

    # 3. POST /api/v1/admin/solicitations/master accepts `solicitation_file` & `funding_agency`
    sol_bytes = (SAMPLES_DIR / "NSF_24-500_Solicitation_Guidelines.pdf").read_bytes()
    upload_ok = await client.post(
        "/api/v1/admin/solicitations/master",
        headers=headers,
        data={
            "title": "NSF 24-500 Program Solicitation Guidelines",
            "funding_agency": "NSF 24-500",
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
    assert upload_ok.status_code == 201, upload_ok.text
    uploaded = upload_ok.json()
    assert uploaded["page_count"] == 2
    assert uploaded["chroma_chunks_indexed"] >= 1
    new_sol_id = uploaded["solicitation_id"]

    # Legacy `file`/`agency` field names fail 422
    upload_bad = await client.post(
        "/api/v1/admin/solicitations/master",
        headers=headers,
        data={
            "title": "NSF 24-500 Program Solicitation Guidelines",
            "agency": "NSF",
            "solicitation_code": "NSF 24-500",
        },
        files={
            "file": (
                "NSF_24-500_Solicitation_Guidelines.pdf",
                sol_bytes,
                "application/pdf",
            )
        },
    )
    assert upload_bad.status_code == 422

    # 4. GET /api/v1/admin/solicitations/master includes the new solicitation_id
    list_res = await client.get("/api/v1/admin/solicitations/master", headers=headers)
    assert list_res.status_code == 200, list_res.text
    assert any(item["solicitation_id"] == new_sol_id for item in list_res.json())

    # 5. GET /api/v1/admin/telemetry returns expected live metric keys
    tel_res = await client.get("/api/v1/admin/telemetry", headers=headers)
    assert tel_res.status_code == 200, tel_res.text
    tel = tel_res.json()
    for key in (
        "chroma_chunks_indexed",
        "cache_hit_rate_pct",
        "avg_gemini_latency_ms",
        "total_tokens_used",
        "master_solicitations_count",
    ):
        assert key in tel
    assert tel["master_solicitations_count"] >= 1
