"""
================================================================================
GrantLens Week 5 - Targeted Context-Preserving Rewrite Generator
================================================================================
Extracts inline academic citations and quantitative metrics via regex prior to
calling Gemini 1.5 Flash, injects them as immutable constraints alongside a
target word-count compression/expansion window, and verifies post-generation
that 100% of locked citations remain intact and the output meets the trim target.
================================================================================
"""

from __future__ import annotations

import logging
import math
import os
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from google.genai import types
from pydantic import BaseModel, Field

from ._gemini_client import (
    DEFAULT_GEMINI_MODEL,
    generate_structured_json,
    mock_fallback_enabled_from_env,
    resolve_gemini_client,
)

logger = logging.getLogger("grantlens.services.context_rewriter")

REWRITER_TEMPERATURE = 0.2
DEFAULT_TRIM_TOLERANCE_PCT = 5.0

# 1. Bracketed numeric citations: [1], [1, 2], [1-3], [1–4, 7]
_BRACKET_CITATION_RE = r"\[\s*\d+(?:\s*(?:[-–—]|\s*,\s*)\s*\d+)*\s*\]"

# 2. Parenthetical author-year citations: (Smith et al., 2024), (Smith & Jones, 2023),
#    (Smith, Jones, & Lee, 2024), (see Doe et al., 2021a; Lee, 2024)
_AUTHOR_GROUP = (
    r"[A-Z][A-Za-z'\-]+(?:\s+(?:de|del|van|von|der|la|le))?"
    r"(?:"
    r"\s+et\s+al\.?"
    r"|(?:,\s*[A-Z][A-Za-z'\-]+)*,?\s*(?:&|and)\s+[A-Z][A-Za-z'\-]+"
    r")?"
)
_PAREN_SINGLE_CITE = rf"{_AUTHOR_GROUP},?\s*(?:19|20)\d{{2}}[a-z]?"
_PAREN_CITATION_RE = (
    rf"\((?:(?:e\.g\.|see|cf\.|i\.e\.|compare),?\s+)?{_PAREN_SINGLE_CITE}"
    rf"(?:\s*;\s*{_PAREN_SINGLE_CITE})*\)"
)

# 3. Narrative author-year citations: Smith et al. (2024), Patel (2022)
_NARRATIVE_CITATION_RE = rf"\b{_AUTHOR_GROUP}\s+\((?:19|20)\d{{2}}[a-z]?\)"

CITATION_REGEX = re.compile(
    f"(?:{_BRACKET_CITATION_RE}|{_PAREN_CITATION_RE}|{_NARRATIVE_CITATION_RE})"
)

# Numerical metrics regex applied AFTER citation spans have been masked out.
_UNITS_PATTERN = (
    r"Kelvin|K|mK|microwatts?|uW|μW|mW|W|kW|MW|"
    r"microseconds?|us|μs|nanoseconds?|ns|milliseconds?|ms|seconds?|sec|s|"
    r"minutes?|min|hours?|hrs?|h|days?|weeks?|months?|mo|years?|yrs?|"
    r"pt|pts|points?|in|inch|inches|mm|cm|m|km|mg|g|kg|ug|μg|mL|L|"
    r"Hz|kHz|MHz|GHz|THz|KB|MB|GB|TB|PB|"
    r"educators?|students?|participants?|teachers?|faculty|fellows?|postdocs?|"
    r"patients?|subjects?|samples?|trials?|sites?|schools?|workshops?|papers?|"
    r"datasets?|qubits?|gates?|layers?|epochs?|iterations?|nodes?|cores?|pages?|FTE"
)

