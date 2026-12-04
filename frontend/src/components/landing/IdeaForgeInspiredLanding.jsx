import React from 'react';
import {
  ArrowRight,
  Award,
  BookOpenCheck,
  Building2,
  CheckCircle2,
  Columns2,
  FileCheck2,
  FileSearch,
  GraduationCap,
  Lock,
  MessageSquareText,
  Scale,
  Send,
  ShieldCheck,
  Sparkles,
  UploadCloud,
} from 'lucide-react';
import editorialHeroImg from '../../assets/grantlens-editorial-hero.png';

const VALUE_METRICS = [
  {
    value: '0–100',
    label: 'CALIBRATED SECTION SCORING',
  },
  {
    value: '$0.00',
    label: 'BUDGET VARIANCE VERIFICATION',
  },
  {
    value: 'RAG',
    label: 'SOLICITATION KNOWLEDGE LAYER',
  },
];

const CORE_SYSTEM_CARDS = [
  {
    title: 'Formatting & Geometry',
    description:
      'Verify page limits, margin bounds, font thresholds, and mandatory headings before desk-screening.',
    icon: FileCheck2,
  },
  {
    title: 'Solicitation Q&A',
    description:
      'Query official agency guidelines with grounded answers and traceable page citations.',
    icon: MessageSquareText,
  },
  {
    title: 'Budget Reconciliation',
    description:
      'Cross-check tabular line items against narrative justifications down to exact dollar figures.',
    icon: Scale,
  },
  {
    title: 'Citation-Locked Rewriter',
    description:
      'Tighten prose and remediate rubric gaps while preserving every inline citation and metric.',
    icon: Sparkles,
  },
];

const RESEARCHER_WORKFLOW_STEPS = [
  {
    title: 'Upload Call & Draft',
    description: 'Pair official agency guidelines with your proposal manuscript.',
    icon: UploadCloud,
  },
  {
    title: 'Compliance Rule Check',
    description: 'Detect margin, font, and structural infractions early.',
    icon: ShieldCheck,
  },
  {
    title: 'Section Rubric Score',
    description: 'Receive calibrated 0–100 feedback across every required section.',
    icon: FileSearch,
  },
  {
    title: 'Budget Variance Check',
    description: 'Confirm $0.00 delta between tabular sheets and narrative prose.',
    icon: Scale,
  },
  {
    title: 'Citation-Locked Polish',
    description: 'Refine narrative clarity with locked references and metrics.',
    icon: Lock,
  },
  {
    title: 'Submit to University OSP',
    description: 'Route a verified package for formal institutional sign-off.',
    icon: Send,
  },
];

const OSP_WORKFLOW_STEPS = [
  {
    title: 'Tenant Review Queue',
    description: 'Manage submissions scoped strictly to your institution.',
    icon: Building2,
  },
  {
    title: 'Executive Risk Brief',
    description: 'Review automated compliance and rubric readiness summaries.',
    icon: BookOpenCheck,
  },
  {
    title: 'F&A Rate Verification',
    description: 'Validate proposed indirect cost rates against university caps.',
    icon: CheckCircle2,
  },
  {
    title: 'Split-Screen Auditor',
    description: 'Inspect manuscript claims alongside agency solicitation citations.',
    icon: Columns2,
  },
  {
    title: 'Approve or Request Edits',
    description: 'Issue formal OSP clearance or structured revision directives.',
    icon: FileCheck2,
  },
  {
    title: 'Compliance Certificate',
    description: 'Export a print-ready SHA-256 verified institutional dossier.',
    icon: Award,
  },
];

