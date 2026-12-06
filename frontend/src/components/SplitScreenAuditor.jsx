import React, { useState, useRef, useEffect, useMemo, useCallback } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  AlertOctagon,
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  Cpu,
  Crosshair,
  DollarSign,
  Download,
  Eye,
  FileText,
  GripVertical,
  Layers,
  RotateCcw,
  Ruler,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Type,
  Wand2,
  X,
} from 'lucide-react';
import { API_BASE, extractErrorMessage } from '../apiConfig';

/**
 * Default NSF 24-500 CISE Core audit dossier used when SplitScreenAuditor is opened
 * standalone or before a live submission is loaded.
 */
const DEFAULT_AUDIT_DOSSIER = {
  id: 'nsf-24-500-cise-01',
  title: 'Federated Quantum-Resilient Clinical Telemetry for Multi-Hospital Intensive Care Networks',
  fundingAgency: 'National Science Foundation (NSF)',
  solicitationCode: 'NSF 24-500 • CISE Core',
  piName: 'Dr. Elena Rostova, Ph.D.',
  institution: 'Northbridge Institute of Technology',
  institutionalStatus: 'ACTION_REQUIRED',
  compositeScore: 76.4,
  pageLimit: 15,
  totalPages: 16,
  pages: [
    {
      pageNumber: 1,
      geometry: {
        marginTopIn: 1.0,
        marginBottomIn: 1.0,
        marginLeftIn: 1.0,
        marginRightIn: 1.0,
        minFontPt: 10.5,
        dominantFont: 'Arial 10.5pt',
        linesPerInch: 5.4,
        marginPass: true,
        fontPass: true,
      },
      sections: [
        {
          section_id: 'sec-1-summary',
          sectionNumber: '1.0',
          heading: 'Project Summary & Intellectual Merit',
          wordCount: 284,
          paragraphs: [
            {
              paragraph_id: 'p-1-1',
              text: 'Overview: Modern intensive care units (ICUs) generate high-frequency multimodal waveform telemetry across heterogeneous bedside monitors, yet cross-hospital predictive modeling remains siloed due to HIPAA privacy boundaries and post-quantum transport vulnerabilities. This project introduces LatticeFed-ICU, a verifiable federated learning architecture secured by ML-KEM-768 lattice key encapsulation.',
              spans: [],
            },
            {
              paragraph_id: 'p-1-2',
              text: 'Intellectual Merit: We formulate a differentially private gradient aggregation theorem that preserves clinical sepsis sensitivity within 1.4% of centralized baselines while cutting inter-institutional TLS handshake overhead by 38%. Benchmarked across 14,200 retrospective ICU stays, our preliminary prototype demonstrates sub-120ms edge inference latency.',
              spans: [],
            },
          ],
        },
      ],
    },
    {
      pageNumber: 4,
      geometry: {
        marginTopIn: 0.95,
        marginBottomIn: 0.95,
        marginLeftIn: 0.62,
        marginRightIn: 0.95,
        minFontPt: 8.5,
        dominantFont: 'Arial 10.5pt',
        linesPerInch: 5.8,
        marginPass: false,
        fontPass: false,
      },
      sections: [
        {
          section_id: 'sec-2-methodology',
          sectionNumber: '2.3',
          heading: 'Experimental Architecture & Cryptographic Overhead',
          wordCount: 342,
          paragraphs: [
            {
              paragraph_id: 'p-4-1',
              text: 'To achieve real-time lattice attestation without saturating hospital gateway switches, each participating clinical node compresses gradient tensors via stochastic 4-bit quantization prior to encrypted aggregation. Table 1 (8.5pt condensed footnote caption) reports throughput across three simulated WAN jitter profiles.',
              spans: [
                {
                  text: 'Table 1 (8.5pt condensed footnote caption)',
                  severity: 'rose',
                  findingId: 'flag-font-01',
                  ruleCode: 'NSF-PAPPG-II.B.2',
                  label: 'Font < 10pt',
                },
              ],
            },
            {
              paragraph_id: 'p-4-2',
              text: 'The wide architecture diagram on page 4 extends into the left binding gutter with a measured 0.62-inch left margin, and assumes clinical IRB waivers will be finalized post-award without specifying an active FWA assurance renewal schedule.',
              spans: [
                {
                  text: '0.62-inch left margin',
                  severity: 'rose',
                  findingId: 'flag-margin-01',
                  ruleCode: 'NSF-PAPPG-II.B.2.b',
                  label: 'Margin < 0.75"',
                },
                {
                  text: 'assumes clinical IRB waivers will be finalized post-award',
                  severity: 'amber',
                  findingId: 'flag-irb-01',
                  rewriteId: 'rw-irb-01',
                  ruleCode: 'NIH-NSF-HUMAN-SUBJ',
                  label: 'IRB Gap',
                },
              ],
            },
          ],
        },
      ],
    },
    {
      pageNumber: 8,
      geometry: {
        marginTopIn: 1.0,
        marginBottomIn: 1.0,
        marginLeftIn: 1.0,
        marginRightIn: 1.0,
        minFontPt: 10.0,
        dominantFont: 'Arial 10.5pt',
        linesPerInch: 5.4,
        marginPass: true,
        fontPass: true,
      },
      sections: [
        {
          section_id: 'sec-3-broader-impacts',
          sectionNumber: '3.1',
          heading: 'Broader Impacts & Workforce Development',
          wordCount: 245,
          paragraphs: [
            {
              paragraph_id: 'p-8-1',
              text: 'We plan to recruit undergraduate students to help with coding and present our research findings at international conferences to broaden the impact of our clinical security tools across regional teaching hospitals.',
              spans: [
                {
                  text: 'recruit undergraduate students to help with coding and present our research findings at international conferences',
                  severity: 'amber',
                  findingId: 'flag-bi-01',
                  rewriteId: 'rw-bi-01',
                  ruleCode: 'NSF-BI-METRICS',
                  label: 'Vague BI Metrics',
                },
              ],
            },
            {
              paragraph_id: 'p-8-2',
              text: 'All synthetic ICU benchmark suites and ML-KEM-768 verification scripts will be released under an Apache-2.0 license with DOIs minted via Zenodo within 90 days of peer-reviewed publication.',
              spans: [],
            },
          ],
        },
      ],
    },
    {
      pageNumber: 12,
      geometry: {
        marginTopIn: 1.0,
        marginBottomIn: 1.0,
        marginLeftIn: 1.0,
        marginRightIn: 1.0,
        minFontPt: 10.0,
        dominantFont: 'Arial 10.5pt',
        linesPerInch: 5.5,
        marginPass: true,
        fontPass: true,
      },
      sections: [
        {
          section_id: 'sec-4-budget',
          sectionNumber: '4.2',
          heading: 'Budget Justification & Personnel Allocation',
          wordCount: 310,
          paragraphs: [
            {
              paragraph_id: 'p-12-1',
              text: 'Senior Personnel & Postdoc Support: Year 1–3 budgets request 1.5 person-months ($102,600 total) for the Senior Postdoctoral Cryptographer to lead formal verification proofs and multi-site clinical deployment.',
              spans: [
                {
                  text: '1.5 person-months ($102,600 total)',
                  severity: 'rose',
                  findingId: 'flag-budget-01',
                  budgetId: 'b-postdoc',
                  rewriteId: 'rw-budget-01',
                  ruleCode: '2CFR-200.414',
                  label: 'Table 2 Mismatch',
                },
              ],
            },
            {
              paragraph_id: 'p-12-2',
              text: 'Cloud GPU & Federated Gateway Compute: $48,000 is allocated for HIPAA-compliant enclave instances, alongside $18,500 for travel to two annual clinical consortium summits. Participant support includes $24,000 in workshop stipends, and indirect costs (F&A) are calculated at the federally negotiated 54.0% MTDC rate.',
              spans: [
                {
                  text: '$18,500 for travel to two annual clinical consortium summits',
                  severity: 'amber',
                  findingId: 'flag-travel-01',
                  budgetId: 'b-travel',
                  ruleCode: 'NSF-TRAVEL-ITEM',
                  label: 'Unitemized Travel',
                },
              ],
            },
          ],
        },
      ],
    },
    {
      pageNumber: 16,
      geometry: {
        marginTopIn: 1.0,
        marginBottomIn: 1.0,
        marginLeftIn: 1.0,
        marginRightIn: 1.0,
        minFontPt: 10.0,
        dominantFont: 'Arial 10.5pt',
        linesPerInch: 5.5,
        marginPass: true,
        fontPass: true,
      },
      sections: [
        {
          section_id: 'sec-5-evaluation',
          sectionNumber: '5.1',
          heading: 'Evaluation Timeline & Milestones (Spillover Page)',
          wordCount: 410,
          paragraphs: [
            {
              paragraph_id: 'p-16-1',
              text: 'Quarter 9–12 Validation: The evaluation team will conduct longitudinal drift audits across three partner ICU networks. Note that this 410-word milestone matrix spills onto Page 16 of the Project Description, exceeding NSF PAPPG II.D.2 15-page statutory limit.',
              spans: [
                {
                  text: 'spills onto Page 16 of the Project Description, exceeding NSF PAPPG II.D.2 15-page statutory limit',
                  severity: 'rose',
                  findingId: 'flag-pagecap-01',
                  rewriteId: 'rw-pagecap-01',
                  ruleCode: 'NSF-PAPPG-II.D.2.d(i)',
                  label: 'Desk-Reject Risk',
                },
              ],
            },
          ],
        },
      ],
    },
  ],
  sectionRubrics: [
    {
      id: 'rub-1',
      section_id: 'sec-1-summary',
      paragraph_id: 'p-1-2',
      pageNumber: 1,
      sectionTitle: 'Project Summary & Intellectual Merit',
      criterion: 'Theoretical Rigor & Clinical Novelty',
      weight: '30%',
      score: 94,
      status: 'STRONG',
      strengths: 'Quantified ML-KEM-768 latency benchmarks (sub-120ms) and clear 1.4% sensitivity delta.',
      gaps: 'Minor clarification needed on threat model assumptions for compromised edge monitors.',
    },
    {
      id: 'rub-2',
      section_id: 'sec-2-methodology',
      paragraph_id: 'p-4-2',
      pageNumber: 4,
      sectionTitle: 'Experimental Architecture & Geometry',
      criterion: 'Methodology & PAPPG Formatting Compliance',
      weight: '25%',
      score: 64,
      status: 'DEFICIENT',
      strengths: 'Stochastic 4-bit gradient quantization workflow is well-specified.',
      gaps: 'Fatal 8.5pt table caption, 0.62" left margin intrusion, and deferred IRB assurance schedule.',
    },
    {
      id: 'rub-3',
      section_id: 'sec-3-broader-impacts',
      paragraph_id: 'p-8-1',
      pageNumber: 8,
      sectionTitle: 'Broader Impacts & Workforce Development',
      criterion: 'Measurable Societal & STEM Outreach',
      weight: '20%',
      score: 71,
      status: 'NEEDS_WORK',
      strengths: 'Strong Apache-2.0 open-source dissemination commitment with Zenodo DOIs.',
      gaps: 'Undergrad recruitment lacks cohort targets, mentoring rubric, and evaluation metrics.',
    },
    {
      id: 'rub-4',
      section_id: 'sec-4-budget',
      paragraph_id: 'p-12-1',
      pageNumber: 12,
      sectionTitle: 'Budget Justification & Personnel',
      criterion: '2 CFR §200 Financial Reconciliation',
      weight: '15%',
      score: 68,
      status: 'DEFICIENT',
      strengths: 'F&A 54.0% MTDC exclusion of participant support costs is properly structured.',
      gaps: '$34,200 discrepancy between Budget Table 2 and Section 4.2 narrative for Postdoc effort.',
    },
    {
      id: 'rub-5',
      section_id: 'sec-5-evaluation',
      paragraph_id: 'p-16-1',
      pageNumber: 16,
      sectionTitle: 'Evaluation Timeline & Milestones',
      criterion: '15-Page Statutory Boundary & Feasibility',
      weight: '10%',
      score: 52,
      status: 'CRITICAL',
      strengths: 'Clear multi-hospital longitudinal drift audit cadence.',
      gaps: '0.4-page spillover onto Page 16 triggers automatic NSF Return Without Review.',
    },
  ],
  budgetMatrix: [
    {
      id: 'b-pi',
      category: 'A. Senior Personnel (PI)',
      description: '1.0 mo/yr academic summer salary (3 yrs)',
      tableAmount: 64500,
      narrativeAmount: 64500,
      agencyCap: '2.0 mo/yr cap',
      status: 'RECONCILED',
      ruleCode: 'NSF-PAPPG-II.D.2.f',
      section_id: 'sec-4-budget',
      paragraph_id: 'p-12-1',
      pageNumber: 12,
      notes: 'Matches SF424 Senior Personnel sheet.',
    },
    {
      id: 'b-postdoc',
      category: 'B.1 Postdoctoral Fellow',
      description: 'Table 2: 2.0 person-mo/yr vs. Narrative: 1.5 mo/yr',
      tableAmount: 136800,
      narrativeAmount: 102600,
      agencyCap: 'Reconciled 100%',
      status: 'FATAL',
      ruleCode: '2CFR-200.414',
      section_id: 'sec-4-budget',
      paragraph_id: 'p-12-1',
      pageNumber: 12,
      notes: 'Delta of $34,200 between Budget Table 2 and Section 4.2 narrative.',
    },
    {
      id: 'b-enclave',
      category: 'G.6 Cloud Compute Enclave',
      description: 'HIPAA-compliant multi-node GPU cluster lease',
      tableAmount: 48000,
      narrativeAmount: 48000,
      agencyCap: 'Allowable direct',
      status: 'RECONCILED',
      ruleCode: '2CFR-200.453',
      section_id: 'sec-4-budget',
      paragraph_id: 'p-12-2',
      pageNumber: 12,
      notes: 'Vendor quote attached in Supplementary Docs.',
    },
    {
      id: 'b-travel',
      category: 'E. Domestic & Consortium Travel',
      description: 'Annual clinical consortium summits (3 yrs)',
      tableAmount: 18500,
      narrativeAmount: 18500,
      agencyCap: 'Itemized breakdown',
      status: 'WARNING',
      ruleCode: 'NSF-TRAVEL-ITEM',
      section_id: 'sec-4-budget',
      paragraph_id: 'p-12-2',
      pageNumber: 12,
      notes: 'Missing per-diem, airfare, and traveler headcount itemization.',
    },
    {
      id: 'b-participant',
      category: 'F. Participant Support Costs',
      description: 'Undergraduate clinical security workshop stipends',
      tableAmount: 24000,
      narrativeAmount: 24000,
      agencyCap: 'Excluded from MTDC',
      status: 'RECONCILED',
      ruleCode: '2CFR-200.456',
      section_id: 'sec-4-budget',
      paragraph_id: 'p-12-2',
      pageNumber: 12,
      notes: 'Properly excluded from 54.0% F&A indirect cost base.',
    },
    {
      id: 'b-indirect',
      category: 'I. Indirect Costs (F&A @ 54%)',
      description: 'Modified Total Direct Costs (MTDC) recovery',
      tableAmount: 144612,
      narrativeAmount: 126144,
      agencyCap: 'Negotiated NICRA 54%',
      status: 'FATAL',
      ruleCode: 'NICRA-MTDC-54',
      section_id: 'sec-4-budget',
      paragraph_id: 'p-12-1',
      pageNumber: 12,
      notes: 'Propagated $18,468 indirect variance caused by Postdoc salary mismatch.',
    },
  ],
  ruleFlags: [
    {
      id: 'flag-pagecap-01',
      severity: 'fatal',
      code: 'NSF-PAPPG-II.D.2.d(i)',
      category: 'PAGE_CAP',
      section_id: 'sec-5-evaluation',
      paragraph_id: 'p-16-1',
      pageNumber: 16,
      title: 'Mandatory 15-Page Project Description Exceeded (15.4 / 15.0 pages)',
      description: 'NSF CISE 24-500 strictly caps the Project Description at 15 pages. Page 16 contains 410 spillover words in Section 5.1.',
      evidence: 'PyMuPDF layout tree: 16 pages detected in Project Description body; trailing block y-range 72pt–384pt on p.16.',
      remediation: 'Apply the AI Rewriter compression on Section 5.1 and tighten Section 2 figure whitespace to eliminate 410 words.',
    },
    {
      id: 'flag-budget-01',
      severity: 'fatal',
      code: '2CFR-200.414',
      category: 'BUDGET_RECON',
      section_id: 'sec-4-budget',
      paragraph_id: 'p-12-1',
      pageNumber: 12,
      title: 'Postdoc Effort & Indirect Cost Reconciliation Failure ($52,668 total delta)',
      description: 'Table 2 budgets 2.0 person-months ($136,800) while Section 4.2 narrative cites 1.5 person-months ($102,600), skewing MTDC indirects.',
      evidence: 'pdfplumber Table 2 Row B.1 ($136,800) != Section 4.2 prose ("1.5 person-months ($102,600 total)").',
      remediation: 'Align Section 4.2 text to 2.0 person-months ($136,800) or revise Table 2 before institutional SRO sign-off.',
    },
    {
      id: 'flag-font-01',
      severity: 'fatal',
      code: 'NSF-PAPPG-II.B.2',
      category: 'FONT_GEOMETRY',
      section_id: 'sec-2-methodology',
      paragraph_id: 'p-4-1',
      pageNumber: 4,
      title: 'Sub-Minimum 8.5pt Font Detected in Table 1 Caption',
      description: 'NSF requires minimum 10pt font size for Arial/Helvetica/Palatino across all text, captions, and footnotes.',
      evidence: 'Span "Table 1 (8.5pt condensed footnote caption)" rendered at 8.5pt Arial on Page 4.',
      remediation: 'Increase Table 1 caption and footnote typography to at least 10.0pt Arial.',
    },
    {
      id: 'flag-margin-01',
      severity: 'fatal',
      code: 'NSF-PAPPG-II.B.2.b',
      category: 'MARGIN_GEOMETRY',
      section_id: 'sec-2-methodology',
      paragraph_id: 'p-4-2',
      pageNumber: 4,
      title: 'Left Margin Violation (0.62 in < 0.75 in minimum)',
      description: 'All pages must preserve at least 1.0-inch margins (0.75-inch hard administrative floor).',
      evidence: 'Bounding box x0=44.6pt (0.62 in) measured for Page 4 wide architecture diagram.',
      remediation: 'Scale Figure 2 width to 6.5 inches max so left/right margins remain >= 1.00 inch.',
    },
    {
      id: 'flag-irb-01',
      severity: 'warning',
      code: 'NIH-NSF-HUMAN-SUBJ',
      category: 'COMPLIANCE_GATE',
      section_id: 'sec-2-methodology',
      paragraph_id: 'p-4-2',
      pageNumber: 4,
      title: 'Missing Active FWA Assurance & Exemption 4 Citation',
      description: 'Clinical retrospective ICU studies require an active Federalwide Assurance (FWA) number and Exemption 4 justification.',
      evidence: 'Section 2.3 defers IRB approval post-award without citing institutional FWA or de-identification protocol.',
      remediation: 'Insert institutional FWA identifier and HIPAA Safe Harbor de-identification confirmation.',
    },
    {
      id: 'flag-bi-01',
      severity: 'warning',
      code: 'NSF-BI-METRICS',
      category: 'MERIT_CRITERIA',
      section_id: 'sec-3-broader-impacts',
      paragraph_id: 'p-8-1',
      pageNumber: 8,
      title: 'Broader Impacts Lacks Quantifiable Cohort & Evaluation Metrics',
      description: 'Reviewers penalize generic statements ("recruit undergrads and attend conferences") without structured milestones.',
      evidence: 'Section 3.1 contains zero quantitative participant targets or assessment instruments.',
      remediation: 'Use the AI Rewriter card to specify REU cohort size, mentorship cadence, and external rubric evaluation.',
    },
    {
      id: 'flag-travel-01',
      severity: 'warning',
      code: 'NSF-TRAVEL-ITEM',
      category: 'BUDGET_RECON',
      section_id: 'sec-4-budget',
      paragraph_id: 'p-12-2',
      pageNumber: 12,
      title: 'Domestic Travel Justification Lacks Per-Trip Breakdown',
      description: 'Travel requests exceeding $10,000 require traveler count, destination, airfare, and GSA lodging/per-diem breakdown.',
      evidence: '$18,500 lump-sum stated in Section 4.2 without per-trip calculation.',
      remediation: 'Add explicit formula (e.g., 3 travelers x 2 summits/yr x $1,028/trip over 3 years).',
    },
    {
      id: 'flag-pass-01',
      severity: 'success',
      code: 'NSF-PAPPG-HEADINGS',
      category: 'MANDATORY_SECTION',
      section_id: 'sec-1-summary',
      paragraph_id: 'p-1-2',
      pageNumber: 1,
      title: 'Mandatory "Intellectual Merit" & "Broader Impacts" Headings Verified',
      description: 'Standalone headings detected in both Project Summary and Project Description in compliance with PAPPG II.D.2.',
      evidence: 'Verified standalone H2 blocks on Pages 1 and 8.',
      remediation: 'No action required — compliance gate passed.',
    },
  ],
  aiRewrites: [
    {
      id: 'rw-bi-01',
      section_id: 'sec-3-broader-impacts',
      paragraph_id: 'p-8-1',
      pageNumber: 8,
      sectionName: '3.1 Broader Impacts & Workforce Development',
      ruleCode: 'NSF-BI-METRICS',
      severity: 'amber',
      scoreBefore: 71,
      scoreProjected: 95,
      weakness: 'Generic undergraduate recruitment phrasing lacks measurable cohort numbers, broadening participation targets, and evaluation metrics.',
      originalExcerpt:
        'We plan to recruit undergraduate students to help with coding and present our research findings at international conferences to broaden the impact of our clinical security tools across regional teaching hospitals.',
      suggestedRewrite:
        'To broaden participation in clinical cybersecurity, we will establish a structured 10-week Paid Summer REU Cohort mentoring 6 underrepresented undergraduates annually (18 total over 3 years) drawn from two regional MSIs. Each fellow will co-develop open-source ML-KEM-768 telemetry modules evaluated via pre/post technical competency rubrics, with quarterly dissemination workshops hosted across 4 safety-net teaching hospitals.',
      rationale: 'Replaces vague intent with quantifiable 3-year cohort targets (n=18), MSI partnerships, and measurable competency assessment required by NSF CISE panels.',
      keyImprovements: [
        'Added concrete 10-week REU cohort metrics (6/yr, 18 total)',
        'Integrated regional Minority-Serving Institution (MSI) pipeline',
        'Specified pre/post competency evaluation instrument',
      ],
    },
    {
      id: 'rw-budget-01',
      section_id: 'sec-4-budget',
      paragraph_id: 'p-12-1',
      pageNumber: 12,
      sectionName: '4.2 Budget Justification & Personnel',
      ruleCode: '2CFR-200.414',
      severity: 'rose',
      scoreBefore: 68,
      scoreProjected: 98,
      weakness: '1.5 person-months ($102,600) in prose conflicts with Budget Table 2 Row B.1 (2.0 person-months / $136,800).',
      originalExcerpt:
        'Senior Personnel & Postdoc Support: Year 1–3 budgets request 1.5 person-months ($102,600 total) for the Senior Postdoctoral Cryptographer to lead formal verification proofs and multi-site clinical deployment.',
      suggestedRewrite:
        'Senior Personnel & Postdoc Support: In exact alignment with Budget Table 2 (Line B.1), Year 1–3 budgets request 2.0 person-months annually ($45,600/yr; $136,800 cumulative including 28% institutional fringe) for the Senior Postdoctoral Cryptographer to lead formal ML-KEM-768 verification proofs and multi-site clinical deployment.',
      rationale: 'Eliminates the $34,200 direct cost and $18,468 MTDC indirect discrepancy under 2 CFR §200.414.',
      keyImprovements: [
        'Reconciled effort to 2.0 person-months/yr ($136,800 total)',
        'Explicitly cross-referenced Budget Table 2 Line B.1',
        'Resolved downstream 54.0% MTDC indirect cost mismatch',
      ],
    },
    {
      id: 'rw-pagecap-01',
      section_id: 'sec-5-evaluation',
      paragraph_id: 'p-16-1',
      pageNumber: 16,
      sectionName: '5.1 Evaluation Timeline & Milestones',
      ruleCode: 'NSF-PAPPG-II.D.2.d(i)',
      severity: 'rose',
      scoreBefore: 52,
      scoreProjected: 93,
      weakness: 'Spills 410 words onto Page 16, triggering mandatory NSF desk rejection.',
      originalExcerpt:
        'Quarter 9–12 Validation: The evaluation team will conduct longitudinal drift audits across three partner ICU networks. Note that this 410-word milestone matrix spills onto Page 16 of the Project Description, exceeding NSF PAPPG II.D.2 15-page statutory limit.',
      suggestedRewrite:
        'Q9–Q12 Validation: Independent clinical auditors will execute quarterly AUROC drift checks (delta <= 1.5%) and ML-KEM-768 throughput stress tests across all three ICU sites, culminating in public release on Zenodo.',
      rationale: 'Condenses milestone wording by 68% while preserving quantitative validation gates so the Project Description fits strictly within 15.0 pages.',
      keyImprovements: [
        'Compresses trailing spillover block to recover 0.45 pages',
        'Preserves quantitative AUROC drift threshold (<= 1.5%)',
        'Removes administrative desk-rejection trigger',
      ],
    },
    {
      id: 'rw-irb-01',
      section_id: 'sec-2-methodology',
      paragraph_id: 'p-4-2',
      pageNumber: 4,
      sectionName: '2.3 Experimental Architecture & Human Subjects',
      ruleCode: 'NIH-NSF-HUMAN-SUBJ',
      severity: 'amber',
      scoreBefore: 64,
      scoreProjected: 91,
      weakness: 'Defers IRB exemption until post-award without citing active FWA assurance or de-identification safeguards.',
      originalExcerpt:
        'The wide architecture diagram on page 4 extends into the left binding gutter with a measured 0.62-inch left margin, and assumes clinical IRB waivers will be finalized post-award without specifying an active FWA assurance renewal schedule.',
      suggestedRewrite:
        'The revised Figure 2 architecture (constrained to 6.5 in width with 1.00 in margins) operates exclusively on HIPAA Safe Harbor de-identified retrospective telemetry governed under active Institutional FWA00018492 (Exemption 4, renewed Oct 2026).',
      rationale: 'Documents active FWA assurance and Exemption 4 compliance upfront to prevent Just-In-Time (JIT) holds.',
      keyImprovements: [
        'Added institutional FWA identifier & Exemption 4 classification',
        'Specified HIPAA Safe Harbor de-identification standard',
        'Aligned diagram width to restore 1.00-inch margins',
      ],
    },
  ],
};

