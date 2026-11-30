"""
================================================================================
GrantLens Week 5 - Unit Tests for AI Rubric Scorer, Context Rewriter & F&A Policy
================================================================================
Verifies:
1. Calibrated 0-100 Section-Level Rubric Engine:
   - Proposal parsing into Abstract, Specific Aims, Research Methodology,
     Broader Impacts, and Budget Justification (with stop-header isolation).
   - ChromaDB top-3 solicitation rule RAG retrieval per section.
   - Gemini 1.5 Flash config invariants (response_mime_type="application/json",
     temperature=0.15, strict calibration anchors in system_instruction).
   - Strict 0-100 score bounds (Pydantic rejection + out-of-range LLM clamping).
2. Targeted Context-Preserving Rewrite Generator:
   - Regex extraction of inline citations ([1], (Smith et al., 2024)) and
     numerical metrics without citation-year cross-contamination.
   - 100% citation lock preservation and trim window satisfaction under -20% trim.
   - Retry correction loop and strict CitationLock violation detection.
   - Offline deterministic fallback compression preserving citations under -20% trim.
3. Institutional F&A Policy Evaluator:
   - Deterministic cap breach detection (> 52.0% MTDC) for both stated rates
     and MTDC-adjusted itemized budgets (Equipment & Subaward > $25k exclusions).
   - Compliant boundary checks (<= 52.0% MTDC) and 3-bullet OSP Executive Risk Brief.
================================================================================
"""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List

import chromadb
import pytest
from pydantic import ValidationError

# Support running pytest either from repository root or from backend/
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from schemas import ExtractedBudgetLine
from services.context_rewriter import (
    ContextPreservingRewriter,
    RewriteVerificationError,
    count_words,
    extract_immutable_constraints,
)
from services.institutional_policy import (
    InstitutionalPolicyConfig,
    InstitutionalPolicyEvaluator,
)
from services.section_rubric_scorer import (
    CALIBRATION_SYSTEM_PROMPT,
    TARGET_SECTIONS,
    CalibrationBand,
    ProposalSectionParser,
    SectionRubricResult,
    SectionRubricScorer,
    resolve_calibration_band,
)


# ------------------------------------------------------------------------------
# Test Doubles for Asynchronous google-genai Client
# ------------------------------------------------------------------------------


class FakeAsyncModels:
    """Async stub mimicking `google.genai.Client.aio.models`."""

    def __init__(self, responses: Any) -> None:
        self._responses = list(responses) if isinstance(responses, list) else responses
        self.calls: List[Dict[str, Any]] = []

    async def generate_content(
        self,
        *,
        model: str,
        contents: str,
        config: Any = None,
    ) -> SimpleNamespace:
        self.calls.append({"model": model, "contents": contents, "config": config})
        if isinstance(self._responses, dict):
            payload = next(
                (val for key, val in self._responses.items() if key in contents),
                None,
            )
            if payload is None:
                raise KeyError(f"No stubbed response matched prompt snippet in: {contents[:120]}")
        else:
            payload = self._responses.pop(0) if len(self._responses) > 1 else self._responses[0]
        return SimpleNamespace(text=json.dumps(payload))


class FakeGeminiClient:
    """Minimal google-genai Client stub exposing `.aio.models.generate_content`."""

    def __init__(self, responses: Any) -> None:
        self.models_stub = FakeAsyncModels(responses)
        self.aio = SimpleNamespace(models=self.models_stub)


def _build_seeded_chroma_collection(name: str = "week5_test_rules"):
    client = chromadb.EphemeralClient()
    collection = client.get_or_create_collection(name=name)
    docs = [
        "NSF 24-500 2.1: Project Summary / Abstract must state Intellectual Merit and Broader Impacts within 1 page.",
        "NSF 24-500 3.1: Specific Aims must present testable hypotheses and quantitative milestone targets.",
        "NSF 24-500 3.4: Research Methodology must detail experimental controls, error budgets, and validation protocols.",
        "NSF 24-500 4.2: Broader Impacts requires verifiable educational partnerships and measurable outreach KPIs.",
        "NSF 24-500 5.1: Budget Justification must reconcile personnel FTEs, equipment quotes, and F&A indirect caps.",
    ]
    ids = ["NSF-2.1", "NSF-3.1", "NSF-3.4", "NSF-4.2", "NSF-5.1"]
    metas = [
        {"rule_id": "NSF-2.1", "section": "Abstract", "solicitation_id": "NSF 24-500"},
        {"rule_id": "NSF-3.1", "section": "Specific Aims", "solicitation_id": "NSF 24-500"},
        {"rule_id": "NSF-3.4", "section": "Research Methodology", "solicitation_id": "NSF 24-500"},
        {"rule_id": "NSF-4.2", "section": "Broader Impacts", "solicitation_id": "NSF 24-500"},
        {"rule_id": "NSF-5.1", "section": "Budget Justification", "solicitation_id": "NSF 24-500"},
    ]
    if collection.count() == 0:
        collection.add(documents=docs, ids=ids, metadatas=metas)
    return collection


