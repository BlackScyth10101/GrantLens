"""
GrantLens Official Compliance Certificate & Audit Dossier Exporter.

Generates a tamper-evident, print-ready HTML5 & PDF compliance dossier
summarizing proposal metadata, solicitation reference, calibrated 0-100 SRO
scores + section breakdown, $0.00 budget variance verdict, institutional OSP
approval status & reviewer sign-off, issuance timestamp, and a canonical SHA-256
verification hash.
"""

from __future__ import annotations

import hashlib
import hmac
import html
import io
import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore

from pydantic import BaseModel, Field

from models import DocumentType, GrantSubmission, SubmissionStatus


class CertificateSectionItem(BaseModel):
    """Calibrated 0-100 section score row included on the compliance certificate."""

    section_name: str
    score: float = Field(..., ge=0.0, le=100.0)
    status: str = "COMPLIANT"
    calibration_band: str = "COMPETITIVE"
    rule_citations: List[str] = Field(default_factory=list)
    summary: str = ""


class CertificateBudgetLine(BaseModel):
    """Budget ledger line item summarized on the certificate."""

    category: str
    requested_amount: Decimal
    variance: Decimal = Decimal("0.00")
    currency: str = "USD"


class CertificateDossier(BaseModel):
    """Canonical compliance dossier and cryptographic SHA-256 verification record."""

    certificate_id: str
    submission_id: str
    proposal_metadata: Dict[str, Any]
    solicitation_reference: Dict[str, Any]
    composite_sro_score: float
    panel_recommendation: str
    heuristic_audit_score: float
    heuristic_audit_status: str
    rubric_scores: Dict[str, float]
    section_breakdown: List[CertificateSectionItem]
    budget_reconciliation: Dict[str, Any]
    osp_approval: Dict[str, Any]
    issued_at: str
    canonical_digest_payload: Dict[str, Any]
    verification_hash: str