function buildLivePages(auditResult, aiReview, fallbackTitle) {
  const meta = auditResult?.document_metadata || {};
  const margins = meta.min_margins || { top_in: 1.0, bottom_in: 1.0, left_in: 1.0, right_in: 1.0 };
  const marginLeftIn = Number(margins.left_in ?? 1.0);
  const marginRightIn = Number(margins.right_in ?? 1.0);
  const marginTopIn = Number(margins.top_in ?? 1.0);
  const marginBottomIn = Number(margins.bottom_in ?? 1.0);
  const minFontPt = Number(meta.min_font_size ?? 11.0);
  const dominantFontName = meta.dominant_font_name || 'Helvetica';
  const dominantFontSize = Number(meta.dominant_font_size ?? minFontPt).toFixed(1);

  const sharedGeometry = {
    marginTopIn,
    marginBottomIn,
    marginLeftIn,
    marginRightIn,
    minFontPt,
    dominantFont: `${dominantFontName} ${dominantFontSize}pt`,
    linesPerInch: 5.4,
    marginPass: marginLeftIn >= 0.75 && marginRightIn >= 0.75 && marginTopIn >= 0.75,
    fontPass: minFontPt >= 10.0,
  };

  const extractedMap = meta.extracted_text_by_page || {};
  const numericPageKeys = Object.keys(extractedMap)
    .map((k) => Number(k))
    .filter((n) => Number.isFinite(n) && extractedMap[String(n)])
    .sort((a, b) => a - b);

  if (numericPageKeys.length > 0) {
    return numericPageKeys.map((pageNumber) => {
      const rawText = String(extractedMap[String(pageNumber)] || '').trim();
      const chunks = rawText
        .split(/\n{2,}/)
        .map((c) => c.trim())
        .filter(Boolean);
      const paragraphs = (chunks.length > 0 ? chunks : [rawText]).map((text, idx) => ({
        paragraph_id: `live-p-${pageNumber}-${idx + 1}`,
        text,
        spans: [],
      }));
      return {
        pageNumber,
        geometry: sharedGeometry,
        sections: [
          {
            section_id: `live-sec-${pageNumber}`,
            sectionNumber: `${pageNumber}.0`,
            heading: `Extracted Manuscript — Page ${pageNumber}`,
            wordCount: rawText ? rawText.split(/\s+/).length : 0,
            paragraphs,
          },
        ],
      };
    });
  }

  const sectionEntries = Object.entries(meta.section_texts || {}).filter(([, v]) => Boolean(v));
  if (sectionEntries.length > 0) {
    return [
      {
        pageNumber: 1,
        geometry: sharedGeometry,
        sections: sectionEntries.map(([secName, secText], idx) => ({
          section_id: `live-sec-${idx + 1}`,
          sectionNumber: `${idx + 1}.0`,
          heading: secName,
          wordCount: String(secText).trim().split(/\s+/).length,
          paragraphs: [
            {
              paragraph_id: `live-p-1-${idx + 1}`,
              text: String(secText),
              spans: [],
            },
          ],
        })),
      },
    ];
  }

  const critiques = Array.isArray(aiReview?.section_critiques) ? aiReview.section_critiques : [];
  if (critiques.length > 0) {
    return [
      {
        pageNumber: 1,
        geometry: sharedGeometry,
        sections: critiques.map((c, idx) => ({
          section_id: `live-sec-${idx + 1}`,
          sectionNumber: `${idx + 1}.0`,
          heading: c.section_name || `Section ${idx + 1}`,
          wordCount: String(c.original_excerpt || '').trim().split(/\s+/).filter(Boolean).length,
          paragraphs: [
            {
              paragraph_id: `live-p-1-${idx + 1}`,
              text: c.original_excerpt || c.identified_weakness || 'Evaluated proposal section.',
              spans: [],
            },
          ],
        })),
      },
    ];
  }

  return [
    {
      pageNumber: 1,
      geometry: sharedGeometry,
      sections: [
        {
          section_id: 'live-sec-1',
          sectionNumber: '1.0',
          heading: fallbackTitle || 'Submitted Proposal Record',
          wordCount: 0,
          paragraphs: [
            {
              paragraph_id: 'live-p-1-1',
              text:
                auditResult?.osp_executive_brief?.recommendation_summary ||
                'Proposal metadata and audit telemetry are loaded in the right-hand inspector.',
              spans: [],
            },
          ],
        },
      ],
    },
  ];
}

