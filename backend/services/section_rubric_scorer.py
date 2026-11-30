"""
================================================================================
GrantLens Week 5 - Calibrated 0-100 Section-Level Rubric Scoring Engine
================================================================================
Parses a grant proposal manuscript into canonical academic sections, retrieves
the top-3 matching agency solicitation rules per section from ChromaDB, and
evaluates each section on a strictly calibrated 0-100 scale via Gemini 1.5 Flash.
================================================================================
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import os
import re
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence, Tuple

import chromadb
from google.genai import types
from pydantic import BaseModel, Field, field_validator

from ._gemini_client import (
    DEFAULT_GEMINI_MODEL,
    generate_structured_json,
    mock_fallback_enabled_from_env,
    resolve_gemini_client,
)

logger = logging.getLogger("grantlens.services.section_rubric_scorer")

TARGET_SECTIONS: Tuple[str, ...] = (
    "Abstract",
    "Specific Aims",
    "Research Methodology",
    "Broader Impacts",
    "Budget Justification",
)

RUBRIC_TEMPERATURE = 0.15
TOP_K_SOLICITATION_RULES = 3
DEFAULT_COLLECTION_NAME = "solicitation_rules"

CALIBRATION_SYSTEM_PROMPT = """You are an expert Scientific Review Officer (SRO) and Federal Grant Rubric Evaluator.
Evaluate the provided grant proposal section strictly against the retrieved agency solicitation rules on a calibrated 0-100 scale.

MANDATORY CALIBRATION ANCHORS:
- 90–100 = Exemplar/Zero Infractions: Exceeds all cited solicitation mandates with explicit quantitative metrics, verifiable milestones, and zero structural or compliance gaps.
- 75–89 = Competitive/Minor Polish: Strong alignment with solicitation rules; minor clarities, secondary metrics, or editorial polish needed before submission.
- 60–74 = Major Gaps: Omits key solicitation deliverables, provides vague methodology or unsupported claims, or weakens budget/narrative linkage.
- <60 = Desk-Reject Risk: Missing required content, directly violates agency caps/mandates, or fails core solicitation eligibility criteria.

