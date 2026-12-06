"""
GrantLens Master End-to-End Acceptance Test Suite (CSE299 Capstone Final Finish).

Exercises the complete unified GrantLens lifecycle in sequence:
1. Super Admin publishes master solicitation PDF to ChromaDB vector store.
2. Researcher uploads compliant draft + tabular budget, executes calibrated
   0-100 section scoring, runs deterministic budget reconciliation ($0.00 variance),
   generates a citation-locked context-preserving AI rewrite, and persists it.
3. Researcher submits proposal to University OSP.
4. Institution Admin verifies F&A rate within university cap and approves.
5. Official Compliance Certificate & Audit Dossier is exported (JSON, HTML, PDF)
   with a valid, tamper-evident SHA-256 verification hash.
"""

from __future__ import annotations

import os
import re
import sys
import unicodedata
import uuid
from decimal import Decimal
from pathlib import Path
from typing import List, Tuple

import chromadb
import httpx
import pymupdf as fitz
import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import routers.admin_and_audit as admin_audit_router_mod
import routes as routes_mod
from auth import get_password_hash
from database import Base, get_db
from main import app
from models import Institution, User, UserRole
from services.certificate_exporter import verify_certificate_sha256
from services.chroma_service import (
    ChromaRAGService,
    DeterministicHashEmbeddingFunction,
)
from services.section_cache import section_cache


