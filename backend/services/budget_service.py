"""
GrantLens Deterministic Budget-to-Narrative Reconciliation Service.

Reconciles tabular financial line items extracted via pdfplumber against dollar
claims in the proposal's Budget Justification narrative, returning itemized
discrepancies, SRO executive verdicts, and exact $0.00 variance confirmation.
"""

from __future__ import annotations

import logging
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional

from models import FindingCategory, FindingSeverity
from schemas import ExtractedBudgetLine

logger = logging.getLogger("grantlens.budget_service")

NARRATIVE_BUDGET_REGEXES = [
    re.compile(
        r"(?:total\s+(?:direct\s+)?(?:and\s+indirect\s+)?(?:costs?|budget|funding|requested)|requesting(?:\s+a)?\s+total\s+of|budget\s+totals?)\s*(?:of|is|to|:)?\s*\$?\s*([\d,]+(?:\.\d{2})?)",
        re.IGNORECASE,
    ),
    re.compile(
        r"\$\s*([\d,]+(?:\.\d{2})?)\s*(?:total|in\s+total|requested|budget|across\s+\d+)",
        re.IGNORECASE,
    ),
    re.compile(
        r"total\s+direct\s+costs?\s*[:\s]\s*\$?\s*([\d,]+(?:\.\d{2})?)",
        re.IGNORECASE,
    ),
]

_DOLLAR_REGEX = re.compile(
    r"\$\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{2})?|[0-9]+(?:\.[0-9]{2})?)"
)

_STOP_CATEGORY_WORDS = frozenset(
    {"and", "the", "for", "with", "cost", "costs", "direct", "indirect", "total"}
)


