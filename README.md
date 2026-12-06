# GrantLens

Pre-flight grant compliance, AI peer-review, and institutional OSP sign-off platform for academic researchers. Built for **CSE299 Section 3, Group 2** at North South University by **Hasin Anzum Inan**, **Anas Ibne Majbha**, **Tazreen Alam**, and **Israt Jahan Susmi**.

GrantLens catches desk-rejection formatting errors, F&A indirect cost cap breaches, and weak proposal sections before manuscripts go out to federal funding agencies (NSF, NIH, DOE) or university Offices of Sponsored Projects (OSP).

---

## Core Capabilities (Weeks 1–5)

- **Dual-PDF Ingestion & Geometry Verification**: Parses agency solicitations and draft proposals using PyMuPDF and `pdfplumber` to check font sizes (`>= 10pt`), page margins (`>= 0.75in`), mandatory sections, and extracted budget line items.
- **Google Gemini 1.5 Flash SRO Rubric Engine**: Evaluates proposals across *Intellectual Merit*, *Broader Impacts*, *Solicitation Alignment*, and *Budget Feasibility*, generating 0–100 section scorecards and side-by-side section critiques (with deterministic fallback when running offline).
- **Context-Preserving Rewrite Playground & SHA-256 Section Cache**: Supports configurable word-trim targets (`-5%` to `-30%`), locked inline citation checks (`[1]`, `[2–4]`), quantitative metric preservation, and stateful `PATCH /api/v1/submissions/{id}/apply-rewrite` updates that invalidate only the edited section's SHA-256 cache entry and recalculate composite scores.
- **Multi-Tenant University OSP Portal (`/institution`)**: Role-gated (`INSTITUTION_ADMIN`) review queue scoped strictly by `institution_id`, automated OSP Executive Risk Briefs, MTDC / F&A overhead cap verification, and submission lifecycle transitions (`DRAFT` → `SUBMITTED_TO_OSP` → `INSTITUTION_APPROVED` / `REVISION_REQUIRED`).

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 19, Vite 8, Tailwind CSS 3, Lucide React, Oxlint |
| **Backend** | FastAPI 5.0, SQLAlchemy 2.0 (Async), Pydantic v2, PyJWT, bcrypt |
| **Document & AI Pipeline** | PyMuPDF, `pdfplumber`, Google Generative AI (`gemini-1.5-flash`), ChromaDB |
| **Database & Testing** | PostgreSQL 16 (Docker Compose), SQLite (`aiosqlite` local fallback), Pytest (`pytest-asyncio`) |

---

## Project Structure

```text
GrantLens/
├── backend/
│   ├── main.py                              # FastAPI entrypoint (v5.0.0) & lifespan DDL init
│   ├── routes.py                            # Auth, dual-PDF ingestion, AI audit & rewrite routes
│   ├── models/
│   │   ├── __init__.py
│   │   ├── core.py                          # Users, submissions, documents, audits, budget & AI reviews
│   │   └── institution.py                   # Institutions, InstitutionalReviews & lifecycle state machine
│   ├── routers/
│   │   ├── admin_router.py                  # Admin governance, ChromaDB RAG & budget reconciliation
│   │   ├── certificate_router.py            # Compliance certificate JSON/HTML/PDF exporter
│   │   └── institution_router.py            # OSP queue, submit-to-osp, decisions & stateful apply-rewrite
│   ├── services/
│   │   ├── _gemini_client.py                # Shared Gemini client wrapper & fallback handling
│   │   ├── section_rubric_scorer.py         # Section parser, Chroma rule lookup & 0-100 rubric scorer
│   │   ├── context_rewriter.py              # Trim window & citation/metric lock verifier
│   │   ├── institutional_policy.py          # MTDC & institutional F&A overhead cap evaluator
│   │   └── section_cache.py                 # Granular SHA-256 section cache invalidation
│   ├── scripts/
│   │   └── seed_institution.py              # Idempotent NSU OSP tenant, admin & faculty seeder
│   ├── tests/
│   │   ├── test_admin_portal_contract.py
│   │   ├── test_ai_rubric_scoring.py
│   │   ├── test_auth_and_rbac.py
│   │   ├── test_institution_workflow.py
│   │   ├── test_osp_draft_dossier.py
│   │   ├── test_platform_e2e.py
│   │   ├── test_proposal_remediation_lifecycle.py
│   │   └── test_researcher_sample_kit.py
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.jsx                          # Landing, Audit Workspace, OSP & Admin routing
│   │   ├── apiConfig.js                     # API_BASE (VITE_API_BASE_URL override) & error parser
│   │   └── components/
│   │       ├── AdminPortal.jsx              # Role-gated Super Admin governance & ChromaDB indexer
│   │       ├── CertificatePreviewModal.jsx  # Official compliance certificate preview & export
│   │       ├── InstitutionPortal.jsx        # Role-gated OSP review queue & F&A decision drawer
│   │       ├── RewriterPlayground.jsx       # Trim slider, citation lock & apply-to-draft workflow
│   │       ├── RoleSwitcherBar.jsx          # Session switcher bar (?demo=1 / Ctrl+Shift+D)
│   │       ├── SectionScoreBreakdown.jsx    # Per-section 0-100 scorecard visualizer
│   │       ├── SplitScreenAuditor.jsx       # Side-by-side manuscript & audit inspector
│   │       ├── landing/                     # HomePage and supporting landing components
│   │       └── portal/                      # AuthPortal, SubmissionPortal & GeminiAdvisor
│   └── package.json
├── others/                                  # Weekly progress reports & presentation decks
└── docker-compose.yml                       # PostgreSQL 16 + FastAPI container stack
```

