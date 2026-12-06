"""
End-to-End Bad Proposal Test Suite:
Demonstrates a researcher uploading a flawed, non-compliant grant proposal PDF
and verifying that GrantLens:
1. Flags fatal layout/margin/font/budget/section infractions (`FAILED`, 20.0%).
2. Scores and reviews weak & missing narrative sections via AI (`DO_NOT_RECOMMEND`,
   calibrated < 60/100 score, section-by-section diagnoses pulled from the PDF).
3. Rewrites weak prose using citation-locked AI (`POST /ai-rewrite`) and applies
   the improved text (`PATCH /apply-rewrite`), lifting the section & composite score.
"""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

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
from database import Base, get_db
from main import app
from scripts.seed_institution import seed_nsu_institution
from services.chroma_service import (
    ChromaRAGService,
    DeterministicHashEmbeddingFunction,
)
from services.section_cache import section_cache


def build_sample_solicitation_pdf() -> bytes:
    """Create a clean 2-page NSF 24-500 solicitation guideline PDF."""
    doc = fitz.open()
    p1 = doc.new_page(width=612, height=792)
    p1.insert_textbox(
        fitz.Rect(72, 72, 540, 120),
        "NSF 24-500 Program Solicitation Guidelines",
        fontsize=14,
        fontname="helv",
    )
    p1.insert_textbox(
        fitz.Rect(72, 130, 540, 260),
        (
            "Formatting Requirements: Minimum 10pt font across all narrative text, "
            "captions, and footnotes. Margins must be at least 0.75 inches on all sides. "
            "Proposals must include Abstract, Specific Aims, Research Methodology, "
            "Broader Impacts, Budget Justification, and References."
        ),
        fontsize=11,
        fontname="helv",
    )
    p2 = doc.new_page(width=612, height=792)
    p2.insert_textbox(
        fitz.Rect(72, 72, 540, 220),
        (
            "Merit Review Criteria: Intellectual Merit requires falsifiable hypotheses, "
            "quantitative benchmarks, and peer-reviewed citations. Broader Impacts requires "
            "measurable educational partnerships and open data archiving."
        ),
        fontsize=11,
        fontname="helv",
    )
    data = doc.tobytes()
    doc.close()
    return data


def build_sample_bad_proposal_pdf() -> bytes:
    """
    Create a deliberately non-compliant, weak researcher draft PDF:
    - Narrow 0.42 in margins (< 0.75 in -> RED)
    - Tiny 8.5 pt footnote font (< 10 pt -> RED)
    - No tabular budget table ($0 -> YELLOW)
    - Missing 'Budget Justification' & 'References' sections (-> YELLOW)
    - Weak, wordy, unquantified narrative paragraphs lacking citations
    """
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)

    # Deliberately narrow left/top margin (30pt = 0.42 in < 0.75 in)
    page.insert_textbox(
        fitz.Rect(30, 30, 582, 70),
        "AI Assistant for Classroom Learning (Rough Unpolished Draft)",
        fontsize=13,
        fontname="helv",
    )

    blocks = [
        ("Abstract", 11.5, 22),
        (
            "Our project will build an AI tool for schools. It might improve learning "
            "outcomes and we will test it later if everything works out.",
            10.5,
            52,
        ),
        ("Specific Aims", 11.5, 22),
        (
            "Aim 1 is to make a prototype software tool. Aim 2 is to ask some students "
            "if they like using our system.",
            10.5,
            50,
        ),
        ("Research Methodology", 11.5, 22),
        (
            "In order to test our system, at the present time we will basically collect "
            "some data from users and see if it works well enough due to the fact that "
            "surveys are easy to run.",
            10.5,
            65,
        ),
        ("Broader Impacts", 11.5, 22),
        (
            "We will share our website online with people if they are interested.",
            10.5,
            45,
        ),
    ]

    y = 80.0
    for text, size, height in blocks:
        page.insert_textbox(
            fitz.Rect(30, y, 582, y + height),
            text,
            fontsize=size,
            fontname="helv",
        )
        y += height + 8.0

    # Tiny 8.5pt footnote violating minimum 10pt federal rule
    page.insert_text(
        fitz.Point(30, 745),
        "Footnote: Preliminary rough notes — budget table and references to be added later.",
        fontsize=8.5,
        fontname="helv",
    )

    data = doc.tobytes()
    doc.close()
    return data