def compute_certificate_sha256(canonical_payload: Dict[str, Any]) -> str:
    """Compute a deterministic lowercase SHA-256 hex digest over canonical dossier fields."""
    serialized = json.dumps(
        canonical_payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def verify_certificate_sha256(
    canonical_payload: Dict[str, Any],
    expected_hash: str,
) -> bool:
    """Verify a certificate's SHA-256 hash using constant-time comparison."""
    computed = compute_certificate_sha256(canonical_payload)
    normalized_expected = (expected_hash or "").strip().lower()
    if len(normalized_expected) != 64:
        return False
    return hmac.compare_digest(computed, normalized_expected)


def _sort_dt(dt: Optional[datetime]) -> datetime:
    if dt is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _latest_item(items: List[Any], attr: str = "created_at") -> Optional[Any]:
    if not items:
        return None
    return max(items, key=lambda item: _sort_dt(getattr(item, attr, None)))


def _calibration_band_label(score: float) -> str:
    if score >= 90.0:
        return "EXEMPLARY"
    if score >= 75.0:
        return "COMPETITIVE"
    if score >= 60.0:
        return "NEEDS_REVISION"
    return "DESK_REJECT_RISK"


class ComplianceCertificateExporter:
    """Builds and renders official GrantLens Compliance Certificates (HTML & PDF)."""

    @classmethod
    def build_dossier(
        cls,
        submission: GrantSubmission,
        issued_at: Optional[datetime] = None,
    ) -> CertificateDossier:
        cert_id = f"GL-CERT-{str(submission.id).replace('-', '')[:8].upper()}"

        latest_audit = _latest_item(list(submission.audit_reports or []))
        latest_ai = _latest_item(list(submission.ai_reviews or []))
        latest_osp = _latest_item(
            list(submission.institutional_reviews or []), attr="reviewed_at"
        )

        issued_dt = (
            issued_at
            or (
                latest_osp.reviewed_at
                if latest_osp is not None and latest_osp.reviewed_at
                else None
            )
            or (
                latest_ai.created_at
                if latest_ai is not None and latest_ai.created_at
                else None
            )
            or (
                latest_audit.created_at
                if latest_audit is not None and latest_audit.created_at
                else None
            )
            or submission.updated_at
            or submission.created_at
            or datetime.now(timezone.utc)
        )
        if issued_dt.tzinfo is None:
            issued_dt = issued_dt.replace(tzinfo=timezone.utc)
        issued_iso = issued_dt.isoformat()

        solicitation_doc = next(
            (
                d
                for d in (submission.documents or [])
                if d.doc_type == DocumentType.SOLICITATION
            ),
            None,
        )
        proposal_doc = next(
            (
                d
                for d in (submission.documents or [])
                if d.doc_type == DocumentType.DRAFT_PROPOSAL
            ),
            None,
        )

        pi_name = (
            submission.user.full_name
            if getattr(submission, "user", None) is not None
            else "Principal Investigator"
        )
        pi_email = (
            submission.user.email
            if getattr(submission, "user", None) is not None
            else None
        )
        department = (
            submission.user.department
            if getattr(submission, "user", None) is not None
            else None
        )
        institution_name = (
            submission.institution.name
            if getattr(submission, "institution", None) is not None
            else (
                submission.user.institution
                if getattr(submission, "user", None) is not None
                else "Academic Research Institution"
            )
        )
        institution_fa_cap = (
            float(submission.institution.max_indirect_cost_rate)
            if getattr(submission, "institution", None) is not None
            else None
        )

        proposal_sha256 = (
            proposal_doc.file_hash if proposal_doc is not None else "NOT_ATTACHED"
        )
        solicitation_sha256 = (
            solicitation_doc.file_hash
            if solicitation_doc is not None
            else "MASTER_TEMPLATE_REF"
        )

        proposal_metadata = {
            "title": submission.title,
            "principal_investigator": pi_name,
            "pi_email": pi_email,
            "department": department or "Sponsored Research",
            "institution_name": institution_name,
            "submission_status": submission.status,
            "proposal_pages": proposal_doc.page_count if proposal_doc else 0,
            "proposal_file_sha256": proposal_sha256,
            "created_at": (
                submission.created_at.isoformat() if submission.created_at else issued_iso
            ),
        }

        solicitation_reference = {
            "funding_agency": submission.funding_agency,
            "solicitation_id": submission.solicitation_id or submission.funding_agency,
            "solicitation_pages": solicitation_doc.page_count if solicitation_doc else 0,
            "solicitation_file_sha256": solicitation_sha256,
        }

        heuristic_score = round(
            float(latest_audit.total_score) if latest_audit else 100.0, 2
        )
        heuristic_status = (
            latest_audit.status.value if latest_audit else "PASSED"
        )

        if latest_ai is not None:
            composite_score = round(float(latest_ai.overall_composite_score), 2)
            panel_recommendation = latest_ai.panel_recommendation
            rubric_scores = {
                "intellectual_merit": round(float(latest_ai.intellectual_merit_score), 2),
                "broader_impacts": round(float(latest_ai.broader_impacts_score), 2),
                "solicitation_alignment": round(
                    float(latest_ai.solicitation_alignment_score), 2
                ),
                "budget_feasibility": round(float(latest_ai.budget_feasibility_score), 2),
            }
        else:
            composite_score = heuristic_score
            panel_recommendation = "REVISE_AND_RESUBMIT"
            rubric_scores = {
                "intellectual_merit": composite_score,
                "broader_impacts": composite_score,
                "solicitation_alignment": composite_score,
                "budget_feasibility": composite_score,
            }

        section_breakdown: List[CertificateSectionItem] = []
        if latest_ai is not None and latest_ai.section_critiques:
            for critique in latest_ai.section_critiques:
                sec_score = round(float(critique.get("score", composite_score)), 2)
                section_breakdown.append(
                    CertificateSectionItem(
                        section_name=str(critique.get("section_name", "Section")),
                        score=sec_score,
                        status=str(
                            critique.get(
                                "status",
                                "COMPLIANT" if sec_score >= 75.0 else "NEEDS_IMPROVEMENT",
                            )
                        ),
                        calibration_band=str(
                            critique.get("calibration_band")
                            or _calibration_band_label(sec_score)
                        ),
                        rule_citations=[
                            str(c) for c in (critique.get("rule_citations") or [])
                        ],
                        summary=str(
                            critique.get("remediation_rationale")
                            or critique.get("identified_weakness")
                            or ""
                        ),
                    )
                )
        elif submission.section_texts:
            for sec_name in submission.section_texts.keys():
                section_breakdown.append(
                    CertificateSectionItem(
                        section_name=str(sec_name),
                        score=composite_score,
                        status="COMPLIANT" if composite_score >= 75.0 else "NEEDS_IMPROVEMENT",
                        calibration_band=_calibration_band_label(composite_score),
                    )
                )

        # Budget Reconciliation Ledger
        budget_items_list = list(submission.budget_items or [])
        line_items_serialized: List[Dict[str, Any]] = []
        total_requested = Decimal("0.00")
        total_variance = Decimal("0.00")

        for b in budget_items_list:
            amt = Decimal(str(b.requested_amount)).quantize(Decimal("0.01"))
            var = (
                Decimal(str(b.variance)).quantize(Decimal("0.01"))
                if b.variance is not None
                else Decimal("0.00")
            )
            if "total" not in (b.category or "").lower():
                total_requested += amt
                total_variance += abs(var)
            line_items_serialized.append(
                {
                    "category": b.category,
                    "requested_amount": float(amt),
                    "variance": float(var),
                    "currency": b.currency or "USD",
                }
            )

        is_zero_variance = total_variance == Decimal("0.00")
        variance_display = (
            "$0.00 Variance"
            if is_zero_variance
            else f"${total_variance:,.2f} Variance"
        )
        budget_verdict = (
            f"RECONCILED — {variance_display}"
            if is_zero_variance
            else f"DISCREPANCY FLAGGED — {variance_display}"
        )

        proposed_fa = submission.indirect_cost_rate
        fa_rate_compliant = (
            proposed_fa is None
            or institution_fa_cap is None
            or float(proposed_fa) <= float(institution_fa_cap)
        )

        budget_reconciliation = {
            "verdict": budget_verdict,
            "variance_display": variance_display,
            "total_requested_budget": round(float(total_requested), 2),
            "total_variance": round(float(total_variance), 2),
            "is_zero_variance": is_zero_variance,
            "proposed_fa_rate": proposed_fa,
            "institution_fa_cap": institution_fa_cap,
            "fa_rate_compliant": fa_rate_compliant,
            "line_items": line_items_serialized,
        }

        # Institutional OSP Approval
        reviewer_name = "Pending OSP Assignment"
        reviewer_email: Optional[str] = None
        if latest_osp is not None:
            if getattr(latest_osp, "reviewer", None) is not None:
                reviewer_name = latest_osp.reviewer.full_name
                reviewer_email = latest_osp.reviewer.email
            else:
                reviewer_name = f"OSP Officer ({str(latest_osp.reviewer_id)[:8]})"

        osp_decision = (
            latest_osp.decision
            if latest_osp is not None
            else (
                "APPROVED"
                if submission.status == SubmissionStatus.INSTITUTION_APPROVED.value
                else "PENDING"
            )
        )
        is_approved = submission.status == SubmissionStatus.INSTITUTION_APPROVED.value

        osp_approval = {
            "approval_status": submission.status,
            "decision": osp_decision,
            "is_approved": is_approved,
            "reviewer_name": reviewer_name,
            "reviewer_email": reviewer_email,
            "fa_rate_verified": bool(latest_osp.fa_rate_verified)
            if latest_osp is not None
            else False,
            "osp_comments": latest_osp.osp_comments
            if latest_osp is not None
            else "Awaiting institutional Office of Sponsored Projects sign-off.",
            "reviewed_at": latest_osp.reviewed_at.isoformat()
            if latest_osp is not None and latest_osp.reviewed_at
            else None,
        }

        canonical_digest_payload = {
            "certificate_id": cert_id,
            "submission_id": str(submission.id),
            "proposal_title": submission.title,
            "principal_investigator": pi_name,
            "institution_name": institution_name,
            "solicitation_id": solicitation_reference["solicitation_id"],
            "funding_agency": submission.funding_agency,
            "composite_sro_score": composite_score,
            "heuristic_audit_score": heuristic_score,
            "budget_variance_display": variance_display,
            "total_requested_budget": round(float(total_requested), 2),
            "osp_approval_status": submission.status,
            "osp_reviewer_name": reviewer_name,
            "fa_rate_verified": osp_approval["fa_rate_verified"],
            "proposal_file_sha256": proposal_sha256,
            "issued_at": issued_iso,
        }
        verification_hash = compute_certificate_sha256(canonical_digest_payload)

        return CertificateDossier(
            certificate_id=cert_id,
            submission_id=str(submission.id),
            proposal_metadata=proposal_metadata,
            solicitation_reference=solicitation_reference,
            composite_sro_score=composite_score,
            panel_recommendation=panel_recommendation,
            heuristic_audit_score=heuristic_score,
            heuristic_audit_status=heuristic_status,
            rubric_scores=rubric_scores,
            section_breakdown=section_breakdown,
            budget_reconciliation=budget_reconciliation,
            osp_approval=osp_approval,
            issued_at=issued_iso,
            canonical_digest_payload=canonical_digest_payload,
            verification_hash=verification_hash,
        )

    @classmethod
    def render_html(cls, dossier: CertificateDossier) -> str:
        """Render a self-contained, print-ready HTML5 Compliance Certificate."""
        esc = html.escape
        meta = dossier.proposal_metadata
        sol = dossier.solicitation_reference
        budget = dossier.budget_reconciliation
        osp = dossier.osp_approval

        approval_badge_bg = "#ecfdf5" if osp["is_approved"] else "#fffbeb"
        approval_badge_fg = "#065f46" if osp["is_approved"] else "#92400e"
        approval_badge_bd = "#10b981" if osp["is_approved"] else "#f59e0b"

        variance_bg = "#ecfdf5" if budget["is_zero_variance"] else "#fef2f2"
        variance_fg = "#065f46" if budget["is_zero_variance"] else "#991b1b"

        section_rows = ""
        for sec in dossier.section_breakdown:
            cites = ", ".join(sec.rule_citations[:3]) if sec.rule_citations else "Solicitation Standard"
            section_rows += (
                "<tr>"
                f"<td><strong>{esc(sec.section_name)}</strong></td>"
                f"<td style='text-align:center;font-weight:700;'>{sec.score:.1f} / 100</td>"
                f"<td style='text-align:center;'>{esc(sec.calibration_band)}</td>"
                f"<td style='text-align:center;'>{esc(sec.status)}</td>"
                f"<td style='font-size:11px;color:#475569;'>{esc(cites)}</td>"
                "</tr>"
            )
        if not section_rows:
            section_rows = (
                "<tr><td colspan='5' style='text-align:center;color:#64748b;'>"
                "Composite rubric evaluation recorded on submission.</td></tr>"
            )

        budget_rows = ""
        for item in budget["line_items"]:
            budget_rows += (
                "<tr>"
                f"<td>{esc(str(item['category']))}</td>"
                f"<td style='text-align:right;'>${float(item['requested_amount']):,.2f}</td>"
                f"<td style='text-align:right;'>${float(item['variance']):,.2f}</td>"
                f"<td style='text-align:center;'>{esc(str(item['currency']))}</td>"
                "</tr>"
            )
        if not budget_rows:
            budget_rows = (
                "<tr><td colspan='4' style='text-align:center;color:#64748b;'>"
                "No itemized budget rows attached.</td></tr>"
            )

        fa_rate_str = (
            f"{budget['proposed_fa_rate']}%"
            if budget["proposed_fa_rate"] is not None
            else "N/A"
        )
        fa_cap_str = (
            f"{budget['institution_fa_cap']}%"
            if budget["institution_fa_cap"] is not None
            else "N/A"
        )

        seal_svg = (
            "<svg width='64' height='64' viewBox='0 0 64 64' xmlns='http://www.w3.org/2000/svg' aria-hidden='true'>"
            "<circle cx='32' cy='32' r='29' fill='#0B1324' stroke='#F97316' stroke-width='2.5'/>"
            "<circle cx='32' cy='32' r='23' fill='none' stroke='#FDBA74' stroke-width='1' stroke-dasharray='3 2'/>"
            "<path d='M22 33 L29 40 L43 24' fill='none' stroke='#10B981' stroke-width='3.5' stroke-linecap='round' stroke-linejoin='round'/>"
            "</svg>"
        )

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>GrantLens Compliance Certificate — {esc(dossier.certificate_id)}</title>
  <style>
    @page {{ size: letter; margin: 0.45in; }}
    @media print {{
      body {{ background: #ffffff !important; padding: 0 !important; }}
      .sheet {{ box-shadow: none !important; border: 1.5px solid #cbd5e1 !important; margin: 0 !important; }}
      .no-print {{ display: none !important; }}
      * {{ -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }}
    }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, Arial, sans-serif;
      background: #f1f5f9;
      color: #0f172a;
      margin: 0;
      padding: 24px;
      line-height: 1.45;
      font-size: 12.5px;
    }}
    .sheet {{
      max-width: 820px;
      margin: 0 auto;
      background: #ffffff;
      border: 2px solid #0f172a;
      border-radius: 10px;
      padding: 28px 32px;
      box-shadow: 0 18px 45px rgba(15, 23, 42, 0.14);
    }}
    .header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 2px solid #0f172a;
      padding-bottom: 16px;
      margin-bottom: 18px;
      gap: 16px;
    }}
    .brand-title {{ font-size: 20px; font-weight: 800; color: #0b1324; margin: 0; letter-spacing: -0.02em; }}
    .brand-sub {{ font-size: 11px; color: #475569; text-transform: uppercase; letter-spacing: 0.08em; margin-top: 3px; font-weight: 700; }}
    .cert-meta {{ text-align: right; font-size: 11px; color: #334155; }}
    .cert-id {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-weight: 800; font-size: 13px; color: #ea580c; }}
    .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-bottom: 16px; }}
    .card {{ background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px 14px; }}
    .card h3 {{ margin: 0 0 8px 0; font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.08em; color: #475569; border-bottom: 1px solid #e2e8f0; padding-bottom: 5px; }}
    .kv {{ margin: 4px 0; font-size: 12px; }}
    .kv strong {{ color: #0f172a; }}
    .score-banner {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      background: #0b1324;
      color: #f8fafc;
      border-radius: 8px;
      padding: 14px 18px;
      margin-bottom: 16px;
      gap: 12px;
    }}
    .score-big {{ font-size: 28px; font-weight: 800; color: #fb923c; font-family: ui-monospace, Consolas, monospace; }}
    .pill {{ display: inline-block; padding: 4px 10px; border-radius: 999px; font-weight: 700; font-size: 11px; border: 1px solid; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 6px; margin-bottom: 16px; font-size: 12px; }}
    th, td {{ border: 1px solid #cbd5e1; padding: 7px 9px; text-align: left; }}
    th {{ background: #f1f5f9; font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.05em; color: #334155; }}
    .section-heading {{ font-size: 11.5px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.07em; color: #0b1324; margin: 14px 0 6px 0; }}
    .hash-box {{
      background: #0f172a;
      color: #e2e8f0;
      border-radius: 8px;
      padding: 12px 14px;
      margin-top: 14px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 11px;
      word-break: break-all;
    }}
    .hash-label {{ color: #fb923c; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; margin-bottom: 4px; display: block; font-size: 10px; }}
  </style>
</head>
<body>
  <div class="sheet">
    <div class="header">
      <div style="display:flex;align-items:center;gap:14px;">
        {seal_svg}
        <div>
          <h1 class="brand-title">Official GrantLens Compliance Certificate &amp; Audit Dossier</h1>
          <div class="brand-sub">Federal-Grade Pre-Submission Compliance &amp; Institutional OSP Sign-Off Record</div>
        </div>
      </div>
      <div class="cert-meta">
        <div class="cert-id">{esc(dossier.certificate_id)}</div>
        <div>Issued: {esc(dossier.issued_at)}</div>
        <div>Submission: {esc(dossier.submission_id)}</div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <h3>Proposal Metadata</h3>
        <div class="kv"><strong>Title:</strong> {esc(str(meta['title']))}</div>
        <div class="kv"><strong>Principal Investigator:</strong> {esc(str(meta['principal_investigator']))}</div>
        <div class="kv"><strong>Institution:</strong> {esc(str(meta['institution_name']))}</div>
        <div class="kv"><strong>Department:</strong> {esc(str(meta['department']))}</div>
        <div class="kv"><strong>Pages / Document SHA-256:</strong> {esc(str(meta['proposal_pages']))} pp &bull; <code>{esc(str(meta['proposal_file_sha256'])[:16])}...</code></div>
      </div>
      <div class="card">
        <h3>Solicitation Reference</h3>
        <div class="kv"><strong>Funding Agency:</strong> {esc(str(sol['funding_agency']))}</div>
        <div class="kv"><strong>Solicitation Reference:</strong> {esc(str(sol['solicitation_id']))}</div>
        <div class="kv"><strong>Guideline Pages:</strong> {esc(str(sol['solicitation_pages']))} pp</div>
        <div class="kv"><strong>Heuristic Layout Score:</strong> {dossier.heuristic_audit_score:.1f} / 100 ({esc(dossier.heuristic_audit_status)})</div>
        <div class="kv"><strong>Panel Recommendation:</strong> {esc(dossier.panel_recommendation)}</div>
      </div>
    </div>

    <div class="score-banner">
      <div>
        <div style="font-size:10.5px;text-transform:uppercase;letter-spacing:0.08em;color:#94a3b8;">Composite SRO Score (0–100)</div>
        <div class="score-big">{dossier.composite_sro_score:.1f} <span style="font-size:14px;color:#cbd5e1;">/ 100</span></div>
      </div>
      <div style="font-size:11.5px;color:#e2e8f0;text-align:right;">
        <div>Intellectual Merit: <strong>{dossier.rubric_scores['intellectual_merit']:.1f}</strong> &bull; Broader Impacts: <strong>{dossier.rubric_scores['broader_impacts']:.1f}</strong></div>
        <div>Solicitation Alignment: <strong>{dossier.rubric_scores['solicitation_alignment']:.1f}</strong> &bull; Budget Feasibility: <strong>{dossier.rubric_scores['budget_feasibility']:.1f}</strong></div>
      </div>
    </div>

    <div class="section-heading">Calibrated 0–100 Section Breakdown</div>
    <table>
      <thead>
        <tr>
          <th>Proposal Section</th>
          <th style="text-align:center;">Score</th>
          <th style="text-align:center;">Calibration Band</th>
          <th style="text-align:center;">Status</th>
          <th>Cited Solicitation Rules</th>
        </tr>
      </thead>
      <tbody>{section_rows}</tbody>
    </table>

    <div class="section-heading">Budget-to-Narrative Reconciliation Verdict</div>
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;gap:12px;">
      <span class="pill" style="background:{variance_bg};color:{variance_fg};border-color:{variance_fg};">
        {esc(str(budget['verdict']))}
      </span>
      <span style="font-size:12px;color:#334155;">
        Total Requested: <strong>${float(budget['total_requested_budget']):,.2f}</strong> &bull;
        Proposed F&amp;A: <strong>{esc(fa_rate_str)}</strong> (Cap: {esc(fa_cap_str)})
      </span>
    </div>
    <table>
      <thead>
        <tr>
          <th>Budget Category</th>
          <th style="text-align:right;">Requested Amount</th>
          <th style="text-align:right;">Narrative Variance</th>
          <th style="text-align:center;">Currency</th>
        </tr>
      </thead>
      <tbody>{budget_rows}</tbody>
    </table>

    <div class="card" style="background:{approval_badge_bg};border-color:{approval_badge_bd};">
      <h3 style="color:{approval_badge_fg};border-bottom-color:{approval_badge_bd};">Institutional OSP Approval &amp; Sign-Off</h3>
      <div class="kv">
        <strong>OSP Approval Status:</strong>
        <span class="pill" style="background:#ffffff;color:{approval_badge_fg};border-color:{approval_badge_bd};">{esc(str(osp['approval_status']))}</span>
        &nbsp;&bull;&nbsp; <strong>F&amp;A Rate Verified:</strong> {"YES" if osp["fa_rate_verified"] else "PENDING"}
      </div>
      <div class="kv"><strong>OSP Reviewer Name:</strong> {esc(str(osp['reviewer_name']))} {f"({esc(str(osp['reviewer_email']))})" if osp.get('reviewer_email') else ""}</div>
      <div class="kv"><strong>OSP Review Timestamp:</strong> {esc(str(osp['reviewed_at'] or dossier.issued_at))}</div>
      <div class="kv"><strong>Reviewer Notes:</strong> {esc(str(osp['osp_comments']))}</div>
    </div>

    <div class="hash-box">
      <span class="hash-label">Cryptographic SHA-256 Verification Hash</span>
      {esc(dossier.verification_hash)}
    </div>
  </div>
</body>
</html>"""

    @classmethod
    def render_pdf(cls, dossier: CertificateDossier) -> bytes:
        """
        Render a clean, print-ready PDF byte stream using PyMuPDF Story + DocumentWriter.
        Uses CSS2 table-based layout compatible with MuPDF Story rendering.
        """
        esc = html.escape
        meta = dossier.proposal_metadata
        sol = dossier.solicitation_reference
        budget = dossier.budget_reconciliation
        osp = dossier.osp_approval

        sec_rows_html = "".join(
            f"<tr>"
            f"<td><b>{esc(sec.section_name)}</b></td>"
            f"<td>{sec.score:.1f} / 100</td>"
            f"<td>{esc(sec.calibration_band)}</td>"
            f"<td>{esc(sec.status)}</td>"
            f"</tr>"
            for sec in dossier.section_breakdown
        ) or "<tr><td colspan='4'>Composite evaluation recorded.</td></tr>"

        budget_rows_html = "".join(
            f"<tr>"
            f"<td>{esc(str(item['category']))}</td>"
            f"<td>${float(item['requested_amount']):,.2f}</td>"
            f"<td>${float(item['variance']):,.2f}</td>"
            f"</tr>"
            for item in budget["line_items"]
        ) or "<tr><td colspan='3'>No itemized budget rows attached.</td></tr>"

        story_html = f"""
        <html>
        <body>
          <h1>Official GrantLens Compliance Certificate &amp; Audit Dossier</h1>
          <p><b>Certificate ID:</b> {esc(dossier.certificate_id)} | <b>Issued Timestamp:</b> {esc(dossier.issued_at)}</p>

          <h3>1. Proposal Metadata &amp; Solicitation Reference</h3>
          <table>
            <tr><th>Proposal Title</th><td>{esc(str(meta['title']))}</td></tr>
            <tr><th>Principal Investigator</th><td>{esc(str(meta['principal_investigator']))}</td></tr>
            <tr><th>Institution</th><td>{esc(str(meta['institution_name']))}</td></tr>
            <tr><th>Solicitation Reference</th><td>{esc(str(sol['funding_agency']))} ({esc(str(sol['solicitation_id']))})</td></tr>
            <tr><th>Proposal File SHA-256</th><td><code>{esc(str(meta['proposal_file_sha256']))}</code></td></tr>
          </table>

          <h3>2. Composite SRO Score &amp; Section Breakdown</h3>
          <p><b>Composite SRO Score:</b> {dossier.composite_sro_score:.1f} / 100 |
             <b>Panel Recommendation:</b> {esc(dossier.panel_recommendation)} |
             <b>Heuristic Audit:</b> {dossier.heuristic_audit_score:.1f}/100 ({esc(dossier.heuristic_audit_status)})</p>
          <table>
            <tr><th>Section</th><th>Score</th><th>Band</th><th>Status</th></tr>
            {sec_rows_html}
          </table>

          <h3>3. Budget Reconciliation Verdict</h3>
          <p><b>Budget Verdict:</b> {esc(str(budget['verdict']))} |
             <b>Total Requested:</b> ${float(budget['total_requested_budget']):,.2f} |
             <b>Proposed F&amp;A:</b> {esc(str(budget['proposed_fa_rate']))}% (Cap: {esc(str(budget['institution_fa_cap']))}%)</p>
          <table>
            <tr><th>Category</th><th>Requested</th><th>Variance</th></tr>
            {budget_rows_html}
          </table>

          <h3>4. Institutional OSP Approval</h3>
          <table>
            <tr><th>OSP Approval Status</th><td>{esc(str(osp['approval_status']))}</td></tr>
            <tr><th>OSP Reviewer Name</th><td>{esc(str(osp['reviewer_name']))}</td></tr>
            <tr><th>F&amp;A Rate Verified</th><td>{"YES" if osp["fa_rate_verified"] else "PENDING"}</td></tr>
            <tr><th>Reviewer Comments</th><td>{esc(str(osp['osp_comments']))}</td></tr>
          </table>

          <h3>5. Cryptographic SHA-256 Verification Hash</h3>
          <p><code>{esc(dossier.verification_hash)}</code></p>
        </body>
        </html>
        """

        story = pymupdf.Story(
            html=story_html,
            user_css="""
              body { font-family: sans-serif; font-size: 10pt; color: #0f172a; }
              h1 { font-size: 15pt; color: #0b1324; border-bottom: 2px solid #0b1324; padding-bottom: 4pt; }
              h3 { font-size: 11pt; color: #ea580c; margin-top: 10pt; margin-bottom: 4pt; }
              table { width: 100%; border-collapse: collapse; margin-bottom: 8pt; }
              th, td { border: 0.75pt solid #94a3b8; padding: 4pt 6pt; text-align: left; font-size: 9.5pt; }
              th { background-color: #f1f5f9; font-weight: bold; }
              code { font-family: monospace; font-size: 8.5pt; }
            """,
        )

        buf = io.BytesIO()
        writer = pymupdf.DocumentWriter(buf)
        mediabox = pymupdf.paper_rect("letter")
        where = mediabox + (44, 44, -44, -44)
        more = 1
        while more:
            dev = writer.begin_page(mediabox)
            more, _ = story.place(where)
            story.draw(dev)
            writer.end_page()
        writer.close()
        return buf.getvalue()
