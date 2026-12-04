/**
 * =============================================================================
 * GrantLens Frontend - Master Application Component (src/App.jsx)
 * =============================================================================
 * Project: GrantLens - AI Grant Auditing & Evaluation Platform
 * Scope: Week 2 Milestone - Full Stack Auth, Dual PDF Ingestion & Compliance Engine
 * =============================================================================
 */

import React, { useState, useEffect, useCallback, useRef } from 'react';

// Lucide React SVG Icons
import {
  ArrowRight,
  Columns2,
  LogIn,
  ShieldCheck,
  UserCheck,
} from 'lucide-react';

import { API_BASE } from './apiConfig';
import AuthPortal from './components/portal/AuthPortal';
import SubmissionPortal from './components/portal/SubmissionPortal';
import InstitutionPortal from './components/InstitutionPortal';
import SplitScreenAuditor from './components/SplitScreenAuditor';
import AdminPortal from './components/AdminPortal';
import CapstoneDemoBar from './components/CapstoneDemoBar';
import CertificatePreviewModal from './components/CertificatePreviewModal';
import IdeaForgeInspiredLanding from './components/landing/IdeaForgeInspiredLanding';

function normalizeRole(user, token) {
  if (!user || !token) return '';
  return String(user.role || 'RESEARCHER').trim().toUpperCase();
}

function getRoleHomeView(user, token) {
  const role = normalizeRole(user, token);
  if (role === 'SUPER_ADMIN') return 'admin';
  if (role === 'INSTITUTION_ADMIN') return 'institution';
  if (role === 'RESEARCHER') return 'portal';
  return 'landing';
}

function isViewAllowed(view, user, token) {
  if (view === 'landing' || view === 'auth') return true;
  const role = normalizeRole(user, token);
  if (!role) return false;
  if (role === 'RESEARCHER') return view === 'portal';
  if (role === 'INSTITUTION_ADMIN') return view === 'institution' || view === 'auditor';
  if (role === 'SUPER_ADMIN') return view === 'admin';
  return false;
}

function getPathForView(view) {
  if (view === 'institution') return '/institution';
  if (view === 'admin') return '/admin';
  return '/';
}