SAMPLE_PROPOSAL_TEXT = """
--- PAGE 1 ---
1. Abstract
This proposal develops a cryogenic nitrogen-vacancy diamond quantum repeater operating at 4 Kelvin with 99.2% entanglement fidelity [1]. We integrate K-12 STEM outreach across 12 regional high schools.

2. Specific Aims
Aim 1 establishes a closed-cycle cryostat achieving T2 > 1.5 ms (Smith et al., 2024). Aim 2 benchmarks distributed Bell-state routing across 4 laboratory nodes.

3. Research Methodology
We will fabricate isotopic 12C diamond substrates and characterize spin-echo coherence using microwave pulse sequences at 2.87 GHz. Validation metrics include photon indistinguishability > 92% and error rates < 0.5%.

4. Broader Impacts
We partner with the Regional STEM Alliance to train 60 science educators and engage 1,800 students over 36 months with open-source curriculum modules archived on Zenodo.

5. Budget Justification
Requested funding includes PI salary ($125,000), one postdoctoral scholar ($70,000), a dilution cryostat ($50,000), and indirect F&A costs calculated at 50.0% MTDC.

References Cited
[1] Doe et al., Quantum Systems 2024.
"""


# ==============================================================================
# 1. SECTION RUBRIC SCORER TESTS (0-100 Bounds, Calibration, ChromaDB RAG)
# ==============================================================================


def test_section_parser_splits_five_canonical_sections_and_stops_at_references() -> None:
    parsed = ProposalSectionParser.parse(SAMPLE_PROPOSAL_TEXT)

    assert list(parsed.keys()) == list(TARGET_SECTIONS)
    for sec in TARGET_SECTIONS:
        assert parsed[sec], f"Expected non-empty parsed text for '{sec}'"
    assert "References Cited" not in parsed["Budget Justification"]
    assert "Doe et al." not in parsed["Budget Justification"]


def test_rubric_score_bounds_and_calibration_bands() -> None:
    assert resolve_calibration_band(95.0) == CalibrationBand.EXEMPLAR
    assert resolve_calibration_band(90.0) == CalibrationBand.EXEMPLAR
    assert resolve_calibration_band(89.9) == CalibrationBand.COMPETITIVE
    assert resolve_calibration_band(75.0) == CalibrationBand.COMPETITIVE
    assert resolve_calibration_band(74.9) == CalibrationBand.MAJOR_GAPS
    assert resolve_calibration_band(60.0) == CalibrationBand.MAJOR_GAPS
    assert resolve_calibration_band(59.9) == CalibrationBand.DESK_REJECT_RISK
    assert resolve_calibration_band(0.0) == CalibrationBand.DESK_REJECT_RISK

    # Pydantic model strictly rejects scores outside [0, 100]
    with pytest.raises(ValidationError):
        SectionRubricResult(
            section_name="Abstract",
            score=100.5,
            calibration_band=CalibrationBand.EXEMPLAR,
            recommended_action="None",
        )
    with pytest.raises(ValidationError):
        SectionRubricResult(
            section_name="Abstract",
            score=-0.1,
            calibration_band=CalibrationBand.DESK_REJECT_RISK,
            recommended_action="Rewrite",
        )