def _build_master_solicitation_pdf() -> bytes:
    """Create a realistic multi-page NSF 24-500 solicitation guideline PDF."""
    doc = fitz.open()

    page1 = doc.new_page(width=612, height=792)
    p1_lines = [
        ("NSF 24-500 Master Program Solicitation Guidelines", 14),
        ("Section I. Program Description & Intellectual Merit Criteria", 12),
        (
            "All proposals submitted to NSF 24-500 must present a concise Abstract "
            "and Specific Aims supported by peer-reviewed citations and verifiable "
            "quantitative performance benchmarks.",
            11,
        ),
        ("Section II. Research Methodology & Reproducibility", 12),
        (
            "Applicants must detail experimental protocols, statistical validation plans, "
            "and latency or accuracy targets under realistic operational loads.",
            11,
        ),
    ]
    y = 76.0
    for text, size in p1_lines:
        rect = fitz.Rect(72, y, 540, y + 60)
        page1.insert_textbox(rect, text, fontsize=size, fontname="helv")
        y += 66.0

    page2 = doc.new_page(width=612, height=792)
    p2_lines = [
        ("Section III. Broader Impacts & STEM Workforce Development", 12),
        (
            "Proposals must specify measurable STEM training cohorts, institutional "
            "partnerships, and open-science dataset dissemination with Zenodo DOIs.",
            11,
        ),
        ("Section IV. Budget Justification & Indirect Cost (F&A) Compliance", 12),
        (
            "Tabular budget totals must reconcile to $0.00 variance against the written "
            "Budget Justification narrative. Indirect costs (F&A) may not exceed the "
            "university's federally negotiated rate ceiling.",
            11,
        ),
    ]
    y = 76.0
    for text, size in p2_lines:
        rect = fitz.Rect(72, y, 540, y + 65)
        page2.insert_textbox(rect, text, fontsize=size, fontname="helv")
        y += 72.0

    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _build_compliant_proposal_pdf(
    budget_rows: List[Tuple[str, str, str]],
) -> bytes:
    """
    Create a compliant proposal PDF (>= 0.75in margins, >= 10pt font) containing
    all 5 canonical sections, References, locked citations/metrics, narrative
    dollar statements, and a crisp pdfplumber-extractable vector budget table.
    """
    doc = fitz.open()

    # Page 1: Title, Abstract, Specific Aims, Research Methodology
    p1 = doc.new_page(width=612, height=792)
    p1_blocks = [
        ("Federated Quantum-Resilient Telemetry for Coastal Sensor Grids", 13.5, 42),
        ("Abstract", 12, 22),
        (
            "Coastal flood early-warning grids require fault-tolerant edge inference under "
            "strict privacy guarantees [1, 2]. Building on transformer telemetry models "
            "(Vaswani et al., 2017), our architecture achieves 94.5% detection recall at "
            "120 ms edge latency across 45 solar-powered river stations while preserving "
            "exact compliance with NSF 24-500 guidelines.",
            10.5,
            82,
        ),
        ("Specific Aims", 12, 22),
        (
            "Aim 1 deploys 45 low-power hydrological edge nodes achieving 96.2% uptime "
            "and 120 ms inference latency [1]. Aim 2 validates differentially private "
            "federated aggregation across 14,200 historical flood episodes with a "
            "targeted false-alarm reduction of 38% (Smith & Patel, 2023).",
            10.5,
            78,
        ),
        ("Research Methodology", 12, 22),
        (
            "Our protocol combines quantization-aware federated graph neural networks "
            "with ML-KEM-768 post-quantum transport security [2, 3]. Experimental "
            "benchmarks evaluate 94.5% precision across 36 months of field telemetry, "
            "publishing reproducible evaluation artifacts and open source checkpoints.",
            10.5,
            78,
        ),
    ]
    y = 76.0
    for text, size, height in p1_blocks:
        p1.insert_textbox(
            fitz.Rect(72, y, 540, y + height),
            text,
            fontsize=size,
            fontname="helv",
        )
        y += height + 8.0

    # Page 2: Broader Impacts, Budget Justification narrative, References
    p2 = doc.new_page(width=612, height=792)
    p2_blocks = [
        ("Broader Impacts", 12, 22),
        (
            "Over 36 months, this initiative establishes an undergraduate STEM fellowship "
            "cohort training 40 engineering students at North South University [4]. All "
            "curated flood datasets and curriculum modules will be archived with FAIR "
            "Zenodo DOIs and open licenses for municipal water agencies.",
            10.5,
            72,
        ),
        ("Budget Justification", 12, 22),
        (
            "The total requested funding across all direct and indirect categories is "
            "$310,000.00 over three years. Personnel - PI Salary requires $120,000.00 "
            "to support two months of summer effort per year. Graduate Research Assistants "
            "require $80,000.00 for two doctoral fellows conducting telemetry modeling. "
            "Field Sensor Equipment requires $50,000.00 to procure and calibrate 45 "
            "weatherproof hydrological gateways. Indirect Costs F&A (48.5%) total "
            "$60,000.00 in strict compliance with the 52.0% university overhead cap.",
            10.5,
            135,
        ),
        ("References", 12, 22),
        (
            "[1] Rahman et al. (2024) Edge Flood Telemetry.\n"
            "[2] Vaswani et al. (2017) Attention Is All You Need.\n"
            "[3] NIST FIPS 203 ML-KEM Standard.\n"
            "[4] NSU STEM Workforce Partnership Report (2025).",
            10.5,
            84,
        ),
    ]
    y = 76.0
    for text, size, height in p2_blocks:
        p2.insert_textbox(
            fitz.Rect(72, y, 540, y + height),
            text,
            fontsize=size,
            fontname="helv",
        )
        y += height + 8.0

    # Page 3: Vector-bordered budget table for pdfplumber extraction
    p3 = doc.new_page(width=612, height=792)
    p3.insert_textbox(
        fitz.Rect(72, 74, 540, 102),
        "Tabular Budget Summary",
        fontsize=12,
        fontname="helv",
    )

    col_x = [72.0, 320.0, 440.0, 540.0]
    row_h = 28.0
    start_y = 112.0

    all_rows = [("Budget Category", "Requested Amount", "Currency")] + budget_rows
    for r_idx, row in enumerate(all_rows):
        top = start_y + r_idx * row_h
        bottom = top + row_h
        for c_idx, cell_val in enumerate(row):
            cell_rect = fitz.Rect(col_x[c_idx], top, col_x[c_idx + 1], bottom)
            p3.draw_rect(cell_rect, color=(0.15, 0.2, 0.3), width=0.8)
            p3.insert_text(
                fitz.Point(col_x[c_idx] + 6.0, top + 18.0),
                cell_val,
                fontsize=10.5,
                fontname="helv",
            )

    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


