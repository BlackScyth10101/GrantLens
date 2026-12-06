import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Building2,
  ShieldCheck,
  Lock,
  FileCheck2,
  Clock,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  X,
  Check,
  MessageSquare,
  ArrowLeft,
  Filter,
  Columns2,
  FileText,
} from 'lucide-react';
import { API_BASE, extractErrorMessage } from '../apiConfig';
import SplitScreenAuditor from './SplitScreenAuditor';

const ALLOWED_OSP_ROLES = [
  'institution_admin',
  'osp',
  'osp_admin',
];

const QUEUE_FILTERS = ['All', 'Draft', 'Pending Review', 'Approved', 'Revision Required'];

const DEFAULT_COHORT = {
  institutionName: 'Stanford University — Office of Sponsored Research',
  maxFaOverheadCap: 54.5,
};

const DEFAULT_SUBMISSIONS = [
  {
    id: 'sub-osp-101',
    piName: 'Dr. Elena Vance',
    department: 'Department of Computer Science',
    grantTitle: 'Scalable Quantum Error Correction in Diamond NV Centers',
    fundingAgency: 'NSF 24-500 (CISE)',
    compositeScore: 91.4,
    budgetVarianceStatus: 'Within Cap ($0 variance)',
    budgetVarianceType: 'compliant',
    faRateProposed: 54.0,
    faCompliance: 'Compliant',
    status: 'Pending Review',
    executiveRiskBrief:
      'Manuscript satisfies NSF PAPPG 24-1 typography, 1.0-inch margin, and mandatory heading rules. Personnel effort in Table 2 aligns with Section 6 budget narrative. Proposed F&A overhead (54.0%) is below the institutional cap (54.5%).',
    faVerified: false,
    reviewerComment: '',
  },
  {
    id: 'sub-osp-102',
    piName: 'Prof. Marcus Chen',
    department: 'Department of Bioengineering',
    grantTitle: 'CRISPR-Guided Epigenetic Switches for Neural Regeneration',
    fundingAgency: 'NIH R01 PA-20-185',
    compositeScore: 76.8,
    budgetVarianceStatus: '+$18,400 Effort Mismatch',
    budgetVarianceType: 'warning',
    faRateProposed: 57.2,
    faCompliance: 'Exceeds Cap',
    status: 'Pending Review',
    executiveRiskBrief:
      'Budget Justification states 1.5 person-months for Senior Postdoc while SF424 Table 2 lists 2.0 person-months (+$18,400 variance). Proposed F&A overhead rate of 57.2% exceeds the negotiated institutional cap of 54.5% by 2.7 points.',
    faVerified: false,
    reviewerComment: '',
  },
  {
    id: 'sub-osp-103',
    piName: 'Dr. Priya Nair',
    department: 'Department of Applied Physics',
    grantTitle: 'Cryogenic Photonic Interconnects for Distributed Sensors',
    fundingAgency: 'DOE Early Career',
    compositeScore: 94.2,
    budgetVarianceStatus: 'Reconciled (-1.2% under cap)',
    budgetVarianceType: 'compliant',
    faRateProposed: 52.5,
    faCompliance: 'Compliant',
    status: 'Approved',
    executiveRiskBrief:
      'All heuristic layout gates and Gemini SRO rubric thresholds passed (>90). Direct and indirect cost schedules reconcile cleanly across Year 1–Year 3 budget tables.',
    faVerified: true,
    reviewerComment: 'Verified F&A indirect schedule against DHHS rate agreement. Cleared for submission.',
  },
  {
    id: 'sub-osp-104',
    piName: 'Dr. David Okafor',
    department: 'School of Earth & Climate Sciences',
    grantTitle: 'Sub-Mesoscale Ocean Eddy Assimilation with Physics-Informed ML',
    fundingAgency: 'NSF 24-500 (GEO)',
    compositeScore: 68.5,
    budgetVarianceStatus: 'Missing Subaward Cap',
    budgetVarianceType: 'critical',
    faRateProposed: 56.0,
    faCompliance: 'Exceeds Cap',
    status: 'Revision Required',
    executiveRiskBrief:
      'Project Description exceeds 15-page threshold by 0.4 pages (desk-rejection risk). Subaward indirect costs exceed the first-$25k MTDC exclusion threshold, pushing effective F&A overhead to 56.0%.',
    faVerified: false,
    reviewerComment: 'Trim Methodology by 15% to clear 15-page ceiling and recalculate MTDC subaward F&A.',
  },
];

function isOspAuthorized(user) {
  if (!user) return false;
  const role = String(user.role || '').trim().toLowerCase();
  return (
    ALLOWED_OSP_ROLES.includes(role) ||
    Boolean(user.is_osp_admin)
  );
}

