/**
 * =============================================================================
 * GrantLens Frontend - Researcher Submission Portal (SubmissionPortal.jsx)
 * =============================================================================
 * Project: GrantLens (CSE299 Section 3, Group 2)
 * Milestone: Week 3 - Dual-Engine Ingestion & Gemini AI Compliance Integration
 * Author: Hasin Anzum Inan, Anas Ibne Majbha, Tazreen Alam, Israt Jahan Susmi
 * =============================================================================
 * This portal serves as the primary workspace for academic researchers:
 * 1. Dual PDF Ingestion Dropzone:
 *    - Ingests Agency Solicitation guideline PDF and Draft Proposal manuscript.
 * 2. Real-Time Heuristic Rule Engine (Week 2):
 *    - Evaluates sub-millimeter margins, min font sizes, and financial budgets.
 * 3. [NEW Week 3] Google Gemini 1.5 Flash AI Narrative Review:
 *    - Mounts GeminiAdvisor.jsx for NSF/NIH peer-review rubrics and side-by-side rewrites.
 *    - Provides tabbed switching between Layout & Geometry vs. Gemini AI Narrative Review.
 * 4. Progressive Multi-Step AI Evaluation Loading Indicator:
 *    - Displays granular progress steps while Gemini synthesizes the panel verdict.
 * =============================================================================
 */

import React, { useEffect, useRef, useState } from 'react';
import {
  Upload,
  FileText,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  ShieldAlert,
  DollarSign,
  Award,
  ArrowRight,
  RotateCcw,
  Sparkles,
  FileCheck,
  Building,
  Layers,
  Cpu,
  RefreshCw,
  Sliders,
  Columns2,
  Download,
  Library,
} from 'lucide-react';
import { API_BASE, extractErrorMessage } from '../../apiConfig';
import GeminiAdvisor from './GeminiAdvisor';
import SplitScreenAuditor from '../SplitScreenAuditor';

const SAMPLE_AUDIT_PRESETS = [
  {
    id: 'compliant',
    label: 'Compliant Quantum Proposal',
    badge: '100% Pass • $248,500 Budget',
    tone: 'emerald',
    description:
      '1.0" margins, >=10.2pt font, 5 budget items ($0.00 variance), and all required sections.',
    title: 'Scalable Quantum Error Correction in Diamond NV Centers',
    fundingAgency: 'NSF 24-500 (National Science Foundation)',
    solicitationUrl: '/samples/NSF_24-500_Solicitation_Guidelines.pdf',
    solicitationName: 'NSF_24-500_Solicitation_Guidelines.pdf',
    proposalUrl: '/samples/NSF_24-500_Compliant_Proposal_Sample.pdf',
    proposalName: 'NSF_24-500_Compliant_Proposal_Sample.pdf',
  },
  {
    id: 'flawed',
    label: 'Flawed Rough Draft',
    badge: '20% Fail • AI Critique & Rewrite',
    tone: 'amber',
    description:
      '0.42" narrow margins, 8.5pt footnote, missing budget/references, and weak prose for AI rewriting.',
    title: 'AI Assistant for Classroom Learning (Rough Unpolished Draft)',
    fundingAgency: 'NSF 24-500 (National Science Foundation)',
    solicitationUrl: '/samples/NSF_24-500_Solicitation_Guidelines.pdf',
    solicitationName: 'NSF_24-500_Solicitation_Guidelines.pdf',
    proposalUrl: '/samples/NSF_24-500_Flawed_Draft_Sample.pdf',
    proposalName: 'NSF_24-500_Flawed_Draft_Sample.pdf',
  },
];

async function fetchSamplePdfAsFile(url, filename) {
  const res = await fetch(url);
  if (!res.ok) {
    throw new Error(`Could not load sample PDF '${filename}' (HTTP ${res.status}).`);
  }
  const blob = await res.blob();
  return new File([blob], filename, { type: 'application/pdf' });
}

const PRESET_AGENCY_OPTIONS = [
  'NSF 24-500 (National Science Foundation)',
  'NIH R01 Research Project Grant',
  'DOE Early Career Research Program',
  'Horizon Europe Pillar II',
  'Custom Agency Solicitation',
];

function formatMasterAgencyLabel(m) {
  if (!m) return PRESET_AGENCY_OPTIONS[0];
  const code = (m.solicitation_code || '').trim();
  const agency = (m.funding_agency || '').trim();
  if (code && agency && !code.toLowerCase().includes(agency.toLowerCase())) {
    return `${code} (${agency})`;
  }
  return code || agency || m.title || 'Custom Agency Solicitation';
}

function resolveAgencyOptionForMaster(m) {
  if (!m) return PRESET_AGENCY_OPTIONS[0];
  const haystack = `${m.solicitation_code || ''} ${m.funding_agency || ''} ${m.title || ''}`.toLowerCase();
  if (haystack.includes('nsf 24-500') || haystack.includes('nsf-24-500')) {
    return PRESET_AGENCY_OPTIONS[0];
  }
  if (haystack.includes('nih') && (haystack.includes('r01') || haystack.includes('pa-25-301'))) {
    return PRESET_AGENCY_OPTIONS[1];
  }
  if (haystack.includes('doe') && (haystack.includes('early career') || haystack.includes('de-foa'))) {
    return PRESET_AGENCY_OPTIONS[2];
  }
  if (haystack.includes('horizon europe') || haystack.includes('horizon-cl4')) {
    return PRESET_AGENCY_OPTIONS[3];
  }
  return formatMasterAgencyLabel(m);
}

