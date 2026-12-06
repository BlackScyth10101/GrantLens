"""
Generate realistic GrantLens Researcher Portal test sample PDFs.

Creates three standalone PDF artifacts in both ``samples/`` and
``frontend/public/samples/`` so researchers can either load them with one click
inside the Researcher Submission Portal or upload them manually from disk:

1. ``NSF_24-500_Solicitation_Guidelines.pdf``
   Agency solicitation PDF with geometry mandates, required sections, budget
   rules, and Merit Review criteria.
2. ``NSF_24-500_Compliant_Proposal_Sample.pdf``
   Full 100%-compliant proposal with 1.0 in margins, >= 10.5pt typography,
   all 5 canonical narrative sections + References Cited, and a vector-drawn
   single-page budget table ($248,500.00) with matching narrative ($0.00 variance).
3. ``NSF_24-500_Flawed_Draft_Sample.pdf``
   Non-compliant rough draft (0.42 in margins, 8.5pt footnote, missing budget
   table, missing Budget Justification & References Cited, weak unquantified
   narrative) designed to demonstrate red/yellow findings and AI rewrites.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence, Tuple

import pymupdf as fitz

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TARGET_DIRS: Tuple[Path, ...] = (
    PROJECT_ROOT / "samples",
    PROJECT_ROOT / "frontend" / "public" / "samples",
)

PAGE_W = 612.0  # US Letter width (8.5 in * 72 pt/in)
PAGE_H = 792.0  # US Letter height (11.0 in * 72 pt/in)


def _draw_paragraphs(
    page: fitz.Page,
    blocks: Sequence[Tuple[str, float, float, str]],
    margin_pt: float,
    start_y: float = 72.0,
) -> float:
    """Draw vertically stacked text blocks and fail fast if any box clips text."""
    y = start_y
    content_width = PAGE_W - (2.0 * margin_pt)
    for text, fontsize, max_height, fontname in blocks:
        rect = fitz.Rect(margin_pt, y, margin_pt + content_width, y + max_height)
        unused_height = page.insert_textbox(rect, text, fontsize=fontsize, fontname=fontname)
        if unused_height < 0:
            raise ValueError(
                f"Text box overflowed ({unused_height:.1f}pt) for block starting with: {text[:45]!r}"
            )
        used_height = max(fontsize * 1.45, max_height - unused_height)
        y += used_height + 10.0
    return y


def _draw_grid_table(
    page: fitz.Page,
    x0: float,
    y0: float,
    col_widths: Sequence[float],
    row_height: float,
    rows: Sequence[Sequence[str]],
    fontsize: float = 10.2,
) -> float:
    """Render a vector-ruled table extractable cleanly by pdfplumber."""
    total_w = sum(col_widths)
    total_h = row_height * len(rows)

    page.draw_rect(
        fitz.Rect(x0, y0, x0 + total_w, y0 + total_h),
        color=(0.15, 0.2, 0.3),
        width=0.9,
    )

    for r_idx in range(1, len(rows)):
        y_line = y0 + (r_idx * row_height)
        page.draw_line(
            fitz.Point(x0, y_line),
            fitz.Point(x0 + total_w, y_line),
            color=(0.35, 0.4, 0.5),
            width=0.6,
        )

    cur_x = x0
    for w in col_widths[:-1]:
        cur_x += w
        page.draw_line(
            fitz.Point(cur_x, y0),
            fitz.Point(cur_x, y0 + total_h),
            color=(0.35, 0.4, 0.5),
            width=0.6,
        )

    for r_idx, row in enumerate(rows):
        cell_x = x0
        cell_y = y0 + (r_idx * row_height)
        font = "hebo" if r_idx == 0 or r_idx == len(rows) - 1 else "helv"
        for c_idx, cell_text in enumerate(row):
            rect = fitz.Rect(
                cell_x + 6.0,
                cell_y + 4.0,
                cell_x + col_widths[c_idx] - 6.0,
                cell_y + row_height - 3.0,
            )
            unused = page.insert_textbox(rect, cell_text, fontsize=fontsize, fontname=font)
            if unused < 0:
                raise ValueError(f"Table cell overflowed: {cell_text!r}")
            cell_x += col_widths[c_idx]

    return y0 + total_h


def build_solicitation_pdf() -> bytes:
    """Generate a 2-page NSF 24-500 solicitation guideline PDF."""
    doc = fitz.open()
    margin = 72.0

    p1 = doc.new_page(width=PAGE_W, height=PAGE_H)
    _draw_paragraphs(
        p1,
        [
            ("NATIONAL SCIENCE FOUNDATION (NSF 24-500)", 13.0, 32.0, "hebo"),
            (
                "Program Solicitation: Directorate for Computer and Information Science "
                "and Engineering (CISE) — Advanced Cyberinfrastructure & Quantum Systems",
                11.0,
                48.0,
                "helv",
            ),
            ("I. Formatting & Geometry Compliance Mandates", 11.5, 28.0, "hebo"),
            (
                "1. Typography: All narrative body text, figure captions, table entries, "
                "and footnotes must use at least 10.0 pt Helvetica, Arial, or 11.0 pt Times Roman. "
                "Any text span below 10.0 pt triggers automatic administrative rejection.",
                10.5,
                64.0,
                "helv",
            ),
            (
                "2. Page Margins: Margins on top, bottom, left, and right sides must be at "
                "least 0.75 inches (recommended 1.0 inch) across every page.",
                10.5,
                48.0,
                "helv",
            ),
            (
                "3. Required Sections: Submissions must contain explicit headers for "
                "Abstract, Specific Aims, Research Methodology, Broader Impacts, "
                "Budget Justification, and References Cited.",
                10.5,
                64.0,
                "helv",
            ),
        ],
        margin_pt=margin,
    )

    p2 = doc.new_page(width=PAGE_W, height=PAGE_H)
    _draw_paragraphs(
        p2,
        [
            ("II. Merit Review & Budget Reconciliation Standards", 11.5, 28.0, "hebo"),
            (
                "Intellectual Merit: Proposals must formulate falsifiable hypotheses, specify "
                "quantitative baseline metrics and statistical power targets, cite peer-reviewed "
                "literature, and define quarterly milestones with risk mitigation.",
                10.5,
                68.0,
                "helv",
            ),
            (
                "Broader Impacts: Must include measurable workforce or STEM education partnerships, "
                "participant recruitment targets, and FAIR open-data archival with persistent DOIs "
                "(e.g., Zenodo or Dataverse) under an open license.",
                10.5,
                68.0,
                "helv",
            ),
            (
                "Financial Controls: Tabular budget line items must reconcile to $0.00 variance "
                "against Budget Justification prose, adhere to institutional F&A indirect cost "
                "caps, and clearly report Total Direct and Indirect Costs.",
                10.5,
                68.0,
                "helv",
            ),
        ],
        margin_pt=margin,
    )

    data = doc.tobytes()
    doc.close()
    return data


def build_compliant_proposal_pdf() -> bytes:
    """
    Generate a 100%-compliant NSF 24-500 proposal PDF (`PASSED`, $248,500.00):
    - Margins >= 1.0 in on all sides
    - Minimum font size = 10.2pt (>= 10.0pt threshold)
    - All 5 canonical sections + References Cited
    - Single-page bordered budget table on Page 2 matching narrative prose ($0.00 variance)
    """
    doc = fitz.open()
    margin = 72.0

    p1 = doc.new_page(width=PAGE_W, height=PAGE_H)
    _draw_paragraphs(
        p1,
        [
            (
                "Scalable Quantum Error Correction in Diamond NV Centers",
                14.0,
                40.0,
                "hebo",
            ),
            (
                "Principal Investigator: Dr. Arif Rahman | North South University | Solicitation: NSF 24-500",
                10.5,
                38.0,
                "helv",
            ),
            ("Abstract", 12.0, 28.0, "hebo"),
            (
                "Fault-tolerant quantum computing requires suppressing physical qubit decoherence "
                "below the 1.0% surface-code threshold while keeping decoding latency under 400 ns. "
                "This project integrates dynamically decoupled Nitrogen-Vacancy (NV) spin registers in "
                "diamond waveguides with an FPGA syndrome decoder to achieve 99.4% two-qubit gate "
                "fidelity and a 38.0% reduction in logical error rate relative to unmitigated baselines "
                "over n = 120 calibrated experimental trials [1, 2].",
                10.5,
                105.0,
                "helv",
            ),
            ("Specific Aims", 12.0, 28.0, "hebo"),
            (
                "Aim 1 (Months 1–9): Fabricate 16-node isotopically purified 12C diamond waveguide arrays "
                "and verify T2* coherence >= 1.8 ms (target p < 0.01 improvement over natural diamond) [1].\n"
                "Aim 2 (Months 10–18): Deploy an FPGA parity-check decoder achieving < 350 ns latency and "
                ">= 99.4% stabilizer measurement fidelity across 10,000 continuous syndrome cycles [2].\n"
                "Aim 3 (Months 19–24): Benchmark end-to-end logical memory lifetime against stabilized "
                "superconducting and trapped-ion baselines and archive all telemetry under a FAIR DOI [3].",
                10.5,
                145.0,
                "helv",
            ),
            ("Research Methodology", 12.0, 28.0, "hebo"),
            (
                "Our falsifiable hypothesis states that closed-loop XY8-K adaptive phase tracking suppresses "
                "magnetic 13C bath drift by >= 38.0% compared to static Hahn-echo schedules. Power analysis "
                "over k = 6 spatial arrays and n = 120 randomized gate-set tomography trials provides 92% "
                "statistical power (alpha = 0.05) to detect a 1.5% fidelity delta. Cryogenic RF drift is "
                "mitigated via dual-tone phase calibration every 15 minutes, with open benchmarking datasets "
                "published continuously to an immutable Zenodo repository [2, 3, 4].",
                10.5,
                125.0,
                "helv",
            ),
            ("Broader Impacts", 12.0, 28.0, "hebo"),
            (
                "In partnership with the Undergraduate Quantum Workforce Alliance, this award establishes a "
                "3-module laboratory curriculum training 180 underrepresented STEM students across three "
                "annual cohorts. All pulse-sequence firmware and raw calibration datasets will be archived "
                "with persistent DOIs on Zenodo under an MIT open-source license and evaluated via quarterly "
                "pre/post proficiency assessments.",
                10.5,
                105.0,
                "helv",
            ),
        ],
        margin_pt=margin,
    )

    p2 = doc.new_page(width=PAGE_W, height=PAGE_H)
    y_after_header = _draw_paragraphs(
        p2,
        [
            ("Budget Justification", 12.0, 28.0, "hebo"),
            (
                "This two-year experimental and algorithmic program requests Total Direct and Indirect "
                "Costs: $248,500.00. Senior Personnel (PI Summer Salary) totals $48,500.00 for two summer "
                "months per year of pulse-architecture leadership. Postdoctoral Researcher (1.0 FTE) "
                "requires $106,000.00 across Years 1–2 for diamond fabrication and FPGA decoder integration. "
                "Equipment (Cryogenic Microwave Control Rack) requires $45,000.00 in Year 1 for ultra-low "
                "phase-noise synthesis. Travel & Dissemination (IEEE Quantum Week) totals $9,000.00 for "
                "annual peer dissemination. Indirect Costs (F&A 48.5% Overhead) totals $40,000.00 strictly "
                "within institutional OSP F&A policy limits.",
                10.5,
                180.0,
                "helv",
            ),
        ],
        margin_pt=margin,
    )

    budget_rows = [
        ["Budget Line Item Category", "Year 1", "Year 2", "Total Amount"],
        ["Senior Personnel (PI Summer Salary)", "$24,000.00", "$24,500.00", "$48,500.00"],
        ["Postdoctoral Researcher (1.0 FTE)", "$52,000.00", "$54,000.00", "$106,000.00"],
        ["Equipment (Cryogenic Microwave Control Rack)", "$45,000.00", "$0.00", "$45,000.00"],
        ["Travel & Dissemination (IEEE Quantum Week)", "$4,000.00", "$5,000.00", "$9,000.00"],
        ["Indirect Costs (F&A 48.5% Overhead)", "$20,000.00", "$20,000.00", "$40,000.00"],
        ["Total Direct and Indirect Costs", "$145,000.00", "$103,500.00", "$248,500.00"],
    ]

    table_bottom = _draw_grid_table(
        page=p2,
        x0=margin,
        y0=y_after_header + 4.0,
        col_widths=[240.0, 74.0, 74.0, 80.0],
        row_height=32.0,
        rows=budget_rows,
        fontsize=10.2,
    )

    _draw_paragraphs(
        p2,
        [
            ("References Cited", 12.0, 28.0, "hebo"),
            (
                "[1] Doherty, M. W. et al. (2022). Nitrogen-vacancy colour centres in diamond waveguide "
                "architectures. Physics Reports, 528(1), 1–45.\n"
                "[2] Bradley, C. E. et al. (2023). A ten-qubit solid-state spin register with "
                "quantum-memory coherence exceeding one second. Physical Review X, 9(3), 031045.\n"
                "[3] Fowler, A. G. et al. (2021). Surface codes toward practical large-scale "
                "fault-tolerant quantum computation. Physical Review A, 86(3), 032324.\n"
                "[4] National Science Foundation (2024). PAPPG Chapter II Proposal Preparation "
                "Guidelines & FAIR Data Archival Standards (NSF 24-1).",
                10.5,
                160.0,
                "helv",
            ),
        ],
        margin_pt=margin,
        start_y=table_bottom + 20.0,
    )

    data = doc.tobytes()
    doc.close()
    return data


def build_flawed_draft_pdf() -> bytes:
    """
    Generate a deliberately non-compliant rough draft PDF (`20.0% FAILED`):
    - Narrow 0.42 in (30pt) margins (< 0.75 in -> RED -20%)
    - Tiny 8.5pt footnote (< 10.0 pt -> RED -25%)
    - Missing budget table ($0 -> YELLOW -15%)
    - Missing Budget Justification & References Cited (YELLOW -10% each)
    - Vague, unquantified narrative prose ideal for Gemini AI critique & rewrite
    """
    doc = fitz.open()
    narrow_margin = 30.0
    page = doc.new_page(width=PAGE_W, height=PAGE_H)

    _draw_paragraphs(
        page,
        [
            ("AI Assistant for Classroom Learning (Rough Unpolished Draft)", 13.0, 36.0, "hebo"),
            ("Abstract", 11.5, 28.0, "hebo"),
            (
                "Our project will build an AI tool for schools. It might improve learning "
                "outcomes and we will test it later if everything works out.",
                10.5,
                60.0,
                "helv",
            ),
            ("Specific Aims", 11.5, 28.0, "hebo"),
            (
                "Aim 1 is to make a prototype software tool. Aim 2 is to ask some students "
                "if they like using our system.",
                10.5,
                56.0,
                "helv",
            ),
            ("Research Methodology", 11.5, 28.0, "hebo"),
            (
                "In order to test our system, at the present time we will basically collect "
                "some data from users and see if it works well enough due to the fact that "
                "surveys are easy to run.",
                10.5,
                70.0,
                "helv",
            ),
            ("Broader Impacts", 11.5, 28.0, "hebo"),
            (
                "We will share our website online with people if they are interested.",
                10.5,
                52.0,
                "helv",
            ),
        ],
        margin_pt=narrow_margin,
        start_y=narrow_margin,
    )

    page.insert_text(
        fitz.Point(narrow_margin, 745.0),
        "Footnote: Preliminary rough notes — budget table, justification, and references to be added later.",
        fontsize=8.5,
        fontname="helv",
    )

    data = doc.tobytes()
    doc.close()
    return data


def write_sample_kit(target_dirs: Iterable[Path] = TARGET_DIRS) -> list[Path]:
    """Write all three sample PDFs into each configured target directory."""
    artifacts = {
        "NSF_24-500_Solicitation_Guidelines.pdf": build_solicitation_pdf(),
        "NSF_24-500_Compliant_Proposal_Sample.pdf": build_compliant_proposal_pdf(),
        "NSF_24-500_Flawed_Draft_Sample.pdf": build_flawed_draft_pdf(),
    }

    written: list[Path] = []
    for directory in target_dirs:
        directory.mkdir(parents=True, exist_ok=True)
        for filename, payload in artifacts.items():
            out_path = directory / filename
            out_path.write_bytes(payload)
            written.append(out_path)
    return written


if __name__ == "__main__":
    paths = write_sample_kit()
    for p in paths:
        print(f"Wrote {p} ({p.stat().st_size} bytes)")