export default function IdeaForgeInspiredLanding({
  activeRole,
  onStartPrimary,
  onSelectRolePortal,
}) {
  const isSignedIn = Boolean(activeRole);

  return (
    <main className="flex-1 bg-[#070A12] text-slate-100">
      {/* ===================================================================
          1. FULL-BLEED EDITORIAL HERO
          =================================================================== */}
      <section className="relative min-h-[86svh] flex items-center overflow-hidden border-b border-slate-800/80">
        <img
          src={editorialHeroImg}
          alt="University researchers reviewing grant compliance dossiers in a research library"
          className="absolute inset-0 w-full h-full object-cover object-center"
        />

        {/* Directional dark editorial scrim for high contrast on left copy */}
        <div
          className="absolute inset-0"
          style={{
            background:
              'linear-gradient(90deg, rgba(7,10,18,0.96) 0%, rgba(7,10,18,0.85) 45%, rgba(7,10,18,0.44) 76%, rgba(7,10,18,0.24) 100%)',
          }}
        />
        <div className="absolute inset-x-0 bottom-0 h-28 bg-gradient-to-t from-[#070A12] to-transparent" />

        <div className="relative z-10 w-full max-w-7xl mx-auto px-5 sm:px-8 py-20 sm:py-24">
          <div className="max-w-3xl">
            <div className="inline-flex items-center gap-2 rounded-md border border-white/15 bg-white/10 px-3.5 py-2 text-xs sm:text-sm font-medium text-brand-200 backdrop-blur-md mb-6">
              <BookOpenCheck className="w-4 h-4 text-brand-400 shrink-0" />
              <span>Pre-submission intelligence for research grants</span>
            </div>

            <h1 className="text-5xl sm:text-6xl lg:text-7xl font-extrabold tracking-tight leading-[1.03] text-white mb-6">
              Grant<span className="text-brand-400">Lens</span>
            </h1>

            <p className="max-w-2xl text-base sm:text-xl leading-relaxed text-slate-200/90 mb-9">
              Validate solicitation formatting, reconcile budgets to zero variance,
              strengthen narrative rigor with citation-locked AI, and streamline
              institutional OSP sign-off in one unified workspace.
            </p>

            <div className="flex flex-wrap items-center gap-3.5">
              <a
                href="#workflow"
                className="inline-flex items-center gap-2 h-12 px-6 rounded-md bg-brand-500 hover:bg-brand-400 text-slate-950 font-bold text-sm sm:text-base transition-all shadow-lg shadow-brand-500/25"
              >
                <span>Explore Workflow</span>
                <ArrowRight className="w-4 h-4" />
              </a>

              <button
                type="button"
                onClick={onStartPrimary}
                className="inline-flex items-center gap-2 h-12 px-6 rounded-md border border-white/20 bg-white/10 hover:bg-white/15 text-white font-semibold text-sm sm:text-base backdrop-blur-md transition-all cursor-pointer"
              >
                <GraduationCap className="w-4 h-4 text-brand-300" />
                <span>{isSignedIn ? 'Open My Workspace' : 'Start as Researcher'}</span>
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* ===================================================================
          2. 3-COLUMN CAPABILITY VALUE STRIP
          =================================================================== */}
      <section id="platform" className="border-b border-slate-800/80 bg-[#0B0F19]">
        <div className="max-w-7xl mx-auto px-5 sm:px-8 grid grid-cols-1 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-slate-800/80">
          {VALUE_METRICS.map((item) => (
            <div key={item.label} className="py-7 sm:px-6 first:sm:pl-0 last:sm:pr-0">
              <div className="text-3xl font-extrabold tracking-tight text-brand-400 font-mono">
                {item.value}
              </div>
              <div className="mt-1.5 text-xs sm:text-sm font-medium uppercase tracking-[0.08em] text-slate-400">
                {item.label}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* ===================================================================
          3. CORE SYSTEM (ASYMMETRIC HEADER + 4-CARD GRID)
          =================================================================== */}
      <section id="workflow" className="py-20 bg-[#070A12]">
        <div className="max-w-7xl mx-auto px-5 sm:px-8">
          <div className="grid grid-cols-1 lg:grid-cols-[0.85fr_1.15fr] gap-6 items-end mb-10">
            <div>
              <span className="text-xs font-bold uppercase tracking-[0.14em] text-brand-400">
                CORE SYSTEM
              </span>
              <h2 className="mt-2 text-3xl sm:text-4xl font-extrabold tracking-tight text-white leading-tight">
                Built around the real grant compliance lifecycle.
              </h2>
            </div>
            <p className="text-sm sm:text-base text-slate-400 leading-relaxed max-w-2xl">
              Every check maps directly to sponsor desk-screening requirements—combining
              layout verification, financial reconciliation, calibrated section rubrics,
              and institutional review before submission.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            {CORE_SYSTEM_CARDS.map((card) => {
              const Icon = card.icon;
              return (
                <article
                  key={card.title}
                  className="rounded-lg border border-slate-800 bg-[#0B0F19] p-6 hover:border-brand-500/45 transition-colors shadow-sm"
                >
                  <div className="w-11 h-11 rounded-md bg-brand-500/12 border border-brand-500/25 flex items-center justify-center text-brand-400 mb-4">
                    <Icon className="w-5 h-5" />
                  </div>
                  <h3 className="text-base font-bold text-white mb-2">
                    {card.title}
                  </h3>
                  <p className="text-sm text-slate-400 leading-relaxed">
                    {card.description}
                  </p>
                </article>
              );
            })}
          </div>
        </div>
      </section>

      {/* ===================================================================
          4. PORTAL ACCESS ROLE SWITCHER ("I am a")
          =================================================================== */}
      <section
        id="portals"
        className="py-20 bg-[#0E1525] border-y border-slate-800/80"
      >
        <div className="max-w-7xl mx-auto px-5 sm:px-8">
          <div className="mb-8">
            <span className="text-xs font-bold uppercase tracking-[0.14em] text-brand-300">
              PORTAL ACCESS
            </span>
            <h2 className="mt-2 text-3xl sm:text-4xl font-extrabold tracking-tight text-white">
              I am a
            </h2>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <button
              type="button"
              onClick={() => onSelectRolePortal('RESEARCHER')}
              className="group text-left rounded-lg border border-white/12 bg-white/[0.05] hover:border-brand-500 hover:bg-white/[0.09] p-6 transition-all cursor-pointer"
            >
              <div className="flex items-start justify-between gap-4">
                <div className="flex items-start gap-4">
                  <div className="w-11 h-11 rounded-md bg-brand-500 text-slate-950 flex items-center justify-center shrink-0 shadow-md shadow-brand-500/25">
                    <GraduationCap className="w-5 h-5" />
                  </div>
                  <div>
                    <h3 className="text-lg font-bold text-white group-hover:text-brand-300 transition-colors">
                      Principal Investigator / Researcher
                    </h3>
                    <p className="mt-1 text-sm text-slate-300">
                      Continue to sign in and open the Researcher Audit Workspace.
                    </p>
                  </div>
                </div>
                <ArrowRight className="w-5 h-5 text-slate-400 group-hover:text-brand-400 group-hover:translate-x-0.5 transition-all shrink-0 mt-1" />
              </div>
            </button>

            <button
              type="button"
              onClick={() => onSelectRolePortal('INSTITUTION_ADMIN')}
              className="group text-left rounded-lg border border-white/12 bg-white/[0.05] hover:border-emerald-400 hover:bg-white/[0.09] p-6 transition-all cursor-pointer"
            >
              <div className="flex items-start justify-between gap-4">
                <div className="flex items-start gap-4">
                  <div className="w-11 h-11 rounded-md bg-emerald-400 text-slate-950 flex items-center justify-center shrink-0 shadow-md shadow-emerald-500/20">
                    <Building2 className="w-5 h-5" />
                  </div>
                  <div>
                    <h3 className="text-lg font-bold text-white group-hover:text-emerald-300 transition-colors">
                      Institutional OSP Officer
                    </h3>
                    <p className="mt-1 text-sm text-slate-300">
                      Continue to sign in and open the University Sponsored Projects Portal.
                    </p>
                  </div>
                </div>
                <ArrowRight className="w-5 h-5 text-slate-400 group-hover:text-emerald-400 group-hover:translate-x-0.5 transition-all shrink-0 mt-1" />
              </div>
            </button>
          </div>
        </div>
      </section>

      {/* ===================================================================
          5. DUAL ROLE WORKFLOW GRIDS
          =================================================================== */}
      <section className="py-20 bg-[#070A12]">
        <div className="max-w-7xl mx-auto px-5 sm:px-8 space-y-16">
          {/* Researcher Workflow */}
          <div className="grid grid-cols-1 lg:grid-cols-[0.72fr_1.28fr] gap-8 items-start">
            <div>
              <span className="text-xs font-bold uppercase tracking-[0.14em] text-brand-400">
                RESEARCHER WORKFLOW
              </span>
              <h2 className="mt-2 text-2xl sm:text-3xl font-extrabold text-white leading-tight">
                Researcher proposal workflow
              </h2>
              <p className="mt-3 text-sm text-slate-400 leading-relaxed">
                Everything a Principal Investigator needs before and after drafting a
                sponsored research proposal.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
              {RESEARCHER_WORKFLOW_STEPS.map((step) => {
                const Icon = step.icon;
                return (
                  <button
                    key={step.title}
                    type="button"
                    onClick={() => onSelectRolePortal('RESEARCHER')}
                    className="text-left min-h-[132px] rounded-md border border-slate-800 bg-[#0B0F19] hover:border-brand-500/60 hover:bg-[#10182A] p-4 transition-all cursor-pointer flex flex-col justify-between"
                  >
                    <div className="w-10 h-10 rounded-md bg-navy-900 border border-slate-800 text-brand-400 flex items-center justify-center mb-3">
                      <Icon className="w-4 h-4" />
                    </div>
                    <div>
                      <h3 className="text-sm font-bold text-white">{step.title}</h3>
                      <p className="mt-1 text-xs text-slate-400 leading-relaxed">
                        {step.description}
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* OSP Review Workflow */}
          <div className="grid grid-cols-1 lg:grid-cols-[0.72fr_1.28fr] gap-8 items-start pt-12 border-t border-slate-800/80">
            <div>
              <span className="text-xs font-bold uppercase tracking-[0.14em] text-emerald-400">
                OSP REVIEW WORKFLOW
              </span>
              <h2 className="mt-2 text-2xl sm:text-3xl font-extrabold text-white leading-tight">
                Institutional review workflow
              </h2>
              <p className="mt-3 text-sm text-slate-400 leading-relaxed">
                Structured tenant-isolated verification tools for University Office of
                Sponsored Projects reviewers.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
              {OSP_WORKFLOW_STEPS.map((step) => {
                const Icon = step.icon;
                return (
                  <button
                    key={step.title}
                    type="button"
                    onClick={() => onSelectRolePortal('INSTITUTION_ADMIN')}
                    className="text-left min-h-[132px] rounded-md border border-slate-800 bg-[#0B0F19] hover:border-emerald-400/60 hover:bg-[#10182A] p-4 transition-all cursor-pointer flex flex-col justify-between"
                  >
                    <div className="w-10 h-10 rounded-md bg-navy-900 border border-slate-800 text-emerald-400 flex items-center justify-center mb-3">
                      <Icon className="w-4 h-4" />
                    </div>
                    <div>
                      <h3 className="text-sm font-bold text-white">{step.title}</h3>
                      <p className="mt-1 text-xs text-slate-400 leading-relaxed">
                        {step.description}
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </section>

      {/* ===================================================================
          6. MINIMALIST CLOSING MISSION CTA
          =================================================================== */}
      <section className="border-t border-slate-800/80 bg-[#0B0F19] py-20 px-5 sm:px-8 text-center">
        <div className="max-w-3xl mx-auto">
          <h2 className="text-4xl sm:text-5xl lg:text-6xl font-extrabold tracking-tight text-brand-400 mb-4">
            Submit With Confidence
          </h2>
          <p className="text-base sm:text-lg text-slate-200 max-w-2xl mx-auto mb-8">
            Eliminate preventable formatting, budget, and rubric deficiencies before your
            proposal reaches the review panel.
          </p>
          <button
            type="button"
            onClick={onStartPrimary}
            className="inline-flex items-center gap-2 px-7 py-3.5 rounded-full bg-brand-500 hover:bg-brand-400 text-slate-950 font-bold text-sm sm:text-base shadow-lg shadow-brand-500/25 transition-all cursor-pointer"
          >
            <span>{isSignedIn ? 'Open My Workspace' : 'Get Started with GrantLens'}</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </section>
    </main>
  );
}