@pytest.mark.asyncio
async def test_section_rubric_scorer_queries_top3_chroma_and_clamps_bounds() -> None:
    collection = _build_seeded_chroma_collection("week5_rubric_bounds")
    fake_client = FakeGeminiClient(
        responses={
            # Out-of-bounds positive LLM output -> must clamp to 100.0
            "Proposal Section: Abstract": {
                "score": 118.4,
                "strengths": ["Quantified 99.2% fidelity target."],
                "weaknesses": [],
                "rule_citations": ["[NSF-2.1] Project Summary covers merit and broader impacts."],
                "recommended_action": "Verify 1-page formatting limit prior to export.",
            },
            # Valid Competitive score
            "Proposal Section: Specific Aims": {
                "score": 82.0,
                "strengths": ["Testable hypotheses with T2 > 1.5 ms target."],
                "weaknesses": ["Clarify fallback contingency for node synchronization."],
                "rule_citations": ["[NSF-3.1] Quantifiable milestone targets verified."],
                "recommended_action": "Add contingency decision gate at Month 18.",
            },
            # Valid Major Gaps score
            "Proposal Section: Research Methodology": {
                "score": 68.0,
                "strengths": ["Specifies 2.87 GHz microwave sequence."],
                "weaknesses": ["Missing statistical power calculation for photon yield."],
                "rule_citations": ["[NSF-3.4] Controls and validation protocol required."],
                "recommended_action": "Insert Monte Carlo sample-size justification.",
            },
            # Valid Exemplar score
            "Proposal Section: Broader Impacts": {
                "score": 93.0,
                "strengths": ["Concrete K-12 reach of 60 educators and 1,800 students."],
                "weaknesses": [],
                "rule_citations": ["[NSF-4.2] Measurable outreach KPIs satisfied."],
                "recommended_action": "Attach signed partner letter from Regional STEM Alliance.",
            },
            # Out-of-bounds negative LLM output -> must clamp to 0.0 (Desk-Reject Risk)
            "Proposal Section: Budget Justification": {
                "score": -14.0,
                "strengths": [],
                "weaknesses": ["Line-item fringe rate breakdown omitted."],
                "rule_citations": ["[NSF-5.1] Budget justification must reconcile FTEs."],
                "recommended_action": "Add itemized fringe rate table and cryostat vendor quote.",
            },
        }
    )

    scorer = SectionRubricScorer(
        gemini_client=fake_client,
        chroma_collection=collection,
    )
    report = await scorer.score_proposal(
        proposal_text=SAMPLE_PROPOSAL_TEXT,
        proposal_title="Cryogenic NV Quantum Repeater",
        funding_agency="NSF 24-500",
    )

    assert len(report.sections) == 5
    assert 0.0 <= report.overall_score <= 100.0
    assert report.desk_reject_risk_sections == ["Budget Justification"]

    # Check bounds clamping and required output fields
    scores_by_name = {sec.section_name: sec for sec in report.sections}
    assert scores_by_name["Abstract"].score == 100.0
    assert scores_by_name["Abstract"].calibration_band == CalibrationBand.EXEMPLAR
    assert scores_by_name["Specific Aims"].score == 82.0
    assert scores_by_name["Specific Aims"].calibration_band == CalibrationBand.COMPETITIVE
    assert scores_by_name["Research Methodology"].score == 68.0
    assert scores_by_name["Research Methodology"].calibration_band == CalibrationBand.MAJOR_GAPS
    assert scores_by_name["Broader Impacts"].score == 93.0
    assert scores_by_name["Budget Justification"].score == 0.0
    assert scores_by_name["Budget Justification"].calibration_band == CalibrationBand.DESK_REJECT_RISK

    for sec in report.sections:
        assert 0.0 <= sec.score <= 100.0
        assert len(sec.retrieved_rules) == 3
        assert sec.rule_citations
        assert sec.recommended_action

    # Verify Gemini SDK config & strict calibration anchors in system prompt
    assert len(fake_client.models_stub.calls) == 5
    first_call = fake_client.models_stub.calls[0]
    assert first_call["model"] == "gemini-1.5-flash"
    assert first_call["config"].response_mime_type == "application/json"
    assert first_call["config"].temperature == pytest.approx(0.15)
    sys_prompt = first_call["config"].system_instruction
    assert sys_prompt == CALIBRATION_SYSTEM_PROMPT
    for anchor in (
        "90–100 = Exemplar/Zero Infractions",
        "75–89 = Competitive/Minor Polish",
        "60–74 = Major Gaps",
        "<60 = Desk-Reject Risk",
    ):
        assert anchor in sys_prompt