function buildLiveBudgetMatrix(auditResult) {
  const recItems = auditResult?.budget_reconciliation?.items;
  if (Array.isArray(recItems) && recItems.length > 0) {
    return recItems.map((row, idx) => ({
      id: `live-rec-${idx}`,
      category: row.category,
      description: row.narrative_quote || 'Tabular vs narrative comparison',
      tableAmount: Number(row.tabular_amount || 0),
      narrativeAmount: Number(row.narrative_amount || 0),
      agencyCap: 'Verify Cap',
      status:
        row.status === 'FATAL_ERROR'
          ? 'FATAL'
          : row.status === 'PASSED'
          ? 'RECONCILED'
          : 'WARNING',
      ruleCode: '2CFR-200',
      section_id: 'live-sec-1',
      paragraph_id: 'live-p-1-1',
      pageNumber: Number(row.page_number || 1),
      notes: row.remediation_note || row.narrative_quote || 'Reconciled against proposal narrative.',
    }));
  }

  if (Array.isArray(auditResult?.budget_items)) {
    return auditResult.budget_items.map((item, idx) => {
      const tableAmt = Number(item.requested_amount ?? item.amount ?? 0);
      const variance = Number(item.variance || 0);
      return {
        id: String(item.id || `live-budget-${idx}`),
        category: item.category,
        description: item.notes || 'Extracted tabular budget item',
        tableAmount: tableAmt,
        narrativeAmount: Math.max(0, tableAmt - variance),
        agencyCap: item.currency || 'USD',
        status: Math.abs(variance) > 0.01 ? 'FATAL' : 'RECONCILED',
        ruleCode: 'PDFPLUMBER',
        section_id: 'live-sec-1',
        paragraph_id: 'live-p-1-1',
        pageNumber: 1,
        notes: item.notes || 'Extracted from uploaded proposal budget table.',
      };
    });
  }

  return [];
}

/**
 * Adapts live backend objects (auditResult/dossier + aiReview) into the unified
 * SplitScreenAuditor dossier structure, falling back to DEFAULT_AUDIT_DOSSIER only
 * when rendered completely standalone with no live props.
 */
function normalizeDossier(dossierProp, auditResult, aiReview) {
  if (dossierProp) {
    return dossierProp;
  }

  if (!auditResult && !aiReview) {
    return DEFAULT_AUDIT_DOSSIER;
  }

  const base = DEFAULT_AUDIT_DOSSIER;
  const title = auditResult?.title || base.title;
  const fundingAgency = auditResult?.funding_agency || base.fundingAgency;
  const pages = buildLivePages(auditResult, aiReview, title);
  const defaultSecId = pages[0]?.sections?.[0]?.section_id || 'live-sec-1';
  const defaultParaId = pages[0]?.sections?.[0]?.paragraphs?.[0]?.paragraph_id || 'live-p-1-1';
  const totalPages = auditResult?.proposal_pages || pages.length;

  const compositeScore =
    typeof aiReview?.overall_composite_score === 'number'
      ? aiReview.overall_composite_score
      : typeof auditResult?.audit_score === 'number'
      ? auditResult.audit_score
      : base.compositeScore;

  const institutionalStatus = auditResult?.institutional_signoff_ready
    ? 'READY'
    : compositeScore >= 80
    ? 'CONDITIONAL'
    : 'ACTION_REQUIRED';

  const mappedFlags = Array.isArray(auditResult?.findings)
    ? auditResult.findings.map((f, idx) => {
        const sev =
          f.severity === 'RED' ? 'fatal' : f.severity === 'YELLOW' ? 'warning' : 'success';
        return {
          id: String(f.id || `live-flag-${idx}`),
          severity: sev,
          code: f.category || `RULE-${idx + 1}`,
          category: f.category || 'COMPLIANCE',
          section_id: defaultSecId,
          paragraph_id: defaultParaId,
          pageNumber: 1,
          title: f.message,
          description: f.message,
          evidence: `Detected during live PyMuPDF / pdfplumber audit (${f.category}).`,
          remediation: f.remediation_advice,
        };
      })
    : [];

  const mappedRewrites = Array.isArray(aiReview?.section_critiques)
    ? aiReview.section_critiques.map((c, idx) => {
        const targetSec = pages[0]?.sections?.[idx % Math.max(1, pages[0]?.sections?.length || 1)];
        const secId = targetSec?.section_id || defaultSecId;
        const paraId = targetSec?.paragraphs?.[0]?.paragraph_id || defaultParaId;
        return {
          id: `live-rw-${idx}`,
          section_id: secId,
          paragraph_id: paraId,
          pageNumber: 1,
          sectionName: c.section_name,
          ruleCode: c.status || 'GEMINI-AUDIT',
          severity: c.severity === 'RED' ? 'rose' : 'amber',
          scoreBefore: Math.round(c.score || 72),
          scoreProjected: Math.min(99, Math.round((c.score || 72) + 18)),
          weakness: c.identified_weakness,
          originalExcerpt: c.original_excerpt,
          suggestedRewrite: c.suggested_rewrite,
          rationale: c.remediation_rationale,
          keyImprovements: [c.remediation_rationale],
        };
      })
    : [];

  const mappedRubrics = aiReview?.rubric_scores
    ? [
        {
          id: 'live-rub-im',
          section_id: defaultSecId,
          paragraph_id: defaultParaId,
          pageNumber: 1,
          sectionTitle: 'Intellectual Merit',
          criterion: 'Scientific Rigor, Novelty & Methodology',
          weight: '30%',
          score: Math.round(aiReview.rubric_scores.intellectual_merit),
          status: aiReview.rubric_scores.intellectual_merit >= 85 ? 'STRONG' : 'NEEDS_WORK',
          strengths: 'Evaluated by peer-review rubric engine.',
          gaps: aiReview.executive_summary || 'See AI Rewriter tab for targeted revisions.',
        },
        {
          id: 'live-rub-bi',
          section_id: defaultSecId,
          paragraph_id: defaultParaId,
          pageNumber: 1,
          sectionTitle: 'Broader Impacts',
          criterion: 'Societal Benefit, STEM Reach & Dissemination',
          weight: '25%',
          score: Math.round(aiReview.rubric_scores.broader_impacts),
          status: aiReview.rubric_scores.broader_impacts >= 85 ? 'STRONG' : 'NEEDS_WORK',
          strengths: 'Evaluated against agency outreach benchmarks.',
          gaps: 'Quantify cohort milestones and dissemination metrics.',
        },
        {
          id: 'live-rub-sa',
          section_id: defaultSecId,
          paragraph_id: defaultParaId,
          pageNumber: 1,
          sectionTitle: 'Solicitation Alignment',
          criterion: 'Direct Call Responsiveness & Formatting',
          weight: '25%',
          score: Math.round(aiReview.rubric_scores.solicitation_alignment),
          status: aiReview.rubric_scores.solicitation_alignment >= 85 ? 'STRONG' : 'DEFICIENT',
          strengths: 'Cross-referenced against uploaded solicitation PDF.',
          gaps: 'Verify geometry margins and mandatory attachment disclosures.',
        },
        {
          id: 'live-rub-bf',
          section_id: defaultSecId,
          paragraph_id: defaultParaId,
          pageNumber: 1,
          sectionTitle: 'Budget Feasibility',
          criterion: 'Resource Justification & Financial Reconciliation',
          weight: '20%',
          score: Math.round(aiReview.rubric_scores.budget_feasibility),
          status: aiReview.rubric_scores.budget_feasibility >= 85 ? 'STRONG' : 'DEFICIENT',
          strengths: 'Tabular financial items extracted via pdfplumber.',
          gaps: 'Ensure narrative effort aligns 100% with tabular budget sheet.',
        },
      ]
    : [];

  return {
    ...base,
    id: String(auditResult?.submission_id || base.id),
    title,
    fundingAgency,
    solicitationCode: fundingAgency,
    piName: auditResult?.pi_name || auditResult?.piName || 'Faculty Investigator',
    institution: auditResult?.institution_name || auditResult?.institution || 'Academic Institution',
    institutionalStatus,
    compositeScore,
    totalPages,
    pages,
    budgetMatrix: buildLiveBudgetMatrix(auditResult),
    sectionRubrics: mappedRubrics,
    ruleFlags: mappedFlags,
    aiRewrites: mappedRewrites,
  };
}