OUTPUT REQUIREMENTS:
Return ONLY valid JSON matching:
{
  "score": <float between 0.0 and 100.0>,
  "strengths": ["specific grounded strength", ...],
  "weaknesses": ["specific grounded weakness or rule gap", ...],
  "rule_citations": ["[RULE-ID] concise cited rule obligation", ...],
  "recommended_action": "single concrete highest-priority revision step"
}
Do not fabricate solicitation rules or cite content absent from the provided section."""

# Map lowercase header variants to canonical GrantLens target sections.
_SECTION_ALIAS_MAP: Dict[str, str] = {
    "abstract": "Abstract",
    "project summary": "Abstract",
    "project summary / abstract": "Abstract",
    "project summary/abstract": "Abstract",
    "executive summary": "Abstract",
    "summary": "Abstract",
    "specific aims": "Specific Aims",
    "aims and objectives": "Specific Aims",
    "research objectives": "Specific Aims",
    "project objectives": "Specific Aims",
    "objectives": "Specific Aims",
    "research methodology": "Research Methodology",
    "methodology": "Research Methodology",
    "research strategy": "Research Methodology",
    "research design": "Research Methodology",
    "research plan": "Research Methodology",
    "experimental design": "Research Methodology",
    "technical approach": "Research Methodology",
    "approach": "Research Methodology",
    "intellectual merit": "Research Methodology",
    "broader impacts": "Broader Impacts",
    "broader impact": "Broader Impacts",
    "societal impacts": "Broader Impacts",
    "education and outreach": "Broader Impacts",
    "stem outreach": "Broader Impacts",
    "budget justification": "Budget Justification",
    "budget narrative": "Budget Justification",
    "detailed budget justification": "Budget Justification",
    "budget and justification": "Budget Justification",
}

# Stop headers prevent trailing non-target sections from bleeding into the prior section.
_STOP_HEADERS: Tuple[str, ...] = (
    "references cited",
    "references",
    "bibliography",
    "literature cited",
    "data management plan",
    "data management and sharing plan",
    "facilities, equipment and other resources",
    "facilities and equipment",
    "equipment",
    "biographical sketch",
    "biosketch",
    "current and pending support",
    "collaborators and other affiliations",
    "postdoctoral mentoring plan",
    "appendix",
    "appendices",
)

_PAGE_MARKER_RE = re.compile(r"^\s*-{2,}\s*PAGE\s+\d+\s*-{2,}\s*$", re.IGNORECASE)
_HEADER_PREFIX_RE = re.compile(
    r"^\s*(?:#{1,6}\s*|(?:\d+(?:\.\d+)*|[IVXLCDM]+|[A-Z])[.)]\s*|section\s+\d+[:.\-\s]+)?",
    re.IGNORECASE,
)


class CalibrationBand(str, Enum):
    """Strict 4-tier score calibration anchor."""

    EXEMPLAR = "Exemplar/Zero Infractions"
    COMPETITIVE = "Competitive/Minor Polish"
    MAJOR_GAPS = "Major Gaps"
    DESK_REJECT_RISK = "Desk-Reject Risk"


def resolve_calibration_band(score: float) -> CalibrationBand:
    """Map a calibrated 0-100 numeric score into its strict calibration tier."""
    if score >= 90.0:
        return CalibrationBand.EXEMPLAR
    if score >= 75.0:
        return CalibrationBand.COMPETITIVE
    if score >= 60.0:
        return CalibrationBand.MAJOR_GAPS
    return CalibrationBand.DESK_REJECT_RISK


def clamp_score(raw_score: Any) -> float:
    """Coerce an arbitrary numeric LLM score into the closed [0.0, 100.0] interval."""
    numeric = float(raw_score)
    if numeric < 0.0 or numeric > 100.0:
        logger.warning("Clamping out-of-range rubric score %.2f into [0.0, 100.0]", numeric)
    return round(max(0.0, min(100.0, numeric)), 2)


class RetrievedRule(BaseModel):
    """Solicitation rule chunk retrieved from ChromaDB RAG."""

    rule_id: str
    text: str
    source: str = "Solicitation RAG"
    section_hint: Optional[str] = None
    distance: Optional[float] = None


class _GeminiSectionEvalPayload(BaseModel):
    """Structured schema passed to google-genai for JSON response validation."""

    score: float
    strengths: List[str] = Field(default_factory=list)
    weaknesses: List[str] = Field(default_factory=list)
    rule_citations: List[str] = Field(default_factory=list)
    recommended_action: str


class SectionRubricResult(BaseModel):
    """Calibrated 0-100 rubric scorecard for one proposal section."""

    section_name: str
    present: bool = True
    word_count: int = Field(default=0, ge=0)
    score: float = Field(..., ge=0.0, le=100.0)
    calibration_band: CalibrationBand
    strengths: List[str] = Field(default_factory=list)
    weaknesses: List[str] = Field(default_factory=list)
    rule_citations: List[str] = Field(default_factory=list)
    recommended_action: str = Field(..., min_length=1)
    retrieved_rules: List[RetrievedRule] = Field(default_factory=list)
    model_used: str = DEFAULT_GEMINI_MODEL

    @field_validator("score")
    @classmethod
    def _validate_bounds(cls, value: float) -> float:
        if value < 0.0 or value > 100.0:
            raise ValueError(f"Section rubric score must be within [0, 100], got {value}")
        return round(float(value), 2)


class ProposalRubricReport(BaseModel):
    """Aggregated section-level rubric scorecard across all canonical sections."""

    proposal_title: str = "Untitled Proposal"
    solicitation_id: Optional[str] = None
    overall_score: float = Field(..., ge=0.0, le=100.0)
    overall_band: CalibrationBand
    sections: List[SectionRubricResult]
    desk_reject_risk_sections: List[str] = Field(default_factory=list)
    model_used: str = DEFAULT_GEMINI_MODEL


class ProposalSectionParser:
    """Deterministic parser splitting proposal text into the 5 canonical sections."""

    _ALL_LABELS: Tuple[str, ...] = tuple(
        sorted(
            list(_SECTION_ALIAS_MAP.keys()) + list(_STOP_HEADERS),
            key=len,
            reverse=True,
        )
    )
    _HEADER_MATCH_RE = re.compile(
        r"^(?P<label>" + "|".join(re.escape(lbl) for lbl in _ALL_LABELS) + r")"
        r"(?:\s*\([^)]{1,45}\))?\s*(?::\s*(?P<inline>.*)|\s*)$",
        re.IGNORECASE,
    )

    @classmethod
    def _classify_line(cls, line: str) -> Tuple[Optional[str], bool, str]:
        """
        Inspect a line for a canonical or stop section heading.
        Returns (canonical_name_or_none, is_stop_header, inline_body_text).
        """
        stripped = line.strip()
        if not stripped or len(stripped) > 160 and ":" not in stripped:
            return None, False, ""

        candidate = _HEADER_PREFIX_RE.sub("", stripped).strip()
        # Reject long prose sentences unless formatted as 'Header: body...'
        if len(candidate) > 95 and ":" not in candidate:
            return None, False, ""

        match = cls._HEADER_MATCH_RE.match(candidate)
        if not match:
            return None, False, ""

        label = match.group("label").lower()
        inline_text = (match.group("inline") or "").strip()

        # Without a colon, ignore lines that still look like prose fragments.
        if ":" not in candidate and len(candidate.split()) > 8:
            return None, False, ""

        if label in _SECTION_ALIAS_MAP:
            return _SECTION_ALIAS_MAP[label], False, inline_text
        if label in _STOP_HEADERS:
            return None, True, ""
        return None, False, ""

    @classmethod
    def parse(cls, proposal_text: str) -> Dict[str, str]:
        """Parse proposal text into an ordered map keyed by TARGET_SECTIONS."""
        buckets: Dict[str, List[str]] = {sec: [] for sec in TARGET_SECTIONS}
        current_section: Optional[str] = None

        for raw_line in (proposal_text or "").splitlines():
            if _PAGE_MARKER_RE.match(raw_line):
                continue

            canonical, is_stop, inline_body = cls._classify_line(raw_line)
            if is_stop:
                current_section = None
                continue
            if canonical is not None:
                current_section = canonical
                if inline_body:
                    buckets[current_section].append(inline_body)
                continue

            if current_section is not None:
                buckets[current_section].append(raw_line.rstrip())

        return {
            sec: re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
            for sec, lines in buckets.items()
        }

    @classmethod
    def parse_from_pages(cls, extracted_text_by_page: Dict[int, str]) -> Dict[str, str]:
        """Assemble sorted PyMuPDF page texts and split into canonical sections."""
        ordered_pages = [
            extracted_text_by_page[p] for p in sorted(extracted_text_by_page.keys())
        ]
        return cls.parse("\n\n".join(ordered_pages))


class SectionRubricScorer:
    """
    Asynchronous section-level grant rubric evaluator grounded in ChromaDB
    solicitation RAG and calibrated Gemini 1.5 Flash structured JSON scoring.
    """

    def __init__(
        self,
        gemini_client: Optional[Any] = None,
        chroma_collection: Optional[Any] = None,
        chroma_client: Optional[Any] = None,
        collection_name: str = DEFAULT_COLLECTION_NAME,
        model_name: Optional[str] = None,
        temperature: float = RUBRIC_TEMPERATURE,
        top_k_rules: int = TOP_K_SOLICITATION_RULES,
        allow_fallback: Optional[bool] = None,
    ) -> None:
        self.model_name = (model_name or os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip()
        self.temperature = float(temperature)
        self.top_k_rules = max(1, int(top_k_rules))
        self.allow_fallback = (
            mock_fallback_enabled_from_env() if allow_fallback is None else allow_fallback
        )
        self.gemini_client = resolve_gemini_client(client=gemini_client)
        self.chroma_collection = self._resolve_collection(
            chroma_collection=chroma_collection,
            chroma_client=chroma_client,
            collection_name=collection_name,
        )

    @staticmethod
    def _resolve_collection(
        chroma_collection: Optional[Any],
        chroma_client: Optional[Any],
        collection_name: str,
    ) -> Any:
        if chroma_collection is not None:
            return chroma_collection
        if chroma_client is None:
            persist_dir = os.getenv("CHROMA_PERSIST_DIRECTORY", "").strip()
            chroma_client = (
                chromadb.PersistentClient(path=persist_dir)
                if persist_dir
                else chromadb.EphemeralClient()
            )
        return chroma_client.get_or_create_collection(name=collection_name)

    async def _get_collection_count(self) -> Optional[int]:
        count_fn = getattr(self.chroma_collection, "count", None)
        if not callable(count_fn):
            return None
        try:
            res = count_fn()
            if inspect.isawaitable(res):
                res = await res
            return int(res) if isinstance(res, int) else None
        except Exception:
            return None

    async def retrieve_top_rules(
        self,
        section_name: str,
        section_text: str,
        where_filter: Optional[Dict[str, Any]] = None,
    ) -> List[RetrievedRule]:
        """Query ChromaDB asynchronously for the top-K solicitation rules matching a section."""
        if self.chroma_collection is None:
            return []

        doc_count = await self._get_collection_count()
        if doc_count == 0:
            return []

        n_results = self.top_k_rules if doc_count is None else min(self.top_k_rules, doc_count)
        query_seed = section_text.strip()[:1500]
        query_text = (
            f"{section_name} solicitation requirements: {query_seed}"
            if query_seed
            else f"{section_name} federal grant solicitation evaluation criteria"
        )

        query_kwargs: Dict[str, Any] = {
            "query_texts": [query_text],
            "n_results": n_results,
            "include": ["documents", "metadatas", "distances"],
        }
        if where_filter:
            query_kwargs["where"] = where_filter

        query_fn = self.chroma_collection.query
        if inspect.iscoroutinefunction(query_fn):
            raw = await query_fn(**query_kwargs)
        else:
            raw = await asyncio.to_thread(query_fn, **query_kwargs)

        return self._parse_chroma_results(raw)

    @staticmethod
    def _parse_chroma_results(raw: Dict[str, Any]) -> List[RetrievedRule]:
        ids = (raw.get("ids") or [[]])[0]
        docs = (raw.get("documents") or [[]])[0]
        metas = (raw.get("metadatas") or [[]])[0]
        dists = (raw.get("distances") or [[]])[0]

        rules: List[RetrievedRule] = []
        for idx, doc_text in enumerate(docs):
            if not doc_text:
                continue
            meta = metas[idx] if idx < len(metas) and isinstance(metas[idx], dict) else {}
            doc_id = ids[idx] if idx < len(ids) else f"RULE-{idx + 1}"
            dist = dists[idx] if idx < len(dists) and dists[idx] is not None else None
            rule_id = str(
                meta.get("rule_id")
                or meta.get("citation")
                or meta.get("clause")
                or doc_id
            )
            source = str(
                meta.get("source")
                or meta.get("solicitation_id")
                or meta.get("agency")
                or "Solicitation RAG"
            )
            section_hint = meta.get("section") or meta.get("section_name")
            rules.append(
                RetrievedRule(
                    rule_id=rule_id,
                    text=str(doc_text).strip(),
                    source=source,
                    section_hint=str(section_hint) if section_hint else None,
                    distance=round(float(dist), 4) if dist is not None else None,
                )
            )
        return rules

    @staticmethod
    def _format_rule_citations(rules: Sequence[RetrievedRule]) -> List[str]:
        return [f"[{r.rule_id}] {r.text[:180]}" for r in rules]

    @staticmethod
    def _build_section_prompt(
        section_name: str,
        section_text: str,
        rules: Sequence[RetrievedRule],
        funding_agency: str,
    ) -> str:
        if rules:
            rules_block = "\n".join(
                f"{idx + 1}. [{r.rule_id}] ({r.source}): {r.text}"
                for idx, r in enumerate(rules)
            )
        else:
            rules_block = "No specific solicitation rules found in RAG store; apply federal NSF/NIH standards."

        return (
            f"Funding Agency / Solicitation: {funding_agency}\n"
            f"Proposal Section: {section_name}\n\n"
            f"TOP-{len(rules) or 3} RETRIEVED SOLICITATION RULES:\n{rules_block}\n\n"
            f"SECTION NARRATIVE ({len(section_text.split())} words):\n"
            f'"""\n{section_text[:12000]}\n"""\n\n'
            "Evaluate this section strictly using the 0-100 calibration anchors in the system instruction."
        )

    def _build_missing_section_result(
        self,
        section_name: str,
        rules: List[RetrievedRule],
    ) -> SectionRubricResult:
        citations = self._format_rule_citations(rules) or [
            f"[MANDATE] Required section '{section_name}' missing from manuscript."
        ]
        return SectionRubricResult(
            section_name=section_name,
            present=False,
            word_count=0,
            score=0.0,
            calibration_band=CalibrationBand.DESK_REJECT_RISK,
            strengths=[],
            weaknesses=[
                f"Mandatory proposal section '{section_name}' was not found or is empty in the submitted manuscript."
            ],
            rule_citations=citations,
            recommended_action=(
                f"Author a dedicated '{section_name}' section addressing the cited solicitation criteria before OSP sign-off."
            ),
            retrieved_rules=rules,
            model_used="deterministic-missing-section-guard",
        )

    def _fallback_score_section(
        self,
        section_name: str,
        section_text: str,
        rules: List[RetrievedRule],
        reason: str = "Offline heuristic calibration",
    ) -> SectionRubricResult:
        """Deterministic rubric scoring fallback when Gemini is unavailable."""
        words = section_text.split()
        word_count = len(words)
        has_numbers = bool(re.search(r"\d+(?:\.\d+)?%|\$\d+|\b\d{2,}\b", section_text))
        has_citations = bool(re.search(r"\[\d+\]|\([A-Z][A-Za-z\-]+.*?(?:19|20)\d{2}\)", section_text))

        score = 62.0
        strengths: List[str] = []
        weaknesses: List[str] = []

        if word_count >= 120:
            score += 14.0
            strengths.append(f"Provides substantive {word_count}-word narrative coverage for {section_name}.")
        elif word_count >= 50:
            score += 7.0
            strengths.append(f"Includes concise {word_count}-word overview of {section_name}.")
        else:
            score -= 10.0
            weaknesses.append(f"Underdeveloped narrative length ({word_count} words); insufficient depth for review panel.")

        if has_numbers:
            score += 10.0
            strengths.append("Includes quantitative benchmarks, resource figures, or measurable targets.")
        else:
            weaknesses.append("Lacks verifiable quantitative metrics, timelines, or measurable milestones.")

        if has_citations or section_name == "Budget Justification":
            score += 6.0
            strengths.append("Anchors technical or budgetary claims with formal references or structured items.")
        else:
            weaknesses.append("Missing peer-reviewed inline citations substantiating baseline feasibility.")

        clamped = clamp_score(score)
        citations = self._format_rule_citations(rules)
        return SectionRubricResult(
            section_name=section_name,
            present=True,
            word_count=word_count,
            score=clamped,
            calibration_band=resolve_calibration_band(clamped),
            strengths=strengths or [f"Section '{section_name}' is present and structurally coherent."],
            weaknesses=weaknesses or ["Minor narrative tightening recommended to meet exemplar standard."],
            rule_citations=citations,
            recommended_action=(
                f"Expand {section_name} with explicit solicitation-mapped milestones and verifiable metrics ({reason})."
            ),
            retrieved_rules=rules,
            model_used=f"{self.model_name} (Fallback)",
        )

    async def score_section(
        self,
        section_name: str,
        section_text: str,
        funding_agency: str = "NSF 24-500",
        where_filter: Optional[Dict[str, Any]] = None,
    ) -> SectionRubricResult:
        """
        Retrieve the top-3 solicitation rules from ChromaDB for `section_name` and
        evaluate `section_text` on the calibrated 0-100 rubric scale.
        """
        rules = await self.retrieve_top_rules(
            section_name=section_name,
            section_text=section_text,
            where_filter=where_filter,
        )

        cleaned_text = (section_text or "").strip()
        if not cleaned_text:
            return self._build_missing_section_result(section_name, rules)

        word_count = len(cleaned_text.split())
        if self.gemini_client is None:
            if not self.allow_fallback:
                raise RuntimeError("Gemini client is not configured and fallback mode is disabled.")
            return self._fallback_score_section(section_name, cleaned_text, rules)

        prompt = self._build_section_prompt(
            section_name=section_name,
            section_text=cleaned_text,
            rules=rules,
            funding_agency=funding_agency,
        )
        config = types.GenerateContentConfig(
            system_instruction=CALIBRATION_SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=_GeminiSectionEvalPayload,
            temperature=self.temperature,
        )

        try:
            payload = await generate_structured_json(
                client=self.gemini_client,
                model_name=self.model_name,
                contents=prompt,
                config=config,
            )
            clamped = clamp_score(payload.get("score", 0.0))
            strengths = [str(s).strip() for s in payload.get("strengths", []) if str(s).strip()]
            weaknesses = [str(w).strip() for w in payload.get("weaknesses", []) if str(w).strip()]
            rule_citations = [
                str(c).strip() for c in payload.get("rule_citations", []) if str(c).strip()
            ] or self._format_rule_citations(rules)
            recommended_action = str(
                payload.get("recommended_action")
                or f"Refine '{section_name}' to directly address the top-3 retrieved solicitation rules."
            ).strip()

            return SectionRubricResult(
                section_name=section_name,
                present=True,
                word_count=word_count,
                score=clamped,
                calibration_band=resolve_calibration_band(clamped),
                strengths=strengths,
                weaknesses=weaknesses,
                rule_citations=rule_citations,
                recommended_action=recommended_action,
                retrieved_rules=rules,
                model_used=self.model_name,
            )
        except Exception as exc:
            logger.error("Gemini section scoring failed for '%s': %s", section_name, exc)
            if not self.allow_fallback:
                raise
            return self._fallback_score_section(
                section_name,
                cleaned_text,
                rules,
                reason=f"Fallback after error: {type(exc).__name__}",
            )

    async def score_sections(
        self,
        sections: Dict[str, str],
        proposal_title: str = "Untitled Proposal",
        funding_agency: str = "NSF 24-500",
        solicitation_id: Optional[str] = None,
        where_filter: Optional[Dict[str, Any]] = None,
    ) -> ProposalRubricReport:
        """Evaluate a mapping of canonical section names concurrently."""
        ordered_names = list(TARGET_SECTIONS) + [
            name for name in sections.keys() if name not in TARGET_SECTIONS
        ]
        results = await asyncio.gather(
            *(
                self.score_section(
                    section_name=name,
                    section_text=sections.get(name, ""),
                    funding_agency=funding_agency,
                    where_filter=where_filter,
                )
                for name in ordered_names
            )
        )

        overall_score = round(
            sum(r.score for r in results) / max(1, len(results)),
            2,
        )
        desk_reject_sections = [
            r.section_name
            for r in results
            if r.calibration_band == CalibrationBand.DESK_REJECT_RISK
        ]

        return ProposalRubricReport(
            proposal_title=proposal_title,
            solicitation_id=solicitation_id or funding_agency,
            overall_score=clamp_score(overall_score),
            overall_band=resolve_calibration_band(overall_score),
            sections=list(results),
            desk_reject_risk_sections=desk_reject_sections,
            model_used=results[0].model_used if results else self.model_name,
        )

    async def score_proposal(
        self,
        proposal_text: str,
        proposal_title: str = "Untitled Proposal",
        funding_agency: str = "NSF 24-500",
        solicitation_id: Optional[str] = None,
        where_filter: Optional[Dict[str, Any]] = None,
    ) -> ProposalRubricReport:
        """
        Parse raw proposal text into the 5 canonical sections and score every
        section concurrently against top-3 ChromaDB solicitation rules.
        """
        parsed_sections = ProposalSectionParser.parse(proposal_text)
        return await self.score_sections(
            sections=parsed_sections,
            proposal_title=proposal_title,
            funding_agency=funding_agency,
            solicitation_id=solicitation_id,
            where_filter=where_filter,
        )