---

## Getting Started

### Option 1: Local Development

**1. Backend (FastAPI + SQLite fallback)**

```bash
cd backend
pip install -r requirements.txt
python scripts/seed_institution.py
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

Interactive OpenAPI docs will be available at `http://127.0.0.1:8000/docs`.

**2. Frontend (React + Vite)**

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. If your backend runs on a non-default port or host, set `VITE_API_BASE_URL` before starting Vite (defaults to `http://127.0.0.1:8000`).

### Option 2: Docker Compose (PostgreSQL 16 + FastAPI)

```bash
docker compose up --build
```

This starts `grantlens_postgres_db` on port `5432` and `grantlens_fastapi_web` on port `8000`.

---

## Seeded Demo Credentials

Running `python scripts/seed_institution.py` idempotently provisions the **North South University — Office of Sponsored Projects** tenant (`52.0%` max F&A overhead cap) along with sample faculty submissions:

| Role | Email | Password | Portal Access |
| :--- | :--- | :--- | :--- |
| **OSP Admin (`INSTITUTION_ADMIN`)** | `osp@grantlens.dev` | `NSU_OSP_Admin_2026!` | `/institution` queue & sign-off drawer |
| **Faculty Researcher** | `dr.rahman@northsouth.edu` | `NSU_Faculty_2026!` | Researcher workspace |
| **Faculty Researcher** | `dr.chowdhury@northsouth.edu` | `NSU_Faculty_2026!` | Researcher workspace |

---

## Key API Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register` | Register researcher (auto-links institution tenant by domain or `institution_id`) |
| `POST` | `/api/v1/auth/login` | Authenticate user and issue JWT tokens |
| `GET` | `/api/v1/auth/me` | Fetch active user profile |
| `POST` | `/api/v1/submissions/upload` | Upload solicitation & proposal PDFs for heuristic layout/budget audit |
| `POST` | `/api/v1/submissions/{id}/ai-audit` | Run Gemini SRO rubric evaluation (`GET` retrieves stored review) |
| `POST` | `/api/v1/submissions/{id}/ai-rewrite` | Generate section rewrite with trim target & citation lock |
| `PATCH` | `/api/v1/submissions/{id}/apply-rewrite` | Persist accepted rewrite, invalidate section SHA-256 cache & recalculate score |
| `POST` | `/api/v1/submissions/{id}/submit-to-osp` | Transition draft to `SUBMITTED_TO_OSP` and generate OSP Executive Brief |
| `GET` | `/api/v1/institution/submissions` | List tenant-scoped faculty submissions (`INSTITUTION_ADMIN` only) |
| `POST` | `/api/v1/institution/submissions/{id}/decision` | Record `APPROVED` or `REVISION_REQUIRED` OSP verdict |

---

## Verification

**Backend test suite:**

```bash
cd backend
pytest tests/test_institution_workflow.py tests/test_ai_rubric_scoring.py tests/test_platform_e2e.py -v
```

**Frontend lint & production build:**

```bash
cd frontend
npm run lint && npm run build
```