function getScoreColor(score) {
  if (score >= 85) return 'text-emerald-400';
  if (score >= 75) return 'text-amber-400';
  return 'text-red-400';
}

function getFaPillClasses(faCompliance) {
  if (faCompliance === 'Compliant') {
    return 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30';
  }
  if (faCompliance === 'Exceeds Cap') {
    return 'bg-red-500/15 text-red-400 border-red-500/30';
  }
  return 'bg-amber-500/15 text-amber-400 border-amber-500/30';
}

function getStatusPillClasses(status) {
  if (status === 'Approved') {
    return 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30';
  }
  if (status === 'Revision Required') {
    return 'bg-amber-500/15 text-amber-400 border-amber-500/30';
  }
  if (status === 'Draft') {
    return 'bg-violet-500/15 text-violet-300 border-violet-500/30';
  }
  return 'bg-cyan-500/15 text-cyan-400 border-cyan-500/30';
}

const UUID_REGEX =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function normalizeSubmissionItem(raw, maxFaCap) {
  if (raw && typeof raw.compositeScore === 'number' && raw.grantTitle) {
    return raw;
  }
  const brief = raw?.osp_executive_brief || {};
  const latestReview = raw?.latest_review || null;
  const rawStatus = String(raw?.status || '').toUpperCase();
  let uiStatus = 'Pending Review';
  if (rawStatus === 'DRAFT' || raw?.status === 'Draft') {
    uiStatus = 'Draft';
  } else if (rawStatus === 'INSTITUTION_APPROVED' || rawStatus === 'APPROVED') {
    uiStatus = 'Approved';
  } else if (rawStatus === 'REVISION_REQUIRED') {
    uiStatus = 'Revision Required';
  } else if (
    raw?.status === 'Approved' ||
    raw?.status === 'Revision Required' ||
    raw?.status === 'Pending Review'
  ) {
    uiStatus = raw.status;
  }

  const faRate =
    raw?.indirect_cost_rate ??
    brief.proposed_indirect_cost_rate ??
    maxFaCap ??
    0;
  const effectiveCap = brief.max_indirect_cost_rate ?? maxFaCap ?? 54.5;
  const faCompliant =
    brief.fa_rate_compliant !== undefined
      ? Boolean(brief.fa_rate_compliant)
      : Number(faRate) <= Number(effectiveCap);

  const riskFlags = Array.isArray(brief.risk_flags) ? brief.risk_flags : [];
  const totalBudget = Number(brief.total_requested_budget || 0);
  const budgetLabel =
    riskFlags.length > 0
      ? riskFlags[0]
      : totalBudget > 0
      ? `Reconciled ($${totalBudget.toLocaleString()})`
      : 'Within Cap ($0 variance)';

  return {
    id: raw.id,
    piName: raw.piName || raw.researcher_name || 'Faculty Investigator',
    department: raw.department || raw.researcher_email || 'Academic Faculty',
    grantTitle: raw.grantTitle || raw.title || 'Untitled Grant Proposal',
    fundingAgency: raw.fundingAgency || raw.funding_agency || 'Federal Call',
    compositeScore: Number(
      raw.compositeScore ?? raw.ai_composite_score ?? raw.audit_score ?? 85.0
    ),
    budgetVarianceStatus: raw.budgetVarianceStatus || budgetLabel,
    budgetVarianceType:
      raw.budgetVarianceType || (riskFlags.length > 0 ? 'warning' : 'compliant'),
    faRateProposed: Number(faRate),
    faCompliance: raw.faCompliance || (faCompliant ? 'Compliant' : 'Exceeds Cap'),
    status: uiStatus,
    executiveRiskBrief:
      raw.executiveRiskBrief ||
      brief.recommendation_summary ||
      'Automated pre-flight compliance and narrative rubric verification completed.',
    faVerified: Boolean(raw.faVerified ?? latestReview?.fa_rate_verified),
    reviewerComment: raw.reviewerComment ?? latestReview?.osp_comments ?? '',
  };
}