@pytest_asyncio.fixture
async def bad_doc_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolated async environment for bad-document upload, scoring, and rewriting."""
    section_cache.clear()
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(routes_mod, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setattr(admin_audit_router_mod, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("MOCK_GEMINI_FALLBACK", "true")

    suffix = uuid.uuid4().hex[:8]
    isolated_chroma = ChromaRAGService(
        chroma_client=chromadb.EphemeralClient(),
        collection_name=f"bad_sol_{suffix}",
        rules_collection_name=f"bad_rules_{suffix}",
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
async def test_researcher_bad_document_scored_reviewed_and_rewritten(bad_doc_env):
    """
    Researcher signs in, uploads a flawed draft proposal PDF, inspects FAILED
    layout findings, receives low document-driven AI scores & section critiques,
    rewrites a weak paragraph with citation locking, and applies the rewrite to
    improve the submission's composite score.
    """
    client = bad_doc_env

    # 1. Researcher login
    login_res = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "dr.rahman@northsouth.edu",
            "password": os.getenv("SEED_FACULTY_PASSWORD", "NSU_Faculty_2026!"),
        },
    )
    assert login_res.status_code == 200, login_res.text
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    # 2. Upload sample solicitation + BAD proposal PDF
    sol_pdf = build_sample_solicitation_pdf()
    bad_pdf = build_sample_bad_proposal_pdf()

    upload_res = await client.post(
        "/api/v1/submissions/upload",
        headers=headers,
        data={
            "title": "AI Assistant for Classroom Learning (Bad Draft)",
            "funding_agency": "NSF 24-500",
        },
        files={
            "solicitation_file": ("sample_nsf_solicitation.pdf", sol_pdf, "application/pdf"),
            "proposal_file": ("sample_bad_proposal.pdf", bad_pdf, "application/pdf"),
        },
    )
    assert upload_res.status_code == 202, upload_res.text
    up = upload_res.json()
    sub_id = up["submission_id"]

    # Heuristic compliance engine catches all formatting & structural defects
    assert up["audit_status"] == "FAILED"
    assert up["institutional_signoff_ready"] is False
    assert up["audit_score"] <= 25.0
    assert up["findings_count"] >= 4
    severities = [f["severity"] for f in up["findings"]]
    assert severities.count("RED") >= 2  # sub-10pt font + narrow margins

    # 3. Run AI narrative review & calibrated section scoring on the bad PDF
    ai_res = await client.post(
        f"/api/v1/submissions/{sub_id}/ai-audit",
        headers=headers,
    )
    assert ai_res.status_code == 200, ai_res.text
    ai = ai_res.json()

    assert ai["overall_composite_score"] < 60.0
    assert ai["panel_recommendation"] == "DO_NOT_RECOMMEND"
    assert "Budget Justification" in ai["executive_summary"]

    critiques_by_sec = {c["section_name"]: c for c in ai["section_critiques"]}
    assert critiques_by_sec["Budget Justification"]["score"] == 0.0
    assert critiques_by_sec["Budget Justification"]["severity"] == "RED"
    assert critiques_by_sec["Budget Justification"]["status"] == "DEFICIENT"
    assert critiques_by_sec["Research Methodology"]["score"] < 65.0
    assert (
        "collect some data" in critiques_by_sec["Research Methodology"]["original_excerpt"]
    )

    # 4. Run citation-locked AI rewrite on a weak/wordy Research Methodology draft
    weak_draft_with_citation = (
        "In order to evaluate our classroom system, at the present time we will "
        "basically collect pilot survey logs from 120 students [1] and measure a "
        "12% accuracy gain due to the fact that baseline grading tools are slow."
    )
    rw_res = await client.post(
        f"/api/v1/submissions/{sub_id}/ai-rewrite",
        headers=headers,
        json={
            "section_name": "Research Methodology",
            "draft_text": weak_draft_with_citation,
            "target_guideline": "NSF 24-500",
            "custom_instructions": "Make it assertive, concise, and panel-ready",
            "target_trim_percent": -18.0,
            "lock_citations": True,
            "locked_citations": ["[1]"],
        },
    )
    assert rw_res.status_code == 200, rw_res.text
    rw = rw_res.json()
    assert "[1]" in rw["rewritten_text"]
    assert "12%" in rw["rewritten_text"]
    assert len(rw["rewritten_text"].split()) < len(weak_draft_with_citation.split())

    # 5. Apply an upgraded Broader Impacts / Methodology rewrite and verify score rises
    upgraded_methodology = (
        "Our experimental protocol evaluates 120 secondary students [1] across 3 public "
        "schools over 18 months using a randomized crossover benchmark protocol, targeting "
        "a reproducible 12% accuracy improvement with 95% confidence intervals and open "
        "Zenodo DOI benchmark artifacts."
    )
    apply_res = await client.patch(
        f"/api/v1/submissions/{sub_id}/apply-rewrite",
        headers=headers,
        json={
            "section_name": "Research Methodology",
            "original_text": critiques_by_sec["Research Methodology"]["original_excerpt"],
            "rewritten_text": upgraded_methodology,
        },
    )
    assert apply_res.status_code == 200, apply_res.text
    applied = apply_res.json()
    assert applied["section_score"] > critiques_by_sec["Research Methodology"]["score"]
    assert applied["recalculated_composite_score"] > ai["overall_composite_score"]
