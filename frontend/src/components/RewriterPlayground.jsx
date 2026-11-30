import React, { useMemo, useState } from 'react';
import {
  Sparkles,
  CheckCircle2,
  Copy,
  Check,
  RefreshCw,
  Lock,
  Unlock,
  Scissors,
  ArrowRight,
  AlertCircle,
} from 'lucide-react';
import { API_BASE, extractErrorMessage } from '../apiConfig';

const INSTRUCTION_PRESETS = [
  'Strengthen Broader Impacts metrics for NSF 24-500',
  'Enhance scientific assertiveness and eliminate passive voice',
  'Add quantifiable K-12 STEM outreach benchmarks',
  'Clarify technical risk mitigation for experimental methodology',
];

const SECTION_OPTIONS = [
  { value: 'Abstract', label: 'Abstract / Project Summary' },
  { value: 'Specific Aims', label: 'Specific Aims' },
  { value: 'Methodology', label: 'Methodology & Work Plan' },
  { value: 'Broader Impacts', label: 'Broader Impacts & Outreach' },
  { value: 'Budget', label: 'Budget Justification' },
  { value: 'Data Management Plan', label: 'Data Management Plan' },
];

function countWords(text) {
  const trimmed = (text || '').trim();
  return trimmed ? trimmed.split(/\s+/).length : 0;
}

function detectInlineCitations(text) {
  if (!text) return [];
  const matches = text.match(/\[\d+(?:\s*[-–,]\s*\d+)*\]/g) || [];
  return Array.from(new Set(matches));
}