class BudgetReconciliationService:
    """
    Evaluates financial consistency between tabular budget line items and
    textual project narrative justifications.
    """

    @staticmethod
    def _parse_decimal(val_str: Any) -> Optional[Decimal]:
        if val_str is None or val_str == "":
            return None
        cleaned = re.sub(r"[^\d.]", "", str(val_str).strip())
        if not cleaned or cleaned == ".":
            return None
        try:
            return Decimal(cleaned).quantize(Decimal("0.01"))
        except InvalidOperation:
            return None

    @classmethod
    def extract_narrative_budget_claims(cls, text: str) -> List[Decimal]:
        """Extract candidate total requested funding figures mentioned in narrative prose."""
        candidates: List[Decimal] = []
        if not text:
            return candidates

        for regex in NARRATIVE_BUDGET_REGEXES:
            for match in regex.finditer(text):
                dec = cls._parse_decimal(match.group(1))
                if dec and dec > Decimal("1000.00"):
                    candidates.append(dec)
        return candidates

    @classmethod
    def calculate_tabular_total(cls, budget_items: List[Any]) -> Decimal:
        """Compute definitive total from extracted tabular budget line items."""
        total_explicit = Decimal("0.00")
        subtotal_sum = Decimal("0.00")

        for item in budget_items:
            if isinstance(item, ExtractedBudgetLine):
                cat = item.category.lower()
                desc = item.description.lower()
                amt = Decimal(str(item.amount)).quantize(Decimal("0.01"))
            elif isinstance(item, dict):
                cat = str(item.get("category", "")).lower()
                desc = str(item.get("description", "")).lower()
                amt = cls._parse_decimal(
                    item.get("amount") or item.get("requested_amount")
                ) or Decimal("0.00")
            elif hasattr(item, "requested_amount"):
                cat = str(getattr(item, "category", "")).lower()
                desc = cat
                amt = Decimal(str(getattr(item, "requested_amount", "0.00"))).quantize(
                    Decimal("0.01")
                )
            else:
                continue

            if "total" in cat or "total" in desc:
                if amt > total_explicit:
                    total_explicit = amt
            else:
                subtotal_sum += amt

        return total_explicit if total_explicit > Decimal("0.00") else subtotal_sum

    @classmethod
    def reconcile_submission_items(
        cls,
        budget_items: List[Any],
        page_text_map: Dict[int, str],
    ) -> Dict[str, Any]:
        """
        Reconcile each tabular budget line item against prose sentences across
        `page_text_map`, returning line-item breakdowns and overall $0.00 variance verdict.
        """
        line_results: List[Dict[str, Any]] = []
        total_tabular = Decimal("0.00")
        total_narrative = Decimal("0.00")

        # Prioritize pages that explicitly mention budget justification
        ordered_pages = sorted(
            page_text_map.items(),
            key=lambda kv: (0 if "budget justification" in kv[1].lower() else 1, kv[0]),
        )

        for item in budget_items:
            if isinstance(item, ExtractedBudgetLine):
                cat_name = item.category
                tab_amt = Decimal(str(item.amount)).quantize(Decimal("0.01"))
            elif isinstance(item, dict):
                cat_name = str(item.get("category", "Budget Item"))
                tab_amt = cls._parse_decimal(
                    item.get("amount") or item.get("requested_amount")
                ) or Decimal("0.00")
            else:
                cat_name = str(getattr(item, "category", "Budget Item"))
                tab_amt = Decimal(
                    str(getattr(item, "requested_amount", "0.00"))
                ).quantize(Decimal("0.01"))

            if "total" in cat_name.lower():
                continue

            total_tabular += tab_amt

            cat_keywords = [
                word.lower()
                for word in re.findall(r"\b[A-Za-z0-9]{2,}\b", cat_name)
                if word.lower() not in _STOP_CATEGORY_WORDS
            ]
            if "pi" in cat_keywords:
                cat_keywords.extend(["principal", "investigator"])
            if "indirect" in cat_name.lower() or "f&a" in cat_name.lower():
                cat_keywords.extend(["indirect", "overhead", "f&a", "facilities"])

            found_quote: Optional[str] = None
            found_page: int = 1
            found_narrative_amount: Optional[Decimal] = None

            for page_num, ptext in ordered_pages:
                sentences = re.split(r"(?<!\d)\.(?!\d)\s+|\n+", ptext)
                for sentence in sentences:
                    sent_clean = sentence.strip()
                    if not sent_clean or len(sent_clean) < 20:
                        continue
                    upper = sent_clean.upper()
                    if (
                        "\t" in sent_clean
                        or "TABLE " in upper
                        or "TOTAL REQUESTED" in upper
                        or "CATEGORY AMOUNT" in upper
                    ):
                        continue

                    sent_lower = sent_clean.lower()
                    if not any(kw in sent_lower for kw in cat_keywords):
                        continue

                    dollars = _DOLLAR_REGEX.findall(sent_clean)
                    if not dollars:
                        continue

                    parsed_amounts: List[Decimal] = []
                    for d in dollars:
                        dec = cls._parse_decimal(d)
                        if dec is not None:
                            parsed_amounts.append(dec)

                    if not parsed_amounts:
                        continue

                    if tab_amt in parsed_amounts:
                        found_narrative_amount = tab_amt
                        found_quote = sent_clean
                        found_page = page_num
                        break
                    elif found_narrative_amount is None:
                        found_narrative_amount = parsed_amounts[0]
                        found_quote = sent_clean
                        found_page = page_num

                if found_narrative_amount == tab_amt:
                    break

            if found_narrative_amount is None:
                narrative_amt = Decimal("0.00")
                delta_amt = tab_amt
                item_status = "FATAL_ERROR"
                quote_text = (
                    f"No explicit narrative justification found for '{cat_name}' in proposal manuscript."
                )
                remediation = (
                    f"Add a Budget Justification sentence detailing the requested ${tab_amt:,.2f} for {cat_name}."
                )
            else:
                narrative_amt = found_narrative_amount
                delta_amt = (tab_amt - narrative_amt).quantize(Decimal("0.01"))
                quote_text = found_quote or f"Justification for {cat_name} at ${narrative_amt:,.2f}."
                if delta_amt == Decimal("0.00"):
                    item_status = "PASSED"
                    remediation = "Verified compliant: Tabular and narrative figures reconcile perfectly."
                elif abs(delta_amt) <= Decimal("5000.00") or (
                    tab_amt > 0 and abs(delta_amt) / tab_amt <= Decimal("0.05")
                ):
                    item_status = "WARNING"
                    remediation = (
                        f"Minor variance of ${abs(delta_amt):,.2f} detected between table "
                        f"(${tab_amt:,.2f}) and narrative (${narrative_amt:,.2f})."
                    )
                else:
                    item_status = "FATAL_ERROR"
                    remediation = (
                        f"Significant discrepancy of ${abs(delta_amt):,.2f} detected between table "
                        f"(${tab_amt:,.2f}) and narrative (${narrative_amt:,.2f})."
                    )

            total_narrative += narrative_amt
            line_results.append(
                {
                    "category": cat_name,
                    "tabular_amount": tab_amt,
                    "narrative_amount": narrative_amt,
                    "delta_amount": delta_amt,
                    "status": item_status,
                    "narrative_quote": quote_text,
                    "page_number": found_page,
                    "remediation_note": remediation,
                }
            )

        net_delta = (total_tabular - total_narrative).quantize(Decimal("0.01"))
        discrepancies_count = sum(1 for row in line_results if row["status"] != "PASSED")

        if any(row["status"] == "FATAL_ERROR" for row in line_results):
            overall_status = "FATAL_ERROR"
            variance_display = f"${abs(net_delta):,.2f} Variance"
            summary_verdict = (
                f"SRO Financial Audit Alert: Fatal discrepancies detected across {discrepancies_count} "
                f"line item(s) with a net financial variance of ${abs(net_delta):,.2f}."
            )
        elif any(row["status"] == "WARNING" for row in line_results):
            overall_status = "WARNING"
            variance_display = f"${abs(net_delta):,.2f} Variance"
            summary_verdict = (
                f"SRO Financial Audit Warning: Minor variances identified across {discrepancies_count} "
                f"line item(s) with a net financial variance of ${abs(net_delta):,.2f}."
            )
        else:
            overall_status = "PASSED"
            variance_display = "$0.00 Variance"
            summary_verdict = (
                f"SRO Financial Audit: Full compliance verified. All {len(line_results)} tabular line items "
                "reconcile 100% with narrative justification ($0.00 variance). Proposal is cleared for institutional submission."
            )

        return {
            "status": overall_status,
            "items": line_results,
            "total_tabular_amount": total_tabular,
            "total_narrative_amount": total_narrative,
            "delta_amount": net_delta,
            "discrepancies_count": discrepancies_count,
            "variance_display": variance_display,
            "executive_summary": summary_verdict,
        }

    @classmethod
    def reconcile(
        cls,
        budget_items: List[Any],
        narrative_text: str,
    ) -> Dict[str, Any]:
        """Lightweight summary reconciliation between tabular budget items and narrative claims."""
        tabular_total = cls.calculate_tabular_total(budget_items)

        if tabular_total == Decimal("0.00") and narrative_text:
            for line in narrative_text.split("\n"):
                if any(
                    kw in line.lower()
                    for kw in (
                        "total direct costs",
                        "total direct and indirect",
                        "total budget costs",
                    )
                ):
                    line_clean = cls._parse_decimal(line)
                    if line_clean and line_clean > tabular_total:
                        tabular_total = line_clean

        narrative_candidates = cls.extract_narrative_budget_claims(narrative_text)
        chosen_narrative: Optional[Decimal] = None
        discrepancy = Decimal("0.00")
        is_mismatch = False

        if tabular_total > Decimal("0.00") and narrative_candidates:
            mismatch_cands = [
                c for c in narrative_candidates if abs(c - tabular_total) >= Decimal("1.00")
            ]
            if mismatch_cands:
                chosen_narrative = mismatch_cands[0]
                discrepancy = abs(chosen_narrative - tabular_total).quantize(Decimal("0.01"))
                is_mismatch = True
            else:
                chosen_narrative = tabular_total
        elif narrative_candidates:
            chosen_narrative = max(narrative_candidates)

        if is_mismatch:
            status_val = "FATAL_ERROR"
            finding = {
                "severity": FindingSeverity.RED.value,
                "category": FindingCategory.BUDGET.value,
                "message": (
                    f"Deterministic budget discrepancy detected: Tabular budget items total "
                    f"${tabular_total:,.2f}, but narrative justification claims ${chosen_narrative:,.2f} "
                    f"(Mismatch of ${discrepancy:,.2f})."
                ),
                "remediation_advice": (
                    "Ensure that direct, indirect, and total funding amounts in the Budget Justification "
                    "narrative match the tabular budget spreadsheet down to the exact dollar."
                ),
                "discrepancy_amount": float(discrepancy),
            }
        else:
            status_val = "PASSED"
            finding = None

        return {
            "tabular_total": tabular_total,
            "narrative_total": chosen_narrative,
            "discrepancy": discrepancy,
            "is_discrepancy": is_mismatch,
            "status": status_val,
            "finding": finding,
        }