function CompositeScoreRing({ score }) {
  const clamped = Math.max(0, Math.min(100, Number(score) || 0));
  const size = 46;
  const strokeWidth = 4;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;

  const tone =
    clamped >= 85
      ? { stroke: '#10B981', text: 'text-emerald-400', label: 'High' }
      : clamped >= 70
      ? { stroke: '#F59E0B', text: 'text-amber-400', label: 'Warn' }
      : { stroke: '#F43F5E', text: 'text-rose-400', label: 'Risk' };

  return (
    <div
      className="flex items-center gap-2.5 px-2.5 py-1 rounded-xl bg-navy-900/90 border border-navy-700/80"
      title={`Composite Compliance Score: ${clamped.toFixed(1)} / 100`}
    >
      <div className="relative w-[46px] h-[46px] flex items-center justify-center shrink-0">
        <svg width={size} height={size} className="-rotate-90">
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="transparent"
            stroke="#1E2D4A"
            strokeWidth={strokeWidth}
          />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="transparent"
            stroke={tone.stroke}
            strokeWidth={strokeWidth}
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            strokeLinecap="round"
            className="transition-all duration-700 ease-out"
          />
        </svg>
        <span className={`absolute text-[11px] font-extrabold font-mono ${tone.text}`}>
          {Math.round(clamped)}
        </span>
      </div>
      <div className="hidden sm:block pr-1">
        <span className="text-[10px] uppercase tracking-wider text-slate-400 font-semibold block leading-none">
          Composite
        </span>
        <span className="text-xs font-bold text-white leading-tight block mt-0.5">
          {clamped.toFixed(1)} <span className="text-slate-500 font-normal">/ 100</span>
        </span>
      </div>
    </div>
  );
}

function formatUsd(amount) {
  return `$${Number(amount || 0).toLocaleString('en-US')}`;
}

function EmptyAiSectionCard({ message, onRunAiAudit, submissionId, aiGenerating }) {
  return (
    <div className="rounded-xl border border-navy-800 bg-navy-900/70 p-6 text-center space-y-3">
      <p className="text-xs text-slate-300">{message}</p>
      {onRunAiAudit && submissionId && (
        <button
          type="button"
          disabled={aiGenerating}
          onClick={() => onRunAiAudit(submissionId)}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-brand-500 hover:bg-brand-400 text-slate-950 font-bold text-xs cursor-pointer disabled:opacity-50"
        >
          <Sparkles className="w-3.5 h-3.5" />
          {aiGenerating ? 'Generating AI Review...' : 'Run AI Narrative Review'}
        </button>
      )}
    </div>
  );
}

