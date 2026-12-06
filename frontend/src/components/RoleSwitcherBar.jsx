import React, { useState } from 'react';
import {
  Award,
  ChevronDown,
  ChevronUp,
  FlaskConical,
  Loader2,
  ShieldCheck,
  Sparkles,
  UserCheck,
  Building2,
} from 'lucide-react';
import { API_BASE } from '../apiConfig';

const DEMO_PERSONAS = [
  {
    role: 'RESEARCHER',
    label: 'Researcher',
    shortLabel: 'RESEARCHER',
    name: 'Dr. Tariq Rahman',
    email: 'dr.rahman@northsouth.edu',
    institution: 'North South University — Office of Sponsored Projects',
    department: 'Electrical & Computer Engineering',
    targetView: 'portal',
    icon: FlaskConical,
    accentClass:
      'border-sky-500/40 bg-sky-500/15 text-sky-300 hover:bg-sky-500/25',
    activeClass:
      'border-sky-400 bg-sky-500 text-slate-950 shadow-md shadow-sky-500/25',
  },
  {
    role: 'INSTITUTION_ADMIN',
    label: 'Institution OSP',
    shortLabel: 'INSTITUTION_ADMIN',
    name: 'NSU OSP Officer',
    email: 'osp@grantlens.dev',
    institution: 'North South University — Office of Sponsored Projects',
    department: 'Office of Sponsored Projects',
    targetView: 'institution',
    icon: Building2,
    accentClass:
      'border-amber-500/40 bg-amber-500/15 text-amber-300 hover:bg-amber-500/25',
    activeClass:
      'border-brand-400 bg-brand-500 text-slate-950 shadow-md shadow-brand-500/25',
  },
  {
    role: 'SUPER_ADMIN',
    label: 'Super Admin',
    shortLabel: 'SUPER_ADMIN',
    name: 'Prof. Hasin Anzum Inan',
    email: 'superadmin@grantlens.dev',
    institution: 'North South University — Office of Sponsored Projects',
    department: 'GrantLens Platform Governance',
    targetView: 'admin',
    icon: ShieldCheck,
    accentClass:
      'border-purple-500/40 bg-purple-500/15 text-purple-300 hover:bg-purple-500/25',
    activeClass:
      'border-purple-400 bg-purple-500 text-slate-950 shadow-md shadow-purple-500/25',
  },
];

const COLLAPSE_STORAGE_KEY = 'grantlens_demo_bar_collapsed';