function findMasterForAgencyOption(agencyLabel, masters) {
  if (!Array.isArray(masters) || masters.length === 0) return null;
  return masters.find((m) => resolveAgencyOptionForMaster(m) === agencyLabel) || null;
}

function pickDefaultMaster(masters) {
  if (!Array.isArray(masters) || masters.length === 0) return null;
  return findMasterForAgencyOption(PRESET_AGENCY_OPTIONS[0], masters) || masters[0];
}

export default function SubmissionPortal({
  user,
  token,
  onSignOut,
  onOpenCertificate,
}) {
  // ---------------------------------------------------------------------------
  // 1. FORM & INGESTION STATE
  // ---------------------------------------------------------------------------
  const [title, setTitle] = useState('');
  const [fundingAgency, setFundingAgency] = useState(PRESET_AGENCY_OPTIONS[0]);
  const [solicitationFile, setSolicitationFile] = useState(null);
  const [masterSolicitations, setMasterSolicitations] = useState([]);
  const [mastersLoading, setMastersLoading] = useState(false);
  const [solicitationSource, setSolicitationSource] = useState('upload');
  const [selectedMasterId, setSelectedMasterId] = useState('');
  const [proposalFile, setProposalFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const hasCustomFileRef = useRef(false);

  // Results of heuristic rule engine audit (Week 2)
  const [auditResult, setAuditResult] = useState(null);

  useEffect(() => {
    hasCustomFileRef.current = Boolean(solicitationFile);
  }, [solicitationFile]);

  useEffect(() => {
    if (!token) return;
    let active = true;
    const loadMasterSolicitations = async () => {
      setMastersLoading(true);
      try {
        const res = await fetch(`${API_BASE}/api/v1/admin/solicitations/master`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!res.ok) return;
        const data = await res.json();
        if (!active || !Array.isArray(data)) return;
        setMasterSolicitations(data);
        const initialMaster = pickDefaultMaster(data);
        if (initialMaster && !hasCustomFileRef.current) {
          setSelectedMasterId((prev) => prev || initialMaster.solicitation_id);
          setSolicitationSource('library');
          setFundingAgency(resolveAgencyOptionForMaster(initialMaster));
        }
      } catch {
        // Non-fatal: researcher can still upload a custom solicitation PDF
      } finally {
        if (active) setMastersLoading(false);
      }
    };
    loadMasterSolicitations();
    return () => {
      active = false;
    };
  }, [token]);

  // ---------------------------------------------------------------------------
  // 2. WEEK 3 TAB & GEMINI AI STATE
  // ---------------------------------------------------------------------------
  // Active audit tab: 'formatting' (Layout / Heuristic) | 'gemini' (AI Narrative Review)
  const [activeTab, setActiveTab] = useState('formatting');

  // AI Review results fetched from FastAPI /api/v1/submissions/{id}/ai-audit
  const [aiReview, setAiReview] = useState(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiStep, setAiStep] = useState(1);
  const [aiError, setAiError] = useState(null);
  const [showSplitAuditor, setShowSplitAuditor] = useState(false);
  const [ospSubmitting, setOspSubmitting] = useState(false);
  const [ospSubmittedStatus, setOspSubmittedStatus] = useState(null);
  const [ospError, setOspError] = useState(null);
  const [presetLoadingId, setPresetLoadingId] = useState(null);
  const [activePresetLabel, setActivePresetLabel] = useState(null);

  // ---------------------------------------------------------------------------
  // 3. INGESTION SUBMISSION HANDLER
  // ---------------------------------------------------------------------------
  const executeAuditUpload = async ({
    submissionTitle,
    agency,
    solFile,
    masterSolId,
    propFile,
  }) => {
    if ((!solFile && !masterSolId) || !propFile) {
      setError(
        'Please select a published Admin Solicitation (or upload a Solicitation PDF) and provide your Draft Proposal PDF.'
      );
      return;
    }

    setLoading(true);
    setError(null);

    const formData = new FormData();
    formData.append('title', submissionTitle);
    formData.append('funding_agency', agency);
    if (solFile) {
      formData.append('solicitation_file', solFile);
    } else if (masterSolId) {
      formData.append('master_solicitation_id', masterSolId);
    }
    formData.append('proposal_file', propFile);

    try {
      const response = await fetch(`${API_BASE}/api/v1/submissions/upload`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
        },
        body: formData,
      });

      const data = await response.json();
      if (!response.ok) {
        if (response.status === 401) {
          throw new Error('Session token expired or unverified. Please sign out and log in again.');
        }
        throw new Error(extractErrorMessage(data, 'Audit processing failed on backend.'));
      }

      setAuditResult(data);
      // Default to formatting tab upon initial upload completion
      setActiveTab('formatting');
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    await executeAuditUpload({
      submissionTitle: title,
      agency: fundingAgency,
      solFile: solicitationSource === 'upload' ? solicitationFile : null,
      masterSolId: solicitationSource === 'library' ? selectedMasterId : '',
      propFile: proposalFile,
    });
  };

  const handleUseSamplePreset = async (preset, { autoSubmit = false } = {}) => {
    setPresetLoadingId(preset.id);
    setError(null);
    setActivePresetLabel(null);
    try {
      const [solFile, propFile] = await Promise.all([
        fetchSamplePdfAsFile(preset.solicitationUrl, preset.solicitationName),
        fetchSamplePdfAsFile(preset.proposalUrl, preset.proposalName),
      ]);
      setTitle(preset.title);
      setFundingAgency(preset.fundingAgency);
      setSolicitationSource('upload');
      setSelectedMasterId('');
      setSolicitationFile(solFile);
      setProposalFile(propFile);
      setActivePresetLabel(preset.label);
      if (autoSubmit) {
        await executeAuditUpload({
          submissionTitle: preset.title,
          agency: preset.fundingAgency,
          solFile,
          masterSolId: '',
          propFile,
        });
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setPresetLoadingId(null);
    }
  };

  // ---------------------------------------------------------------------------
  // 4. GEMINI AI AUDIT EXECUTION HANDLER
  // ---------------------------------------------------------------------------
  const handleRunAiAudit = async () => {
    if (!auditResult?.submission_id) return;

    setAiLoading(true);
    setAiError(null);
    setAiStep(1);

    // Simulate multi-step progress animation for realistic academic review
    const t1 = setTimeout(() => setAiStep(2), 700);
    const t2 = setTimeout(() => setAiStep(3), 1500);

    try {
      const response = await fetch(
        `${API_BASE}/api/v1/submissions/${auditResult.submission_id}/ai-audit`,
        {
          method: 'POST',
          headers: {
            Authorization: `Bearer ${token}`,
            'Content-Type': 'application/json',
          },
        }
      );

      const data = await response.json();
      if (!response.ok) {
        throw new Error(extractErrorMessage(data, 'Gemini AI evaluation failed.'));
      }

      setAiReview(data);
      setActiveTab('gemini');
    } catch (err) {
      setAiError(err.message);
    } finally {
      clearTimeout(t1);
      clearTimeout(t2);
      setAiLoading(false);
    }
  };

  const handleSubmitToOsp = async () => {
    if (!auditResult?.submission_id) return;
    setOspSubmitting(true);
    setOspError(null);
    try {
      const response = await fetch(
        `${API_BASE}/api/v1/submissions/${auditResult.submission_id}/submit-to-osp`,
        {
          method: 'POST',
          headers: {
            Authorization: `Bearer ${token}`,
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            indirect_cost_rate: 48.5,
            researcher_notes:
              'Submitted from Researcher Workspace after pre-flight compliance audit.',
          }),
        }
      );
      const data = await response.json();
      if (!response.ok) {
        throw new Error(extractErrorMessage(data, 'Failed to submit proposal to University OSP.'));
      }
      setOspSubmittedStatus(data.status || 'SUBMITTED_TO_OSP');
    } catch (err) {
      setOspError(err.message);
    } finally {
      setOspSubmitting(false);
    }
  };

  // ---------------------------------------------------------------------------
  // 5. RESET STATE TO SUBMIT NEW GRANT
  // ---------------------------------------------------------------------------
  const handleReset = () => {
    setAuditResult(null);
    setAiReview(null);
    setShowSplitAuditor(false);
    setOspSubmittedStatus(null);
    setOspError(null);
    setSolicitationFile(null);
    setProposalFile(null);
    setTitle('');
    setActivePresetLabel(null);
    setPresetLoadingId(null);
    const defaultMaster = pickDefaultMaster(masterSolicitations);
    if (defaultMaster) {
      setSolicitationSource('library');
      setSelectedMasterId(defaultMaster.solicitation_id);
      setFundingAgency(resolveAgencyOptionForMaster(defaultMaster));
    } else {
      setSolicitationSource('upload');
      setSelectedMasterId('');
      setFundingAgency(PRESET_AGENCY_OPTIONS[0]);
    }
    setActiveTab('formatting');
    setError(null);
    setAiError(null);
  };

  if (auditResult && showSplitAuditor) {
    return (
      <SplitScreenAuditor
        auditResult={auditResult}
        aiReview={aiReview}
        token={token}
        onBack={() => setShowSplitAuditor(false)}
      />
    );
  }

  return (
    <div className="max-w-6xl mx-auto px-4 py-8">
      {/* =====================================================================
          RESEARCHER PROFILE BAR & STATUS BADGE
          ===================================================================== */}
      <div className="bg-navy-900 border border-navy-800 rounded-2xl p-5 mb-8 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-center gap-3.5">
          <div className="w-11 h-11 rounded-xl bg-brand-500/10 border border-brand-500/20 flex items-center justify-center text-brand-400 font-bold text-lg">
            {user?.full_name ? user.full_name[0] : 'R'}
          </div>
          <div>
            <h2 className="text-white font-semibold text-base">
              {user?.full_name || 'Authenticated Researcher'}
            </h2>
            <p className="text-xs text-slate-400 flex items-center gap-1.5">
              <span>{user?.institution || 'Academic Institution'}</span>
              <span>•</span>
              <span className="text-brand-400">{user?.department || 'Research Faculty'}</span>
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={onSignOut}
            className="text-xs bg-navy-800 hover:bg-navy-750 text-slate-300 px-3 py-1.5 rounded-lg border border-navy-700 transition-colors"
          >
            Sign Out
          </button>
        </div>
      </div>

      {!auditResult ? (
        /* =====================================================================
            DUAL-DOCUMENT UPLOAD FORM
            ===================================================================== */
        <div className="bg-navy-900 border border-navy-800 rounded-2xl p-8 backdrop-blur-xl">
          <div className="max-w-2xl mb-8">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-brand-500/10 border border-brand-500/20 text-brand-400 text-xs font-semibold uppercase tracking-wider mb-3">
              <Sparkles className="w-3.5 h-3.5" />
              Dual-Document Ingestion Engine
            </div>
            <h1 className="text-2xl font-bold text-white tracking-tight">
              Pre-Flight Grant Audit Submission
            </h1>
            <p className="text-sm text-slate-400 mt-1">
              Upload the agency solicitation PDF and your proposal manuscript. GrantLens evaluates page limits, font geometry, budget line-items, and mandatory sections.
            </p>
          </div>

          {/* Sample Test Kit for Quick Researcher Audit Testing */}
          <div className="mb-8 rounded-2xl border border-navy-750 bg-navy-950/70 p-5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-4">
              <div>
                <h2 className="text-sm font-bold text-white flex items-center gap-2">
                  <Sparkles className="w-4 h-4 text-brand-400" />
                  Sample Audit Test Kit
                </h2>
                <p className="text-xs text-slate-400 mt-0.5">
                  Load a pre-built NSF 24-500 solicitation + proposal pair into the form, run immediately, or download the raw PDFs.
                </p>
              </div>
              <a
                href="/samples/NSF_24-500_Solicitation_Guidelines.pdf"
                download="NSF_24-500_Solicitation_Guidelines.pdf"
                className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-cyan-300 hover:text-cyan-200 border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1.5 rounded-lg shrink-0"
              >
                <Download className="w-3.5 h-3.5" />
                Download Solicitation PDF
              </a>
            </div>

            {activePresetLabel && (
              <div className="mb-4 px-3.5 py-2.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300 flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 shrink-0" />
                <span>
                  Loaded <strong>{activePresetLabel}</strong> into the submission fields below. Click{' '}
                  <strong>Execute Automated Pre-Flight Compliance Audit</strong> to run it.
                </span>
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {SAMPLE_AUDIT_PRESETS.map((preset) => {
                const isBusy = presetLoadingId === preset.id || loading;
                const isCompliant = preset.tone === 'emerald';
                return (
                  <div
                    key={preset.id}
                    className={`rounded-xl border p-4 flex flex-col justify-between gap-3 ${
                      isCompliant
                        ? 'border-emerald-500/30 bg-emerald-500/5'
                        : 'border-amber-500/30 bg-amber-500/5'
                    }`}
                  >
                    <div>
                      <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                        <span className="text-xs font-bold text-white">{preset.label}</span>
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                            isCompliant
                              ? 'bg-emerald-500/20 text-emerald-300'
                              : 'bg-amber-500/20 text-amber-300'
                          }`}
                        >
                          {preset.badge}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-400 leading-relaxed">
                        {preset.description}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => handleUseSamplePreset(preset, { autoSubmit: false })}
                        className="px-3 py-1.5 rounded-lg bg-navy-800 hover:bg-navy-700 border border-navy-600 text-xs font-semibold text-slate-200 transition-colors cursor-pointer disabled:opacity-50"
                      >
                        Load into Form
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => handleUseSamplePreset(preset, { autoSubmit: true })}
                        className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-colors cursor-pointer disabled:opacity-50 ${
                          isCompliant
                            ? 'bg-emerald-500 hover:bg-emerald-400 text-slate-950'
                            : 'bg-amber-500 hover:bg-amber-400 text-slate-950'
                        }`}
                      >
                        {presetLoadingId === preset.id ? 'Running...' : 'Load & Run Audit'}
                      </button>
                      <a
                        href={preset.proposalUrl}
                        download={preset.proposalName}
                        className="ml-auto inline-flex items-center gap-1 text-[11px] text-slate-300 hover:text-white underline underline-offset-2"
                      >
                        <Download className="w-3 h-3" />
                        PDF
                      </a>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {error && (
            <div className="mb-6 p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-300 flex items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <XCircle className="w-4 h-4 text-red-400 shrink-0" />
                <span>{error}</span>
              </div>
              {(error.toLowerCase().includes('token') ||
                error.toLowerCase().includes('session') ||
                error.toLowerCase().includes('credential')) && (
                <button
                  type="button"
                  onClick={onSignOut}
                  className="px-3 py-1.5 bg-red-500/20 hover:bg-red-500/30 text-red-200 border border-red-500/40 rounded-lg font-semibold transition-all cursor-pointer shrink-0"
                >
                  Sign Out & Re-Login
                </button>
              )}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-6">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                  Proposal Working Title
                </label>
                <input
                  type="text"
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g. Scalable Quantum Error Correction in Diamond NV Centers"
                  className="w-full bg-navy-950 border border-navy-800 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-brand-500 transition-colors"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                  Target Funding Agency / Solicitation Call
                </label>
                <select
                  value={fundingAgency}
                  onChange={(e) => {
                    const nextAgency = e.target.value;
                    setFundingAgency(nextAgency);
                    if (nextAgency === 'Custom Agency Solicitation') {
                      setSolicitationSource('upload');
                      setSelectedMasterId('');
                    } else {
                      const matched = findMasterForAgencyOption(nextAgency, masterSolicitations);
                      if (matched) {
                        setSolicitationSource('library');
                        setSolicitationFile(null);
                        setSelectedMasterId(matched.solicitation_id);
                      }
                    }
                  }}
                  className="w-full bg-navy-950 border border-navy-800 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-brand-500 transition-colors"
                >
                  {(() => {
                    const standard = PRESET_AGENCY_OPTIONS.slice(0, 4);
                    const customLabel = PRESET_AGENCY_OPTIONS[4];
                    const extras = masterSolicitations
                      .map((m) => resolveAgencyOptionForMaster(m))
                      .filter(
                        (lbl) =>
                          lbl &&
                          lbl !== customLabel &&
                          !standard.includes(lbl)
                      );
                    const uniqueExtras = [...new Set(extras)];
                    const allOptions = [
                      ...standard,
                      ...uniqueExtras,
                      ...(fundingAgency &&
                      !standard.includes(fundingAgency) &&
                      !uniqueExtras.includes(fundingAgency) &&
                      fundingAgency !== customLabel
                        ? [fundingAgency]
                        : []),
                      customLabel,
                    ];
                    return allOptions.map((opt) => (
                      <option key={opt} value={opt}>
                        {opt}
                      </option>
                    ));
                  })()}
                </select>
              </div>
            </div>

            {/* Dual Solicitation & Proposal Selection */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6 pt-2">
              {/* Solicitation Source: Admin Library OR Custom PDF Upload */}
              <div className="border-2 border-dashed border-navy-750 hover:border-brand-500/50 rounded-2xl p-6 text-center transition-colors bg-navy-950/50 flex flex-col justify-between">
                <div>
                  <div className="inline-flex items-center p-1 rounded-xl bg-navy-900 border border-navy-800 mb-4">
                    <button
                      type="button"
                      onClick={() => {
                        setSolicitationSource('library');
                        setSolicitationFile(null);
                        const chosen =
                          masterSolicitations.find((m) => m.solicitation_id === selectedMasterId) ||
                          findMasterForAgencyOption(fundingAgency, masterSolicitations) ||
                          pickDefaultMaster(masterSolicitations);
                        if (chosen) {
                          setSelectedMasterId(chosen.solicitation_id);
                          setFundingAgency(resolveAgencyOptionForMaster(chosen));
                        }
                      }}
                      className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[11px] font-semibold transition-colors cursor-pointer ${
                        solicitationSource === 'library'
                          ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/30'
                          : 'text-slate-400 hover:text-white'
                      }`}
                    >
                      <Library className="w-3.5 h-3.5" />
                      Admin Library ({masterSolicitations.length})
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setSolicitationSource('upload');
                        setSelectedMasterId('');
                      }}
                      className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[11px] font-semibold transition-colors cursor-pointer ${
                        solicitationSource === 'upload'
                          ? 'bg-brand-500/20 text-brand-300 border border-brand-500/30'
                          : 'text-slate-400 hover:text-white'
                      }`}
                    >
                      <Upload className="w-3.5 h-3.5" />
                      Upload Custom PDF
                    </button>
                  </div>

                  {solicitationSource === 'library' ? (
                    <>
                      <Library className="w-10 h-10 text-cyan-400 mx-auto mb-3" />
                      <h3 className="text-sm font-semibold text-white mb-1">
                        Published Admin Solicitation Library
                      </h3>
                      <p className="text-xs text-slate-400 mb-4">
                        Select an agency call published by GrantLens Admin — no personal PDF upload needed
                      </p>

                      {mastersLoading ? (
                        <div className="text-xs text-slate-400 py-2">
                          Loading published solicitations...
                        </div>
                      ) : masterSolicitations.length === 0 ? (
                        <div className="rounded-xl border border-navy-800 bg-navy-900/70 p-3 text-xs text-slate-400 space-y-2">
                          <p>No Admin solicitations have been published yet.</p>
                          <button
                            type="button"
                            onClick={() => setSolicitationSource('upload')}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-navy-800 hover:bg-navy-700 text-cyan-300 font-semibold rounded-lg cursor-pointer"
                          >
                            Switch to Custom PDF Upload
                          </button>
                        </div>
                      ) : (
                        <div className="space-y-3 text-left">
                          <select
                            id="masterSolicitationSelect"
                            aria-label="Published Admin Solicitation"
                            value={selectedMasterId}
                            onChange={(e) => {
                              const nextId = e.target.value;
                              setSelectedMasterId(nextId);
                              const chosen = masterSolicitations.find(
                                (m) => m.solicitation_id === nextId
                              );
                              if (chosen) {
                                setFundingAgency(resolveAgencyOptionForMaster(chosen));
                              }
                            }}
                            className="w-full bg-navy-900 border border-navy-700 rounded-xl px-3.5 py-2.5 text-xs text-white focus:outline-none focus:border-cyan-400"
                          >
                            {masterSolicitations.map((m) => (
                              <option key={m.solicitation_id} value={m.solicitation_id}>
                                {m.solicitation_code || m.funding_agency} — {m.title} ({m.page_count}p)
                              </option>
                            ))}
                          </select>
                          {(() => {
                            const activeMaster = masterSolicitations.find(
                              (m) => m.solicitation_id === selectedMasterId
                            );
                            if (!activeMaster) return null;
                            return (
                              <div className="rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-3 py-2 text-[11px] text-cyan-200 flex items-center justify-between gap-2">
                                <span className="truncate font-medium">
                                  {activeMaster.title}
                                </span>
                                <span className="shrink-0 font-bold text-cyan-300">
                                  {activeMaster.page_count} pages • Ready
                                </span>
                              </div>
                            );
                          })()}
                        </div>
                      )}
                    </>
                  ) : (
                    <>
                      <FileText className="w-10 h-10 text-cyan-400 mx-auto mb-3" />
                      <h3 className="text-sm font-semibold text-white mb-1">
                        Agency Call / Solicitation PDF
                      </h3>
                      <p className="text-xs text-slate-400 mb-4">
                        Ingests guidelines, format rules, budget caps
                      </p>

                      <input
                        type="file"
                        id="solicitationInput"
                        accept=".pdf,application/pdf"
                        onChange={(e) => {
                          setSolicitationFile(e.target.files[0]);
                          setSelectedMasterId('');
                        }}
                        className="hidden"
                      />
                      <label
                        htmlFor="solicitationInput"
                        className="inline-flex items-center gap-2 px-4 py-2 bg-navy-800 hover:bg-navy-700 text-xs font-semibold text-slate-200 rounded-lg cursor-pointer transition-colors"
                      >
                        <Upload className="w-3.5 h-3.5" />
                        {solicitationFile ? solicitationFile.name : 'Select Solicitation PDF'}
                      </label>
                    </>
                  )}
                </div>
              </div>

              {/* Proposal File */}
              <div className="border-2 border-dashed border-navy-750 hover:border-brand-500/50 rounded-2xl p-6 text-center transition-colors bg-navy-950/50">
                <FileCheck className="w-10 h-10 text-brand-400 mx-auto mb-3" />
                <h3 className="text-sm font-semibold text-white mb-1">Draft Proposal Manuscript PDF</h3>
                <p className="text-xs text-slate-400 mb-4">
                  Ingests narrative, layout geometry, tables, and budget sheet
                </p>

                <input
                  type="file"
                  id="proposalInput"
                  accept=".pdf,application/pdf"
                  onChange={(e) => setProposalFile(e.target.files[0])}
                  className="hidden"
                />
                <label
                  htmlFor="proposalInput"
                  className="inline-flex items-center gap-2 px-4 py-2 bg-brand-500 hover:bg-brand-400 text-xs font-semibold text-slate-950 rounded-lg cursor-pointer transition-colors"
                >
                  <Upload className="w-3.5 h-3.5" />
                  {proposalFile ? proposalFile.name : 'Select Proposal PDF'}
                </label>
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full py-3.5 px-6 rounded-xl bg-brand-500 hover:bg-brand-400 text-slate-950 font-bold text-sm flex items-center justify-center gap-2 shadow-xl shadow-brand-500/20 disabled:opacity-50 transition-all cursor-pointer"
            >
              {loading ? (
                <span>Extracting Geometry & Tables with PyMuPDF & pdfplumber...</span>
              ) : (
                <>
                  <span>Execute Automated Pre-Flight Compliance Audit</span>
                  <ArrowRight className="w-4 h-4" />
                </>
              )}
            </button>
          </form>
        </div>
      ) : (
        /* =====================================================================
            AUDIT RESULTS WORKSPACE (WEEK 3 DUAL-ENGINE TABBED VIEW)
            ===================================================================== */
        <div className="space-y-6">
          {/* Top Banner Overview Card */}
          <div className="bg-navy-900 border border-navy-800 rounded-2xl p-6 backdrop-blur-xl">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-6 border-b border-navy-800">
              <div>
                <span className="text-xs font-bold text-brand-400 uppercase tracking-wider">
                  Audit Evaluation Complete
                </span>
                <h2 className="text-2xl font-bold text-white mt-1">{auditResult.title}</h2>
                <p className="text-xs text-slate-400 mt-1">Agency Target: {auditResult.funding_agency}</p>
              </div>

              <div className="flex items-center gap-4">
                <div className="text-right">
                  <span className="text-xs text-slate-400 block">Heuristic Score</span>
                  <span
                    className={`text-3xl font-extrabold ${
                      auditResult.audit_score >= 80 ? 'text-emerald-400' : 'text-amber-400'
                    }`}
                  >
                    {auditResult.audit_score.toFixed(1)}%
                  </span>
                </div>
                <div
                  className={`px-4 py-2 rounded-xl text-xs font-bold border ${
                    auditResult.institutional_signoff_ready
                      ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                      : 'bg-red-500/10 border-red-500/30 text-red-400'
                  }`}
                >
                  {auditResult.institutional_signoff_ready
                    ? '✓ SRO Clearance Ready'
                    : '⚠ Action Required'}
                </div>
              </div>
            </div>

            {/* Quick Metrics Grid */}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mt-6">
              <div className="bg-navy-950/60 p-4 rounded-xl border border-navy-800/80">
                <span className="text-xs text-slate-400 block mb-1">Solicitation Pages</span>
                <span className="text-xl font-bold text-white">{auditResult.solicitation_pages}</span>
              </div>
              <div className="bg-navy-950/60 p-4 rounded-xl border border-navy-800/80">
                <span className="text-xs text-slate-400 block mb-1">Proposal Pages</span>
                <span className="text-xl font-bold text-white">{auditResult.proposal_pages}</span>
              </div>
              <div className="bg-navy-950/60 p-4 rounded-xl border border-navy-800/80">
                <span className="text-xs text-slate-400 block mb-1">Reconciled Budget</span>
                <span className="text-xl font-bold text-emerald-400">
                  ${Number(auditResult.total_budget_extracted).toLocaleString()}
                </span>
              </div>
              <div className="bg-navy-950/60 p-4 rounded-xl border border-navy-800/80">
                <span className="text-xs text-slate-400 block mb-1">Risk Flags Identified</span>
                <span className="text-xl font-bold text-brand-400">{auditResult.findings_count}</span>
              </div>
            </div>
          </div>

          {/* ===================================================================
              WEEK 3 TAB NAVIGATION SWITCHER
              =================================================================== */}
          <div className="flex flex-col sm:flex-row items-center justify-between gap-4 border-b border-navy-800 pb-3">
            <div className="flex items-center gap-2 bg-navy-950 p-1.5 rounded-xl border border-navy-800">
              <button
                type="button"
                onClick={() => setActiveTab('formatting')}
                className={`px-4 py-2 rounded-lg text-xs font-bold flex items-center gap-2 transition-all cursor-pointer ${
                  activeTab === 'formatting'
                    ? 'bg-navy-800 text-white shadow-md'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                <Sliders className="w-3.5 h-3.5" />
                Layout & Formatting Rule Engine
              </button>

              <button
                type="button"
                onClick={() => {
                  setActiveTab('gemini');
                  if (!aiReview && !aiLoading) {
                    handleRunAiAudit();
                  }
                }}
                className={`px-4 py-2 rounded-lg text-xs font-bold flex items-center gap-2 transition-all cursor-pointer ${
                  activeTab === 'gemini'
                    ? 'bg-brand-500 text-slate-950 shadow-md shadow-brand-500/20'
                    : 'text-brand-400 hover:text-brand-300'
                }`}
              >
                <Sparkles className="w-3.5 h-3.5" />
                Gemini AI Narrative Review
                {aiReview && (
                  <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse ml-0.5" />
                )}
              </button>
            </div>

            {/* Quick Action Button */}
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setShowSplitAuditor(true)}
                className="inline-flex items-center gap-2 px-4 py-2 bg-navy-800 hover:bg-navy-750 text-brand-300 border border-brand-500/40 text-xs font-bold rounded-xl transition-all cursor-pointer"
              >
                <Columns2 className="w-3.5 h-3.5 text-brand-400" />
                Split-Screen Auditor
              </button>

              <button
                type="button"
                onClick={() =>
                  onOpenCertificate?.(auditResult.submission_id, {
                    ...auditResult,
                    piName: user?.full_name,
                    institution_name: user?.institution,
                    compositeScore:
                      aiReview?.overall_composite_score ?? auditResult.audit_score,
                    status: ospSubmittedStatus || 'DRAFT',
                  })
                }
                className="inline-flex items-center gap-2 px-4 py-2 bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 border border-emerald-500/40 text-xs font-bold rounded-xl transition-all cursor-pointer"
              >
                <Award className="w-3.5 h-3.5" />
                Official Compliance Certificate
              </button>

              {!ospSubmittedStatus ? (
                <button
                  type="button"
                  disabled={ospSubmitting}
                  onClick={handleSubmitToOsp}
                  className="inline-flex items-center gap-2 px-4 py-2 bg-navy-800 hover:bg-navy-700 text-slate-100 border border-navy-600 text-xs font-bold rounded-xl transition-all cursor-pointer disabled:opacity-50"
                >
                  <Building className="w-3.5 h-3.5 text-brand-400" />
                  {ospSubmitting ? 'Submitting to OSP...' : 'Submit to University OSP'}
                </button>
              ) : (
                <span className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs font-bold">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  {ospSubmittedStatus}
                </span>
              )}

              {activeTab === 'formatting' && !aiReview && (
                <button
                  onClick={handleRunAiAudit}
                  disabled={aiLoading}
                  className="inline-flex items-center gap-2 px-4 py-2 bg-brand-500 hover:bg-brand-400 text-slate-950 text-xs font-bold rounded-xl transition-all shadow-md shadow-brand-500/20 cursor-pointer disabled:opacity-50"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  {aiLoading ? 'Evaluating with Gemini...' : 'Run Gemini AI Narrative Review'}
                </button>
              )}
            </div>
          </div>

          {ospError && (
            <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-300">
              {ospError}
            </div>
          )}

          {/* ===================================================================
              TAB 1: FORMATTING & HEURISTIC RULE ENGINE (WEEK 2)
              =================================================================== */}
          {activeTab === 'formatting' && (
            <div className="bg-navy-900 border border-navy-800 rounded-2xl p-6">
              <h3 className="text-base font-bold text-white mb-4 flex items-center gap-2">
                <ShieldAlert className="w-5 h-5 text-brand-400" />
                Identified Formatting Findings & Remediation Advisory
              </h3>

              {auditResult.findings.length === 0 ? (
                <div className="p-6 text-center bg-emerald-500/10 border border-emerald-500/20 rounded-xl text-emerald-300 text-sm">
                  No compliance infractions found! Proposal adheres to page, font, and section limits.
                </div>
              ) : (
                <div className="space-y-4">
                  {auditResult.findings.map((f) => {
                    const isRed = f.severity === 'RED';
                    const isYellow = f.severity === 'YELLOW';
                    return (
                      <div
                        key={f.id}
                        className={`p-5 rounded-xl border ${
                          isRed
                            ? 'bg-red-500/10 border-red-500/30'
                            : isYellow
                            ? 'bg-amber-500/10 border-amber-500/30'
                            : 'bg-emerald-500/10 border-emerald-500/30'
                        }`}
                      >
                        <div className="flex items-center justify-between mb-2">
                          <span
                            className={`text-[11px] font-extrabold uppercase px-2.5 py-0.5 rounded-full ${
                              isRed ? 'bg-red-500/20 text-red-400' : 'bg-amber-500/20 text-amber-400'
                            }`}
                          >
                            {isRed ? 'Fatal Rejection Risk' : 'Advisory Warning'} • {f.category}
                          </span>
                        </div>
                        <p className="text-sm font-semibold text-white mb-2">{f.message}</p>
                        <div className="text-xs text-slate-300 bg-navy-950/60 p-3 rounded-lg border border-navy-800 flex items-start gap-2">
                          <span className="text-brand-400 font-bold shrink-0">Remediation:</span>
                          <span>{f.remediation_advice}</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              <div className="mt-6 flex flex-col sm:flex-row items-center justify-between gap-4 pt-4 border-t border-navy-800">
                <button
                  onClick={handleRunAiAudit}
                  disabled={aiLoading}
                  className="inline-flex items-center gap-2 px-5 py-2.5 bg-brand-500 hover:bg-brand-400 text-slate-950 text-xs font-bold rounded-xl transition-all shadow-md shadow-brand-500/20 cursor-pointer disabled:opacity-50"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  Proceed to Gemini AI Narrative Review
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>

                <button
                  onClick={handleReset}
                  className="inline-flex items-center gap-2 px-5 py-2.5 bg-navy-800 hover:bg-navy-700 text-slate-200 text-xs font-semibold rounded-xl border border-navy-700 transition-colors"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  Submit Another Grant for Audit
                </button>
              </div>
            </div>
          )}

          {/* ===================================================================
              TAB 2: GEMINI AI NARRATIVE REVIEW & ADVISOR (WEEK 3)
              =================================================================== */}
          {activeTab === 'gemini' && (
            <div>
              {/* Step-by-Step Loading Indicator */}
              {aiLoading && (
                <div className="bg-navy-900 border border-navy-800 rounded-2xl p-8 text-center space-y-6">
                  <div className="w-16 h-16 rounded-2xl bg-brand-500/10 border border-brand-500/20 flex items-center justify-center text-brand-400 mx-auto animate-bounce">
                    <Sparkles className="w-8 h-8" />
                  </div>
                  <div>
                    <h3 className="text-xl font-bold text-white mb-2">
                      Synthesizing Peer Review via Google Gemini 1.5 Flash
                    </h3>
                    <p className="text-xs text-slate-400 max-w-md mx-auto">
                      Ingesting proposal sections, cross-referencing solicitation mandates, and generating side-by-side section rewrites.
                    </p>
                  </div>

                  {/* Multi-step progress list */}
                  <div className="max-w-md mx-auto space-y-2.5 text-left bg-navy-950/70 p-4 rounded-xl border border-navy-800">
                    <div className="flex items-center gap-3 text-xs">
                      <span className="w-4 h-4 rounded-full bg-emerald-500/20 text-emerald-400 flex items-center justify-center font-bold text-[10px]">
                        ✓
                      </span>
                      <span className="text-slate-300">PyMuPDF Document Text Stream Extracted</span>
                    </div>

                    <div className="flex items-center gap-3 text-xs">
                      <span
                        className={`w-4 h-4 rounded-full flex items-center justify-center font-bold text-[10px] ${
                          aiStep >= 2
                            ? 'bg-emerald-500/20 text-emerald-400'
                            : 'bg-navy-800 text-slate-500 animate-pulse'
                        }`}
                      >
                        {aiStep >= 2 ? '✓' : '2'}
                      </span>
                      <span className={aiStep >= 2 ? 'text-slate-300' : 'text-slate-500'}>
                        Solicitation Alignment Rubric Cross-Referencing
                      </span>
                    </div>

                    <div className="flex items-center gap-3 text-xs">
                      <span
                        className={`w-4 h-4 rounded-full flex items-center justify-center font-bold text-[10px] ${
                          aiStep >= 3
                            ? 'bg-emerald-500/20 text-emerald-400'
                            : 'bg-brand-500/20 text-brand-400 animate-pulse'
                        }`}
                      >
                        {aiStep >= 3 ? '✓' : '3'}
                      </span>
                      <span className={aiStep >= 3 ? 'text-slate-300' : 'text-brand-300'}>
                        Querying Google Gemini 1.5 Flash (JSON Schema Mode)...
                      </span>
                    </div>
                  </div>
                </div>
              )}

              {/* Error Callout */}
              {aiError && (
                <div className="mb-6 p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-300 flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <XCircle className="w-4 h-4 text-red-400 shrink-0" />
                    <span>{aiError}</span>
                  </div>
                  <button
                    onClick={handleRunAiAudit}
                    className="px-3 py-1.5 bg-red-500/20 hover:bg-red-500/30 text-red-200 border border-red-500/40 rounded-lg font-semibold cursor-pointer"
                  >
                    Retry Evaluation
                  </button>
                </div>
              )}

              {/* Render Core Gemini Advisor UI Component */}
              {!aiLoading && aiReview && (
                <div className="space-y-6">
                  <GeminiAdvisor
                    submissionId={auditResult.submission_id}
                    token={token}
                    aiReview={aiReview}
                    onReviewUpdate={setAiReview}
                  />

                  <div className="flex justify-end">
                    <button
                      onClick={handleReset}
                      className="inline-flex items-center gap-2 px-5 py-2.5 bg-navy-800 hover:bg-navy-700 text-slate-200 text-xs font-semibold rounded-xl border border-navy-700 transition-colors"
                    >
                      <RotateCcw className="w-3.5 h-3.5" />
                      Submit Another Grant for Audit
                    </button>
                  </div>
                </div>
              )}

              {/* Trigger prompt if not yet loaded */}
              {!aiLoading && !aiReview && !aiError && (
                <div className="bg-navy-900 border border-navy-800 rounded-2xl p-10 text-center">
                  <Sparkles className="w-12 h-12 text-brand-400 mx-auto mb-4" />
                  <h3 className="text-xl font-bold text-white mb-2">
                    Ready to Generate Gemini AI Narrative Review
                  </h3>
                  <p className="text-xs text-slate-400 max-w-md mx-auto mb-6">
                    Analyze the proposal's Intellectual Merit, Broader Impacts, and Solicitation Alignment against federal review standards.
                  </p>
                  <button
                    onClick={handleRunAiAudit}
                    className="inline-flex items-center gap-2 px-6 py-3 bg-brand-500 hover:bg-brand-400 text-slate-950 font-bold text-xs rounded-xl shadow-lg shadow-brand-500/20 transition-all cursor-pointer"
                  >
                    <Sparkles className="w-4 h-4" />
                    Start Gemini 1.5 Flash Evaluation
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