@pytest_asyncio.fixture
async def e2e_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """
    Isolated end-to-end test fixture with in-memory SQLite, temporary file storage,
    and an isolated ChromaDB EphemeralClient backed by deterministic hashing embeddings.
    """
    section_cache.clear()

    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(routes_mod, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setattr(admin_audit_router_mod, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("MOCK_GEMINI_FALLBACK", "true")
    monkeypatch.setenv("ENABLE_CAPSTONE_DEMO", "true")

    suffix = uuid.uuid4().hex[:8]
    isolated_chroma = ChromaRAGService(
        chroma_client=chromadb.EphemeralClient(),
        collection_name=f"solicitations_master_{suffix}",
        rules_collection_name=f"solicitation_rules_{suffix}",
        embedding_function=DeterministicHashEmbeddingFunction(),
    )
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
        yield client, session_factory, isolated_chroma

    app.dependency_overrides.clear()
    section_cache.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


async def _login_user(
    client: httpx.AsyncClient, email: str, password: str
) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_complete_grantlens_master_lifecycle_e2e(e2e_env):
    """
    Full 5-stage capstone acceptance suite:
    (1) Super Admin publishes master solicitation to ChromaDB.
    (2) Researcher uploads draft + budget, runs 0-100 section scoring &
        budget reconciliation ($0.00 variance), applies citation-locked AI rewrite.
    (3) Researcher submits to university OSP.
    (4) Institution Admin verifies F&A rate and approves.
    (5) Official Compliance Certificate is exported with valid SHA-256 hash.
    """
    client, session_factory, chroma_svc = e2e_env

    # Seed University Tenant & 3 Role Accounts
    async with session_factory() as session:
        nsu = Institution(
            name="North South University — Office of Sponsored Projects",
            domain="northsouth.edu",
            max_indirect_cost_rate=52.0,
        )
        session.add(nsu)
        await session.flush()

        super_admin = User(
            email="superadmin@grantlens.dev",
            hashed_password=get_password_hash("SuperPass_2026!"),
            full_name="Prof. Hasin Anzum Inan",
            institution=nsu.name,
            institution_id=nsu.id,
            role=UserRole.SUPER_ADMIN.value,
            department="Platform Governance",
        )
        researcher = User(
            email="dr.rahman@northsouth.edu",
            hashed_password=get_password_hash("ResearchPass_2026!"),
            full_name="Dr. Tariq Rahman",
            institution=nsu.name,
            institution_id=nsu.id,
            role=UserRole.RESEARCHER.value,
            department="Electrical & Computer Engineering",
        )
        osp_admin = User(
            email="osp@grantlens.dev",
            hashed_password=get_password_hash("OspPass_2026!"),
            full_name="Dr. Tazreen Alam (OSP Officer)",
            institution=nsu.name,
            institution_id=nsu.id,
            role=UserRole.INSTITUTION_ADMIN.value,
            department="Office of Sponsored Projects",
        )
        session.add_all([super_admin, researcher, osp_admin])
        await session.commit()

    super_headers = await _login_user(client, "superadmin@grantlens.dev", "SuperPass_2026!")
    researcher_headers = await _login_user(client, "dr.rahman@northsouth.edu", "ResearchPass_2026!")
    osp_headers = await _login_user(client, "osp@grantlens.dev", "OspPass_2026!")

    # ------------------------------------------------------------------
    # STAGE 1: Super Admin publishes master solicitation to ChromaDB
    # ------------------------------------------------------------------
    solicitation_pdf = _build_master_solicitation_pdf()

    # Non-super-admin must be blocked (RBAC 403)
    forbidden_res = await client.post(
        "/api/v1/admin/solicitations/master",
        headers=researcher_headers,
        data={"title": "Unauthorized Call", "funding_agency": "NSF 24-500"},
        files={
            "solicitation_file": ("nsf_master.pdf", solicitation_pdf, "application/pdf")
        },
    )
    assert forbidden_res.status_code == 403

    publish_res = await client.post(
        "/api/v1/admin/solicitations/master",
        headers=super_headers,
        data={
            "title": "NSF 24-500 CISE Core Program Guidelines",
            "funding_agency": "NSF 24-500",
            "solicitation_code": "NSF-24-500",
        },
        files={
            "solicitation_file": ("nsf_24_500_master.pdf", solicitation_pdf, "application/pdf")
        },
    )
    assert publish_res.status_code == 201, publish_res.text
    pub_data = publish_res.json()
    assert pub_data["is_master_template"] is True
    assert pub_data["chroma_chunks_indexed"] >= 2
    assert chroma_svc.get_chunk_count() >= 2

    # Confirm ChromaDB RAG query retrieves indexed solicitation citations
    rag_res = await client.post(
        "/api/v1/rag/query",
        headers=researcher_headers,
        json={
            "solicitation_id": pub_data["solicitation_id"],
            "question": "What are the Broader Impacts and budget variance rules?",
            "top_k": 3,
        },
    )
    assert rag_res.status_code == 200, rag_res.text
    rag_data = rag_res.json()
    assert len(rag_data["citations"]) >= 1

    # ------------------------------------------------------------------
    # STAGE 2: Researcher uploads draft + budget, scores 0-100, reconciles
    #          budget ($0.00 variance), and applies citation-locked rewrite
    # ------------------------------------------------------------------
    proposal_title = "Federated Quantum-Resilient Telemetry for Coastal Sensor Grids"
    proposal_pdf = _build_compliant_proposal_pdf(
        budget_rows=[
            ("Personnel - PI Salary", "$120,000.00", "USD"),
            ("Graduate Research Assistants", "$80,000.00", "USD"),
            ("Field Sensor Equipment", "$50,000.00", "USD"),
            ("Indirect Costs F&A (48.5%)", "$60,000.00", "USD"),
            ("Total Requested Budget", "$310,000.00", "USD"),
        ]
    )

    upload_res = await client.post(
        "/api/v1/submissions/upload",
        headers=researcher_headers,
        data={
            "title": proposal_title,
            "funding_agency": "NSF 24-500",
        },
        files={
            "solicitation_file": ("nsf_24_500.pdf", solicitation_pdf, "application/pdf"),
            "proposal_file": ("coastal_proposal.pdf", proposal_pdf, "application/pdf"),
        },
    )
    assert upload_res.status_code == 202, upload_res.text
    upload_data = upload_res.json()
    submission_id = upload_data["submission_id"]
    assert upload_data["audit_status"] == "PASSED"
    assert Decimal(str(upload_data["total_budget_extracted"])) == Decimal("310000.00")

    # 2A. Calibrated 0-100 section scoring grounded in ChromaDB rules
    score_res = await client.post(
        f"/api/v1/submissions/{submission_id}/score-sections",
        headers=researcher_headers,
    )
    assert score_res.status_code == 200, score_res.text
    score_data = score_res.json()
    assert 0.0 <= score_data["overall_score"] <= 100.0
    assert len(score_data["sections"]) == 5
    for sec in score_data["sections"]:
        assert 0.0 <= sec["score"] <= 100.0
        assert sec["present"] is True
        assert len(sec["retrieved_rules"]) >= 1

    # 2B. Budget-to-Narrative Reconciliation ($0.00 Variance)
    reconcile_res = await client.post(
        f"/api/v1/submissions/{submission_id}/reconcile-budget",
        headers=researcher_headers,
    )
    assert reconcile_res.status_code == 200, reconcile_res.text
    reconcile_data = reconcile_res.json()
    assert reconcile_data["status"] == "PASSED"
    assert Decimal(str(reconcile_data["total_tabular_amount"])) == Decimal("310000.00")
    assert Decimal(str(reconcile_data["delta_amount"])) == Decimal("0.00")
    assert reconcile_data["discrepancies_count"] == 0
    assert "$0.00 variance" in reconcile_data["executive_summary"].lower()

    # 2C. Citation-locked Context-Preserving AI Rewrite + Apply Rewrite
    original_abstract = (
        "In order to improve coastal flood early-warning grids, it is important to note "
        "that edge inference requires fault-tolerant models [1, 2]. Building on "
        "transformer telemetry architectures (Vaswani et al., 2017), our prototype "
        "currently achieves 94.5% detection recall at 120 ms edge latency across 45 "
        "river stations while maintaining full compliance with NSF 24-500 guidelines."
    )
    rewrite_res = await client.post(
        f"/api/v1/submissions/{submission_id}/context-rewrite",
        headers=researcher_headers,
        json={
            "section_name": "Abstract",
            "original_text": original_abstract,
            "weakness_context": "Tighten prose conciseness while locking citations and telemetry metrics.",
            "target_trim_pct": -15.0,
            "lock_citations": True,
        },
    )
    assert rewrite_res.status_code == 200, rewrite_res.text
    rw_data = rewrite_res.json()
    assert rw_data["citations_intact"] is True
    assert rw_data["metrics_intact"] is True
    assert rw_data["verification_passed"] is True
    assert "[1, 2]" in rw_data["rewritten_text"]
    assert "Vaswani et al., 2017" in rw_data["rewritten_text"]
    assert "94.5%" in rw_data["rewritten_text"]

    apply_res = await client.patch(
        f"/api/v1/submissions/{submission_id}/apply-rewrite",
        headers=researcher_headers,
        json={
            "section_name": "Abstract",
            "original_text": original_abstract,
            "rewritten_text": rw_data["rewritten_text"],
            "solicitation_id": "NSF-24-500",
        },
    )
    assert apply_res.status_code == 200, apply_res.text
    apply_data = apply_res.json()
    assert apply_data["persisted_text"] == rw_data["rewritten_text"]
    assert apply_data["new_cache_key"] != apply_data["previous_cache_key"]
    assert 0.0 <= apply_data["recalculated_composite_score"] <= 100.0

    # ------------------------------------------------------------------
    # STAGE 3: Researcher submits proposal to University OSP
    # ------------------------------------------------------------------
    submit_osp_res = await client.post(
        f"/api/v1/submissions/{submission_id}/submit-to-osp",
        headers=researcher_headers,
        json={
            "indirect_cost_rate": 48.5,
            "researcher_notes": "All 5 sections scored and budget reconciled at $0.00 variance.",
        },
    )
    assert submit_osp_res.status_code == 200, submit_osp_res.text
    osp_sub_data = submit_osp_res.json()
    assert osp_sub_data["status"] == "SUBMITTED_TO_OSP"
    assert osp_sub_data["osp_executive_brief"]["fa_rate_compliant"] is True

    # ------------------------------------------------------------------
    # STAGE 4: Institution Admin verifies F&A rate and approves
    # ------------------------------------------------------------------
    queue_res = await client.get(
        "/api/v1/institution/submissions",
        headers=osp_headers,
    )
    assert queue_res.status_code == 200, queue_res.text
    queue_ids = [item["id"] for item in queue_res.json()["submissions"]]
    assert submission_id in queue_ids

    decision_res = await client.post(
        f"/api/v1/institution/submissions/{submission_id}/decision",
        headers=osp_headers,
        json={
            "decision": "APPROVED",
            "fa_rate_verified": True,
            "osp_comments": (
                "F&A rate 48.5% verified within NSU 52.0% ceiling and $0.00 budget "
                "variance confirmed. Cleared for NSF FastLane submission."
            ),
        },
    )
    assert decision_res.status_code == 200, decision_res.text
    dec_data = decision_res.json()
    assert dec_data["status"] == "INSTITUTION_APPROVED"
    assert dec_data["review"]["fa_rate_verified"] is True

    # ------------------------------------------------------------------
    # STAGE 5: Export Official Compliance Certificate & Verify SHA-256 Hash
    # ------------------------------------------------------------------
    cert_json_res = await client.get(
        f"/api/v1/submissions/{submission_id}/export-certificate",
        headers=researcher_headers,
    )
    assert cert_json_res.status_code == 200, cert_json_res.text
    cert_json = cert_json_res.json()

    cert_hash = cert_json["verification_hash"]
    assert re.fullmatch(r"[0-9a-f]{64}", cert_hash)
    assert cert_json_res.headers.get("x-certificate-sha256") == cert_hash
    assert verify_certificate_sha256(cert_json["canonical_digest_payload"], cert_hash) is True

    # Tamper detection check
    tampered_payload = dict(cert_json["canonical_digest_payload"])
    tampered_payload["composite_sro_score"] = 99.99
    assert verify_certificate_sha256(tampered_payload, cert_hash) is False

    # Verify all required dossier sections in JSON
    assert cert_json["proposal_metadata"]["title"] == proposal_title
    assert cert_json["proposal_metadata"]["principal_investigator"] == "Dr. Tariq Rahman"
    assert cert_json["solicitation_reference"]["funding_agency"] == "NSF 24-500"
    assert 0.0 <= cert_json["composite_sro_score"] <= 100.0
    assert len(cert_json["section_breakdown"]) >= 5
    assert cert_json["budget_reconciliation"]["is_zero_variance"] is True
    assert "$0.00 Variance" in cert_json["budget_reconciliation"]["verdict"]
    assert cert_json["osp_approval"]["approval_status"] == "INSTITUTION_APPROVED"
    assert cert_json["osp_approval"]["reviewer_name"] == "Dr. Tazreen Alam (OSP Officer)"
    assert cert_json["osp_approval"]["fa_rate_verified"] is True
    assert bool(cert_json["issued_at"])

    # Verify self-contained HTML export
    cert_html_res = await client.get(
        f"/api/v1/submissions/{submission_id}/export-certificate?format=html",
        headers=osp_headers,
    )
    assert cert_html_res.status_code == 200
    assert cert_html_res.headers.get("x-certificate-sha256") == cert_hash
    assert "text/html" in cert_html_res.headers.get("content-type", "")
    html_body = cert_html_res.text
    assert proposal_title in html_body
    assert "$0.00 Variance" in html_body
    assert "INSTITUTION_APPROVED" in html_body
    assert "Dr. Tazreen Alam (OSP Officer)" in html_body
    assert cert_hash in html_body

    # Verify binary PDF export & readable PDF text stream
    cert_pdf_res = await client.get(
        f"/api/v1/submissions/{submission_id}/export-certificate?format=pdf",
        headers=super_headers,
    )
    assert cert_pdf_res.status_code == 200
    assert cert_pdf_res.headers.get("x-certificate-sha256") == cert_hash
    assert cert_pdf_res.headers.get("content-type") == "application/pdf"
    assert cert_pdf_res.content.startswith(b"%PDF-")

    with fitz.open(stream=cert_pdf_res.content, filetype="pdf") as pdf_doc:
        raw_pdf_text = "\n".join(page.get_text("text") for page in pdf_doc)
    pdf_text = unicodedata.normalize("NFKC", raw_pdf_text)
    assert proposal_title in pdf_text
    assert "$0.00 Variance" in pdf_text
    assert "Dr. Tazreen Alam (OSP Officer)" in pdf_text
    assert cert_hash in pdf_text


@pytest.mark.asyncio
async def test_certificate_rbac_and_multi_tenant_isolation(e2e_env):
    """
    Another university's INSTITUTION_ADMIN and an unrelated RESEARCHER must
    receive 403 Forbidden when attempting to export a tenant's certificate.
    """
    client, session_factory, _ = e2e_env

    async with session_factory() as session:
        univ_a = Institution(name="NSU", domain="northsouth.edu", max_indirect_cost_rate=52.0)
        univ_b = Institution(name="Other Univ", domain="other.edu", max_indirect_cost_rate=48.0)
        session.add_all([univ_a, univ_b])
        await session.flush()

        owner = User(
            email="owner@northsouth.edu",
            hashed_password=get_password_hash("Pass1234!"),
            full_name="Owner PI",
            institution=univ_a.name,
            institution_id=univ_a.id,
            role=UserRole.RESEARCHER.value,
        )
        stranger_pi = User(
            email="stranger@northsouth.edu",
            hashed_password=get_password_hash("Pass1234!"),
            full_name="Stranger PI",
            institution=univ_a.name,
            institution_id=univ_a.id,
            role=UserRole.RESEARCHER.value,
        )
        other_admin = User(
            email="osp@other.edu",
            hashed_password=get_password_hash("Pass1234!"),
            full_name="Other OSP Admin",
            institution=univ_b.name,
            institution_id=univ_b.id,
            role=UserRole.INSTITUTION_ADMIN.value,
        )
        same_admin = User(
            email="osp@northsouth.edu",
            hashed_password=get_password_hash("Pass1234!"),
            full_name="NSU OSP Admin",
            institution=univ_a.name,
            institution_id=univ_a.id,
            role=UserRole.INSTITUTION_ADMIN.value,
        )
        session.add_all([owner, stranger_pi, other_admin, same_admin])
        await session.commit()

    owner_headers = await _login_user(client, "owner@northsouth.edu", "Pass1234!")
    stranger_headers = await _login_user(client, "stranger@northsouth.edu", "Pass1234!")
    other_admin_headers = await _login_user(client, "osp@other.edu", "Pass1234!")
    same_admin_headers = await _login_user(client, "osp@northsouth.edu", "Pass1234!")

    sol_pdf = _build_master_solicitation_pdf()
    prop_pdf = _build_compliant_proposal_pdf(
        [("Personnel - PI Salary", "$120,000.00", "USD")]
    )
    upload_res = await client.post(
        "/api/v1/submissions/upload",
        headers=owner_headers,
        data={"title": "Tenant Scoped Proposal", "funding_agency": "NSF 24-500"},
        files={
            "solicitation_file": ("sol.pdf", sol_pdf, "application/pdf"),
            "proposal_file": ("prop.pdf", prop_pdf, "application/pdf"),
        },
    )
    assert upload_res.status_code == 202
    sub_id = upload_res.json()["submission_id"]

    # Unrelated researcher and cross-tenant admin denied
    assert (
        await client.get(
            f"/api/v1/submissions/{sub_id}/export-certificate",
            headers=stranger_headers,
        )
    ).status_code == 403
    assert (
        await client.get(
            f"/api/v1/submissions/{sub_id}/export-certificate",
            headers=other_admin_headers,
        )
    ).status_code == 403

    # Owning researcher and same-tenant OSP admin succeed
    assert (
        await client.get(
            f"/api/v1/submissions/{sub_id}/export-certificate",
            headers=owner_headers,
        )
    ).status_code == 200
    assert (
        await client.get(
            f"/api/v1/submissions/{sub_id}/export-certificate",
            headers=same_admin_headers,
        )
    ).status_code == 200


@pytest.mark.asyncio
async def test_capstone_demo_bar_persona_session_endpoint(e2e_env):
    """
    Verify CapstoneDemoBar backend endpoint issues valid JWTs for RESEARCHER,
    INSTITUTION_ADMIN, and SUPER_ADMIN and seeds an APPROVED showcase submission
    ready for immediate certificate export.
    """
    client, _, _ = e2e_env

    expected = [
        ("RESEARCHER", "portal"),
        ("INSTITUTION_ADMIN", "institution"),
        ("SUPER_ADMIN", "admin"),
    ]
    showcase_id = None
    last_token = None

    for role_name, expected_view in expected:
        res = await client.post(
            "/api/v1/auth/demo-session",
            json={"role": role_name},
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["user"]["role"] == role_name
        assert body["recommended_view"] == expected_view
        assert body["showcase_submission_id"] is not None
        showcase_id = body["showcase_submission_id"]
        last_token = body["access_token"]

        me_res = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {last_token}"},
        )
        assert me_res.status_code == 200
        assert me_res.json()["role"] == role_name

    # Showcase submission immediately exports a valid SHA-256 compliance certificate
    cert_res = await client.get(
        f"/api/v1/submissions/{showcase_id}/export-certificate",
        headers={"Authorization": f"Bearer {last_token}"},
    )
    assert cert_res.status_code == 200, cert_res.text
    cert_data = cert_res.json()
    assert cert_data["osp_approval"]["approval_status"] == "INSTITUTION_APPROVED"
    assert cert_data["budget_reconciliation"]["is_zero_variance"] is True
    assert verify_certificate_sha256(
        cert_data["canonical_digest_payload"],
        cert_data["verification_hash"],
    )