export default function SplitScreenAuditor({
  dossier = null,
  auditResult = null,
  aiReview = null,
  token = null,
  onBack = null,
  onExportDossier = null,
  onRunAiAudit = null,
  aiGenerating = false,
  availableSubmissions = null,
  selectedSubmissionId = null,
  onSelectSubmission = null,
  switchingSubmission = false,
}) {
  const data = useMemo(
    () => normalizeDossier(dossier, auditResult, aiReview),
    [dossier, auditResult, aiReview]
  );

  // Split-screen sizing & mobile responsive pane state
  const containerRef = useRef(null);
  const [leftPaneWidth, setLeftPaneWidth] = useState(50);
  const [isDragging, setIsDragging] = useState(false);
  const [mobilePane, setMobilePane] = useState('split'); // 'document' | 'inspector'

  // Right pane tab & filter state
  const [activeTab, setActiveTab] = useState('flags'); // 'rubrics' | 'budget' | 'flags' | 'rewriter'
  const [flagSeverityFilter, setFlagSeverityFilter] = useState('all');

  // Left pane viewer controls
  const [searchQuery, setSearchQuery] = useState('');
  const [showGeometryBadges, setShowGeometryBadges] = useState(true);

  // Bidirectional highlight & pulse state
  const [activeSectionId, setActiveSectionId] = useState(null);
  const [activeParagraphId, setActiveParagraphId] = useState(null);
  const [pulseSeverity, setPulseSeverity] = useState('brand');
  const [activeRightItemId, setActiveRightItemId] = useState(null);

  // Rewrite actions & live composer state
  const [appliedRewrites, setAppliedRewrites] = useState({});
  const [copiedId, setCopiedId] = useState(null);
  const [exportedNotice, setExportedNotice] = useState(false);

  const [composerSection, setComposerSection] = useState(
    data.aiRewrites[0]?.sectionName || '3.1 Broader Impacts & Workforce Development'
  );
  const [composerDraft, setComposerDraft] = useState(
    data.aiRewrites[0]?.originalExcerpt || ''
  );
  const [composerInstruction, setComposerInstruction] = useState(
    'Add quantifiable metrics, MSI outreach targets, and NSF 24-500 compliance language'
  );
  const [composerLoading, setComposerLoading] = useState(false);
  const [composerError, setComposerError] = useState(null);
  const [composerOutput, setComposerOutput] = useState(null);

  // DOM refs for synchronized smooth scrolling
  const sectionRefs = useRef({});
  const paragraphRefs = useRef({});
  const rightItemRefs = useRef({});
  const pulseTimerRef = useRef(null);
  const rightPulseTimerRef = useRef(null);

  // Clean up timers on unmount
  useEffect(() => {
    return () => {
      if (pulseTimerRef.current) clearTimeout(pulseTimerRef.current);
      if (rightPulseTimerRef.current) clearTimeout(rightPulseTimerRef.current);
    };
  }, []);

  // Mouse drag handlers for the resizable split divider
  useEffect(() => {
    if (!isDragging) return;

    const handleMouseMove = (e) => {
      if (!containerRef.current) return;
      const rect = containerRef.current.getBoundingClientRect();
      if (rect.width <= 0) return;
      const nextPct = ((e.clientX - rect.left) / rect.width) * 100;
      const clamped = Math.min(68, Math.max(32, nextPct));
      setLeftPaneWidth(Number(clamped.toFixed(1)));
    };

    const handleMouseUp = () => {
      setIsDragging(false);
    };

    window.addEventListener('mousemove', handleMouseMove);
    window.addEventListener('mouseup', handleMouseUp);
    return () => {
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseup', handleMouseUp);
    };
  }, [isDragging]);

  const handleDividerKeyDown = (e) => {
    if (e.key === 'ArrowLeft') {
      e.preventDefault();
      setLeftPaneWidth((prev) => Math.max(32, prev - 3));
    } else if (e.key === 'ArrowRight') {
      e.preventDefault();
      setLeftPaneWidth((prev) => Math.min(68, prev + 3));
    } else if (e.key === 'Home') {
      e.preventDefault();
      setLeftPaneWidth(50);
    }
  };

  /**
   * Smoothly scrolls Left Pane to exact section_id (and optional paragraph_id)
   * and triggers a pulsing highlight ring around the target paragraph/section.
   */
  const focusDocumentLocation = useCallback(
    (sectionId, paragraphId = null, severity = 'brand') => {
      if (!sectionId && !paragraphId) return;

      // On mobile screens, switch to document view so user sees the scroll target
      if (typeof window !== 'undefined' && window.innerWidth < 1024) {
        setMobilePane('document');
      }

      setActiveSectionId(sectionId);
      setActiveParagraphId(paragraphId);
      setPulseSeverity(severity);

      if (pulseTimerRef.current) clearTimeout(pulseTimerRef.current);
      pulseTimerRef.current = setTimeout(() => {
        setActiveParagraphId(null);
        setActiveSectionId(null);
      }, 2800);

      requestAnimationFrame(() => {
        setTimeout(() => {
          const targetEl =
            (paragraphId && paragraphRefs.current[paragraphId]) ||
            (sectionId && sectionRefs.current[sectionId]);
          if (targetEl && typeof targetEl.scrollIntoView === 'function') {
            targetEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
          }
        }, 60);
      });
    },
    []
  );

  /**
   * Reverse sync: clicking an inline highlighted span or section in the Left Pane
   * opens the corresponding Right Pane tab, scrolls to the linked item, and pulses it.
   */
  const focusInspectorItem = useCallback(
    ({ tab, itemId, sectionId, paragraphId, severity = 'brand' }) => {
      if (typeof window !== 'undefined' && window.innerWidth < 1024) {
        setMobilePane('inspector');
      }

      if (tab) {
        setActiveTab(tab);
      }
      if (tab === 'flags') {
        setFlagSeverityFilter('all');
      }

      setActiveSectionId(sectionId || null);
      setActiveParagraphId(paragraphId || null);
      setPulseSeverity(severity);
      setActiveRightItemId(itemId || null);

      if (rightPulseTimerRef.current) clearTimeout(rightPulseTimerRef.current);
      rightPulseTimerRef.current = setTimeout(() => {
        setActiveRightItemId(null);
      }, 2600);

      requestAnimationFrame(() => {
        setTimeout(() => {
          const rightEl = itemId && rightItemRefs.current[itemId];
          if (rightEl && typeof rightEl.scrollIntoView === 'function') {
            rightEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
          }
        }, 90);
      });
    },
    []
  );

  const handleSpanClick = (span, sectionId, paragraphId) => {
    const severity = span.severity === 'rose' ? 'rose' : 'amber';
    if (span.budgetId) {
      focusInspectorItem({
        tab: 'budget',
        itemId: span.budgetId,
        sectionId,
        paragraphId,
        severity,
      });
      return;
    }
    if (span.findingId) {
      focusInspectorItem({
        tab: 'flags',
        itemId: span.findingId,
        sectionId,
        paragraphId,
        severity,
      });
      return;
    }
    if (span.rewriteId) {
      focusInspectorItem({
        tab: 'rewriter',
        itemId: span.rewriteId,
        sectionId,
        paragraphId,
        severity,
      });
      return;
    }
    focusInspectorItem({
      tab: 'rubrics',
      itemId: sectionId,
      sectionId,
      paragraphId,
      severity,
    });
  };

  const handleCopyText = (text, id) => {
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(text);
    }
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2200);
  };

  const toggleApplyRewrite = (rewrite) => {
    setAppliedRewrites((prev) => {
      const next = { ...prev };
      if (next[rewrite.paragraph_id]) {
        delete next[rewrite.paragraph_id];
      } else {
        next[rewrite.paragraph_id] = {
          id: rewrite.id,
          text: rewrite.suggestedRewrite,
          sectionName: rewrite.sectionName,
        };
      }
      return next;
    });
    focusDocumentLocation(rewrite.section_id, rewrite.paragraph_id, 'brand');
  };

  const handleExport = () => {
    if (onExportDossier) {
      onExportDossier(data);
    } else {
      const payload = {
        exported_at: new Date().toISOString(),
        platform: 'GrantLens Pre-Submission Auditor',
        ...data,
        applied_rewrite_previews: appliedRewrites,
      };
      const blob = new Blob([JSON.stringify(payload, null, 2)], {
        type: 'application/json',
      });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `grantlens-dossier-${data.id || 'audit'}.json`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    }
    setExportedNotice(true);
    setTimeout(() => setExportedNotice(false), 2400);
  };

  const handleRunComposerRewrite = async (e) => {
    e.preventDefault();
    if (!composerDraft.trim()) {
      setComposerError('Paste or select a paragraph excerpt to rewrite.');
      return;
    }
    setComposerLoading(true);
    setComposerError(null);

    try {
      if (token && auditResult?.submission_id) {
        const res = await fetch(
          `${API_BASE}/api/v1/submissions/${auditResult.submission_id}/ai-rewrite`,
          {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              Authorization: `Bearer ${token}`,
            },
            body: JSON.stringify({
              section_name: composerSection,
              draft_text: composerDraft,
              target_guideline: data.solicitationCode,
              custom_instructions: composerInstruction,
            }),
          }
        );
        const json = await res.json();
        if (!res.ok) {
          throw new Error(extractErrorMessage(json, 'Rewrite generation failed.'));
        }
        setComposerOutput(json);
      } else {
        // Local simulated response when running standalone/demo dossier
        await new Promise((r) => setTimeout(r, 450));
        setComposerOutput({
          section_name: composerSection,
          original_text: composerDraft,
          rewritten_text: `${composerDraft.trim().replace(/\.$/, '')} — explicitly benchmarked against ${data.solicitationCode} quantitative evaluation milestones, verifiable compliance deliverables, and reconciled institutional resource allocations.`,
          key_improvements: [
            `Aligned rhetorical framing with ${data.solicitationCode} panel rubric`,
            'Added verifiable milestone language for reviewer scoring clarity',
            'Eliminated passive/ambiguous phrasing without inflating page count',
          ],
          model_used: 'Gemini 1.5 Flash (Local Demo Preview)',
        });
      }
    } catch (err) {
      setComposerError(err.message);
    } finally {
      setComposerLoading(false);
    }
  };

  // Derived summaries
  const fatalCount = data.ruleFlags.filter((f) => f.severity === 'fatal').length;
  const warningCount = data.ruleFlags.filter((f) => f.severity === 'warning').length;
  const passedCount = data.ruleFlags.filter((f) => f.severity === 'success').length;

  const filteredFlags = useMemo(() => {
    if (flagSeverityFilter === 'all') return data.ruleFlags;
    return data.ruleFlags.filter((f) => f.severity === flagSeverityFilter);
  }, [data.ruleFlags, flagSeverityFilter]);

  const budgetTotals = useMemo(() => {
    const tableTotal = data.budgetMatrix.reduce((acc, row) => acc + Number(row.tableAmount || 0), 0);
    const narrativeTotal = data.budgetMatrix.reduce(
      (acc, row) => acc + Number(row.narrativeAmount || 0),
      0
    );
    const delta = tableTotal - narrativeTotal;
    const mismatchCount = data.budgetMatrix.filter((r) => r.status !== 'RECONCILED').length;
    return { tableTotal, narrativeTotal, delta, mismatchCount };
  }, [data.budgetMatrix]);

  const allSections = useMemo(() => {
    const list = [];
    data.pages.forEach((p) => {
      p.sections.forEach((s) => {
        list.push({ ...s, pageNumber: p.pageNumber });
      });
    });
    return list;
  }, [data.pages]);

  // Institutional Status Pill styling
  const statusPill = useMemo(() => {
    if (data.institutionalStatus === 'READY') {
      return {
        label: 'SRO Clearance Ready',
        classes: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
        dot: 'bg-emerald-400',
      };
    }
    if (data.institutionalStatus === 'CONDITIONAL') {
      return {
        label: 'Conditional Hold • Warnings',
        classes: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
        dot: 'bg-amber-400 animate-pulse',
      };
    }
    return {
      label: 'Action Required • Desk-Reject Risk',
      classes: 'bg-rose-500/15 text-rose-300 border-rose-500/40',
      dot: 'bg-rose-400 animate-pulse',
    };
  }, [data.institutionalStatus]);

  /**
   * Renders paragraph prose with clickable inline highlighted spans (amber / rose)
   * and optional search query highlighting.
   */
  const renderParagraphContent = (paragraph, sectionId) => {
    const text = paragraph.text || '';
    const spans = paragraph.spans || [];

    if (spans.length === 0) {
      return highlightSearchMatches(text, searchQuery);
    }

    // Locate non-overlapping occurrences of each span inside the paragraph text
    const matches = [];
    spans.forEach((sp, idx) => {
      if (!sp.text) return;
      const startIdx = text.indexOf(sp.text);
      if (startIdx !== -1) {
        matches.push({
          ...sp,
          idx,
          start: startIdx,
          end: startIdx + sp.text.length,
        });
      }
    });

    matches.sort((a, b) => a.start - b.start);

    const nodes = [];
    let cursor = 0;

    matches.forEach((m) => {
      if (m.start < cursor) return;
      if (m.start > cursor) {
        nodes.push(
          <React.Fragment key={`txt-${m.idx}-${cursor}`}>
            {highlightSearchMatches(text.slice(cursor, m.start), searchQuery)}
          </React.Fragment>
        );
      }

      const isRose = m.severity === 'rose';
      nodes.push(
        <button
          key={`span-${m.idx}-${m.start}`}
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            handleSpanClick(m, sectionId, paragraph.paragraph_id);
          }}
          title={`${m.ruleCode}: Click to inspect finding in right pane`}
          className={`inline text-left rounded px-1 py-0.5 mx-0.5 font-medium underline decoration-2 underline-offset-2 transition-all cursor-pointer ${
            isRose
              ? 'bg-rose-500/20 text-rose-200 decoration-rose-400 hover:bg-rose-500/35 ring-1 ring-rose-500/40'
              : 'bg-amber-500/20 text-amber-200 decoration-amber-400 hover:bg-amber-500/35 ring-1 ring-amber-500/40'
          }`}
        >
          <span>{text.slice(m.start, m.end)}</span>
          <span
            className={`ml-1.5 inline-flex items-center px-1.5 py-0 rounded text-[10px] font-mono font-bold uppercase align-middle ${
              isRose ? 'bg-rose-500/30 text-rose-200' : 'bg-amber-500/30 text-amber-200'
            }`}
          >
            {m.label || m.ruleCode}
          </span>
        </button>
      );
      cursor = m.end;
    });

    if (cursor < text.length) {
      nodes.push(
        <React.Fragment key={`txt-end-${cursor}`}>
          {highlightSearchMatches(text.slice(cursor), searchQuery)}
        </React.Fragment>
      );
    }

    return nodes;
  };

  return (
    <div
      className={`min-h-[calc(100vh-4rem)] bg-[#070A12] text-slate-100 flex flex-col font-sans ${
        isDragging ? 'select-none cursor-col-resize' : ''
      }`}
    >
      {/* =====================================================================
          TOP STICKY COMMAND BAR
          ===================================================================== */}
      <header className="sticky top-0 z-30 bg-[#070A12]/95 backdrop-blur-xl border-b border-navy-800 px-3 sm:px-5 py-2.5 shadow-lg shadow-black/40 space-y-2.5">
        {Array.isArray(availableSubmissions) &&
          availableSubmissions.length > 0 &&
          onSelectSubmission && (() => {
            const currentIdx = availableSubmissions.findIndex(
              (s) => String(s.id) === String(selectedSubmissionId)
            );
            const hasPrev = currentIdx > 0;
            const hasNext =
              currentIdx >= 0 && currentIdx < availableSubmissions.length - 1;
            return (
              <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-navy-800/80">
                <div className="flex flex-wrap items-center gap-2 min-w-0 flex-1">
                  <span className="text-[11px] font-bold uppercase tracking-wider text-brand-400 shrink-0">
                    Reviewing Submission ({currentIdx >= 0 ? currentIdx + 1 : 1} of{' '}
                    {availableSubmissions.length}):
                  </span>
                  <label className="sr-only" htmlFor="reviewer-submission-select">
                    Select Proposal or Draft to Review
                  </label>
                  <select
                    id="reviewer-submission-select"
                    aria-label="Select Proposal or Draft to Review"
                    disabled={switchingSubmission}
                    value={String(selectedSubmissionId || availableSubmissions[0].id)}
                    onChange={(e) => onSelectSubmission(e.target.value)}
                    className="min-w-0 flex-1 max-w-2xl bg-navy-900 hover:bg-navy-800 border border-brand-500/40 rounded-lg px-3 py-1.5 text-xs font-semibold text-white focus:outline-none focus:border-brand-400 cursor-pointer disabled:opacity-50"
                  >
                    {availableSubmissions.map((sub) => (
                      <option key={String(sub.id)} value={String(sub.id)}>
                        [{sub.status}] {sub.grantTitle} — {sub.piName} (
                        {Number(sub.compositeScore ?? 0).toFixed(0)}%)
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    disabled={switchingSubmission || !hasPrev}
                    onClick={() =>
                      hasPrev && onSelectSubmission(availableSubmissions[currentIdx - 1].id)
                    }
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-navy-900 hover:bg-navy-800 border border-navy-700 text-xs font-semibold text-slate-200 disabled:opacity-40 cursor-pointer"
                  >
                    <ArrowLeft className="w-3 h-3" />
                    <span>Prev</span>
                  </button>
                  <button
                    type="button"
                    disabled={switchingSubmission || !hasNext}
                    onClick={() =>
                      hasNext && onSelectSubmission(availableSubmissions[currentIdx + 1].id)
                    }
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-navy-900 hover:bg-navy-800 border border-navy-700 text-xs font-semibold text-slate-200 disabled:opacity-40 cursor-pointer"
                  >
                    <span>Next</span>
                    <ArrowRight className="w-3 h-3" />
                  </button>
                </div>
              </div>
            );
          })()}

        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Left: Back Action + Proposal Identity + Status Pill */}
          <div className="flex items-center gap-3 min-w-0 flex-1">
            {onBack && (
              <button
                type="button"
                onClick={onBack}
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-navy-900 hover:bg-navy-800 border border-navy-700 text-xs font-medium text-slate-300 hover:text-white transition-colors shrink-0 cursor-pointer"
                title="Exit Split-Screen Auditor"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Exit</span>
              </button>
            )}

            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-sm sm:text-base font-bold text-white truncate max-w-xl">
                  {data.title}
                </h1>
                <span
                  className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border shrink-0 ${statusPill.classes}`}
                >
                  <span className={`w-1.5 h-1.5 rounded-full ${statusPill.dot}`} />
                  {statusPill.label}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-400 mt-0.5">
                <span className="font-mono text-brand-400 font-semibold">
                  {data.solicitationCode}
                </span>
                <span className="text-slate-600">•</span>
                <span className="truncate">{data.piName}</span>
                <span className="hidden md:inline text-slate-600">•</span>
                <span className="hidden md:inline truncate">{data.institution}</span>
                <span className="text-slate-600">•</span>
                <span
                  className={`font-mono font-semibold ${
                    data.totalPages > data.pageLimit ? 'text-rose-400' : 'text-emerald-400'
                  }`}
                >
                  {data.totalPages} / {data.pageLimit} pages
                </span>
              </div>
            </div>
          </div>

          {/* Right: Ratio Presets, Composite Gauge & Export Dossier */}
          <div className="flex items-center gap-2.5 shrink-0">
            {/* Desktop Split Ratio Quick Presets */}
            <div className="hidden xl:flex items-center gap-1 bg-navy-900 border border-navy-800 rounded-lg p-1 text-[11px] font-mono">
              {[
                { label: '40/60', value: 40 },
                { label: '50/50', value: 50 },
                { label: '60/40', value: 60 },
              ].map((preset) => (
                <button
                  key={preset.label}
                  type="button"
                  onClick={() => setLeftPaneWidth(preset.value)}
                  className={`px-2 py-0.5 rounded transition-colors cursor-pointer ${
                    Math.round(leftPaneWidth) === preset.value
                      ? 'bg-navy-700 text-brand-400 font-semibold'
                      : 'text-slate-400 hover:text-white'
                  }`}
                >
                  {preset.label}
                </button>
              ))}
            </div>

            {/* Mobile / Tablet Pane Toggle */}
            <div className="flex lg:hidden items-center bg-navy-900 border border-navy-800 rounded-lg p-1 text-xs">
              <button
                type="button"
                onClick={() => setMobilePane('document')}
                className={`px-2.5 py-1 rounded-md font-semibold transition-colors cursor-pointer ${
                  mobilePane !== 'inspector'
                    ? 'bg-brand-500 text-slate-950'
                    : 'text-slate-300'
                }`}
              >
                Document
              </button>
              <button
                type="button"
                onClick={() => setMobilePane('inspector')}
                className={`px-2.5 py-1 rounded-md font-semibold transition-colors cursor-pointer ${
                  mobilePane === 'inspector'
                    ? 'bg-brand-500 text-slate-950'
                    : 'text-slate-300'
                }`}
              >
                Inspector
              </button>
            </div>

            {/* Composite 0-100 Ring Gauge */}
            <CompositeScoreRing score={data.compositeScore} />

            {/* Export Dossier CTA */}
            <button
              type="button"
              onClick={handleExport}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-brand-500 hover:bg-brand-400 text-slate-950 font-bold text-xs shadow-lg shadow-brand-500/20 transition-all cursor-pointer"
            >
              {exportedNotice ? (
                <>
                  <Check className="w-3.5 h-3.5" />
                  <span>Exported</span>
                </>
              ) : (
                <>
                  <Download className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">Export Dossier</span>
                  <span className="sm:hidden">Export</span>
                </>
              )}
            </button>
          </div>
        </div>
      </header>

      {/* =====================================================================
          RESIZABLE 50/50 SPLIT-SCREEN WORKSPACE
          ===================================================================== */}
      <div
        ref={containerRef}
        className="flex-1 flex flex-col lg:flex-row lg:h-[calc(100vh-8.25rem)] lg:overflow-hidden"
      >
        {/* -------------------------------------------------------------------
            LEFT PANE: SYNCHRONIZED DOCUMENT & SECTION VIEWER
            ------------------------------------------------------------------- */}
        <section
          aria-label="Synchronized Document and Section Viewer"
          style={{ '--left-pane-width': `${leftPaneWidth}%` }}
          className={`flex flex-col bg-[#080C16] border-b lg:border-b-0 border-navy-800 lg:h-full lg:overflow-hidden lg:w-[var(--left-pane-width)] lg:shrink-0 ${
            mobilePane === 'inspector' ? 'hidden lg:flex' : 'flex'
          }`}
        >
          {/* Sticky Document Controls Sub-bar */}
          <div className="px-4 py-2.5 bg-navy-950/90 border-b border-navy-800/90 flex flex-wrap items-center justify-between gap-2 shrink-0">
            <div className="flex items-center gap-2">
              <FileText className="w-4 h-4 text-brand-400" />
              <span className="text-xs font-bold uppercase tracking-wider text-slate-200">
                Proposal Manuscript Viewer
              </span>
              <span className="hidden sm:inline-flex items-center gap-2 ml-2 text-[11px]">
                <span className="inline-flex items-center gap-1 text-amber-300">
                  <span className="w-2 h-2 rounded-sm bg-amber-400/70" />
                  Warning
                </span>
                <span className="inline-flex items-center gap-1 text-rose-300">
                  <span className="w-2 h-2 rounded-sm bg-rose-400/70" />
                  Fatal Rule
                </span>
              </span>
            </div>

            <div className="flex items-center gap-2">
              {/* Search inside document */}
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Find text..."
                  className="w-32 sm:w-44 bg-navy-900 border border-navy-750 rounded-lg pl-8 pr-7 py-1 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-brand-500"
                />
                {searchQuery && (
                  <button
                    type="button"
                    onClick={() => setSearchQuery('')}
                    className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white cursor-pointer"
                    aria-label="Clear search"
                  >
                    <X className="w-3 h-3" />
                  </button>
                )}
              </div>

              {/* Geometry Toggle */}
              <button
                type="button"
                onClick={() => setShowGeometryBadges((prev) => !prev)}
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition-colors cursor-pointer ${
                  showGeometryBadges
                    ? 'bg-brand-500/15 text-brand-300 border-brand-500/40'
                    : 'bg-navy-900 text-slate-400 border-navy-750 hover:text-slate-200'
                }`}
                title="Toggle margin & font geometry badges"
              >
                <Ruler className="w-3 h-3" />
                <span className="hidden sm:inline">Geometry</span>
              </button>
            </div>
          </div>

          {/* Quick Section Jump Strip */}
          <div className="px-4 py-2 bg-navy-900/50 border-b border-navy-800/70 flex items-center gap-1.5 overflow-x-auto shrink-0">
            <span className="text-[10px] font-mono uppercase tracking-wider text-slate-500 mr-1 shrink-0">
              Jump:
            </span>
            {allSections.map((sec) => (
              <button
                key={sec.section_id}
                type="button"
                onClick={() => focusDocumentLocation(sec.section_id, null, 'brand')}
                className={`px-2.5 py-1 rounded-md text-[11px] font-medium whitespace-nowrap border transition-all cursor-pointer ${
                  activeSectionId === sec.section_id
                    ? 'bg-brand-500/20 text-brand-300 border-brand-500/50'
                    : 'bg-navy-950/70 text-slate-400 border-navy-800 hover:text-slate-200 hover:border-navy-600'
                }`}
              >
                §{sec.sectionNumber} <span className="text-slate-500 ml-0.5">p.{sec.pageNumber}</span>
              </button>
            ))}
          </div>

          {/* Scrollable Pages & Sections Canvas */}
          <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-5">
            {data.pages.map((page) => {
              const isOverCap = page.pageNumber > data.pageLimit;
              const geo = page.geometry;

              return (
                <article
                  key={page.pageNumber}
                  className={`rounded-2xl border bg-[#0B0F19] shadow-xl overflow-hidden transition-colors ${
                    isOverCap ? 'border-rose-500/50' : 'border-navy-800'
                  }`}
                >
                  {/* Page-Number Marker & Geometry Status Badges */}
                  <div className="px-4 py-2.5 bg-navy-950/80 border-b border-navy-800/90 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span
                        className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-md text-[11px] font-mono font-bold border ${
                          isOverCap
                            ? 'bg-rose-500/20 text-rose-300 border-rose-500/40'
                            : 'bg-navy-900 text-slate-200 border-navy-700'
                        }`}
                      >
                        Page {page.pageNumber} of {data.totalPages}
                      </span>
                      {isOverCap && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-rose-500/15 border border-rose-500/40 text-rose-300 text-[10px] font-bold uppercase tracking-wider">
                          <AlertOctagon className="w-3 h-3" />
                          Over {data.pageLimit}-Page Cap
                        </span>
                      )}
                    </div>

                    {showGeometryBadges && geo && (
                      <div className="flex flex-wrap items-center gap-1.5">
                        {/* Margin Geometry Badge */}
                        <span
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] font-mono border ${
                            geo.marginPass
                              ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30'
                              : 'bg-rose-500/15 text-rose-300 border-rose-500/40'
                          }`}
                        >
                          <Ruler className="w-3 h-3" />
                          {geo.marginPass
                            ? `Margins ${geo.marginLeftIn.toFixed(2)}"`
                            : `Left ${geo.marginLeftIn.toFixed(2)}" (<0.75")`}
                        </span>

                        {/* Font Geometry Badge */}
                        <span
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] font-mono border ${
                            geo.fontPass
                              ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30'
                              : 'bg-rose-500/15 text-rose-300 border-rose-500/40'
                          }`}
                        >
                          <Type className="w-3 h-3" />
                          {geo.fontPass
                            ? geo.dominantFont
                            : `Min ${geo.minFontPt}pt (<10pt)`}
                        </span>
                      </div>
                    )}
                  </div>

                  {/* Sections Inside Page */}
                  <div className="p-4 sm:p-5 space-y-5">
                    {page.sections.map((section) => {
                      const isSectionFocused =
                        activeSectionId === section.section_id && !activeParagraphId;

                      return (
                        <div
                          key={section.section_id}
                          ref={(el) => {
                            if (el) sectionRefs.current[section.section_id] = el;
                          }}
                          onClick={() =>
                            focusInspectorItem({
                              tab: 'rubrics',
                              itemId: section.section_id,
                              sectionId: section.section_id,
                              severity: 'brand',
                            })
                          }
                          className={`rounded-xl p-3.5 border transition-all cursor-pointer ${
                            isSectionFocused
                              ? 'border-brand-500/70 bg-brand-500/5 ring-2 ring-brand-500/40 audit-pulse-brand'
                              : 'border-navy-800/70 bg-navy-900/35 hover:border-navy-700'
                          }`}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                            <div className="flex items-center gap-2">
                              <span className="text-[11px] font-mono font-bold px-2 py-0.5 rounded bg-navy-800 text-brand-400 border border-navy-700">
                                {section.section_id}
                              </span>
                              <h2 className="text-sm font-bold text-white">
                                {section.sectionNumber} {section.heading}
                              </h2>
                            </div>
                            <span className="text-[11px] font-mono text-slate-400">
                              {section.wordCount} words
                            </span>
                          </div>

                          <div className="space-y-3">
                            {section.paragraphs.map((paragraph) => {
                              const isTargeted = activeParagraphId === paragraph.paragraph_id;
                              const appliedPreview = appliedRewrites[paragraph.paragraph_id];

                              const pulseClass = isTargeted
                                ? pulseSeverity === 'rose'
                                  ? 'ring-2 ring-rose-500 bg-rose-500/10 border-rose-500/60 audit-pulse-rose'
                                  : pulseSeverity === 'amber'
                                  ? 'ring-2 ring-amber-400 bg-amber-500/10 border-amber-400/60 audit-pulse-amber'
                                  : 'ring-2 ring-brand-500 bg-brand-500/10 border-brand-500/60 audit-pulse-brand'
                                : 'border-transparent hover:border-navy-800';

                              return (
                                <div
                                  key={paragraph.paragraph_id}
                                  ref={(el) => {
                                    if (el) paragraphRefs.current[paragraph.paragraph_id] = el;
                                  }}
                                  className={`rounded-lg p-3 border transition-all ${pulseClass}`}
                                >
                                  {appliedPreview ? (
                                    <div className="space-y-2">
                                      <div className="flex items-center justify-between gap-2">
                                        <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-emerald-400">
                                          <Sparkles className="w-3.5 h-3.5" />
                                          AI Revision Preview Active
                                        </span>
                                        <button
                                          type="button"
                                          onClick={(e) => {
                                            e.stopPropagation();
                                            setAppliedRewrites((prev) => {
                                              const next = { ...prev };
                                              delete next[paragraph.paragraph_id];
                                              return next;
                                            });
                                          }}
                                          className="inline-flex items-center gap-1 text-[11px] text-slate-300 hover:text-white bg-navy-800 px-2 py-0.5 rounded border border-navy-700 cursor-pointer"
                                        >
                                          <RotateCcw className="w-3 h-3" />
                                          Revert
                                        </button>
                                      </div>
                                      <p className="text-[13px] leading-relaxed text-emerald-100 bg-emerald-950/30 border border-emerald-500/30 rounded-lg p-3">
                                        {appliedPreview.text}
                                      </p>
                                    </div>
                                  ) : (
                                    <p className="text-[13px] leading-relaxed text-slate-200">
                                      {renderParagraphContent(paragraph, section.section_id)}
                                    </p>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </article>
              );
            })}
          </div>
        </section>

        {/* -------------------------------------------------------------------
            RESIZABLE VERTICAL DIVIDER (DESKTOP)
            ------------------------------------------------------------------- */}
        <div
          role="separator"
          tabIndex={0}
          aria-orientation="vertical"
          aria-label="Resize document and inspector panes"
          aria-valuemin={32}
          aria-valuemax={68}
          aria-valuenow={Math.round(leftPaneWidth)}
          onMouseDown={() => setIsDragging(true)}
          onDoubleClick={() => setLeftPaneWidth(50)}
          onKeyDown={handleDividerKeyDown}
          title="Drag to resize split panes • Double-click to reset 50/50"
          className={`hidden lg:flex w-2 shrink-0 items-center justify-center bg-navy-950 hover:bg-brand-500/20 border-x border-navy-800 transition-colors cursor-col-resize focus:outline-none focus:bg-brand-500/25 ${
            isDragging ? 'bg-brand-500/30 border-brand-500/50' : ''
          }`}
        >
          <GripVertical className="w-3.5 h-3.5 text-slate-500" />
        </div>

        {/* -------------------------------------------------------------------
            RIGHT PANE: TABBED AUDIT & AI ACTION INSPECTOR
            ------------------------------------------------------------------- */}
        <section
          aria-label="Tabbed Audit and AI Action Inspector"
          className={`flex-1 flex flex-col bg-[#070A12] lg:h-full lg:overflow-hidden min-w-0 ${
            mobilePane === 'document' ? 'hidden lg:flex' : 'flex'
          }`}
        >
          {/* Sticky 4-Tab Bar */}
          <div className="px-4 pt-3 pb-2.5 bg-navy-950/90 border-b border-navy-800 shrink-0">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5 bg-navy-900 p-1 rounded-xl border border-navy-800">
              <button
                type="button"
                onClick={() => setActiveTab('rubrics')}
                className={`px-2.5 py-2 rounded-lg text-xs font-semibold flex items-center justify-center gap-1.5 transition-all cursor-pointer ${
                  activeTab === 'rubrics'
                    ? 'bg-brand-500 text-slate-950 font-bold shadow-md shadow-brand-500/20'
                    : 'text-slate-300 hover:text-white hover:bg-navy-800/70'
                }`}
              >
                <Layers className="w-3.5 h-3.5 shrink-0" />
                <span className="truncate">Section Rubrics (0–100)</span>
              </button>

              <button
                type="button"
                onClick={() => setActiveTab('budget')}
                className={`px-2.5 py-2 rounded-lg text-xs font-semibold flex items-center justify-center gap-1.5 transition-all cursor-pointer ${
                  activeTab === 'budget'
                    ? 'bg-brand-500 text-slate-950 font-bold shadow-md shadow-brand-500/20'
                    : 'text-slate-300 hover:text-white hover:bg-navy-800/70'
                }`}
              >
                <DollarSign className="w-3.5 h-3.5 shrink-0" />
                <span className="truncate">Budget Matrix</span>
                {budgetTotals.mismatchCount > 0 && (
                  <span
                    className={`px-1.5 py-0 rounded-full text-[10px] font-mono ${
                      activeTab === 'budget'
                        ? 'bg-slate-950/20 text-slate-950'
                        : 'bg-rose-500/20 text-rose-300'
                    }`}
                  >
                    {budgetTotals.mismatchCount}
                  </span>
                )}
              </button>

              <button
                type="button"
                onClick={() => setActiveTab('flags')}
                className={`px-2.5 py-2 rounded-lg text-xs font-semibold flex items-center justify-center gap-1.5 transition-all cursor-pointer ${
                  activeTab === 'flags'
                    ? 'bg-brand-500 text-slate-950 font-bold shadow-md shadow-brand-500/20'
                    : 'text-slate-300 hover:text-white hover:bg-navy-800/70'
                }`}
              >
                <ShieldAlert className="w-3.5 h-3.5 shrink-0" />
                <span className="truncate">Rule Flags</span>
                <span
                  className={`px-1.5 py-0 rounded-full text-[10px] font-mono ${
                    activeTab === 'flags'
                      ? 'bg-slate-950/20 text-slate-950'
                      : 'bg-amber-500/20 text-amber-300'
                  }`}
                >
                  {fatalCount + warningCount}
                </span>
              </button>

              <button
                type="button"
                onClick={() => setActiveTab('rewriter')}
                className={`px-2.5 py-2 rounded-lg text-xs font-semibold flex items-center justify-center gap-1.5 transition-all cursor-pointer ${
                  activeTab === 'rewriter'
                    ? 'bg-brand-500 text-slate-950 font-bold shadow-md shadow-brand-500/20'
                    : 'text-slate-300 hover:text-white hover:bg-navy-800/70'
                }`}
              >
                <Sparkles className="w-3.5 h-3.5 shrink-0" />
                <span className="truncate">AI Rewriter</span>
                <span
                  className={`px-1.5 py-0 rounded-full text-[10px] font-mono ${
                    activeTab === 'rewriter'
                      ? 'bg-slate-950/20 text-slate-950'
                      : 'bg-emerald-500/20 text-emerald-300'
                  }`}
                >
                  {data.aiRewrites.length}
                </span>
              </button>
            </div>
          </div>

          {/* Scrollable Tab Content Area */}
          <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-4">
            {/* ===============================================================
                TAB 1: SECTION RUBRICS (0-100)
                =============================================================== */}
            {activeTab === 'rubrics' && (
              <div className="space-y-4">
                <div className="rounded-xl bg-navy-900/80 border border-navy-800 p-4 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <span className="text-[11px] font-mono uppercase tracking-wider text-brand-400 font-semibold">
                      Peer-Review Rubric Breakdown
                    </span>
                    <p className="text-xs text-slate-400 mt-0.5">
                      Click any section rubric card to scroll the manuscript to its target `section_id`.
                    </p>
                  </div>
                  <span className="text-xs font-mono text-slate-300 bg-navy-950 px-3 py-1.5 rounded-lg border border-navy-800">
                    {data.sectionRubrics.length} Evaluated Sections
                  </span>
                </div>

                {data.sectionRubrics.length === 0 && (
                  <EmptyAiSectionCard
                    message="AI Narrative Peer-Review Rubric has not yet been generated for this draft."
                    onRunAiAudit={onRunAiAudit}
                    submissionId={auditResult?.submission_id}
                    aiGenerating={aiGenerating}
                  />
                )}

                {data.sectionRubrics.map((rubric) => {
                  const scoreTone =
                    rubric.score >= 85
                      ? { bar: 'bg-emerald-400', text: 'text-emerald-400', sev: 'brand' }
                      : rubric.score >= 70
                      ? { bar: 'bg-amber-400', text: 'text-amber-400', sev: 'amber' }
                      : { bar: 'bg-rose-500', text: 'text-rose-400', sev: 'rose' };
                  const isHighlighted =
                    activeRightItemId === rubric.id || activeRightItemId === rubric.section_id;

                  return (
                    <div
                      key={rubric.id}
                      ref={(el) => {
                        if (el) {
                          rightItemRefs.current[rubric.id] = el;
                          rightItemRefs.current[rubric.section_id] = el;
                        }
                      }}
                      onClick={() =>
                        focusDocumentLocation(rubric.section_id, rubric.paragraph_id, scoreTone.sev)
                      }
                      className={`rounded-xl border p-4 bg-navy-900/70 hover:bg-navy-900 transition-all cursor-pointer ${
                        isHighlighted
                          ? 'border-brand-500 ring-2 ring-brand-500/40 audit-pulse-brand'
                          : 'border-navy-800 hover:border-navy-600'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-3 mb-2">
                        <div>
                          <div className="flex flex-wrap items-center gap-2 mb-1">
                            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-navy-950 border border-navy-700 text-brand-400">
                              {rubric.section_id} • p.{rubric.pageNumber}
                            </span>
                            <span className="text-[10px] font-mono text-slate-400">
                              Weight {rubric.weight}
                            </span>
                          </div>
                          <h3 className="text-sm font-bold text-white">{rubric.sectionTitle}</h3>
                          <p className="text-xs text-slate-400">{rubric.criterion}</p>
                        </div>

                        <div className="text-right shrink-0">
                          <span className={`text-2xl font-black font-mono ${scoreTone.text}`}>
                            {rubric.score}
                          </span>
                          <span className="text-xs text-slate-500 font-mono"> / 100</span>
                        </div>
                      </div>

                      <div className="w-full h-2 bg-navy-950 rounded-full overflow-hidden mb-3 border border-navy-800">
                        <div
                          className={`h-full rounded-full transition-all duration-500 ${scoreTone.bar}`}
                          style={{ width: `${rubric.score}%` }}
                        />
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
                        <div className="bg-emerald-950/20 border border-emerald-500/20 rounded-lg p-2.5">
                          <span className="text-[10px] font-bold uppercase text-emerald-400 block mb-0.5">
                            Verified Strengths
                          </span>
                          <p className="text-slate-300 leading-snug">{rubric.strengths}</p>
                        </div>
                        <div className="bg-navy-950/80 border border-navy-800 rounded-lg p-2.5">
                          <span className="text-[10px] font-bold uppercase text-amber-400 block mb-0.5">
                            Reviewer Gap
                          </span>
                          <p className="text-slate-300 leading-snug">{rubric.gaps}</p>
                        </div>
                      </div>

                      <div className="mt-3 pt-2.5 border-t border-navy-800/80 flex items-center justify-between text-[11px]">
                        <span className="text-slate-400 font-mono">Status: {rubric.status}</span>
                        <span className="inline-flex items-center gap-1 text-brand-400 font-semibold">
                          <Crosshair className="w-3.5 h-3.5" />
                          Locate in Document
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            {/* ===============================================================
                TAB 2: BUDGET MATRIX
                =============================================================== */}
            {activeTab === 'budget' && (
              <div className="space-y-4">
                {/* Summary Strip */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div className="rounded-xl bg-navy-900/80 border border-navy-800 p-3">
                    <span className="text-[11px] text-slate-400 block">Table 2 Total</span>
                    <span className="text-base font-extrabold font-mono text-white">
                      {formatUsd(budgetTotals.tableTotal)}
                    </span>
                  </div>
                  <div className="rounded-xl bg-navy-900/80 border border-navy-800 p-3">
                    <span className="text-[11px] text-slate-400 block">Narrative Total</span>
                    <span className="text-base font-extrabold font-mono text-slate-200">
                      {formatUsd(budgetTotals.narrativeTotal)}
                    </span>
                  </div>
                  <div
                    className={`rounded-xl p-3 border ${
                      budgetTotals.delta === 0
                        ? 'bg-emerald-950/25 border-emerald-500/35'
                        : 'bg-rose-950/25 border-rose-500/35'
                    }`}
                  >
                    <span
                      className={`text-[11px] block ${
                        budgetTotals.delta === 0 ? 'text-emerald-300' : 'text-rose-300'
                      }`}
                    >
                      Reconciliation Delta
                    </span>
                    <span
                      className={`text-base font-extrabold font-mono ${
                        budgetTotals.delta === 0 ? 'text-emerald-400' : 'text-rose-400'
                      }`}
                    >
                      {budgetTotals.delta === 0 ? '$0' : `+${formatUsd(budgetTotals.delta)}`}
                    </span>
                  </div>
                  <div className="rounded-xl bg-navy-900/80 border border-navy-800 p-3">
                    <span className="text-[11px] text-slate-400 block">Flagged Lines</span>
                    <span className="text-base font-extrabold font-mono text-amber-400">
                      {budgetTotals.mismatchCount} / {data.budgetMatrix.length}
                    </span>
                  </div>
                </div>

                {/* Budget Table */}
                <div className="rounded-xl border border-navy-800 bg-navy-900/60 overflow-hidden">
                  <div className="px-4 py-2.5 bg-navy-950/80 border-b border-navy-800 flex items-center justify-between">
                    <span className="text-xs font-bold text-white">
                      Line-Item Financial Reconciliation Matrix
                    </span>
                    <span className="text-[11px] text-slate-400">
                      Click any row to highlight paragraph
                    </span>
                  </div>

                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse">
                      <thead>
                        <tr className="border-b border-navy-800 text-[10px] font-mono uppercase tracking-wider text-slate-400 bg-navy-950/50">
                          <th className="py-2.5 px-3">Category</th>
                          <th className="py-2.5 px-3 text-right">Table</th>
                          <th className="py-2.5 px-3 text-right">Narrative</th>
                          <th className="py-2.5 px-3 text-right">Delta</th>
                          <th className="py-2.5 px-3">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-navy-800/70 text-xs">
                        {data.budgetMatrix.length === 0 ? (
                          <tr>
                            <td colSpan={5} className="py-8 px-4 text-center text-slate-400">
                              No structured tabular budget line items were extracted from this manuscript.
                            </td>
                          </tr>
                        ) : (
                          data.budgetMatrix.map((row) => {
                          const diff = row.tableAmount - row.narrativeAmount;
                          const isFatal = row.status === 'FATAL';
                          const isWarn = row.status === 'WARNING';
                          const isFocused = activeRightItemId === row.id;

                          return (
                            <tr
                              key={row.id}
                              ref={(el) => {
                                if (el) rightItemRefs.current[row.id] = el;
                              }}
                              onClick={() =>
                                focusDocumentLocation(
                                  row.section_id,
                                  row.paragraph_id,
                                  isFatal ? 'rose' : isWarn ? 'amber' : 'brand'
                                )
                              }
                              className={`transition-colors cursor-pointer ${
                                isFocused
                                  ? 'bg-brand-500/15 ring-1 ring-inset ring-brand-500/60'
                                  : isFatal
                                  ? 'bg-rose-950/20 hover:bg-rose-950/35'
                                  : isWarn
                                  ? 'bg-amber-950/15 hover:bg-amber-950/30'
                                  : 'hover:bg-navy-800/60'
                              }`}
                            >
                              <td className="py-3 px-3 align-top">
                                <div className="font-semibold text-white">{row.category}</div>
                                <div className="text-[11px] text-slate-400 mt-0.5">
                                  {row.notes}
                                </div>
                                <span className="inline-block mt-1 text-[10px] font-mono text-slate-500">
                                  {row.ruleCode} • p.{row.pageNumber}
                                </span>
                              </td>
                              <td className="py-3 px-3 text-right font-mono text-slate-200 whitespace-nowrap align-top">
                                {formatUsd(row.tableAmount)}
                              </td>
                              <td className="py-3 px-3 text-right font-mono text-slate-300 whitespace-nowrap align-top">
                                {formatUsd(row.narrativeAmount)}
                              </td>
                              <td
                                className={`py-3 px-3 text-right font-mono font-bold whitespace-nowrap align-top ${
                                  diff !== 0 ? 'text-rose-400' : 'text-emerald-400'
                                }`}
                              >
                                {diff === 0 ? '$0' : `+${formatUsd(diff)}`}
                              </td>
                              <td className="py-3 px-3 align-top whitespace-nowrap">
                                <span
                                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold uppercase border ${
                                    isFatal
                                      ? 'bg-rose-500/20 text-rose-300 border-rose-500/40'
                                      : isWarn
                                      ? 'bg-amber-500/20 text-amber-300 border-amber-500/40'
                                      : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                                  }`}
                                >
                                  {isFatal ? 'Mismatch' : isWarn ? 'Advisory' : 'Verified'}
                                </span>
                              </td>
                            </tr>
                          );
                        })
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            )}

            {/* ===============================================================
                TAB 3: RULE FLAGS
                =============================================================== */}
            {activeTab === 'flags' && (
              <div className="space-y-4">
                {/* Severity Filter Bar */}
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {[
                      { id: 'all', label: `All (${data.ruleFlags.length})` },
                      { id: 'fatal', label: `Fatal (${fatalCount})` },
                      { id: 'warning', label: `Warnings (${warningCount})` },
                      { id: 'success', label: `Passed (${passedCount})` },
                    ].map((pill) => (
                      <button
                        key={pill.id}
                        type="button"
                        onClick={() => setFlagSeverityFilter(pill.id)}
                        className={`px-3 py-1 rounded-lg text-xs font-semibold border transition-all cursor-pointer ${
                          flagSeverityFilter === pill.id
                            ? 'bg-brand-500 text-slate-950 border-brand-400 font-bold'
                            : 'bg-navy-900 text-slate-300 border-navy-800 hover:border-navy-600'
                        }`}
                      >
                        {pill.label}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Flag Cards */}
                <div className="space-y-3">
                  {filteredFlags.length === 0 ? (
                    <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/20 p-5 text-center text-xs text-emerald-300">
                      {data.ruleFlags.length === 0
                        ? 'All heuristic formatting, typography, margin, and required-section rules passed (0 infractions).'
                        : 'No findings match the selected severity filter.'}
                    </div>
                  ) : (
                    filteredFlags.map((flag) => {
                    const isFatal = flag.severity === 'fatal';
                    const isWarn = flag.severity === 'warning';
                    const isHighlighted = activeRightItemId === flag.id;

                    return (
                      <div
                        key={flag.id}
                        ref={(el) => {
                          if (el) rightItemRefs.current[flag.id] = el;
                        }}
                        onClick={() =>
                          focusDocumentLocation(
                            flag.section_id,
                            flag.paragraph_id,
                            isFatal ? 'rose' : isWarn ? 'amber' : 'brand'
                          )
                        }
                        className={`rounded-xl border p-4 transition-all cursor-pointer ${
                          isHighlighted
                            ? isFatal
                              ? 'bg-rose-950/35 border-rose-500 ring-2 ring-rose-500/50 audit-pulse-rose'
                              : 'bg-amber-950/35 border-amber-400 ring-2 ring-amber-400/50 audit-pulse-amber'
                            : isFatal
                            ? 'bg-rose-950/15 border-rose-500/35 hover:border-rose-500/70'
                            : isWarn
                            ? 'bg-amber-950/15 border-amber-500/35 hover:border-amber-500/70'
                            : 'bg-emerald-950/10 border-emerald-500/30 hover:border-emerald-500/60'
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                          <div className="flex items-center gap-2">
                            {isFatal ? (
                              <AlertOctagon className="w-4 h-4 text-rose-400 shrink-0" />
                            ) : isWarn ? (
                              <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
                            ) : (
                              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                            )}
                            <span className="font-mono text-[11px] font-bold px-2 py-0.5 rounded bg-navy-950 border border-navy-700 text-slate-200">
                              {flag.code}
                            </span>
                          </div>

                          <span
                            className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full border ${
                              isFatal
                                ? 'bg-rose-500/20 text-rose-300 border-rose-500/40'
                                : isWarn
                                ? 'bg-amber-500/20 text-amber-300 border-amber-500/40'
                                : 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                            }`}
                          >
                            {isFatal ? 'Fatal Infraction' : isWarn ? 'Warning' : 'Compliant'}
                          </span>
                        </div>

                        <h3 className="text-sm font-bold text-white mb-1">{flag.title}</h3>
                        <p className="text-xs text-slate-300 leading-relaxed mb-2.5">
                          {flag.description}
                        </p>

                        <div className="rounded-lg bg-navy-950/80 border border-navy-800 p-2.5 text-[11px] font-mono text-slate-300 mb-2">
                          <span className="text-slate-500 font-sans font-semibold">Evidence: </span>
                          {flag.evidence}
                        </div>

                        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] pt-2 border-t border-navy-800/70">
                          <span className="text-brand-300">
                            <strong>Fix:</strong> {flag.remediation}
                          </span>
                          <span className="inline-flex items-center gap-1 text-brand-400 font-semibold shrink-0">
                            <Crosshair className="w-3.5 h-3.5" />
                            p.{flag.pageNumber} ({flag.section_id})
                          </span>
                        </div>
                      </div>
                    );
                  })
                  )}
                </div>
              </div>
            )}

            {/* ===============================================================
                TAB 4: AI REWRITER
                =============================================================== */}
            {activeTab === 'rewriter' && (
              <div className="space-y-5">
                {/* Targeted Section Rewrite Cards */}
                <div className="space-y-4">
                  {data.aiRewrites.length === 0 ? (
                    <EmptyAiSectionCard
                      message="Section-level AI diagnoses and suggested revisions have not yet been generated for this draft."
                      onRunAiAudit={onRunAiAudit}
                      submissionId={auditResult?.submission_id}
                      aiGenerating={aiGenerating}
                    />
                  ) : (
                    data.aiRewrites.map((rw) => {
                    const isApplied = Boolean(appliedRewrites[rw.paragraph_id]);
                    const isHighlighted = activeRightItemId === rw.id;
                    const isRose = rw.severity === 'rose';

                    return (
                      <div
                        key={rw.id}
                        ref={(el) => {
                          if (el) rightItemRefs.current[rw.id] = el;
                        }}
                        onClick={() =>
                          focusDocumentLocation(
                            rw.section_id,
                            rw.paragraph_id,
                            isRose ? 'rose' : 'amber'
                          )
                        }
                        className={`rounded-xl border p-4 bg-navy-900/75 transition-all cursor-pointer ${
                          isHighlighted
                            ? 'border-brand-500 ring-2 ring-brand-500/40 audit-pulse-brand'
                            : 'border-navy-800 hover:border-navy-600'
                        }`}
                      >
                        {/* Header */}
                        <div className="flex flex-wrap items-center justify-between gap-2 pb-3 mb-3 border-b border-navy-800">
                          <div>
                            <div className="flex items-center gap-2">
                              <span
                                className={`text-[10px] font-mono font-bold px-2 py-0.5 rounded border ${
                                  isRose
                                    ? 'bg-rose-500/20 text-rose-300 border-rose-500/40'
                                    : 'bg-amber-500/20 text-amber-300 border-amber-500/40'
                                }`}
                              >
                                {rw.ruleCode}
                              </span>
                              <span className="text-[11px] font-mono text-slate-400">
                                {rw.section_id} • p.{rw.pageNumber}
                              </span>
                            </div>
                            <h3 className="text-sm font-bold text-white mt-1">{rw.sectionName}</h3>
                          </div>

                          <div className="flex items-center gap-1.5 text-xs font-mono bg-navy-950 px-2.5 py-1 rounded-lg border border-navy-800">
                            <span className="text-amber-400">{rw.scoreBefore}</span>
                            <ArrowRight className="w-3 h-3 text-slate-500" />
                            <span className="text-emerald-400 font-bold">{rw.scoreProjected}</span>
                          </div>
                        </div>

                        <p className="text-xs text-slate-300 mb-3">
                          <span className="text-amber-400 font-semibold">Diagnosis: </span>
                          {rw.weakness}
                        </p>

                        {/* Diff Blocks */}
                        <div className="grid grid-cols-1 gap-3">
                          <div className="rounded-lg bg-rose-950/20 border border-rose-500/30 p-3">
                            <span className="text-[10px] font-bold uppercase tracking-wider text-rose-300 block mb-1">
                              Original Manuscript Excerpt
                            </span>
                            <p className="text-xs text-rose-100/90 italic leading-relaxed">
                              "{rw.originalExcerpt}"
                            </p>
                          </div>

                          <div className="rounded-lg bg-emerald-950/20 border border-emerald-500/30 p-3">
                            <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                              <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-300 flex items-center gap-1">
                                <Sparkles className="w-3 h-3" />
                                Gemini Publication-Grade Revision
                              </span>
                              <div className="flex items-center gap-1.5">
                                <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    handleCopyText(rw.suggestedRewrite, rw.id);
                                  }}
                                  className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] font-semibold bg-navy-900 hover:bg-navy-800 text-slate-200 border border-navy-700 cursor-pointer"
                                >
                                  {copiedId === rw.id ? (
                                    <>
                                      <Check className="w-3 h-3 text-emerald-400" />
                                      Copied
                                    </>
                                  ) : (
                                    <>
                                      <Copy className="w-3 h-3" />
                                      Copy
                                    </>
                                  )}
                                </button>
                                <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    toggleApplyRewrite(rw);
                                  }}
                                  className={`inline-flex items-center gap-1 px-2.5 py-1 rounded text-[11px] font-bold border transition-colors cursor-pointer ${
                                    isApplied
                                      ? 'bg-slate-800 text-slate-200 border-slate-600'
                                      : 'bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-300 border-emerald-500/40'
                                  }`}
                                >
                                  <Eye className="w-3 h-3" />
                                  {isApplied ? 'Revert Preview' : 'Preview in Document'}
                                </button>
                              </div>
                            </div>
                            <p className="text-xs text-emerald-100 leading-relaxed">
                              "{rw.suggestedRewrite}"
                            </p>
                          </div>
                        </div>

                        {rw.keyImprovements?.length > 0 && (
                          <ul className="mt-3 pt-2.5 border-t border-navy-800/80 space-y-1">
                            {rw.keyImprovements.map((imp, i) => (
                              <li key={i} className="text-[11px] text-slate-300 flex items-start gap-1.5">
                                <ShieldCheck className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                                <span>{imp}</span>
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    );
                  })
                  )}
                </div>

                {/* On-Demand AI Rewrite Composer */}
                <div className="rounded-xl border border-navy-750 bg-navy-900/90 p-4">
                  <div className="flex items-center justify-between gap-2 mb-2">
                    <h3 className="text-sm font-bold text-white flex items-center gap-2">
                      <Wand2 className="w-4 h-4 text-brand-400" />
                      Custom AI Paragraph Rewriter
                    </h3>
                    <span className="text-[10px] font-mono text-slate-400 flex items-center gap-1">
                      <Cpu className="w-3 h-3 text-cyan-400" />
                      {token && auditResult?.submission_id ? 'Live API Engine' : 'Interactive Preview'}
                    </span>
                  </div>

                  {composerError && (
                    <div className="mb-3 p-2.5 rounded-lg bg-rose-500/15 border border-rose-500/35 text-xs text-rose-300">
                      {composerError}
                    </div>
                  )}

                  <form onSubmit={handleRunComposerRewrite} className="space-y-3">
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                      <input
                        type="text"
                        value={composerSection}
                        onChange={(e) => setComposerSection(e.target.value)}
                        placeholder="Target section name"
                        className="bg-navy-950 border border-navy-800 rounded-lg px-3 py-1.5 text-xs text-white focus:outline-none focus:border-brand-500"
                      />
                      <input
                        type="text"
                        value={composerInstruction}
                        onChange={(e) => setComposerInstruction(e.target.value)}
                        placeholder="Revision instruction..."
                        className="bg-navy-950 border border-navy-800 rounded-lg px-3 py-1.5 text-xs text-white focus:outline-none focus:border-brand-500"
                      />
                    </div>
                    <textarea
                      rows={3}
                      value={composerDraft}
                      onChange={(e) => setComposerDraft(e.target.value)}
                      placeholder="Paste draft paragraph from proposal..."
                      className="w-full bg-navy-950 border border-navy-800 rounded-lg p-2.5 text-xs text-slate-200 focus:outline-none focus:border-brand-500"
                    />
                    <div className="flex justify-end">
                      <button
                        type="submit"
                        disabled={composerLoading}
                        className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-brand-500 hover:bg-brand-400 text-slate-950 font-bold text-xs disabled:opacity-50 transition-colors cursor-pointer"
                      >
                        <Sparkles className="w-3.5 h-3.5" />
                        {composerLoading ? 'Synthesizing...' : 'Generate AI Rewrite'}
                      </button>
                    </div>
                  </form>

                  {composerOutput && (
                    <div className="mt-3 pt-3 border-t border-navy-800">
                      <div className="flex items-center justify-between mb-1.5">
                        <span className="text-[11px] font-bold text-emerald-400">
                          Generated Revision ({composerOutput.section_name})
                        </span>
                        <button
                          type="button"
                          onClick={() => handleCopyText(composerOutput.rewritten_text, 'composer-out')}
                          className="inline-flex items-center gap-1 text-[11px] text-emerald-300 bg-emerald-500/10 px-2 py-0.5 rounded border border-emerald-500/30 cursor-pointer"
                        >
                          {copiedId === 'composer-out' ? (
                            <>
                              <Check className="w-3 h-3" />
                              Copied
                            </>
                          ) : (
                            <>
                              <Copy className="w-3 h-3" />
                              Copy
                            </>
                          )}
                        </button>
                      </div>
                      <p className="text-xs text-emerald-100 leading-relaxed bg-navy-950 p-3 rounded-lg border border-emerald-500/25">
                        "{composerOutput.rewritten_text}"
                      </p>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}

function highlightSearchMatches(text, query) {
  const trimmed = (query || '').trim();
  if (!trimmed) return text;

  const escaped = trimmed.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const regex = new RegExp(`(${escaped})`, 'gi');
  const parts = text.split(regex);

  return parts.map((part, idx) =>
    idx % 2 === 1 ? (
      <mark key={idx} className="bg-brand-500/35 text-brand-100 rounded px-0.5">
        {part}
      </mark>
    ) : (
      <React.Fragment key={idx}>{part}</React.Fragment>
    )
  );
}