export default function InstitutionPortal({
  user,
  token,
  viewMode = 'institution',
  onViewModeChange = null,
  onSignIn,
  onBackToWorkspace,
  onOpenCertificate,
  initialCohort,
  initialSubmissions,
}) {
  const authorized = isOspAuthorized(user);

  const [cohort, setCohort] = useState({
    institutionName:
      initialCohort?.institutionName ||
      user?.institution ||
      DEFAULT_COHORT.institutionName,
    maxFaOverheadCap:
      initialCohort?.maxFaOverheadCap ?? DEFAULT_COHORT.maxFaOverheadCap,
  });

  const [submissions, setSubmissions] = useState(
    initialSubmissions || DEFAULT_SUBMISSIONS
  );
  const [activeFilter, setActiveFilter] = useState('All');
  const [selectedId, setSelectedId] = useState(null);
  const [faChecked, setFaChecked] = useState(false);
  const [reviewerComment, setReviewerComment] = useState('');
  const [actionLoading, setActionLoading] = useState(false);
  const [actionError, setActionError] = useState(null);
  const [activeDashboard, setActiveDashboard] = useState(null);
  const [dashboardLoadingId, setDashboardLoadingId] = useState(null);
  const [dashboardError, setDashboardError] = useState(null);
  const [aiGenerating, setAiGenerating] = useState(false);
  const [queueReady, setQueueReady] = useState(Boolean(initialSubmissions));

  const openReviewerDashboard = useCallback(
    async (submission) => {
      if (!submission) return;
      setDashboardError(null);
      const isLiveUuid = UUID_REGEX.test(String(submission.id));
      if (token && isLiveUuid) {
        setDashboardLoadingId(submission.id);
        try {
          const res = await fetch(
            `${API_BASE}/api/v1/institution/submissions/${submission.id}/dossier`,
            {
              headers: { Authorization: `Bearer ${token}` },
            }
          );
          const data = await res.json().catch(() => null);
          if (!res.ok || !data) {
            throw new Error(
              extractErrorMessage(data, 'Unable to load reviewer dashboard for this submission.')
            );
          }
          setSelectedId(null);
          setActiveDashboard({
            submission,
            auditResult: data,
            aiReview: data.ai_review || null,
          });
          onViewModeChange?.('auditor');
        } catch (err) {
          setDashboardError(err.message);
        } finally {
          setDashboardLoadingId(null);
        }
        return;
      }

      setSelectedId(null);
      setActiveDashboard({
        submission,
        auditResult: {
          submission_id: submission.id,
          title: submission.grantTitle,
          funding_agency: submission.fundingAgency,
          pi_name: submission.piName,
          institution_name: cohort.institutionName,
          audit_score: submission.compositeScore,
          institutional_signoff_ready: submission.status === 'Approved',
          proposal_pages: 1,
          findings: [],
          budget_items: [],
          document_metadata: {
            section_texts: {
              'Executive Risk Brief': submission.executiveRiskBrief,
            },
          },
          osp_executive_brief: {
            recommendation_summary: submission.executiveRiskBrief,
          },
        },
        aiReview: null,
      });
      onViewModeChange?.('auditor');
    },
    [token, cohort.institutionName, onViewModeChange]
  );

  const handleRunAiAuditForDashboard = async (submissionId) => {
    if (!token || !submissionId) return;
    setAiGenerating(true);
    setDashboardError(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/submissions/${submissionId}/ai-audit`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
      });
      const aiData = await res.json().catch(() => null);
      if (!res.ok || !aiData) {
        throw new Error(extractErrorMessage(aiData, 'AI evaluation failed for this draft.'));
      }
      setActiveDashboard((prev) =>
        prev
          ? {
              ...prev,
              aiReview: aiData,
            }
          : prev
      );
      setSubmissions((prev) =>
        prev.map((item) =>
          item.id === submissionId
            ? {
                ...item,
                compositeScore: Number(aiData.overall_composite_score ?? item.compositeScore),
              }
            : item
        )
      );
    } catch (err) {
      setDashboardError(err.message);
    } finally {
      setAiGenerating(false);
    }
  };

  useEffect(() => {
    if (!authorized || !token || initialSubmissions) return;

    let cancelled = false;
    const loadInstitutionQueue = async () => {
      try {
        const res = await fetch(`${API_BASE}/api/v1/institution/submissions`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!res.ok) return;
        const data = await res.json();
        if (cancelled) return;
        const nextCap =
          data?.max_indirect_cost_rate ??
          data?.cohort?.max_fa_overhead_cap ??
          DEFAULT_COHORT.maxFaOverheadCap;
        if (data?.institution_name || data?.cohort) {
          setCohort((prev) => ({
            institutionName:
              data.institution_name ||
              data?.cohort?.institution_name ||
              prev.institutionName,
            maxFaOverheadCap: nextCap ?? prev.maxFaOverheadCap,
          }));
        }
        if (Array.isArray(data?.submissions) && data.submissions.length > 0) {
          setSubmissions(
            data.submissions.map((item) => normalizeSubmissionItem(item, nextCap))
          );
        }
      } catch {
        // Retain local cohort baseline if institution endpoint is unavailable
      } finally {
        if (!cancelled) {
          setQueueReady(true);
        }
      }
    };
    loadInstitutionQueue();
    return () => {
      cancelled = true;
    };
  }, [authorized, token, initialSubmissions]);

  useEffect(() => {
    if (
      viewMode === 'auditor' &&
      queueReady &&
      !activeDashboard &&
      !dashboardLoadingId &&
      !dashboardError &&
      submissions.length > 0
    ) {
      openReviewerDashboard(submissions[0]);
    }
  }, [
    viewMode,
    queueReady,
    activeDashboard,
    dashboardLoadingId,
    dashboardError,
    submissions,
    openReviewerDashboard,
  ]);

  const metrics = useMemo(() => {
    const total = submissions.length;
    const pending = submissions.filter((s) => s.status === 'Pending Review').length;
    const approved = submissions.filter((s) => s.status === 'Approved').length;
    const approvalRate = total > 0 ? (approved / total) * 100 : 0;
    return { total, pending, approvalRate };
  }, [submissions]);

  const filteredSubmissions = useMemo(() => {
    if (activeFilter === 'All') return submissions;
    return submissions.filter((s) => s.status === activeFilter);
  }, [submissions, activeFilter]);

  const selectedSubmission = useMemo(
    () => submissions.find((s) => s.id === selectedId) || null,
    [submissions, selectedId]
  );

  const openReviewDrawer = (submission) => {
    setSelectedId(submission.id);
    setFaChecked(Boolean(submission.faVerified));
    setReviewerComment(submission.reviewerComment || '');
    setActionError(null);
  };

  const closeReviewDrawer = () => {
    setSelectedId(null);
    setActionError(null);
  };

  const handleDecision = async (nextStatus) => {
    if (!selectedSubmission) return;
    if (nextStatus === 'Approved' && !faChecked) {
      setActionError('Confirm F&A overhead compliance before approving for agency submission.');
      return;
    }

    setActionLoading(true);
    setActionError(null);

    try {
      const isLiveUuid = UUID_REGEX.test(String(selectedSubmission.id));
      if (token && isLiveUuid) {
        const decisionEnum =
          nextStatus === 'Approved' ? 'APPROVED' : 'REVISION_REQUIRED';
        const effectiveComment =
          reviewerComment.trim() ||
          (nextStatus === 'Approved'
            ? 'Verified F&A indirect schedule and cleared for agency submission.'
            : 'Revisions requested by OSP prior to institutional sign-off.');

        const res = await fetch(
          `${API_BASE}/api/v1/institution/submissions/${selectedSubmission.id}/decision`,
          {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              Authorization: `Bearer ${token}`,
            },
            body: JSON.stringify({
              decision: decisionEnum,
              osp_comments: effectiveComment,
              fa_rate_verified: faChecked,
            }),
          }
        );
        if (!res.ok && res.status !== 404 && res.status !== 405) {
          const errData = await res.json().catch(() => null);
          throw new Error(extractErrorMessage(errData, 'Failed to record OSP decision.'));
        }
      }

      setSubmissions((prev) =>
        prev.map((item) =>
          item.id === selectedSubmission.id
            ? {
                ...item,
                status: nextStatus,
                faVerified: faChecked,
                faCompliance:
                  nextStatus === 'Approved' && faChecked
                    ? 'Compliant'
                    : item.faCompliance,
                reviewerComment: reviewerComment.trim(),
              }
            : item
        )
      );
      closeReviewDrawer();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setActionLoading(false);
    }
  };

  if (!user || !token) {
    return (
      <div className="max-w-2xl mx-auto px-4 py-16">
        <div className="bg-navy-900 border border-navy-800 rounded-2xl p-8 text-center shadow-2xl">
          <div className="w-12 h-12 rounded-xl bg-brand-500/10 border border-brand-500/30 flex items-center justify-center text-brand-400 mx-auto mb-4">
            <Lock className="w-6 h-6" />
          </div>
          <h1 className="text-xl font-bold text-white mb-2">
            University OSP Portal Sign-In Required
          </h1>
          <p className="text-sm text-slate-400 mb-6">
            Access to <span className="font-mono text-slate-300">/institution</span> is restricted to authenticated Office of Sponsored Programs (OSP) officers.
          </p>
          <div className="flex items-center justify-center gap-3">
            {onSignIn && (
              <button
                type="button"
                onClick={onSignIn}
                className="px-5 py-2.5 rounded-xl bg-brand-500 hover:bg-brand-400 text-slate-950 text-xs font-bold transition-all cursor-pointer"
              >
                Sign In with Institutional Credentials
              </button>
            )}
            {onBackToWorkspace && (
              <button
                type="button"
                onClick={onBackToWorkspace}
                className="px-4 py-2.5 rounded-xl bg-navy-800 hover:bg-navy-750 text-slate-200 text-xs font-semibold border border-navy-700 transition-colors cursor-pointer"
              >
                Return to Overview
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  if (!authorized) {
    return (
      <div className="max-w-2xl mx-auto px-4 py-16">
        <div className="bg-navy-900 border border-red-500/30 rounded-2xl p-8 text-center shadow-2xl">
          <div className="w-12 h-12 rounded-xl bg-red-500/10 border border-red-500/30 flex items-center justify-center text-red-400 mx-auto mb-4">
            <ShieldCheck className="w-6 h-6" />
          </div>
          <h1 className="text-xl font-bold text-white mb-2">
            Role-Gated Access: OSP Clearance Required
          </h1>
          <p className="text-sm text-slate-400 mb-4">
            Signed in as <span className="text-slate-200 font-medium">{user.email}</span> (role:{' '}
            <span className="font-mono text-amber-400">{user.role || 'researcher'}</span>). The University Institution Portal requires an OSP or Institution Admin role.
          </p>
          {onBackToWorkspace && (
            <button
              type="button"
              onClick={onBackToWorkspace}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-navy-800 hover:bg-navy-750 text-slate-200 text-xs font-semibold border border-navy-700 transition-colors cursor-pointer"
            >
              <ArrowLeft className="w-4 h-4" />
              Return to Overview
            </button>
          )}
        </div>
      </div>
    );
  }

  const showAuditorView =
    viewMode === 'auditor' || (!onViewModeChange && Boolean(activeDashboard));

  if (showAuditorView) {
    if (!activeDashboard) {
      return (
        <div className="max-w-4xl mx-auto px-4 py-20 text-center space-y-3">
          <div className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-navy-900 border border-navy-800 text-xs text-slate-300">
            <Clock className="w-4 h-4 text-brand-400 animate-spin" />
            <span>Loading faculty drafts and Reviewer Dashboard dossiers...</span>
          </div>
          {dashboardError && (
            <p className="text-xs text-red-400">{dashboardError}</p>
          )}
        </div>
      );
    }

    const activeSubmissionId =
      activeDashboard.auditResult?.submission_id || activeDashboard.submission?.id;

    return (
      <SplitScreenAuditor
        key={String(activeSubmissionId || 'default')}
        auditResult={activeDashboard.auditResult}
        aiReview={activeDashboard.aiReview}
        token={token}
        availableSubmissions={submissions}
        selectedSubmissionId={activeSubmissionId}
        onSelectSubmission={(nextId) => {
          const target = submissions.find((s) => String(s.id) === String(nextId));
          if (target) openReviewerDashboard(target);
        }}
        switchingSubmission={Boolean(dashboardLoadingId)}
        onBack={() => {
          setActiveDashboard(null);
          onViewModeChange?.('institution');
        }}
        onRunAiAudit={handleRunAiAuditForDashboard}
        aiGenerating={aiGenerating}
      />
    );
  }

  return (
    <div className="max-w-6xl mx-auto px-4 py-8 space-y-6">
      {/* University Cohort Banner */}
      <div className="bg-navy-900 border border-navy-800 rounded-2xl p-6 shadow-xl">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-5 border-b border-navy-800">
          <div className="flex items-center gap-3.5">
            <div className="w-11 h-11 rounded-xl bg-brand-500/10 border border-brand-500/30 flex items-center justify-center text-brand-400 shrink-0">
              <Building2 className="w-6 h-6" />
            </div>
            <div>
              <span className="text-[11px] font-bold uppercase tracking-wider text-brand-400">
                University Institution Portal • /institution
              </span>
              <h1 className="text-xl sm:text-2xl font-bold text-white mt-0.5">
                {cohort.institutionName}
              </h1>
            </div>
          </div>

          <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/25 text-emerald-400 text-xs font-semibold self-start md:self-auto">
            <ShieldCheck className="w-4 h-4" />
            OSP Sign-Off Authority Active
          </span>
        </div>

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mt-5">
          <div className="bg-[#070A12] border border-navy-800 rounded-xl p-4">
            <span className="text-xs text-slate-400 block mb-1">Max F&amp;A Overhead Cap</span>
            <span className="text-2xl font-extrabold text-brand-400 font-mono">
              {cohort.maxFaOverheadCap.toFixed(1)}%
            </span>
          </div>

          <div className="bg-[#070A12] border border-navy-800 rounded-xl p-4">
            <span className="text-xs text-slate-400 block mb-1">Total Faculty Submissions</span>
            <span className="text-2xl font-extrabold text-white font-mono">
              {metrics.total}
            </span>
          </div>

          <div className="bg-[#070A12] border border-navy-800 rounded-xl p-4">
            <span className="text-xs text-slate-400 block mb-1">Pending OSP Reviews</span>
            <span className="text-2xl font-extrabold text-amber-400 font-mono">
              {metrics.pending}
            </span>
          </div>

          <div className="bg-[#070A12] border border-navy-800 rounded-xl p-4">
            <span className="text-xs text-slate-400 block mb-1">Institutional Approval Rate</span>
            <span className="text-2xl font-extrabold text-emerald-400 font-mono">
              {metrics.approvalRate.toFixed(1)}%
            </span>
          </div>
        </div>
      </div>

      {/* Filterable Faculty Submission Queue */}
      <div className="bg-navy-900 border border-navy-800 rounded-2xl overflow-hidden shadow-xl">
        <div className="p-5 border-b border-navy-800 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-center gap-2">
            <Filter className="w-4 h-4 text-brand-400" />
            <h2 className="text-base font-bold text-white">Faculty Submission Queue</h2>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {QUEUE_FILTERS.map((filterName) => {
              const count =
                filterName === 'All'
                  ? submissions.length
                  : submissions.filter((s) => s.status === filterName).length;
              const isActive = activeFilter === filterName;
              return (
                <button
                  key={filterName}
                  type="button"
                  onClick={() => setActiveFilter(filterName)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer flex items-center gap-1.5 ${
                    isActive
                      ? 'bg-brand-500 text-slate-950 font-bold shadow-md shadow-brand-500/20'
                      : 'bg-[#070A12] text-slate-300 hover:text-white border border-navy-800'
                  }`}
                >
                  <span>{filterName}</span>
                  <span
                    className={`px-1.5 py-0.2 rounded text-[10px] font-mono ${
                      isActive ? 'bg-slate-950/20 text-slate-950' : 'bg-navy-800 text-slate-400'
                    }`}
                  >
                    {count}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-[#070A12] border-b border-navy-800 text-[11px] font-bold uppercase tracking-wider text-slate-400">
                <th className="py-3.5 px-5">PI Name</th>
                <th className="py-3.5 px-5">Grant Title</th>
                <th className="py-3.5 px-5">Composite Score</th>
                <th className="py-3.5 px-5">Budget Variance Status</th>
                <th className="py-3.5 px-5">F&amp;A Compliance</th>
                <th className="py-3.5 px-5">Status</th>
                <th className="py-3.5 px-5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-navy-800 text-xs">
              {filteredSubmissions.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-slate-400">
                    No faculty submissions match the "{activeFilter}" filter.
                  </td>
                </tr>
              ) : (
                filteredSubmissions.map((item) => (
                  <tr
                    key={item.id}
                    className="hover:bg-navy-850/60 transition-colors"
                  >
                    <td className="py-4 px-5 align-top">
                      <div className="font-semibold text-white">{item.piName}</div>
                      <div className="text-[11px] text-slate-400 mt-0.5">{item.department}</div>
                    </td>
                    <td className="py-4 px-5 align-top max-w-xs">
                      <div className="font-medium text-slate-100 leading-snug">
                        {item.grantTitle}
                      </div>
                      <div className="text-[11px] text-brand-400 font-mono mt-0.5">
                        {item.fundingAgency}
                      </div>
                    </td>
                    <td className="py-4 px-5 align-top">
                      <div className="flex items-center gap-2">
                        <span className={`font-extrabold font-mono text-sm ${getScoreColor(item.compositeScore)}`}>
                          {item.compositeScore.toFixed(1)}
                        </span>
                        <span className="text-[11px] text-slate-500">/ 100</span>
                      </div>
                      <div className="w-20 h-1.5 bg-navy-800 rounded-full overflow-hidden mt-1.5">
                        <div
                          className={`h-full rounded-full ${
                            item.compositeScore >= 85
                              ? 'bg-emerald-400'
                              : item.compositeScore >= 75
                              ? 'bg-amber-400'
                              : 'bg-red-400'
                          }`}
                          style={{ width: `${Math.min(100, Math.max(0, item.compositeScore))}%` }}
                        />
                      </div>
                    </td>
                    <td className="py-4 px-5 align-top">
                      <span
                        className={`inline-flex items-center gap-1.5 font-medium ${
                          item.budgetVarianceType === 'compliant'
                            ? 'text-emerald-400'
                            : item.budgetVarianceType === 'warning'
                            ? 'text-amber-400'
                            : 'text-red-400'
                        }`}
                      >
                        {item.budgetVarianceType === 'compliant' ? (
                          <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                        ) : item.budgetVarianceType === 'warning' ? (
                          <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                        ) : (
                          <XCircle className="w-3.5 h-3.5 shrink-0" />
                        )}
                        {item.budgetVarianceStatus}
                      </span>
                    </td>
                    <td className="py-4 px-5 align-top">
                      <span
                        className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-semibold ${getFaPillClasses(
                          item.faCompliance
                        )}`}
                      >
                        <span>{item.faCompliance}</span>
                        <span className="font-mono opacity-80">({item.faRateProposed}%)</span>
                      </span>
                    </td>
                    <td className="py-4 px-5 align-top">
                      <span
                        className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full border text-[11px] font-semibold ${getStatusPillClasses(
                          item.status
                        )}`}
                      >
                        {item.status === 'Pending Review' && <Clock className="w-3 h-3" />}
                        {item.status === 'Draft' && <FileText className="w-3 h-3" />}
                        {item.status === 'Approved' && <CheckCircle2 className="w-3 h-3" />}
                        {item.status === 'Revision Required' && <AlertTriangle className="w-3 h-3" />}
                        {item.status}
                      </span>
                    </td>
                    <td className="py-4 px-5 align-top text-right">
                      <div className="inline-flex items-center justify-end gap-2 flex-wrap">
                        {item.status === 'Approved' && (
                          <button
                            type="button"
                            onClick={() =>
                              onOpenCertificate?.(item.id, {
                                ...item,
                                institution_name: cohort.institutionName,
                                reviewerName:
                                  user?.full_name ||
                                  'NSU Office of Sponsored Projects Administrator',
                              })
                            }
                            className="px-3 py-1.5 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 border border-emerald-500/35 font-bold text-xs transition-all cursor-pointer"
                          >
                            Certificate
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={dashboardLoadingId === item.id}
                          onClick={() => openReviewerDashboard(item)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-navy-800 hover:bg-navy-700 text-brand-300 border border-brand-500/35 font-bold text-xs transition-all cursor-pointer disabled:opacity-50"
                        >
                          <Columns2 className="w-3.5 h-3.5" />
                          <span>
                            {dashboardLoadingId === item.id ? 'Loading...' : 'Reviewer Dashboard'}
                          </span>
                        </button>
                        <button
                          type="button"
                          onClick={() => openReviewDrawer(item)}
                          className="px-3.5 py-1.5 rounded-lg bg-brand-500 hover:bg-brand-400 text-slate-950 font-bold text-xs transition-all cursor-pointer shadow-sm shadow-brand-500/20"
                        >
                          Review
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        {dashboardError && (
          <div className="px-5 py-3 bg-red-500/10 border-t border-red-500/30 text-xs text-red-300">
            {dashboardError}
          </div>
        )}
      </div>

      {/* Interactive OSP Decision Drawer */}
      {selectedSubmission && (
        <div
          className="fixed inset-0 z-50 flex justify-end bg-black/70 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
          aria-label="OSP Decision Drawer"
        >
          <div className="w-full max-w-lg bg-[#070A12] border-l border-navy-700 h-full overflow-y-auto p-6 flex flex-col justify-between shadow-2xl">
            <div className="space-y-5">
              {/* Drawer Header */}
              <div className="flex items-start justify-between gap-4 pb-4 border-b border-navy-800">
                <div>
                  <span className="text-[11px] font-bold uppercase tracking-wider text-brand-400">
                    OSP Pre-Submission Review Drawer
                  </span>
                  <h3 className="text-lg font-bold text-white mt-1 leading-snug">
                    {selectedSubmission.grantTitle}
                  </h3>
                  <p className="text-xs text-slate-400 mt-1">
                    {selectedSubmission.piName} • {selectedSubmission.fundingAgency}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={closeReviewDrawer}
                  aria-label="Close drawer"
                  className="p-2 rounded-lg bg-navy-900 hover:bg-navy-800 text-slate-400 hover:text-white border border-navy-800 cursor-pointer"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              {/* Score & F&A Snapshot */}
              <div className="grid grid-cols-3 gap-3">
                <div className="bg-navy-900 border border-navy-800 rounded-xl p-3">
                  <span className="text-[11px] text-slate-400 block">Composite Score</span>
                  <span className={`text-lg font-extrabold font-mono ${getScoreColor(selectedSubmission.compositeScore)}`}>
                    {selectedSubmission.compositeScore.toFixed(1)} / 100
                  </span>
                </div>
                <div className="bg-navy-900 border border-navy-800 rounded-xl p-3">
                  <span className="text-[11px] text-slate-400 block">Proposed F&amp;A</span>
                  <span className="text-lg font-extrabold font-mono text-white">
                    {selectedSubmission.faRateProposed}%
                  </span>
                </div>
                <div className="bg-navy-900 border border-navy-800 rounded-xl p-3">
                  <span className="text-[11px] text-slate-400 block">Cohort Cap</span>
                  <span className="text-lg font-extrabold font-mono text-brand-400">
                    {cohort.maxFaOverheadCap}%
                  </span>
                </div>
              </div>

              {/* Executive Risk Brief */}
              <div className="bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-2">
                <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-brand-400">
                  <FileCheck2 className="w-4 h-4" />
                  <span>Executive Risk Brief</span>
                </div>
                <p className="text-xs text-slate-200 leading-relaxed">
                  {selectedSubmission.executiveRiskBrief}
                </p>
                <div className="pt-2 border-t border-navy-800 flex items-center justify-between text-[11px]">
                  <span className="text-slate-400">Budget Variance:</span>
                  <span className="font-semibold text-slate-200">
                    {selectedSubmission.budgetVarianceStatus}
                  </span>
                </div>
              </div>

              {/* F&A Overhead Verification Checkbox */}
              <label className="flex items-start gap-3 p-4 rounded-xl bg-navy-900 border border-navy-700 cursor-pointer hover:border-brand-500/50 transition-colors">
                <input
                  type="checkbox"
                  checked={faChecked}
                  onChange={(e) => {
                    setFaChecked(e.target.checked);
                    if (actionError) setActionError(null);
                  }}
                  className="mt-0.5 w-4 h-4 accent-[#F97316] rounded cursor-pointer"
                />
                <span className="text-xs text-slate-200 leading-relaxed">
                  <strong className="text-white block mb-0.5">
                    F&amp;A Overhead Rate Verification
                  </strong>
                  I confirm the indirect cost schedule ({selectedSubmission.faRateProposed}%) has been reconciled against the university&apos;s {cohort.maxFaOverheadCap}% F&amp;A cap and MTDC exclusions.
                </span>
              </label>

              {/* Reviewer Comment Box */}
              <div>
                <label
                  htmlFor="osp-reviewer-comment"
                  className="flex items-center gap-1.5 text-xs font-semibold text-slate-300 mb-2"
                >
                  <MessageSquare className="w-3.5 h-3.5 text-brand-400" />
                  <span>OSP Reviewer Comment</span>
                </label>
                <textarea
                  id="osp-reviewer-comment"
                  rows={4}
                  value={reviewerComment}
                  onChange={(e) => setReviewerComment(e.target.value)}
                  placeholder="Document F&A adjustments, budget reconciliation notes, or revision directives for the PI..."
                  className="w-full bg-navy-900 border border-navy-800 rounded-xl p-3 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-brand-500"
                />
              </div>

              {actionError && (
                <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-300">
                  {actionError}
                </div>
              )}
            </div>

            {/* Action Buttons */}
            <div className="pt-5 mt-6 border-t border-navy-800 flex flex-col gap-3">
              <button
                type="button"
                disabled={dashboardLoadingId === selectedSubmission.id}
                onClick={() => openReviewerDashboard(selectedSubmission)}
                className="w-full py-2.5 px-4 rounded-xl bg-navy-800 hover:bg-navy-700 text-brand-300 border border-brand-500/40 font-bold text-xs flex items-center justify-center gap-2 transition-all cursor-pointer disabled:opacity-50"
              >
                <Columns2 className="w-4 h-4" />
                <span>
                  {dashboardLoadingId === selectedSubmission.id
                    ? 'Loading Reviewer Dashboard...'
                    : 'Open Full Reviewer Dashboard'}
                </span>
              </button>

              {selectedSubmission.status === 'Draft' && (
                <div className="p-3 rounded-xl bg-violet-500/10 border border-violet-500/30 text-xs text-violet-200 leading-relaxed">
                  This manuscript is still in researcher <strong>Draft</strong> stage. You can inspect all audit metrics and AI scores in the full Reviewer Dashboard now; formal OSP sign-off activates once the PI clicks <strong>Submit to University OSP</strong>.
                </div>
              )}

              {selectedSubmission.status === 'Approved' && (
                <button
                  type="button"
                  onClick={() =>
                    onOpenCertificate?.(selectedSubmission.id, {
                      ...selectedSubmission,
                      institution_name: cohort.institutionName,
                      reviewerName:
                        user?.full_name ||
                        'NSU Office of Sponsored Projects Administrator',
                    })
                  }
                  className="w-full py-2.5 px-4 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 border border-emerald-500/40 font-bold text-xs flex items-center justify-center gap-2 transition-all cursor-pointer"
                >
                  <FileCheck2 className="w-4 h-4" />
                  <span>Preview &amp; Export Compliance Certificate</span>
                </button>
              )}
              <div className="flex flex-col sm:flex-row gap-3">
              <button
                type="button"
                disabled={actionLoading || !faChecked || selectedSubmission.status === 'Draft'}
                onClick={() => handleDecision('Approved')}
                className="flex-1 py-2.5 px-4 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-xs flex items-center justify-center gap-2 transition-all disabled:opacity-45 disabled:cursor-not-allowed cursor-pointer"
              >
                <Check className="w-4 h-4" />
                <span>Approve for Agency Submission</span>
              </button>

              <button
                type="button"
                disabled={actionLoading || selectedSubmission.status === 'Draft'}
                onClick={() => handleDecision('Revision Required')}
                className="flex-1 py-2.5 px-4 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-xs flex items-center justify-center gap-2 transition-all disabled:opacity-45 disabled:cursor-not-allowed cursor-pointer"
              >
                <AlertTriangle className="w-4 h-4" />
                <span>Request Revisions</span>
              </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