function App() {
  // Authenticated user state
  const [currentUser, setCurrentUser] = useState(() => {
    try {
      const saved = localStorage.getItem('grantlens_user');
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });

  const [authToken, setAuthToken] = useState(() => {
    return localStorage.getItem('grantlens_token') || null;
  });

  const [showDemoBar, setShowDemoBar] = useState(() => {
    if (typeof window === 'undefined') return false;
    const demoParam = new URLSearchParams(window.location.search).get('demo');
    return demoParam === '1' || demoParam === 'true';
  });

  // Navigation / View state: 'landing' | 'auth' | 'portal' | 'institution' | 'auditor' | 'admin'
  const [currentView, setCurrentView] = useState(() => {
    if (typeof window === 'undefined') return 'landing';
    const path = window.location.pathname;
    const requested =
      path === '/institution' ? 'institution' : path === '/admin' ? 'admin' : 'landing';
    if (isViewAllowed(requested, currentUser, authToken)) {
      return requested;
    }
    const fallbackView = getRoleHomeView(currentUser, authToken);
    const fallbackPath = getPathForView(fallbackView);
    if (window.location.pathname !== fallbackPath) {
      window.history.replaceState({}, '', fallbackPath);
    }
    return fallbackView;
  });

  const userRef = useRef(currentUser);
  const tokenRef = useRef(authToken);

  useEffect(() => {
    userRef.current = currentUser;
    tokenRef.current = authToken;
  }, [currentUser, authToken]);

  const navigateTo = useCallback((view, opts = {}) => {
    const checkUser = opts.user !== undefined ? opts.user : userRef.current;
    const checkToken = opts.token !== undefined ? opts.token : tokenRef.current;
    const resolvedView = isViewAllowed(view, checkUser, checkToken)
      ? view
      : getRoleHomeView(checkUser, checkToken);

    setCurrentView(resolvedView);
    if (typeof window === 'undefined') return;
    const targetPath = getPathForView(resolvedView);
    if (window.location.pathname !== targetPath) {
      if (opts.replace) {
        window.history.replaceState({}, '', targetPath);
      } else {
        window.history.pushState({}, '', targetPath);
      }
    }
  }, []);

  const [authMode, setAuthMode] = useState('login');
  const [authRoleHint, setAuthRoleHint] = useState(null);

  useEffect(() => {
    const handlePopState = () => {
      const path = window.location.pathname;
      const requested =
        path === '/institution' ? 'institution' : path === '/admin' ? 'admin' : 'landing';
      if (isViewAllowed(requested, userRef.current, tokenRef.current)) {
        setCurrentView(requested);
      } else {
        const fallbackView = getRoleHomeView(userRef.current, tokenRef.current);
        setCurrentView(fallbackView);
        const fallbackPath = getPathForView(fallbackView);
        if (window.location.pathname !== fallbackPath) {
          window.history.replaceState({}, '', fallbackPath);
        }
      }
    };
    window.addEventListener('popstate', handlePopState);

    const handleDemoShortcut = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === 'd') {
        e.preventDefault();
        setShowDemoBar((prev) => !prev);
      }
    };
    window.addEventListener('keydown', handleDemoShortcut);

    const validateSession = async () => {
      const token = localStorage.getItem('grantlens_token');
      if (!token) return;
      try {
        const res = await fetch(`${API_BASE}/api/v1/auth/me`, {
          headers: { 'Authorization': `Bearer ${token}` }
        });
        if (!res.ok) {
          localStorage.removeItem('grantlens_token');
          localStorage.removeItem('grantlens_user');
          setCurrentUser(null);
          setAuthToken(null);
        } else {
          const freshUser = await res.json();
          setCurrentUser(freshUser);
          localStorage.setItem('grantlens_user', JSON.stringify(freshUser));
        }
      } catch (err) {
        console.warn('Auth session check skipped (offline or network error):', err);
      }
    };
    validateSession();

    return () => {
      window.removeEventListener('popstate', handlePopState);
      window.removeEventListener('keydown', handleDemoShortcut);
    };
  }, []);

  useEffect(() => {
    if (!isViewAllowed(currentView, currentUser, authToken)) {
      navigateTo(getRoleHomeView(currentUser, authToken), { replace: true });
    }
  }, [currentView, currentUser, authToken, navigateTo]);

  const [showcaseSubmissionId, setShowcaseSubmissionId] = useState(null);
  const [certModal, setCertModal] = useState({
    open: false,
    submissionId: null,
    fallback: null,
  });

  const handleOpenCertificate = (submissionId, fallbackSubmission = null) => {
    setCertModal({
      open: true,
      submissionId: submissionId || showcaseSubmissionId || null,
      fallback: fallbackSubmission,
    });
  };

  const handleDemoSessionSwitch = (user, token, targetView, showcaseId) => {
    setCurrentUser(user);
    setAuthToken(token);
    if (showcaseId) {
      setShowcaseSubmissionId(showcaseId);
    }
    const destination = targetView || getRoleHomeView(user, token);
    navigateTo(destination, { user, token });
  };

  const activeRole = normalizeRole(currentUser, authToken);

  const handleAuthSuccess = (user, token) => {
    setCurrentUser(user);
    setAuthToken(token);
    navigateTo(getRoleHomeView(user, token), { user, token });
  };

  const handleSignOut = () => {
    localStorage.removeItem('grantlens_token');
    localStorage.removeItem('grantlens_user');
    setCurrentUser(null);
    setAuthToken(null);
    navigateTo('landing', { user: null, token: null, replace: true });
  };

  const openAuthScreen = (mode = 'login', roleHint = null) => {
    setAuthMode(mode);
    setAuthRoleHint(roleHint);
    navigateTo('auth');
  };

  const handleSelectRolePortal = (role) => {
    if (currentUser && authToken && activeRole === role) {
      navigateTo(getRoleHomeView(currentUser, authToken));
      return;
    }
    openAuthScreen('login', role);
  };

  const handleEnterWorkspace = () => {
    if (currentUser && authToken) {
      navigateTo(getRoleHomeView(currentUser, authToken));
    } else {
      openAuthScreen('login', 'RESEARCHER');
    }
  };

  return (
    <div className="min-h-screen bg-[#070A12] text-slate-100 flex flex-col font-sans selection:bg-brand-500 selection:text-white">
      {showDemoBar && (
        <CapstoneDemoBar
          currentUser={currentUser}
          currentView={currentView}
          onSessionSwitch={handleDemoSessionSwitch}
          onPreviewCertificate={(sid) => handleOpenCertificate(sid)}
        />
      )}
      
      {/* =====================================================================
          GLOBAL NAVIGATION BAR
          ===================================================================== */}
      <nav className="border-b border-slate-800/80 bg-[#070A12]/90 backdrop-blur-md sticky top-0 z-50">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          
          {/* Brand Logo */}
          <button 
            onClick={() => navigateTo('landing')}
            className="flex items-center gap-2.5 text-left cursor-pointer bg-transparent border-0"
          >
            <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-brand-600 to-brand-500 flex items-center justify-center shadow-md shadow-brand-500/20">
              <ShieldCheck className="w-5 h-5 text-white" />
            </div>
            <span className="text-xl font-bold tracking-tight text-white">
              Grant<span className="text-brand-500">Lens</span>
            </span>
          </button>

          {/* Simple Navigation Anchor Links */}
          <div className="hidden md:flex items-center gap-6 text-sm text-slate-300">
            {currentView === 'landing' && !activeRole && (
              <>
                <a href="#platform" className="hover:text-white transition-colors">
                  Platform
                </a>
                <a href="#workflow" className="hover:text-white transition-colors">
                  Workflow
                </a>
                <a href="#portals" className="hover:text-white transition-colors">
                  Portals
                </a>
              </>
            )}
            {activeRole === 'RESEARCHER' && (
              <button 
                onClick={() => navigateTo('portal')} 
                className={`hover:text-white transition-colors cursor-pointer ${currentView === 'portal' ? 'text-white font-semibold' : ''}`}
              >
                Audit Workspace
              </button>
            )}
            {activeRole === 'INSTITUTION_ADMIN' && (
              <>
                <button 
                  onClick={() => navigateTo('institution')} 
                  className={`hover:text-white transition-colors cursor-pointer ${currentView === 'institution' ? 'text-brand-400 font-semibold' : ''}`}
                >
                  Institution OSP
                </button>
                <button
                  onClick={() => navigateTo('auditor')}
                  className={`inline-flex items-center gap-1.5 hover:text-white transition-colors cursor-pointer ${currentView === 'auditor' ? 'text-brand-400 font-semibold' : ''}`}
                >
                  <Columns2 className="w-3.5 h-3.5 text-brand-400" />
                  <span>Reviewer Dashboard</span>
                </button>
              </>
            )}
            {activeRole === 'SUPER_ADMIN' && (
              <button
                onClick={() => navigateTo('admin')}
                className={`hover:text-white transition-colors cursor-pointer ${currentView === 'admin' ? 'text-purple-400 font-semibold' : ''}`}
              >
                System Admin
              </button>
            )}
          </div>

          {/* Right Controls: Portal Access */}
          <div className="flex items-center gap-3">
            {currentUser && authToken ? (
              <div className="flex items-center gap-2">
                <button
                  onClick={() => navigateTo(getRoleHomeView(currentUser, authToken))}
                  className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-navy-800 hover:bg-navy-750 text-white text-xs sm:text-sm font-semibold transition-all border border-navy-700 cursor-pointer"
                >
                  <UserCheck className="w-3.5 h-3.5 text-emerald-400" />
                  <span className="hidden sm:inline">
                    {currentUser?.full_name ? currentUser.full_name.split(' ')[0] : (currentUser?.email?.split('@')[0] || 'User')}
                  </span>
                  <span>
                    {activeRole === 'SUPER_ADMIN'
                      ? 'Admin Panel'
                      : activeRole === 'INSTITUTION_ADMIN'
                      ? 'OSP Portal'
                      : 'Workspace'}
                  </span>
                </button>
                <button
                  onClick={handleSignOut}
                  className="px-3 py-1.5 rounded-lg bg-navy-900 hover:bg-navy-800 text-slate-300 hover:text-white text-xs font-semibold border border-navy-700 transition-colors cursor-pointer"
                >
                  Sign Out
                </button>
              </div>
            ) : currentView === 'auth' ? (
              <button
                onClick={() => navigateTo('landing')}
                className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-md border border-slate-700 bg-navy-900 hover:bg-navy-800 text-slate-200 text-xs sm:text-sm font-semibold transition-all cursor-pointer"
              >
                <span>Back</span>
              </button>
            ) : (
              <div className="flex items-center gap-2">
                <button
                  onClick={() => openAuthScreen('login', null)}
                  className="hidden sm:inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-md border border-slate-700 bg-white/[0.06] hover:bg-white/[0.12] text-white text-xs sm:text-sm font-semibold transition-all cursor-pointer"
                >
                  <LogIn className="w-3.5 h-3.5" />
                  <span>Login</span>
                </button>
                <button
                  onClick={() => openAuthScreen('register', 'RESEARCHER')}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-md bg-brand-500 hover:bg-brand-400 text-slate-950 text-xs sm:text-sm font-bold transition-all shadow-md shadow-brand-500/20 cursor-pointer"
                >
                  <span>Register</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            )}
          </div>

        </div>
      </nav>

      {/* =====================================================================
          VIEW ROUTER
          ===================================================================== */}
      {currentView === 'auth' && (
        <AuthPortal
          key={`${authMode}-${authRoleHint || 'default'}`}
          initialMode={authMode}
          roleHint={authRoleHint}
          onAuthSuccess={handleAuthSuccess}
          onCancel={() => navigateTo('landing')}
        />
      )}

      {currentView === 'portal' && activeRole === 'RESEARCHER' && (
        <SubmissionPortal 
          user={currentUser} 
          token={authToken} 
          onSignOut={handleSignOut}
          onOpenCertificate={handleOpenCertificate}
        />
      )}

      {currentView === 'institution' && activeRole === 'INSTITUTION_ADMIN' && (
        <InstitutionPortal
          user={currentUser}
          token={authToken}
          onSignIn={() => navigateTo('auth')}
          onBackToWorkspace={() => navigateTo('landing')}
          onOpenCertificate={handleOpenCertificate}
        />
      )}

      {currentView === 'admin' && activeRole === 'SUPER_ADMIN' && (
        <AdminPortal
          user={currentUser}
          token={authToken}
          onNavigate={navigateTo}
          onSignIn={() => navigateTo('auth')}
        />
      )}

      {currentView === 'auditor' && activeRole === 'INSTITUTION_ADMIN' && (
        <SplitScreenAuditor onBack={() => navigateTo('institution')} />
      )}

      <CertificatePreviewModal
        isOpen={certModal.open}
        submissionId={certModal.submissionId}
        fallbackSubmission={certModal.fallback}
        token={authToken}
        onClose={() => setCertModal((prev) => ({ ...prev, open: false }))}
      />

      {currentView === 'landing' && (
        <IdeaForgeInspiredLanding
          activeRole={activeRole}
          onStartPrimary={handleEnterWorkspace}
          onSelectRolePortal={handleSelectRolePortal}
        />
      )}

    </div>
  );
}

export default App;