@pytest.mark.asyncio
async def test_missing_section_triggers_desk_reject_risk_without_crashing() -> None:
    collection = _build_seeded_chroma_collection("week5_missing_sec")
    scorer = SectionRubricScorer(
        gemini_client=FakeGeminiClient([{"score": 85.0, "strengths": ["Clear"], "weaknesses": [], "rule_citations": ["[NSF-2.1]"], "recommended_action": "Polish"}]),
        chroma_collection=collection,
    )
    partial_proposal = "Abstract\nWe evaluate quantum sensors [1] with 95% precision over 24 months."
    report = await scorer.score_proposal(partial_proposal)

    by_name = {s.section_name: s for s in report.sections}
    assert by_name["Abstract"].present is True
    assert by_name["Broader Impacts"].present is False
    assert by_name["Broader Impacts"].score == 0.0
    assert by_name["Broader Impacts"].calibration_band == CalibrationBand.DESK_REJECT_RISK
    assert len(by_name["Broader Impacts"].retrieved_rules) == 3


# ==============================================================================
# 2. CONTEXT-PRESERVING REWRITE TESTS (Citations + -20% Trim Window)
# ==============================================================================


def test_regex_extracts_citations_and_metrics_without_contamination() -> None:
    sample = (
        "Prior diamond coherence benchmarks [1] and recent cryogenic noise models "
        "(Smith et al., 2024; Lee & Patel, 2023) achieve 98.5% state fidelity at 4 K "
        "with $125,000 instrumentation cost over 36 months [2, 4] and p < 0.01."
    )
    constraints = extract_immutable_constraints(sample)

    assert constraints.citations == [
        "[1]",
        "(Smith et al., 2024; Lee & Patel, 2023)",
        "[2, 4]",
    ]
    assert "$125,000" in constraints.metrics
    assert "98.5%" in constraints.metrics
    assert "4 K" in constraints.metrics
    assert "36 months" in constraints.metrics
    assert "p < 0.01" in constraints.metrics
    # Citation numbers/years must NOT leak into numerical metrics
    assert "1" not in constraints.metrics
    assert "2024" not in constraints.metrics
    assert "2023" not in constraints.metrics


@pytest.mark.asyncio
async def test_citation_lock_preservation_under_20_percent_trim_with_gemini() -> None:
    original_text = (
        "In order to substantially improve spin coherence across distributed quantum repeater nodes, "
        "our experimental protocol builds directly upon established cryocooler benchmarks [1] and "
        "high-purity nitrogen-vacancy substrate synthesis methods (Smith et al., 2024). Currently, "
        "existing room-temperature implementations suffer from severe thermal decoherence bottlenecks "
        "that limit entanglement fidelity to below 72.5% across 15 km fiber links [2, 3]. "
        "By maintaining the diamond chip at 4 K with $125,000 in precision microwave shielding, "
        "our preliminary simulations demonstrate 96.4% fidelity over 36 months of continuous trials."
    )
    orig_wc = count_words(original_text)
    # 20% trim target: ~80% of original words
    target_wc = round(orig_wc * 0.80)

    # Attempt 1 intentionally violates citation lock & trim window to test automatic retry recovery;
    # Attempt 2 satisfies 100% locked citations, metrics, and exact -20% trim window.
    bad_attempt = {
        "rewritten_text": (
            "Our experimental protocol improves spin coherence across distributed quantum repeater nodes "
            "using cryocooler benchmarks and substrate synthesis methods. Room-temperature systems fail "
            "below 72.5% fidelity over 15 km links. Maintaining the diamond chip at 4 K with $125,000 "
            "microwave shielding achieves 96.4% fidelity across 36 months of continuous trials."
        ),
        "changes_made": ["Trimmed text but dropped citations."],
    }

    # Craft a valid -20% condensed paragraph preserving [1], (Smith et al., 2024), [2, 3], and metrics
    valid_words_target = (
        "To improve spin coherence across distributed quantum repeater nodes, our experimental protocol "
        "builds on cryocooler benchmarks [1] and nitrogen-vacancy substrate synthesis methods (Smith et al., 2024). "
        "Room-temperature systems suffer thermal decoherence bottlenecks that limit entanglement fidelity below "
        "72.5% across 15 km fiber links [2, 3]. Maintaining the diamond chip at 4 K with $125,000 in precision "
        "microwave shielding achieves 96.4% fidelity over 36 months of testing."
    )
    # Ensure fixture lands strictly inside [min_words, max_words] for -20% ±5%
    assert abs(count_words(valid_words_target) - target_wc) <= 4

    good_attempt = {
        "rewritten_text": valid_words_target,
        "changes_made": ["Eliminated filler phrases while locking citations and numerical metrics."],
    }

    fake_client = FakeGeminiClient([bad_attempt, good_attempt])
    rewriter = ContextPreservingRewriter(gemini_client=fake_client, max_retries=2)

    result = await rewriter.rewrite(
        original_text=original_text,
        weakness_context="Paragraph exceeds space limit by 20%; tighten redundant qualifiers.",
        target_trim_pct=-20.0,
        lock_citations=True,
        strict=True,
    )

    assert result.attempts == 2
    assert result.verification_passed is True
    assert result.citations_intact is True
    assert result.citation_preservation_rate == 1.0
    assert result.missing_citations == []
    assert "[1]" in result.rewritten_text
    assert "(Smith et al., 2024)" in result.rewritten_text
    assert "[2, 3]" in result.rewritten_text
    assert result.metrics_intact is True
    assert result.within_trim_window is True
    assert result.target_min_words <= result.rewritten_word_count <= result.target_max_words
    assert result.rewritten_word_count < result.original_word_count

    # Confirm locked citations and trim target were injected into the Gemini prompt
    first_prompt = fake_client.models_stub.calls[0]["contents"]
    assert "(Smith et al., 2024)" in first_prompt
    assert "[1]" in first_prompt
    assert "-20.0%" in first_prompt
    assert "CORRECTION REQUIRED" in fake_client.models_stub.calls[1]["contents"]


