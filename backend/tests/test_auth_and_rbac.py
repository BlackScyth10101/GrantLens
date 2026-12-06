"""
Comprehensive Authentication, Login, JWT Claims & RBAC Isolation Tests.

Tests every GrantLens user login path:
- Seeded RESEARCHER faculty logins (dr.rahman@northsouth.edu, dr.chowdhury@northsouth.edu)
- Seeded INSTITUTION_ADMIN OSP login (osp@grantlens.dev)
- Seeded SUPER_ADMIN login (superadmin@grantlens.dev)
- New researcher self-registration + immediate login
- Negative login checks (wrong password, unknown email, deactivated user)
- Cross-role RBAC endpoint isolation after login
- Capstone Demo Session switcher endpoints
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx
import jwt
import pytest
import pytest_asyncio
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from auth import ALGORITHM, SECRET_KEY, get_password_hash
from database import Base, get_db
from main import app
from models import User, UserRole
from scripts.seed_institution import OSP_ADMIN_EMAIL, seed_nsu_institution


@pytest_asyncio.fixture
async def login_env(monkeypatch: pytest.MonkeyPatch):
    """Isolated async client and in-memory SQLite DB seeded with all role accounts."""
    monkeypatch.setenv("ENABLE_CAPSTONE_DEMO", "true")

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

    # Seed NSU institution, OSP admin, 2 researchers, plus default SUPER_ADMIN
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
        yield client, session_factory

    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("email", "password", "expected_role"),
    [
        (
            "dr.rahman@northsouth.edu",
            os.getenv("SEED_FACULTY_PASSWORD", "NSU_Faculty_2026!"),
            "RESEARCHER",
        ),
        (
            "dr.chowdhury@northsouth.edu",
            os.getenv("SEED_FACULTY_PASSWORD", "NSU_Faculty_2026!"),
            "RESEARCHER",
        ),
        (
            OSP_ADMIN_EMAIL,
            os.getenv("SEED_OSP_ADMIN_PASSWORD", "NSU_OSP_Admin_2026!"),
            "INSTITUTION_ADMIN",
        ),
        (
            os.getenv("SEED_SUPER_ADMIN_EMAIL", "superadmin@grantlens.dev"),
            os.getenv("SEED_SUPER_ADMIN_PASSWORD", "GrantLens_Super_2026!"),
            "SUPER_ADMIN",
        ),
    ],
)
async def test_all_seeded_role_logins_and_me_verification(
    login_env, email: str, password: str, expected_role: str
):
    """Every seeded account signs in cleanly, receives valid JWTs, and passes /auth/me."""
    client, _ = login_env

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_res.status_code == 200, f"{email} login failed: {login_res.text}"
    body = login_res.json()

    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["user"]["email"] == email
    assert body["user"]["role"] == expected_role

    decoded = jwt.decode(body["access_token"], SECRET_KEY, algorithms=[ALGORITHM])
    assert decoded["email"] == email
    assert decoded["role"] == expected_role
    assert decoded["type"] == "access"

    me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me_res.status_code == 200, me_res.text
    assert me_res.json()["email"] == email
    assert me_res.json()["role"] == expected_role


@pytest.mark.asyncio
async def test_register_and_login_new_researcher(login_env):
    """Registering a new researcher auto-links matching institution domain and enables login."""
    client, _ = login_env

    reg_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "new.faculty@northsouth.edu",
            "password": "StrongPassword_2026!",
            "full_name": "Dr. Arif Hossain",
            "institution": "North South University",
            "department": "Computer Science",
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    reg_body = reg_res.json()
    assert reg_body["role"] == "RESEARCHER"
    assert reg_body["institution_id"] is not None

    login_res = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "new.faculty@northsouth.edu",
            "password": "StrongPassword_2026!",
        },
    )
    assert login_res.status_code == 200, login_res.text
    token = login_res.json()["access_token"]

    me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["full_name"] == "Dr. Arif Hossain"
    assert me_res.json()["role"] == "RESEARCHER"


@pytest.mark.asyncio
async def test_login_failure_cases_and_deactivated_user(login_env):
    """Wrong passwords, unknown emails, and deactivated users are cleanly rejected."""
    client, session_factory = login_env

    bad_pw_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "dr.rahman@northsouth.edu", "password": "IncorrectPassword!"},
    )
    assert bad_pw_res.status_code == 401

    unknown_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@northsouth.edu", "password": "NSU_Faculty_2026!"},
    )
    assert unknown_res.status_code == 401

    # Obtain valid token then deactivate user
    ok_res = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "dr.chowdhury@northsouth.edu",
            "password": os.getenv("SEED_FACULTY_PASSWORD", "NSU_Faculty_2026!"),
        },
    )
    assert ok_res.status_code == 200
    token = ok_res.json()["access_token"]

    async with session_factory() as session:
        user = (
            await session.execute(
                select(User).where(User.email == "dr.chowdhury@northsouth.edu")
            )
        ).scalar_one()
        user.is_active = False
        await session.commit()

    me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_res.status_code == 401


@pytest.mark.asyncio
async def test_strict_rbac_endpoints_per_logged_in_role(login_env):
    """Each logged-in role accesses only its permitted portal APIs and gets 403 elsewhere."""
    client, _ = login_env

    async def _token_for(email: str, password: str) -> dict[str, str]:
        res = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        assert res.status_code == 200, res.text
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    r_headers = await _token_for(
        "dr.rahman@northsouth.edu",
        os.getenv("SEED_FACULTY_PASSWORD", "NSU_Faculty_2026!"),
    )
    osp_headers = await _token_for(
        OSP_ADMIN_EMAIL,
        os.getenv("SEED_OSP_ADMIN_PASSWORD", "NSU_OSP_Admin_2026!"),
    )
    super_headers = await _token_for(
        os.getenv("SEED_SUPER_ADMIN_EMAIL", "superadmin@grantlens.dev"),
        os.getenv("SEED_SUPER_ADMIN_PASSWORD", "GrantLens_Super_2026!"),
    )

    # RESEARCHER: allowed on /submissions/me, blocked on OSP & Super Admin endpoints
    assert (await client.get("/api/v1/submissions/me", headers=r_headers)).status_code == 200
    assert (await client.get("/api/v1/institution/submissions", headers=r_headers)).status_code == 403
    assert (await client.get("/api/v1/admin/users", headers=r_headers)).status_code == 403
    assert (await client.get("/api/v1/admin/telemetry", headers=r_headers)).status_code == 403

    # INSTITUTION_ADMIN: allowed on /institution/submissions, blocked on Super Admin endpoints
    assert (await client.get("/api/v1/institution/submissions", headers=osp_headers)).status_code == 200
    assert (await client.get("/api/v1/admin/users", headers=osp_headers)).status_code == 403
    assert (await client.get("/api/v1/admin/telemetry", headers=osp_headers)).status_code == 403

    # SUPER_ADMIN: allowed on /admin/users & /admin/telemetry, blocked on tenant OSP queue
    assert (await client.get("/api/v1/admin/users", headers=super_headers)).status_code == 200
    assert (await client.get("/api/v1/admin/telemetry", headers=super_headers)).status_code == 200
    assert (await client.get("/api/v1/institution/submissions", headers=super_headers)).status_code == 403


@pytest.mark.asyncio
async def test_demo_session_switch_all_roles(login_env):
    """POST /api/v1/auth/demo-session issues valid tokens for all 3 RBAC roles."""
    client, _ = login_env

    for role, expected_view in [
        ("RESEARCHER", "portal"),
        ("INSTITUTION_ADMIN", "institution"),
        ("SUPER_ADMIN", "admin"),
    ]:
        res = await client.post("/api/v1/auth/demo-session", json={"role": role})
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["user"]["role"] == role
        assert data["recommended_view"] == expected_view
        me_res = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {data['access_token']}"},
        )
        assert me_res.status_code == 200
        assert me_res.json()["role"] == role