METRIC_REGEX = re.compile(
    rf"(?:USD\s*)?\$\s*\d{{1,3}}(?:,\d{{3}})*(?:\.\d+)?(?:\s*[kKmMbB](?:illion)?)?"
    rf"|\$\s*\d+(?:\.\d+)?(?:\s*[kKmMbB](?:illion)?)?"
    rf"|\b(?:n|N|p|R\^?2|r|F|t|z|SD|SE|CI)\s*(?:[<>=≤≥])\s*-?\d+(?:\.\d+)?(?:\s*[eE][+-]?\d+)?\b"
    rf"|[+-]?\d{{1,3}}(?:,\d{{3}})*(?:\.\d+)?\s*(?:%|percent)\b|[+-]?\d+(?:\.\d+)?%"
    rf"|\b\d{{1,3}}(?:,\d{{3}})*(?:\.\d+)?(?:\s*[-–]\s*\d+(?:\.\d+)?)?(?:\s+|-)(?:{_UNITS_PATTERN})\b"
    rf"|\b\d+(?:\.\d+)?\s*(?:[x×]|\^\s*[+-]?\d+|[eE][+-]?\d+|×\s*10\^?[+-]?\d+)\b"
    rf"|\b\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?\b|\b\d+\.\d+\b|\b\d+\b"
)

_WHITESPACE_RE = re.compile(r"\s+")

REWRITER_SYSTEM_PROMPT = """You are an expert Academic Grant Editor and Scientific Communications Strategist.
Your task is to revise the provided proposal paragraph to resolve the identified weakness while strictly honoring ALL immutable constraints and the target word-count trim window.

STRICT INVARIANTS:
1. IMMUTABLE CITATIONS: Every locked inline citation listed under LOCKED CITATIONS must appear verbatim in your rewritten text (exact characters, brackets, parentheses, years, and author formatting). Never delete, renumber, merge, or paraphrase a locked citation.
2. IMMUTABLE METRICS: Every quantitative metric listed under LOCKED NUMERICAL METRICS must remain factually intact in your rewritten text.
3. TARGET WORD COUNT WINDOW: Your rewritten paragraph word count MUST fall strictly within the specified [min_words, max_words] target window.
4. Return ONLY valid JSON matching:
{
  "rewritten_text": "revised publication-grade paragraph",
  "changes_made": ["concise summary of structural/rhetorical edit", ...]
}"""


class RewriteVerificationError(ValueError):
    """Raised when strict verification fails after all rewrite attempts."""

    def __init__(self, message: str, result: "ContextRewriteResult") -> None:
        super().__init__(message)
        self.result = result


class ExtractedConstraints(BaseModel):
    """Inline citations and quantitative metrics extracted before LLM invocation."""

    citations: List[str] = Field(default_factory=list)
    metrics: List[str] = Field(default_factory=list)


class _GeminiRewritePayload(BaseModel):
    rewritten_text: str
    changes_made: List[str] = Field(default_factory=list)


class ContextRewriteResult(BaseModel):
    """Complete rewrite output with pre- and post-generation verification telemetry."""

    original_text: str
    rewritten_text: str
    weakness_context: str
    target_trim_pct: float
    original_word_count: int = Field(..., ge=1)
    rewritten_word_count: int = Field(..., ge=0)
    actual_change_pct: float
    target_word_count: int = Field(..., ge=1)
    target_min_words: int = Field(..., ge=1)
    target_max_words: int = Field(..., ge=1)
    within_trim_window: bool
    lock_citations: bool
    locked_citations: List[str] = Field(default_factory=list)
    missing_citations: List[str] = Field(default_factory=list)
    citations_intact: bool
    citation_preservation_rate: float = Field(..., ge=0.0, le=1.0)
    locked_metrics: List[str] = Field(default_factory=list)
    missing_metrics: List[str] = Field(default_factory=list)
    metrics_intact: bool
    metric_preservation_rate: float = Field(..., ge=0.0, le=1.0)
    verification_passed: bool
    attempts: int = Field(..., ge=1)
    changes_made: List[str] = Field(default_factory=list)
    model_used: str = DEFAULT_GEMINI_MODEL


def count_words(text: str) -> int:
    """Count whitespace-delimited tokens matching standard grant word counters."""
    return len(text.split())