@pytest.mark.asyncio
async def test_citation_lock_violation_detected_and_raised_in_strict_mode() -> None:
    original_text = (
        "In order to validate cryogenic qubit stability, we follow standard pulsed-ESR calibration "
        "protocols [1] and fault-tolerant error thresholds (Smith et al., 2024) yielding 99.1% accuracy "
        "over 24 months across 40 test devices in controlled laboratory conditions."
    )
    # Mock Gemini persistently dropping (Smith et al., 2024)
    dropped_citation_payload = {
        "rewritten_text": (
            "To validate cryogenic qubit stability, we apply pulsed-ESR calibration protocols [1] "
            "achieving 99.1% accuracy over 24 months across 40 laboratory devices."
        ),
        "changes_made": ["Shortened text."],
    }

    rewriter = ContextPreservingRewriter(
        gemini_client=FakeGeminiClient([dropped_citation_payload]),
        max_retries=1,
    )
    with pytest.raises(RewriteVerificationError) as exc_info:
        await rewriter.rewrite(
            original_text=original_text,
            weakness_context="Condense by 20%.",
            target_trim_pct=-20.0,
            lock_citations=True,
            strict=True,
        )

    failed_res = exc_info.value.result
    assert failed_res.citations_intact is False
    assert "(Smith et al., 2024)" in failed_res.missing_citations
    assert failed_res.verification_passed is False


@pytest.mark.asyncio
async def test_fallback_rewriter_preserves_citations_under_20_percent_trim() -> None:
    original_text = (
        "It is important to note that in order to achieve scalable error correction [1], "
        "our laboratory team will carefully leverage diamond fabrication workflows (Smith et al., 2024). "
        "Furthermore, we will significantly reduce microwave crosstalk by 45.0% across 16 nodes "
        "over 36 months using $180,000 of dedicated cryogenic hardware."
    )
    rewriter = ContextPreservingRewriter(gemini_client=None, allow_fallback=True)
    result = await rewriter.rewrite(
        original_text=original_text,
        weakness_context="Trim overlength narrative by 20%.",
        target_trim_pct=-20.0,
        lock_citations=True,
        strict=True,
    )

    assert result.verification_passed is True
    assert result.citations_intact is True
    assert result.metrics_intact is True
    assert result.within_trim_window is True
    assert "[1]" in result.rewritten_text
    assert "(Smith et al., 2024)" in result.rewritten_text
    assert "45.0%" in result.rewritten_text
    assert "$180,000" in result.rewritten_text