export default function RoleSwitcherBar({
  currentUser,
  currentView,
  onSessionSwitch,
  onPreviewCertificate,
}) {
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return sessionStorage.getItem(COLLAPSE_STORAGE_KEY) === 'true';
    } catch {
      return false;
    }
  });

  const [switchingRole, setSwitchingRole] = useState(null);
  const [sessionMode, setSessionMode] = useState('ready');
  const [showcaseSubmissionId, setShowcaseSubmissionId] = useState(null);

  const activeRole = String(currentUser?.role || '').trim().toUpperCase();

  const toggleCollapsed = () => {
    const next = !collapsed;
    setCollapsed(next);
    try {
      sessionStorage.setItem(COLLAPSE_STORAGE_KEY, String(next));
    } catch {
      // Ignore storage errors in restricted environments
    }
  };

  const handleSwitchRole = async (persona) => {
    setSwitchingRole(persona.role);
    try {
      let userObj = null;
      let accessToken = null;
      let targetView = persona.targetView;
      let showcaseId = showcaseSubmissionId;

      try {
        const res = await fetch(`${API_BASE}/api/v1/auth/demo-session`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ role: persona.role }),
        });

        if (res.ok) {
          const data = await res.json();
          userObj = data.user;
          accessToken = data.access_token;
          targetView = data.recommended_view || persona.targetView;
          showcaseId = data.showcase_submission_id || showcaseId;
          setSessionMode('live');
        } else if (res.status === 404 || res.status === 405) {
          throw new Error('demo-session-unavailable');
        } else {
          throw new Error('demo-session-failed');
        }
      } catch {
        // Offline / preview fallback so live defense switching never stalls
        userObj = {
          id: `demo-${persona.role.toLowerCase()}`,
          email: persona.email,
          full_name: persona.name,
          institution: persona.institution,
          department: persona.department,
          role: persona.role,
        };
        accessToken = `demo-offline-token-${persona.role.toLowerCase()}`;
        setSessionMode('offline');
      }

      try {
        localStorage.setItem('grantlens_token', accessToken);
        localStorage.setItem('grantlens_user', JSON.stringify(userObj));
      } catch {
        // Ignore storage errors
      }

      if (showcaseId) {
        setShowcaseSubmissionId(showcaseId);
      }

      onSessionSwitch?.(userObj, accessToken, targetView, showcaseId);
    } finally {
      setSwitchingRole(null);
    }
  };

  if (collapsed) {
    return (
      <div className="bg-[#050810] border-b border-brand-500/25 px-4 py-1.5 flex items-center justify-between text-xs z-[60]">
        <div className="flex items-center gap-2 text-slate-300">
          <Sparkles className="w-3.5 h-3.5 text-brand-400" />
          <span className="font-bold text-brand-400 uppercase tracking-wider text-[11px]">
            Capstone Demo Bar
          </span>
          {currentUser && (
            <span className="px-2 py-0.5 rounded-full bg-navy-800 border border-navy-700 font-mono text-[10px] text-slate-200">
              {activeRole || 'RESEARCHER'} • {currentUser.full_name}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onPreviewCertificate?.(showcaseSubmissionId)}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 border border-emerald-500/35 font-semibold text-[11px] cursor-pointer"
          >
            <Award className="w-3 h-3" />
            <span>Official Certificate</span>
          </button>
          <button
            type="button"
            onClick={toggleCollapsed}
            aria-label="Expand Capstone Demo Bar"
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-navy-800 hover:bg-navy-700 text-slate-200 border border-navy-700 font-semibold text-[11px] cursor-pointer"
          >
            <span>Expand</span>
            <ChevronDown className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    );
  }

  return (
    <div
      className="bg-gradient-to-r from-[#070A12] via-[#0B1222] to-[#070A12] border-b border-brand-500/30 px-4 sm:px-6 py-2 text-xs z-[60]"
      role="region"
      aria-label="Capstone Defense Role Switcher"
    >
      <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-3">
        {/* Left: Defense Mode Title + Current Session */}
        <div className="flex items-center gap-2.5 flex-wrap">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-brand-500/15 border border-brand-500/40 text-brand-400 font-bold tracking-wider uppercase text-[10px]">
            <Sparkles className="w-3 h-3" />
            CSE299 Defense Switcher
          </span>

          {currentUser ? (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-navy-900 border border-navy-700 text-slate-200">
              <UserCheck className="w-3.5 h-3.5 text-emerald-400" />
              <span className="font-semibold text-white">{currentUser.full_name}</span>
              <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-navy-800 text-brand-300 border border-navy-700">
                {activeRole || 'RESEARCHER'}
              </span>
              <span className="text-[10px] text-slate-400 hidden sm:inline">
                ({currentView})
              </span>
            </span>
          ) : (
            <span className="text-slate-400 text-[11px]">
              Select a pre-seeded persona for instant RBAC switching:
            </span>
          )}

          {sessionMode !== 'ready' && (
            <span
              className={`text-[10px] font-mono px-2 py-0.5 rounded-full border ${
                sessionMode === 'live'
                  ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30'
                  : 'bg-amber-500/10 text-amber-300 border-amber-500/30'
              }`}
            >
              {sessionMode === 'live' ? 'LIVE JWT' : 'LOCAL DEMO'}
            </span>
          )}
        </div>

        {/* Right: Role Switch Buttons + Official Certificate + Collapse */}
        <div className="flex items-center gap-2 flex-wrap">
          {DEMO_PERSONAS.map((persona) => {
            const Icon = persona.icon;
            const isActive = activeRole === persona.role;
            const isLoading = switchingRole === persona.role;
            return (
              <button
                key={persona.role}
                type="button"
                disabled={Boolean(switchingRole)}
                onClick={() => handleSwitchRole(persona)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border font-bold text-[11px] transition-all cursor-pointer disabled:opacity-60 ${
                  isActive ? persona.activeClass : persona.accentClass
                }`}
                title={`Switch instantly to ${persona.name} (${persona.role})`}
              >
                {isLoading ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Icon className="w-3.5 h-3.5" />
                )}
                <span>{persona.shortLabel}</span>
              </button>
            );
          })}

          <div className="h-5 w-px bg-navy-700 mx-0.5 hidden sm:block" />

          <button
            type="button"
            onClick={() => onPreviewCertificate?.(showcaseSubmissionId)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 border border-emerald-500/40 font-bold text-[11px] transition-all cursor-pointer"
          >
            <Award className="w-3.5 h-3.5" />
            <span>Official Certificate</span>
          </button>

          <button
            type="button"
            onClick={toggleCollapsed}
            aria-label="Collapse Capstone Demo Bar"
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-navy-800 hover:bg-navy-700 text-slate-300 border border-navy-700 text-[11px] font-semibold cursor-pointer"
          >
            <ChevronUp className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Collapse</span>
          </button>
        </div>
      </div>
    </div>
  );
}
