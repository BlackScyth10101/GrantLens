"""
================================================================================
GrantLens Week 5 - Institutional F&A Policy Evaluator & OSP Risk Brief
================================================================================
Deterministically audits proposal Indirect Cost (Facilities & Administrative,
F&A) rates against the university's configured cap (default 52.0% MTDC) using
Uniform Guidance MTDC exclusion rules and IEEE-754 safe Decimal arithmetic,
then generates a 3-bullet Office of Sponsored Programs (OSP) Executive Risk Brief.
================================================================================
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, Iterable, List, Literal, Optional, Sequence, Tuple, Union

from pydantic import BaseModel, Field

DEFAULT_FA_CAP_PCT = Decimal("52.00")
DEFAULT_SUBAWARD_MTDC_THRESHOLD = Decimal("25000.00")
TWO_PLACES = Decimal("0.01")

_INDIRECT_KEYWORDS = (
    "indirect",
    "f&a",
    "facilities & admin",
    "facilities and admin",
    "overhead",
)
_MTDC_EXCLUDED_KEYWORDS = (
    "equipment",
    "capital expenditure",
    "capital equipment",
    "tuition",
    "scholarship",
    "fellowship",
    "participant support",
    "off-site rent",
    "rental of off-site",
    "alterations and renovations",
    "patient care",
)
_SUBAWARD_KEYWORDS = ("subaward", "subcontract", "sub-award", "subrecipient")
_SUMMARY_ROW_RE = re.compile(
    r"^(?:grand\s+total|total\s+(?:direct(?:\s+and\s+indirect)?|project|requested|budget|costs?))\b",
    re.IGNORECASE,
)

# Extracts stated F&A rates such as "F&A rate of 55.0% MTDC" or "52.5% indirect cost"
_STATED_FA_RATE_RE = re.compile(
    r"(?:(?:f&a|facilities\s*(?:&|and)\s*administrative|indirect\s+cost(?:\s+rate)?|overhead)"
    r"[^.\n]{0,45}?\b(\d{1,3}(?:\.\d+)?)\s*%"
    r"|\b(\d{1,3}(?:\.\d+)?)\s*%\s*(?:mtdc|tdc|f&a|indirect(?:\s+cost)?))",
    re.IGNORECASE,
)


def _to_decimal(value: Union[int, float, str, Decimal]) -> Decimal:
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value).replace(",", "").replace("$", "").strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid numeric monetary/rate value: {value!r}") from exc


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


class InstitutionalPolicyConfig(BaseModel):
    """University Office of Sponsored Programs (OSP) F&A compliance configuration."""

    institution_name: str = "University Office of Sponsored Programs (OSP)"
    max_fa_rate_pct: Decimal = Field(
        default=DEFAULT_FA_CAP_PCT,
        ge=Decimal("0.00"),
        le=Decimal("100.00"),
    )
    rate_base: Literal["MTDC", "TDC"] = "MTDC"
    subaward_mtdc_threshold: Decimal = Field(
        default=DEFAULT_SUBAWARD_MTDC_THRESHOLD,
        ge=Decimal("0.00"),
    )
    rate_discrepancy_tolerance_pct: Decimal = Field(
        default=Decimal("0.25"),
        ge=Decimal("0.00"),
    )


class BudgetCategoryInput(BaseModel):
    """Normalized budget line item input compatible with ExtractedBudgetLine & ORM items."""

    category: str
    amount: Decimal
    description: Optional[str] = None
    is_indirect: Optional[bool] = None
    exclude_from_mtdc: Optional[bool] = None


class PolicyFinding(BaseModel):
    """Deterministic institutional compliance finding."""

    code: str
    severity: Literal["RED", "YELLOW", "GREEN"]
    message: str
    remediation_action: str


class InstitutionalPolicyResult(BaseModel):
    """Complete deterministic F&A audit outcome and 3-bullet OSP Executive Risk Brief."""

    institution_name: str
    proposal_title: str
    funding_agency: str
    compliant: bool
    cap_breached: bool
    configured_cap_pct: float
    rate_base: Literal["MTDC", "TDC"]
    stated_fa_rate_pct: Optional[float] = None
    effective_fa_rate_pct: Optional[float] = None
    evaluated_fa_rate_pct: float
    variance_pct: float
    total_direct_costs: Decimal
    mtdc_exclusions: Decimal
    mtdc_base: Decimal
    indirect_costs: Decimal
    max_allowed_indirect_costs: Decimal
    excess_indirect_dollars: Decimal
    total_project_cost: Decimal
    risk_level: Literal["LOW", "MODERATE", "HIGH", "CRITICAL"]
    osp_signoff_recommendation: Literal["APPROVE", "CONDITIONAL_HOLD", "REJECT_CAP_BREACH"]
    findings: List[PolicyFinding] = Field(default_factory=list)
    osp_executive_risk_brief: List[str] = Field(..., min_length=3, max_length=3)


class InstitutionalPolicyEvaluator:
    """
    Deterministic evaluator verifying Indirect Cost (F&A) compliance against the
    university's configured rate cap and producing a 3-bullet OSP Executive Risk Brief.
    """

    def __init__(self, config: Optional[InstitutionalPolicyConfig] = None) -> None:
        self.config = config or InstitutionalPolicyConfig()

    @staticmethod
    def extract_stated_fa_rate(budget_narrative_text: Optional[str]) -> Optional[Decimal]:
        """Extract the highest explicitly stated F&A rate percentage from narrative text."""
        if not budget_narrative_text:
            return None
        matches: List[Decimal] = []
        for match in _STATED_FA_RATE_RE.finditer(budget_narrative_text):
            raw_num = match.group(1) or match.group(2)
            if raw_num:
                rate = _quantize(_to_decimal(raw_num))
                if Decimal("0.00") <= rate <= Decimal("100.00"):
                    matches.append(rate)
        return max(matches) if matches else None

    @staticmethod
    def _coerce_budget_item(raw_item: Any) -> BudgetCategoryInput:
        if isinstance(raw_item, BudgetCategoryInput):
            return raw_item
        if isinstance(raw_item, dict):
            amount_val = raw_item.get("amount", raw_item.get("requested_amount", 0))
            return BudgetCategoryInput(
                category=str(raw_item.get("category") or raw_item.get("description") or "Other Direct"),
                amount=_to_decimal(amount_val),
                description=raw_item.get("description"),
                is_indirect=raw_item.get("is_indirect"),
                exclude_from_mtdc=raw_item.get("exclude_from_mtdc"),
            )
        # Compatible with schemas.ExtractedBudgetLine and models.BudgetLineItem
        category = getattr(raw_item, "category", None) or getattr(raw_item, "description", "Other Direct")
        amount_attr = getattr(raw_item, "amount", None)
        if amount_attr is None:
            amount_attr = getattr(raw_item, "requested_amount", 0)
        return BudgetCategoryInput(
            category=str(category),
            amount=_to_decimal(amount_attr),
            description=getattr(raw_item, "description", None),
        )

    def _aggregate_budget_items(
        self, budget_items: Sequence[Any]
    ) -> Tuple[Decimal, Decimal, Decimal, List[str]]:
        """
        Deterministically classify budget rows into Direct Costs, MTDC Exclusions,
        and Indirect (F&A) Costs following Uniform Guidance 2 CFR 200.
        """
        direct_total = Decimal("0.00")
        exclusions_total = Decimal("0.00")
        indirect_total = Decimal("0.00")
        exclusion_notes: List[str] = []

        for raw in budget_items:
            item = self._coerce_budget_item(raw)
            label = f"{item.category} {item.description or ''}".strip()
            label_lower = label.lower()

            if _SUMMARY_ROW_RE.match(item.category.strip()):
                continue

            is_indirect = (
                item.is_indirect
                if item.is_indirect is not None
                else any(kw in label_lower for kw in _INDIRECT_KEYWORDS)
            )
            if is_indirect:
                indirect_total += item.amount
                continue

            direct_total += item.amount

            if item.exclude_from_mtdc is True:
                exclusions_total += item.amount
                exclusion_notes.append(f"{item.category} (${_quantize(item.amount):,.2f})")
            elif item.exclude_from_mtdc is None:
                if any(kw in label_lower for kw in _SUBAWARD_KEYWORDS):
                    subaward_excess = max(
                        Decimal("0.00"),
                        item.amount - self.config.subaward_mtdc_threshold,
                    )
                    if subaward_excess > Decimal("0.00"):
                        exclusions_total += subaward_excess
                        exclusion_notes.append(
                            f"{item.category} >${self.config.subaward_mtdc_threshold:,.0f} "
                            f"(${_quantize(subaward_excess):,.2f})"
                        )
                elif any(kw in label_lower for kw in _MTDC_EXCLUDED_KEYWORDS):
                    exclusions_total += item.amount
                    exclusion_notes.append(f"{item.category} (${_quantize(item.amount):,.2f})")

        return (
            _quantize(direct_total),
            _quantize(exclusions_total),
            _quantize(indirect_total),
            exclusion_notes,
        )

    def evaluate_sync(
        self,
        proposed_fa_rate_pct: Optional[Union[float, Decimal]] = None,
        budget_items: Optional[Sequence[Any]] = None,
        total_direct_costs: Optional[Union[float, Decimal]] = None,
        indirect_costs: Optional[Union[float, Decimal]] = None,
        mtdc_exclusions: Optional[Union[float, Decimal]] = None,
        budget_narrative_text: Optional[str] = None,
        section_scores: Optional[Dict[str, float]] = None,
        proposal_title: str = "Submitted Grant Proposal",
        funding_agency: str = "NSF 24-500",
    ) -> InstitutionalPolicyResult:
        """Execute deterministic F&A cap verification and build the 3-bullet OSP risk brief."""
        agg_direct = Decimal("0.00")
        agg_exclusions = Decimal("0.00")
        agg_indirect = Decimal("0.00")
        exclusion_notes: List[str] = []

        if budget_items:
            agg_direct, agg_exclusions, agg_indirect, exclusion_notes = (
                self._aggregate_budget_items(budget_items)
            )

        resolved_direct = (
            _quantize(_to_decimal(total_direct_costs))
            if total_direct_costs is not None
            else agg_direct
        )
        resolved_exclusions = (
            _quantize(_to_decimal(mtdc_exclusions))
            if mtdc_exclusions is not None
            else agg_exclusions
        )
        resolved_indirect = (
            _quantize(_to_decimal(indirect_costs))
            if indirect_costs is not None
            else agg_indirect
        )

        if self.config.rate_base == "TDC":
            resolved_exclusions = Decimal("0.00")

        cost_base = max(Decimal("0.00"), _quantize(resolved_direct - resolved_exclusions))

        stated_rate: Optional[Decimal] = (
            _quantize(_to_decimal(proposed_fa_rate_pct))
            if proposed_fa_rate_pct is not None
            else self.extract_stated_fa_rate(budget_narrative_text)
        )

        effective_rate: Optional[Decimal] = None
        zero_base_indirect_violation = False
        if cost_base > Decimal("0.00") and resolved_indirect > Decimal("0.00"):
            effective_rate = _quantize((resolved_indirect / cost_base) * Decimal("100"))
        elif cost_base > Decimal("0.00") and resolved_indirect == Decimal("0.00") and budget_items is not None:
            effective_rate = Decimal("0.00")
        elif cost_base == Decimal("0.00") and resolved_indirect > Decimal("0.00"):
            # Indirect costs requested when 100% of direct costs are MTDC-excluded
            zero_base_indirect_violation = True
            effective_rate = Decimal("100.00")

        if stated_rate is None and effective_rate is None:
            raise ValueError(
                "Must provide proposed_fa_rate_pct, itemized budget_items/totals, "
                "or budget_narrative_text containing an F&A rate."
            )

        if stated_rate is not None and effective_rate is not None:
            evaluated_rate = max(stated_rate, effective_rate)
        else:
            evaluated_rate = effective_rate if effective_rate is not None else stated_rate  # type: ignore[assignment]

        cap_pct = _quantize(self.config.max_fa_rate_pct)
        cap_breached = evaluated_rate > cap_pct or zero_base_indirect_violation
        variance_pct = _quantize(evaluated_rate - cap_pct)

        if cost_base > Decimal("0.00"):
            max_allowed_indirect = _quantize((cost_base * cap_pct) / Decimal("100"))
            excess_indirect = max(
                Decimal("0.00"),
                _quantize(resolved_indirect - max_allowed_indirect),
            )
            if cap_breached and excess_indirect == Decimal("0.00"):
                # Stated rate breached cap even if itemized indirect was absent/understated
                projected_indirect = _quantize((cost_base * evaluated_rate) / Decimal("100"))
                excess_indirect = max(Decimal("0.00"), _quantize(projected_indirect - max_allowed_indirect))
        elif zero_base_indirect_violation:
            max_allowed_indirect = Decimal("0.00")
            excess_indirect = resolved_indirect
        else:
            max_allowed_indirect = Decimal("0.00")
            excess_indirect = Decimal("0.00")

        findings: List[PolicyFinding] = []

        if cap_breached:
            findings.append(
                PolicyFinding(
                    code="FA_CAP_BREACH",
                    severity="RED",
                    message=(
                        f"Indirect Cost (F&A) rate {evaluated_rate:.2f}% {self.config.rate_base} "
                        f"exceeds institutional cap of {cap_pct:.2f}% {self.config.rate_base} "
                        f"by +{variance_pct:.2f} percentage points"
                        + (
                            f" (${excess_indirect:,.2f} excess indirect charges)."
                            if excess_indirect > Decimal("0.00")
                            else "."
                        )
                    ),
                    remediation_action=(
                        f"Reduce indirect cost allocation to <= {cap_pct:.2f}% {self.config.rate_base}"
                        + (
                            f" (cut F&A request by at least ${excess_indirect:,.2f} to <= ${max_allowed_indirect:,.2f})."
                            if max_allowed_indirect > Decimal("0.00")
                            else "."
                        )
                    ),
                )
            )
        else:
            findings.append(
                PolicyFinding(
                    code="FA_RATE_COMPLIANT",
                    severity="GREEN",
                    message=(
                        f"Indirect Cost (F&A) rate {evaluated_rate:.2f}% {self.config.rate_base} "
                        f"is within the university's {cap_pct:.2f}% {self.config.rate_base} cap "
                        f"(headroom: {abs(variance_pct):.2f} percentage points)."
                    ),
                    remediation_action="No F&A rate adjustment required prior to OSP submission.",
                )
            )

        has_rate_discrepancy = False
        if (
            stated_rate is not None
            and effective_rate is not None
            and abs(stated_rate - effective_rate) > self.config.rate_discrepancy_tolerance_pct
        ):
            has_rate_discrepancy = True
            findings.append(
                PolicyFinding(
                    code="FA_RATE_DISCREPANCY",
                    severity="YELLOW",
                    message=(
                        f"Stated F&A rate ({stated_rate:.2f}%) diverges from calculated effective rate "
                        f"({effective_rate:.2f}% on ${cost_base:,.2f} {self.config.rate_base} base)."
                    ),
                    remediation_action=(
                        "Reconcile budget narrative rate disclosures with spreadsheet MTDC exclusions "
                        "(equipment, tuition remission, participant support, subawards > $25,000)."
                    ),
                )
            )

        if resolved_exclusions > Decimal("0.00"):
            ex_detail = ", ".join(exclusion_notes) if exclusion_notes else f"${resolved_exclusions:,.2f} excluded"
            findings.append(
                PolicyFinding(
                    code="MTDC_EXCLUSION_VERIFIED",
                    severity="GREEN",
                    message=(
                        f"Uniform Guidance MTDC exclusions totaling ${resolved_exclusions:,.2f} "
                        f"applied ({ex_detail}), yielding ${cost_base:,.2f} MTDC base."
                    ),
                    remediation_action="Retain exclusion schedule in budget justification appendix.",
                )
            )

        desk_reject_sections = [
            sec for sec, score in (section_scores or {}).items() if score < 60.0
        ]
        if desk_reject_sections:
            findings.append(
                PolicyFinding(
                    code="RUBRIC_DESK_REJECT_ALERT",
                    severity="YELLOW",
                    message=(
                        f"Section rubric audit flagged Desk-Reject Risk (<60) in: "
                        f"{', '.join(desk_reject_sections)}."
                    ),
                    remediation_action="Resolve critical narrative gaps before routing to AOR sign-off.",
                )
            )

        compliant = not cap_breached and not has_rate_discrepancy

        if cap_breached:
            risk_level: Literal["LOW", "MODERATE", "HIGH", "CRITICAL"] = (
                "CRITICAL"
                if (variance_pct >= Decimal("2.00") or excess_indirect >= Decimal("5000.00"))
                else "HIGH"
            )
            recommendation: Literal["APPROVE", "CONDITIONAL_HOLD", "REJECT_CAP_BREACH"] = (
                "REJECT_CAP_BREACH"
            )
        elif has_rate_discrepancy or desk_reject_sections:
            risk_level = "HIGH" if desk_reject_sections else "MODERATE"
            recommendation = "CONDITIONAL_HOLD"
        else:
            risk_level = "LOW"
            recommendation = "APPROVE"

        brief = self._build_osp_executive_risk_brief(
            proposal_title=proposal_title,
            funding_agency=funding_agency,
            cap_breached=cap_breached,
            cap_pct=cap_pct,
            evaluated_rate=evaluated_rate,
            variance_pct=variance_pct,
            cost_base=cost_base,
            resolved_direct=resolved_direct,
            resolved_exclusions=resolved_exclusions,
            resolved_indirect=resolved_indirect,
            max_allowed_indirect=max_allowed_indirect,
            excess_indirect=excess_indirect,
            stated_rate=stated_rate,
            effective_rate=effective_rate,
            has_rate_discrepancy=has_rate_discrepancy,
            desk_reject_sections=desk_reject_sections,
            recommendation=recommendation,
            risk_level=risk_level,
        )

        return InstitutionalPolicyResult(
            institution_name=self.config.institution_name,
            proposal_title=proposal_title,
            funding_agency=funding_agency,
            compliant=compliant,
            cap_breached=cap_breached,
            configured_cap_pct=float(cap_pct),
            rate_base=self.config.rate_base,
            stated_fa_rate_pct=float(stated_rate) if stated_rate is not None else None,
            effective_fa_rate_pct=float(effective_rate) if effective_rate is not None else None,
            evaluated_fa_rate_pct=float(evaluated_rate),
            variance_pct=float(variance_pct),
            total_direct_costs=resolved_direct,
            mtdc_exclusions=resolved_exclusions,
            mtdc_base=cost_base,
            indirect_costs=resolved_indirect,
            max_allowed_indirect_costs=max_allowed_indirect,
            excess_indirect_dollars=excess_indirect,
            total_project_cost=_quantize(resolved_direct + resolved_indirect),
            risk_level=risk_level,
            osp_signoff_recommendation=recommendation,
            findings=findings,
            osp_executive_risk_brief=brief,
        )

    def _build_osp_executive_risk_brief(
        self,
        *,
        proposal_title: str,
        funding_agency: str,
        cap_breached: bool,
        cap_pct: Decimal,
        evaluated_rate: Decimal,
        variance_pct: Decimal,
        cost_base: Decimal,
        resolved_direct: Decimal,
        resolved_exclusions: Decimal,
        resolved_indirect: Decimal,
        max_allowed_indirect: Decimal,
        excess_indirect: Decimal,
        stated_rate: Optional[Decimal],
        effective_rate: Optional[Decimal],
        has_rate_discrepancy: bool,
        desk_reject_sections: List[str],
        recommendation: str,
        risk_level: str,
    ) -> List[str]:
        """Generate exactly 3 executive summary bullets for OSP leadership."""
        # Bullet 1: F&A Rate Cap Compliance & Exposure
        if cap_breached:
            dollar_clause = (
                f" generating ${excess_indirect:,.2f} in unallowable indirect recovery above the ${max_allowed_indirect:,.2f} ceiling"
                if excess_indirect > Decimal("0.00")
                else ""
            )
            bullet_1 = (
                f"F&A Cap Breach ({risk_level}): '{proposal_title}' ({funding_agency}) requests "
                f"{evaluated_rate:.2f}% {self.config.rate_base}, exceeding the university's {cap_pct:.2f}% "
                f"{self.config.rate_base} cap by +{variance_pct:.2f}%{dollar_clause}."
            )
        else:
            headroom = abs(variance_pct)
            bullet_1 = (
                f"F&A Cap Verified ({risk_level}): '{proposal_title}' ({funding_agency}) proposes "
                f"{evaluated_rate:.2f}% {self.config.rate_base}, remaining compliant under the university's "
                f"{cap_pct:.2f}% {self.config.rate_base} cap with {headroom:.2f}% headroom."
            )

        # Bullet 2: Cost Base Integrity & Cross-Audit Alignment
        if cost_base > Decimal("0.00"):
            discrepancy_note = (
                f" Rate mismatch detected: narrative states {stated_rate:.2f}% vs {effective_rate:.2f}% calculated."
                if has_rate_discrepancy and stated_rate is not None and effective_rate is not None
                else " Budget spreadsheet math matches stated rate disclosures."
            )
            bullet_2 = (
                f"Cost Base & Reconciliation: Audited ${resolved_direct:,.2f} direct costs less "
                f"${resolved_exclusions:,.2f} {self.config.rate_base} exclusions (${cost_base:,.2f} base) "
                f"with ${resolved_indirect:,.2f} indirect costs.{discrepancy_note}"
            )
        elif resolved_direct > Decimal("0.00"):
            bullet_2 = (
                f"Cost Base & Reconciliation: Audited ${resolved_direct:,.2f} direct costs with "
                f"${resolved_exclusions:,.2f} {self.config.rate_base} exclusions ($0.00 eligible base), "
                f"rendering ${resolved_indirect:,.2f} in indirect costs unallowable."
            )
        else:
            bullet_2 = f"Cost Base & Reconciliation: Rate evaluated directly at {evaluated_rate:.2f}% {self.config.rate_base}. No itemized cost table supplied; rate evaluated from stated disclosure."

        if desk_reject_sections:
            bullet_2 += f" Rubric Desk-Reject Risk (<60) in: {', '.join(desk_reject_sections)}."

        # Bullet 3: OSP Sign-Off Directive & Remediation
        if recommendation == "REJECT_CAP_BREACH":
            cut_clause = (
                f"reduce indirect costs by ${excess_indirect:,.2f} (to <= ${max_allowed_indirect:,.2f}) and "
                if excess_indirect > Decimal("0.00")
                else ""
            )
            bullet_3 = (
                f"OSP Sign-Off Directive [HOLD — CAP BREACH]: Do not authorize institutional AOR submission; "
                f"instruct PI to {cut_clause}re-baseline the budget to <= {cap_pct:.2f}% {self.config.rate_base}."
            )
        elif recommendation == "CONDITIONAL_HOLD":
            reasons: List[str] = []
            if has_rate_discrepancy:
                reasons.append("reconcile stated vs. effective F&A rate variance")
            if desk_reject_sections:
                reasons.append(f"remediate Desk-Reject Risk sections ({', '.join(desk_reject_sections)})")
            bullet_3 = (
                f"OSP Sign-Off Directive [CONDITIONAL HOLD]: Hold institutional sign-off until PI completes: "
                f"{'; '.join(reasons)}."
            )
        else:
            bullet_3 = (
                "OSP Sign-Off Directive [APPROVED FOR ROUTING]: F&A rate, MTDC exclusion base, and policy "
                "thresholds satisfy university NICRA controls; cleared for Authorized Organizational Representative (AOR) sign-off."
            )

        return [bullet_1, bullet_2, bullet_3]

    async def evaluate(
        self,
        proposed_fa_rate_pct: Optional[Union[float, Decimal]] = None,
        budget_items: Optional[Sequence[Any]] = None,
        total_direct_costs: Optional[Union[float, Decimal]] = None,
        indirect_costs: Optional[Union[float, Decimal]] = None,
        mtdc_exclusions: Optional[Union[float, Decimal]] = None,
        budget_narrative_text: Optional[str] = None,
        section_scores: Optional[Dict[str, float]] = None,
        proposal_title: str = "Submitted Grant Proposal",
        funding_agency: str = "NSF 24-500",
    ) -> InstitutionalPolicyResult:
        """Asynchronously execute deterministic institutional F&A policy evaluation."""
        return self.evaluate_sync(
            proposed_fa_rate_pct=proposed_fa_rate_pct,
            budget_items=budget_items,
            total_direct_costs=total_direct_costs,
            indirect_costs=indirect_costs,
            mtdc_exclusions=mtdc_exclusions,
            budget_narrative_text=budget_narrative_text,
            section_scores=section_scores,
            proposal_title=proposal_title,
            funding_agency=funding_agency,
        )