# ==============================================================================
# 3. INSTITUTIONAL F&A POLICY EVALUATOR TESTS (Cap Breach + 3-Bullet OSP Brief)
# ==============================================================================


@pytest.mark.asyncio
async def test_fa_cap_breach_detected_from_mtdc_budget_items() -> None:
    """
    Total direct costs = $200,000 ($120k Salary + $30k Fringe + $50k Equipment).
    Uniform Guidance MTDC excludes $50k Equipment -> MTDC base = $150,000.
    Indirect costs = $84,000 -> Effective rate = 84,000 / 150,000 = 56.00% MTDC.
    Against university cap of 52.00% MTDC: max allowed = $78,000 -> $6,000 breach!
    """
    evaluator = InstitutionalPolicyEvaluator(
        InstitutionalPolicyConfig(max_fa_rate_pct=Decimal("52.00"))
    )
    budget_items = [
        {"category": "Personnel - PI Salary", "amount": Decimal("120000.00")},
        {"category": "Fringe Benefits", "amount": Decimal("30000.00")},
        {"category": "Equipment - Dilution Cryostat", "amount": Decimal("50000.00")},
        {"category": "Indirect Costs (F&A Overhead)", "amount": Decimal("84000.00")},
    ]

    result = await evaluator.evaluate(
        budget_items=budget_items,
        section_scores={"Abstract": 88.0, "Budget Justification": 54.0},
        proposal_title="Scalable Quantum Repeater",
        funding_agency="NSF 24-500",
    )

    assert result.compliant is False
    assert result.cap_breached is True
    assert result.configured_cap_pct == 52.0
    assert result.total_direct_costs == Decimal("200000.00")
    assert result.mtdc_exclusions == Decimal("50000.00")
    assert result.mtdc_base == Decimal("150000.00")
    assert result.indirect_costs == Decimal("84000.00")
    assert result.effective_fa_rate_pct == 56.0
    assert result.variance_pct == 4.0
    assert result.max_allowed_indirect_costs == Decimal("78000.00")
    assert result.excess_indirect_dollars == Decimal("6000.00")
    assert result.risk_level == "CRITICAL"
    assert result.osp_signoff_recommendation == "REJECT_CAP_BREACH"
    assert any(f.code == "FA_CAP_BREACH" and f.severity == "RED" for f in result.findings)

    # Exactly 3-bullet OSP Executive Risk Brief
    assert len(result.osp_executive_risk_brief) == 3
    assert "56.00% MTDC" in result.osp_executive_risk_brief[0]
    assert "$6,000.00" in result.osp_executive_risk_brief[0]
    assert "Budget Justification" in result.osp_executive_risk_brief[1]
    assert "HOLD" in result.osp_executive_risk_brief[2]


@pytest.mark.asyncio
async def test_fa_cap_breach_detected_with_subaward_exclusion_and_stated_rate() -> None:
    """
    Subaward of $65,000 has first $25,000 included in MTDC and $40,000 excluded.
    Direct = $100k salary + $65k subaward = $165,000 -> MTDC base = $125,000.
    Stated rate 55.0% exceeds 52.0% cap even if indirect dollars match 52.0% ($65,000).
    """
    evaluator = InstitutionalPolicyEvaluator()
    budget_items = [
        {"category": "PI & Graduate Salaries", "amount": "100000.00"},
        {"category": "Subaward - Partner University", "amount": "65000.00"},
        {"category": "Facilities & Administrative (F&A)", "amount": "65000.00"},
    ]

    result = await evaluator.evaluate(
        proposed_fa_rate_pct=55.0,
        budget_items=budget_items,
    )

    assert result.mtdc_exclusions == Decimal("40000.00")
    assert result.mtdc_base == Decimal("125000.00")
    assert result.effective_fa_rate_pct == 52.0
    assert result.stated_fa_rate_pct == 55.0
    assert result.cap_breached is True
    assert result.compliant is False
    assert any(f.code == "FA_RATE_DISCREPANCY" for f in result.findings)
    assert len(result.osp_executive_risk_brief) == 3