export default function RewriterPlayground({
  submissionId,
  token,
  onApplyRewrite,
}) {
  const [interactiveSection, setInteractiveSection] = useState('Broader Impacts');
  const [customDraft, setCustomDraft] = useState('');
  const [customInstruction, setCustomInstruction] = useState(INSTRUCTION_PRESETS[0]);
  const [trimPercent, setTrimPercent] = useState(15);
  const [lockCitations, setLockCitations] = useState(true);

  const [rewriteLoading, setRewriteLoading] = useState(false);
  const [rewriteResult, setRewriteResult] = useState(null);
  const [rewriteError, setRewriteError] = useState(null);

  const [applyLoading, setApplyLoading] = useState(false);
  const [applyError, setApplyError] = useState(null);
  const [appliedSuccess, setAppliedSuccess] = useState(false);

  const [copied, setCopied] = useState(false);

  const detectedCitations = useMemo(
    () => detectInlineCitations(customDraft),
    [customDraft]
  );

  const beforeWordCount = useMemo(() => countWords(customDraft), [customDraft]);
  const targetWordCount = useMemo(
    () => Math.max(0, Math.round(beforeWordCount * (1 - trimPercent / 100))),
    [beforeWordCount, trimPercent]
  );

  const afterWordCount = useMemo(
    () => (rewriteResult ? countWords(rewriteResult.rewritten_text) : null),
    [rewriteResult]
  );

  const wordDelta = useMemo(() => {
    if (afterWordCount === null) return null;
    const diff = afterWordCount - beforeWordCount;
    const pct =
      beforeWordCount > 0 ? Math.round((diff / beforeWordCount) * 100) : 0;
    return { diff, pct };
  }, [beforeWordCount, afterWordCount]);

  const missingLockedCitations = useMemo(() => {
    if (!rewriteResult || !lockCitations || detectedCitations.length === 0) {
      return [];
    }
    const output = rewriteResult.rewritten_text || '';
    return detectedCitations.filter((cit) => !output.includes(cit));
  }, [rewriteResult, lockCitations, detectedCitations]);

  const handleCopy = (text) => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2500);
  };

  const handleRequestRewrite = async (e) => {
    e.preventDefault();
    if (!customDraft.trim()) {
      setRewriteError('Please provide a paragraph excerpt to polish.');
      return;
    }

    setRewriteLoading(true);
    setRewriteError(null);
    setApplyError(null);
    setAppliedSuccess(false);

    const citationDirective =
      lockCitations && detectedCitations.length > 0
        ? ` Preserve all inline citations verbatim: ${detectedCitations.join(', ')}.`
        : '';
    const trimDirective = ` Target word trim: -${trimPercent}% (approx. ${targetWordCount} words).`;

    try {
      const response = await fetch(
        `${API_BASE}/api/v1/submissions/${submissionId}/ai-rewrite`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            section_name: interactiveSection,
            draft_text: customDraft,
            custom_instructions: `${customInstruction}.${trimDirective}${citationDirective}`,
            target_trim_percent: -trimPercent,
            lock_citations: lockCitations,
            locked_citations: lockCitations ? detectedCitations : [],
          }),
        }
      );

      const data = await response.json();
      if (!response.ok) {
        throw new Error(extractErrorMessage(data, 'Rewrite request failed.'));
      }
      setRewriteResult(data);
    } catch (err) {
      setRewriteError(err.message);
    } finally {
      setRewriteLoading(false);
    }
  };

  const handleAcceptAndApply = async () => {
    if (!rewriteResult?.rewritten_text || !submissionId) return;

    setApplyLoading(true);
    setApplyError(null);

    try {
      const response = await fetch(
        `${API_BASE}/api/v1/submissions/${submissionId}/apply-rewrite`,
        {
          method: 'PATCH',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            section_name: rewriteResult.section_name || interactiveSection,
            original_text: customDraft,
            rewritten_text: rewriteResult.rewritten_text,
            target_trim_percent: -trimPercent,
            lock_citations: lockCitations,
            locked_citations: lockCitations ? detectedCitations : [],
          }),
        }
      );

      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(
          extractErrorMessage(data, 'Failed to apply rewrite to draft.')
        );
      }

      setAppliedSuccess(true);
      if (onApplyRewrite) {
        onApplyRewrite(data, {
          sectionName: rewriteResult.section_name || interactiveSection,
          originalText: customDraft,
          rewrittenText: rewriteResult.rewritten_text,
          beforeWordCount,
          afterWordCount,
        });
      }
    } catch (err) {
      setApplyError(err.message);
    } finally {
      setApplyLoading(false);
    }
  };

  return (
    <div className="bg-navy-900 border border-navy-800 rounded-2xl p-6 md:p-8 backdrop-blur-xl">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-2">
        <div className="flex items-center gap-2">
          <Sparkles className="w-5 h-5 text-brand-400" />
          <h3 className="text-lg font-bold text-white">
            Interactive Grant Rewrite Playground
          </h3>
        </div>

        {/* Live Before/After Word Count Delta Pills */}
        <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono">
          <span className="px-2.5 py-1 rounded-full bg-[#070A12] border border-navy-800 text-slate-300">
            Before: <strong className="text-white">{beforeWordCount}w</strong>
          </span>
          <span className="px-2.5 py-1 rounded-full bg-[#070A12] border border-navy-800 text-slate-300">
            {afterWordCount !== null ? (
              <>
                After: <strong className="text-emerald-400">{afterWordCount}w</strong>
              </>
            ) : (
              <>
                Target: <strong className="text-brand-400">~{targetWordCount}w</strong>
              </>
            )}
          </span>
          {wordDelta && (
            <span
              className={`px-2.5 py-1 rounded-full border font-bold ${
                wordDelta.diff <= 0
                  ? 'bg-emerald-500/15 border-emerald-500/30 text-emerald-400'
                  : 'bg-amber-500/15 border-amber-500/30 text-amber-400'
              }`}
            >
              Delta: {wordDelta.diff > 0 ? `+${wordDelta.diff}` : wordDelta.diff}w (
              {wordDelta.pct > 0 ? `+${wordDelta.pct}` : wordDelta.pct}%)
            </span>
          )}
        </div>
      </div>

      <p className="text-xs text-slate-400 mb-6">
        Paste any paragraph from your proposal draft, calibrate trim targets and citation locks, and apply the polished revision directly to your scored draft.
      </p>

      {rewriteError && (
        <div className="mb-4 p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-300 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 text-red-400 shrink-0" />
          <span>{rewriteError}</span>
        </div>
      )}

      <form onSubmit={handleRequestRewrite} className="space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">
              Target Proposal Section
            </label>
            <select
              value={interactiveSection}
              onChange={(e) => setInteractiveSection(e.target.value)}
              className="w-full bg-navy-950 border border-navy-800 rounded-xl px-4 py-2 text-xs text-white focus:outline-none focus:border-brand-500"
            >
              {SECTION_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5">
              Rhetorical Instruction Preset
            </label>
            <select
              value={customInstruction}
              onChange={(e) => setCustomInstruction(e.target.value)}
              className="w-full bg-navy-950 border border-navy-800 rounded-xl px-4 py-2 text-xs text-white focus:outline-none focus:border-brand-500"
            >
              {INSTRUCTION_PRESETS.map((preset, idx) => (
                <option key={idx} value={preset}>
                  {preset}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Target Word Trim % Slider & Lock Inline Citations Controls */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 p-4 rounded-xl bg-[#070A12] border border-navy-800">
          {/* Target Word Trim % Slider (-5% to -30%) */}
          <div>
            <div className="flex items-center justify-between text-xs mb-2">
              <label
                htmlFor="target-word-trim-slider"
                className="font-semibold text-slate-200 flex items-center gap-1.5"
              >
                <Scissors className="w-3.5 h-3.5 text-brand-400" />
                <span>Target Word Trim %</span>
              </label>
              <span className="font-mono font-bold text-brand-400 bg-brand-500/10 border border-brand-500/30 px-2 py-0.5 rounded-md">
                -{trimPercent}%
              </span>
            </div>
            <input
              id="target-word-trim-slider"
              type="range"
              min={5}
              max={30}
              step={1}
              value={trimPercent}
              onChange={(e) => setTrimPercent(Number(e.target.value))}
              className="w-full accent-[#F97316] cursor-pointer"
            />
            <div className="flex justify-between text-[10px] font-mono text-slate-500 mt-1">
              <span>-5% (Light)</span>
              <span>-15% (Balanced)</span>
              <span>-30% (Aggressive)</span>
            </div>
          </div>

          {/* Lock Inline Citations Toggle Badge */}
          <div className="flex flex-col justify-between">
            <div className="flex items-center justify-between gap-2 mb-2">
              <span className="text-xs font-semibold text-slate-200">
                Citation Protection
              </span>
              <button
                type="button"
                aria-pressed={lockCitations}
                onClick={() => setLockCitations((prev) => !prev)}
                className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full border text-xs font-semibold transition-all cursor-pointer ${
                  lockCitations
                    ? 'bg-brand-500/15 border-brand-500/40 text-brand-300'
                    : 'bg-navy-900 border-navy-700 text-slate-400 hover:text-slate-200'
                }`}
              >
                {lockCitations ? (
                  <Lock className="w-3.5 h-3.5 text-brand-400" />
                ) : (
                  <Unlock className="w-3.5 h-3.5 text-slate-400" />
                )}
                <span>Lock Inline Citations</span>
                <span className="font-mono text-[10px] px-1.5 py-0.2 rounded bg-navy-950/80 text-slate-200">
                  {detectedCitations.length}
                </span>
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-1.5 min-h-[28px]">
              {detectedCitations.length > 0 ? (
                detectedCitations.map((cit) => (
                  <span
                    key={cit}
                    className={`px-2 py-0.5 rounded-md text-[11px] font-mono border ${
                      lockCitations
                        ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                        : 'bg-navy-900 border-navy-700 text-slate-400'
                    }`}
                  >
                    {cit}
                  </span>
                ))
              ) : (
                <span className="text-[11px] text-slate-500">
                  No inline citations detected (e.g. [1], [2]) in draft excerpt.
                </span>
              )}
            </div>
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-300 mb-1.5">
            Draft Paragraph Excerpt
          </label>
          <textarea
            rows={4}
            value={customDraft}
            onChange={(e) => {
              setCustomDraft(e.target.value);
              if (appliedSuccess) setAppliedSuccess(false);
            }}
            placeholder="e.g., We plan to recruit undergraduate students [1] and present our research at international conferences [2] to broaden our impact."
            className="w-full bg-navy-950 border border-navy-800 rounded-xl p-3.5 text-xs text-white focus:outline-none focus:border-brand-500 transition-colors"
          />
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={rewriteLoading}
            className="px-5 py-2.5 rounded-xl bg-brand-500 hover:bg-brand-400 text-slate-950 font-bold text-xs flex items-center gap-2 shadow-lg shadow-brand-500/20 disabled:opacity-50 cursor-pointer transition-all"
          >
            {rewriteLoading ? (
              <>
                <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                Generating Gemini Revision...
              </>
            ) : (
              <>
                <Sparkles className="w-3.5 h-3.5" />
                Execute Gemini Section Rewrite
              </>
            )}
          </button>
        </div>
      </form>

      {/* Live Rewrite Output Display */}
      {rewriteResult && (
        <div className="mt-6 pt-6 border-t border-navy-800 space-y-4">
          <div className="bg-emerald-950/30 border border-emerald-900/50 rounded-xl p-5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-bold text-emerald-400 uppercase tracking-wider flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                  Rewritten Paragraph ({rewriteResult.section_name})
                </span>

                {/* Before / After / Delta Pill inside result */}
                {wordDelta && (
                  <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-[#070A12] border border-emerald-500/30 text-emerald-300">
                    {beforeWordCount}w <ArrowRight className="w-3 h-3 inline mx-0.5" /> {afterWordCount}w (
                    {wordDelta.pct > 0 ? `+${wordDelta.pct}` : wordDelta.pct}%)
                  </span>
                )}
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => handleCopy(rewriteResult.rewritten_text)}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-300 bg-emerald-500/10 hover:bg-emerald-500/20 px-3 py-1.5 rounded-lg border border-emerald-500/30 transition-all cursor-pointer"
                >
                  {copied ? (
                    <>
                      <Check className="w-3.5 h-3.5" />
                      Copied!
                    </>
                  ) : (
                    <>
                      <Copy className="w-3.5 h-3.5" />
                      Copy to Manuscript
                    </>
                  )}
                </button>

                <button
                  type="button"
                  disabled={applyLoading || appliedSuccess}
                  onClick={handleAcceptAndApply}
                  className={`inline-flex items-center gap-1.5 text-xs font-bold px-3.5 py-1.5 rounded-lg transition-all cursor-pointer disabled:opacity-60 ${
                    appliedSuccess
                      ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                      : 'bg-brand-500 hover:bg-brand-400 text-slate-950 shadow-md shadow-brand-500/20'
                  }`}
                >
                  {applyLoading ? (
                    <>
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                      Applying...
                    </>
                  ) : appliedSuccess ? (
                    <>
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      Applied to Draft
                    </>
                  ) : (
                    <>
                      <Check className="w-3.5 h-3.5" />
                      Accept &amp; Apply to Draft
                    </>
                  )}
                </button>
              </div>
            </div>

            {lockCitations && detectedCitations.length > 0 && (
              <div className="mb-3 text-[11px] flex items-center gap-2">
                <Lock className="w-3.5 h-3.5 text-brand-400 shrink-0" />
                {missingLockedCitations.length === 0 ? (
                  <span className="text-emerald-300">
                    All {detectedCitations.length} locked inline citations preserved ({detectedCitations.join(', ')}).
                  </span>
                ) : (
                  <span className="text-amber-300">
                    Warning: Missing locked citations in generated output: {missingLockedCitations.join(', ')}.
                  </span>
                )}
              </div>
            )}

            {applyError && (
              <div className="mb-3 p-2.5 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-300">
                {applyError}
              </div>
            )}

            <p className="text-xs text-emerald-100 leading-relaxed font-sans bg-navy-950/60 p-4 rounded-xl border border-emerald-900/30">
              "{rewriteResult.rewritten_text}"
            </p>

            {/* Key Improvements Bullet Points */}
            {rewriteResult.key_improvements?.length > 0 && (
              <div className="mt-4 pt-3 border-t border-emerald-900/30">
                <span className="text-[11px] font-bold text-slate-300 uppercase tracking-wider block mb-1.5">
                  Strategic Improvements Implemented:
                </span>
                <ul className="space-y-1">
                  {rewriteResult.key_improvements.map((imp, idx) => (
                    <li key={idx} className="text-xs text-slate-300 flex items-start gap-2">
                      <span className="text-emerald-400 font-bold shrink-0">•</span>
                      <span>{imp}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