def _normalize_ws(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip()


def _ordered_unique(items: Sequence[str]) -> List[str]:
    seen = set()
    ordered: List[str] = []
    for item in items:
        cleaned = _normalize_ws(item)
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            ordered.append(cleaned)
    return ordered


def extract_immutable_constraints(text: str) -> ExtractedConstraints:
    """
    Extract inline citations and numerical metrics from `text`.
    Citation spans are masked prior to metric extraction so citation indices
    and publication years (e.g. '1' in '[1]' or '2024' in '(Smith et al., 2024)')
    are never misclassified as standalone numerical metrics.
    """
    citation_matches = list(CITATION_REGEX.finditer(text or ""))
    citations = _ordered_unique([m.group(0) for m in citation_matches])

    chars = list(text or "")
    for match in citation_matches:
        for idx in range(match.start(), match.end()):
            chars[idx] = " "
    masked_text = "".join(chars)

    metrics = _ordered_unique([m.group(0) for m in METRIC_REGEX.finditer(masked_text)])
    return ExtractedConstraints(citations=citations, metrics=metrics)


def compute_trim_window(
    original_word_count: int,
    target_trim_pct: float,
    tolerance_pct: float = DEFAULT_TRIM_TOLERANCE_PCT,
) -> Tuple[int, int, int]:
    """
    Compute (target_words, min_words, max_words) for a target percentage change.
    Negative `target_trim_pct` (e.g. -18.0 or -20.0) compresses the text.
    """
    if original_word_count <= 0:
        raise ValueError("original_text must contain at least one word.")
    if target_trim_pct <= -95.0 or target_trim_pct > 200.0:
        raise ValueError(
            f"target_trim_pct must be within (-95.0, 200.0], got {target_trim_pct}."
        )
    if tolerance_pct < 0.0:
        raise ValueError("tolerance_pct must be non-negative.")

    target_words = max(1, round(original_word_count * (1.0 + target_trim_pct / 100.0)))
    min_words = max(
        1,
        math.floor(original_word_count * (1.0 + (target_trim_pct - tolerance_pct) / 100.0)),
    )
    max_words = max(
        min_words,
        math.ceil(original_word_count * (1.0 + (target_trim_pct + tolerance_pct) / 100.0)),
    )

    # For negative trims, never let the upper bound equal or exceed the original count
    if target_trim_pct < 0.0 and original_word_count >= 5 and max_words >= original_word_count:
        max_words = max(min_words, original_word_count - 1)
    elif target_trim_pct > 0.0 and original_word_count >= 5 and min_words <= original_word_count:
        min_words = min(max_words, original_word_count + 1)

    return target_words, min_words, max_words


def _token_present(token: str, candidate_text: str) -> bool:
    norm_token = _normalize_ws(token)
    norm_text = _normalize_ws(candidate_text)
    if not norm_token:
        return True
    if norm_token.startswith("$"):
        pattern = rf"(?<![A-Za-z0-9$]){re.escape(norm_token)}(?![0-9])"
        return bool(re.search(pattern, norm_text))
    if norm_token[0].isalnum():
        pattern = rf"(?<![A-Za-z0-9]){re.escape(norm_token)}(?![A-Za-z0-9])"
        return bool(re.search(pattern, norm_text))
    return norm_token in norm_text


def verify_constraints(
    rewritten_text: str,
    constraints: ExtractedConstraints,
    original_word_count: int,
    min_words: int,
    max_words: int,
    lock_citations: bool,
) -> Dict[str, Any]:
    """Deterministically verify citation preservation, metric retention, and word count window."""
    missing_citations = [
        c for c in constraints.citations if not _token_present(c, rewritten_text)
    ]
    missing_metrics = [
        m for m in constraints.metrics if not _token_present(m, rewritten_text)
    ]

    total_cites = len(constraints.citations)
    total_metrics = len(constraints.metrics)
    citations_intact = len(missing_citations) == 0
    metrics_intact = len(missing_metrics) == 0

    cite_rate = (
        1.0 if total_cites == 0 else round((total_cites - len(missing_citations)) / total_cites, 4)
    )
    metric_rate = (
        1.0 if total_metrics == 0 else round((total_metrics - len(missing_metrics)) / total_metrics, 4)
    )

    rewritten_wc = count_words(rewritten_text)
    actual_change_pct = round(((rewritten_wc - original_word_count) / original_word_count) * 100.0, 2)
    within_trim_window = min_words <= rewritten_wc <= max_words
    verification_passed = (not lock_citations or citations_intact) and within_trim_window

    return {
        "missing_citations": missing_citations,
        "citations_intact": citations_intact,
        "citation_preservation_rate": cite_rate,
        "missing_metrics": missing_metrics,
        "metrics_intact": metrics_intact,
        "metric_preservation_rate": metric_rate,
        "rewritten_word_count": rewritten_wc,
        "actual_change_pct": actual_change_pct,
        "within_trim_window": within_trim_window,
        "verification_passed": verification_passed,
    }


class ContextPreservingRewriter:
    """
    Asynchronous context-preserving grant paragraph rewriter that locks inline
    citations and numerical metrics and enforces target length trim windows.
    """

    _FILLER_REPLACEMENTS: Tuple[Tuple[re.Pattern[str], str], ...] = (
        (re.compile(r"\bin order to\b", re.IGNORECASE), "to"),
        (re.compile(r"\bat the present time\b", re.IGNORECASE), "currently"),
        (re.compile(r"\bdue to the fact that\b", re.IGNORECASE), "because"),
        (re.compile(r"\ba large number of\b", re.IGNORECASE), "many"),
        (re.compile(r"\bfor the purpose of\b", re.IGNORECASE), "to"),
        (re.compile(r"\bit is important to note that\b", re.IGNORECASE), ""),
        (re.compile(r"\bit should be noted that\b", re.IGNORECASE), ""),
        (re.compile(r"\bin the context of\b", re.IGNORECASE), "in"),
        (re.compile(r"\bwith respect to\b", re.IGNORECASE), "regarding"),
        (re.compile(r"\bin addition to this,\s*", re.IGNORECASE), ""),
        (re.compile(r"\badditionally,\s*", re.IGNORECASE), ""),
        (re.compile(r"\bfurthermore,\s*", re.IGNORECASE), ""),
        (re.compile(r"\bmoreover,\s*", re.IGNORECASE), ""),
    )

    _REMOVABLE_MODIFIERS = frozenset({
        "very", "really", "basically", "essentially", "significantly", "substantially",
        "particularly", "specifically", "currently", "presently", "various", "several",
        "numerous", "quite", "rather", "overall", "also", "clearly", "effectively",
    })

    def __init__(
        self,
        gemini_client: Optional[Any] = None,
        model_name: Optional[str] = None,
        temperature: float = REWRITER_TEMPERATURE,
        tolerance_pct: float = DEFAULT_TRIM_TOLERANCE_PCT,
        max_retries: int = 2,
        allow_fallback: Optional[bool] = None,
    ) -> None:
        self.model_name = (model_name or os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip()
        self.temperature = float(temperature)
        self.tolerance_pct = float(tolerance_pct)
        self.max_retries = max(0, int(max_retries))
        self.allow_fallback = (
            mock_fallback_enabled_from_env() if allow_fallback is None else allow_fallback
        )
        self.gemini_client = resolve_gemini_client(client=gemini_client)

    @staticmethod
    def _build_prompt(
        original_text: str,
        weakness_context: str,
        constraints: ExtractedConstraints,
        target_trim_pct: float,
        original_wc: int,
        target_wc: int,
        min_words: int,
        max_words: int,
        lock_citations: bool,
        retry_feedback: Optional[str] = None,
    ) -> str:
        cites_block = (
            "\n".join(f"  - {c}" for c in constraints.citations)
            if (lock_citations and constraints.citations)
            else "  - None locked"
        )
        metrics_block = (
            "\n".join(f"  - {m}" for m in constraints.metrics)
            if constraints.metrics
            else "  - None extracted"
        )
        feedback_section = f"\nCORRECTION REQUIRED FROM PREVIOUS ATTEMPT:\n{retry_feedback}\n" if retry_feedback else ""

        return (
            f"IDENTIFIED WEAKNESS TO REMEDIATE:\n{weakness_context.strip() or 'Tighten prose while preserving technical claims.'}\n\n"
            f"WORD COUNT TARGET:\n"
            f"  - Original Word Count: {original_wc} words\n"
            f"  - Requested Change: {target_trim_pct:+.1f}%\n"
            f"  - Ideal Target: {target_wc} words (ALLOWED WINDOW: {min_words} to {max_words} words inclusive)\n\n"
            f"IMMUTABLE LOCKED CITATIONS (100% must remain verbatim):\n{cites_block}\n\n"
            f"IMMUTABLE LOCKED NUMERICAL METRICS:\n{metrics_block}\n"
            f"{feedback_section}\n"
            f"ORIGINAL PARAGRAPH:\n\"\"\"\n{original_text.strip()}\n\"\"\""
        )

    @staticmethod
    def _build_retry_feedback(verification: Dict[str, Any], min_words: int, max_words: int, lock_citations: bool) -> str:
        issues: List[str] = []
        if lock_citations and verification["missing_citations"]:
            issues.append(
                f"Missing locked citations that MUST appear verbatim: {verification['missing_citations']}."
            )
        if verification["missing_metrics"]:
            issues.append(
                f"Missing locked numerical metrics that MUST remain intact: {verification['missing_metrics']}."
            )
        if not verification["within_trim_window"]:
            issues.append(
                f"Word count was {verification['rewritten_word_count']}, outside the required [{min_words}, {max_words}] word window."
            )
        return " ".join(issues)

    def _deterministic_fallback_rewrite(
        self,
        original_text: str,
        weakness_context: str,
        constraints: ExtractedConstraints,
        target_wc: int,
        min_words: int,
        max_words: int,
        lock_citations: bool,
    ) -> Tuple[str, List[str]]:
        """
        Deterministic context-preserving compressor/expander for offline mode.
        Protects all locked citations and numerical metrics as atomic placeholders
        so they can never be dropped while trimming to the target word window.
        """
        protected: Dict[str, str] = {}
        placeholder_weights: Dict[str, int] = {}
        working = original_text.strip()
        raw_tokens = list(constraints.citations if lock_citations else []) + list(constraints.metrics)
        # Deduplicate and sort longest-first so compound citations/numbers match before substrings.
        tokens_to_protect = sorted(
            {tok for tok in raw_tokens if tok},
            key=len,
            reverse=True,
        )

        if tokens_to_protect:
            token_pattern = re.compile("|".join(re.escape(tok) for tok in tokens_to_protect))
            counter = 0

            def _protect_match(match: re.Match[str]) -> str:
                nonlocal counter
                literal = match.group(0)
                placeholder = f"__LOCKED_{counter}__"
                counter += 1
                protected[placeholder] = literal
                placeholder_weights[placeholder] = max(1, count_words(literal))
                return placeholder

            working = token_pattern.sub(_protect_match, working)

        def _effective_wc(token_list: Sequence[str]) -> int:
            total = 0
            for tok in token_list:
                phs = re.findall(r"__LOCKED_\d+__", tok)
                if phs:
                    total += sum(placeholder_weights.get(ph, 1) for ph in phs)
                else:
                    total += 1
            return total

        changes: List[str] = []
        for pattern, repl in self._FILLER_REPLACEMENTS:
            updated = pattern.sub(repl, working)
            if updated != working:
                working = updated
        if working != original_text.strip():
            changes.append("Condensed verbose connective phrases while retaining core scientific claims.")

        words = _normalize_ws(working).split()

        # Trim removable modifiers first while effective word count remains above target_wc
        current_wc = _effective_wc(words)
        if current_wc > target_wc:
            filtered: List[str] = []
            for tok in words:
                stripped = tok.strip(",.;:()").lower()
                if (
                    current_wc > target_wc
                    and "__LOCKED_" not in tok
                    and stripped in self._REMOVABLE_MODIFIERS
                ):
                    current_wc -= 1
                    continue
                filtered.append(tok)
            if len(filtered) < len(words):
                changes.append("Removed non-essential qualifiers to tighten narrative density.")
            words = filtered

        # If still above target_wc, deterministically prune non-locked interior words
        while _effective_wc(words) > target_wc and _effective_wc(words) > min_words:
            drop_idx: Optional[int] = None
            # Scan backwards avoiding first 3 words, final token, and any locked placeholders
            for i in range(len(words) - 2, 2, -1):
                tok = words[i]
                if "__LOCKED_" in tok or tok.endswith((".", "!", "?")):
                    continue
                drop_idx = i
                break
            if drop_idx is None:
                for i in range(len(words) - 1, -1, -1):
                    if "__LOCKED_" not in words[i]:
                        drop_idx = i
                        break
            if drop_idx is None:
                break
            words.pop(drop_idx)
        final_effective_wc = _effective_wc(words)
        if final_effective_wc < count_words(original_text):
            changes.append(f"Compressed narrative to {final_effective_wc} words targeting requested trim window.")

        # Handle expansion requests in fallback mode if below min_words
        if _effective_wc(words) < min_words:
            remediation_clause = (
                f"To address {weakness_context.strip().rstrip('.')}, this plan establishes verifiable "
                "quarterly milestones, quantitative evaluation benchmarks, and rigorous compliance monitoring."
            ).split()
            while _effective_wc(words) < min_words:
                needed = min_words - _effective_wc(words)
                words.extend(remediation_clause[: max(1, min(needed, len(remediation_clause)))])
            changes.append("Expanded narrative with concrete milestone and compliance context.")

        rebuilt = " ".join(words)
        if protected:
            rebuilt = re.sub(
                r"__LOCKED_\d+__",
                lambda match: protected.get(match.group(0), match.group(0)),
                rebuilt,
            )

        # Clean stray double punctuation or spacing around commas/periods
        rebuilt = re.sub(r"\s+([,.;:!?])", r"\1", rebuilt)
        rebuilt = _normalize_ws(rebuilt)
        if rebuilt and rebuilt[0].islower():
            rebuilt = rebuilt[0].upper() + rebuilt[1:]
        if rebuilt and rebuilt[-1] not in ".!?":
            rebuilt += "."

        return rebuilt, changes or ["Preserved all locked citations and metrics under deterministic condensation."]

    async def rewrite(
        self,
        original_text: str,
        weakness_context: str = "",
        target_trim_pct: float = -18.0,
        lock_citations: bool = True,
        strict: bool = False,
    ) -> ContextRewriteResult:
        """
        Rewrite `original_text` to remediate `weakness_context` within the
        `target_trim_pct` word-count window while locking inline citations and metrics.
        """
        cleaned_original = (original_text or "").strip()
        original_wc = count_words(cleaned_original)
        target_wc, min_words, max_words = compute_trim_window(
            original_word_count=original_wc,
            target_trim_pct=target_trim_pct,
            tolerance_pct=self.tolerance_pct,
        )
        constraints = extract_immutable_constraints(cleaned_original)

        if self.gemini_client is None:
            if not self.allow_fallback:
                raise RuntimeError("Gemini client is not configured and fallback mode is disabled.")
            rewritten_text, changes_made = self._deterministic_fallback_rewrite(
                original_text=cleaned_original,
                weakness_context=weakness_context,
                constraints=constraints,
                target_wc=target_wc,
                min_words=min_words,
                max_words=max_words,
                lock_citations=lock_citations,
            )
            verification = verify_constraints(
                rewritten_text=rewritten_text,
                constraints=constraints,
                original_word_count=original_wc,
                min_words=min_words,
                max_words=max_words,
                lock_citations=lock_citations,
            )
            result = ContextRewriteResult(
                original_text=cleaned_original,
                rewritten_text=rewritten_text,
                weakness_context=weakness_context,
                target_trim_pct=target_trim_pct,
                original_word_count=original_wc,
                target_word_count=target_wc,
                target_min_words=min_words,
                target_max_words=max_words,
                lock_citations=lock_citations,
                locked_citations=constraints.citations,
                locked_metrics=constraints.metrics,
                attempts=1,
                changes_made=changes_made,
                model_used=f"{self.model_name} (Fallback)",
                **verification,
            )
            if strict and not result.verification_passed:
                raise RewriteVerificationError(
                    "Fallback rewrite failed post-generation citation/trim verification.", result
                )
            return result

        config = types.GenerateContentConfig(
            system_instruction=REWRITER_SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=_GeminiRewritePayload,
            temperature=self.temperature,
        )

        last_result: Optional[ContextRewriteResult] = None
        retry_feedback: Optional[str] = None
        total_attempts = 1 + self.max_retries

        for attempt in range(1, total_attempts + 1):
            prompt = self._build_prompt(
                original_text=cleaned_original,
                weakness_context=weakness_context,
                constraints=constraints,
                target_trim_pct=target_trim_pct,
                original_wc=original_wc,
                target_wc=target_wc,
                min_words=min_words,
                max_words=max_words,
                lock_citations=lock_citations,
                retry_feedback=retry_feedback,
            )
            try:
                payload = await generate_structured_json(
                    client=self.gemini_client,
                    model_name=self.model_name,
                    contents=prompt,
                    config=config,
                )
                candidate_text = str(payload.get("rewritten_text", "")).strip()
                changes_made = [
                    str(c).strip() for c in payload.get("changes_made", []) if str(c).strip()
                ]
            except Exception as exc:
                logger.error("Gemini rewrite attempt %d failed: %s", attempt, exc)
                if attempt == total_attempts:
                    if not self.allow_fallback:
                        raise
                    fallback_text, fallback_changes = self._deterministic_fallback_rewrite(
                        original_text=cleaned_original,
                        weakness_context=weakness_context,
                        constraints=constraints,
                        target_wc=target_wc,
                        min_words=min_words,
                        max_words=max_words,
                        lock_citations=lock_citations,
                    )
                    verification = verify_constraints(
                        rewritten_text=fallback_text,
                        constraints=constraints,
                        original_word_count=original_wc,
                        min_words=min_words,
                        max_words=max_words,
                        lock_citations=lock_citations,
                    )
                    last_result = ContextRewriteResult(
                        original_text=cleaned_original,
                        rewritten_text=fallback_text,
                        weakness_context=weakness_context,
                        target_trim_pct=target_trim_pct,
                        original_word_count=original_wc,
                        target_word_count=target_wc,
                        target_min_words=min_words,
                        target_max_words=max_words,
                        lock_citations=lock_citations,
                        locked_citations=constraints.citations,
                        locked_metrics=constraints.metrics,
                        attempts=attempt,
                        changes_made=fallback_changes,
                        model_used=f"{self.model_name} (Fallback)",
                        **verification,
                    )
                    break
                retry_feedback = f"Previous attempt raised {type(exc).__name__}; return valid JSON."
                continue

            verification = verify_constraints(
                rewritten_text=candidate_text,
                constraints=constraints,
                original_word_count=original_wc,
                min_words=min_words,
                max_words=max_words,
                lock_citations=lock_citations,
            )
            last_result = ContextRewriteResult(
                original_text=cleaned_original,
                rewritten_text=candidate_text,
                weakness_context=weakness_context,
                target_trim_pct=target_trim_pct,
                original_word_count=original_wc,
                target_word_count=target_wc,
                target_min_words=min_words,
                target_max_words=max_words,
                lock_citations=lock_citations,
                locked_citations=constraints.citations,
                locked_metrics=constraints.metrics,
                attempts=attempt,
                changes_made=changes_made,
                model_used=self.model_name,
                **verification,
            )

            all_constraints_ok = (
                last_result.verification_passed and last_result.metrics_intact
            )
            if all_constraints_ok:
                return last_result

            retry_feedback = self._build_retry_feedback(
                verification=verification,
                min_words=min_words,
                max_words=max_words,
                lock_citations=lock_citations,
            )
            logger.warning(
                "Rewrite verification retry %d/%d: %s",
                attempt,
                total_attempts,
                retry_feedback,
            )

        assert last_result is not None
        if strict and not last_result.verification_passed:
            raise RewriteVerificationError(
                (
                    f"Rewrite verification failed after {last_result.attempts} attempt(s): "
                    f"citations_intact={last_result.citations_intact} "
                    f"(missing={last_result.missing_citations}), "
                    f"within_trim_window={last_result.within_trim_window} "
                    f"({last_result.rewritten_word_count} words vs [{min_words}, {max_words}])."
                ),
                last_result,
            )
        return last_result