@pytest.mark.asyncio
async def test_fa_policy_compliant_at_exact_52_percent_mtdc_cap() -> None:
    evaluator = InstitutionalPolicyEvaluator(
        InstitutionalPolicyConfig(max_fa_rate_pct=Decimal("52.00"))
    )
    budget_items = [
        {"category": "Personnel", "amount": Decimal("100000.00")},
        {"category": "Tuition Remission", "amount": Decimal("20000.00")},
        {"category": "Indirect Costs (F&A)", "amount": Decimal("52000.00")},
    ]

    result = await evaluator.evaluate(
        proposed_fa_rate_pct=52.0,
        budget_items=budget_items,
    )

    assert result.compliant is True
    assert result.cap_breached is False
    assert result.mtdc_base == Decimal("100000.00")
    assert result.effective_fa_rate_pct == 52.0
    assert result.variance_pct == 0.0
    assert result.excess_indirect_dollars == Decimal("0.00")
    assert result.risk_level == "LOW"
    assert result.osp_signoff_recommendation == "APPROVE"
    assert len(result.osp_executive_risk_brief) == 3
    assert "APPROVED FOR ROUTING" in result.osp_executive_risk_brief[2]


@pytest.mark.asyncio
async def test_fa_narrative_regex_extraction_detects_cap_breach() -> None:
    evaluator = InstitutionalPolicyEvaluator()
    result = await evaluator.evaluate(
        budget_narrative_text="Indirect costs are applied at the institutional F&A rate of 54.5% MTDC."
    )

    assert result.stated_fa_rate_pct == 54.5
    assert result.cap_breached is True
    assert result.variance_pct == 2.5
    assert len(result.osp_executive_risk_brief) == 3


@pytest.mark.asyncio
async def test_offline_fallback_rubric_scorer_enforces_bounds_and_rag_citations() -> None:
    collection = _build_seeded_chroma_collection("week5_offline_fallback")
    scorer = SectionRubricScorer(
        gemini_client=None,
        chroma_collection=collection,
        allow_fallback=True,
    )
    report = await scorer.score_proposal(SAMPLE_PROPOSAL_TEXT)

    assert len(report.sections) == 5
    for sec in report.sections:
        assert 0.0 <= sec.score <= 100.0
        assert len(sec.retrieved_rules) == 3
        assert sec.rule_citations
        assert sec.recommended_action


@pytest.mark.asyncio
async def test_unlocked_citations_mode_allows_18_percent_trim_without_citation_error() -> None:
    original_text = (
        "In order to demonstrate translational feasibility [1], our computational team evaluates "
        "cryogenic noise suppression (Smith et al., 2024) across 120 superconducting resonator channels "
        "for 24 months with $95,000 in instrumentation support."
    )
    # 33 words -> -18% is ~27 words (window [25, 29])
    rewritten_without_citation = (
        "To demonstrate translational feasibility [1], our computational team evaluates cryogenic noise "
        "suppression across 120 superconducting resonator channels over 24 months using $95,000 in "
        "dedicated instrumentation funding support."
    )
    rewriter = ContextPreservingRewriter(
        gemini_client=FakeGeminiClient([{"rewritten_text": rewritten_without_citation, "changes_made": ["Trimmed 18%."]}]),
    )
    result = await rewriter.rewrite(
        original_text=original_text,
        weakness_context="Reduce by 18%.",
        target_trim_pct=-18.0,
        lock_citations=False,
        strict=True,
    )

    assert result.within_trim_window is True
    assert result.citations_intact is False
    assert result.verification_passed is True


@pytest.mark.asyncio
async def test_extracted_budget_line_compatibility_and_zero_mtdc_base_violation() -> None:
    evaluator = InstitutionalPolicyEvaluator()
    items = [
        ExtractedBudgetLine(
            category="Equipment - NMR Spectrometer",
            description="Major capital equipment",
            amount=Decimal("250000.00"),
            page=4,
            source_table_index=0,
        ),
        ExtractedBudgetLine(
            category="Indirect Overhead (F&A)",
            description="Requested F&A",
            amount=Decimal("25000.00"),
            page=4,
            source_table_index=0,
        ),
    ]
    result = await evaluator.evaluate(budget_items=items)

    assert result.mtdc_base == Decimal("0.00")
    assert result.cap_breached is True
    assert result.compliant is False
    assert result.excess_indirect_dollars == Decimal("25000.00")
    assert result.osp_signoff_recommendation == "REJECT_CAP_BREACH"
    assert len(result.osp_executive_risk_brief) == 3
    assert "unallowable" in result.osp_executive_risk_brief[1]
