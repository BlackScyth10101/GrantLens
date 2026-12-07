# GrantLens

Pre-flight grant compliance, AI peer-review, and institutional OSP sign-off platform for academic researchers. Built for **CSE299 Section 3, Group 3** at North South University by **Hasin Anzum Inan**, **Anas Ibne Majbha**, **Tazreen Alam**, and **Israt Jahan Susmi**.

GrantLens catches desk-rejection formatting errors, F&A indirect cost cap breaches, and weak proposal sections before manuscripts go out to federal funding agencies (NSF, NIH, DOE) or university Offices of Sponsored Projects (OSP).

---

## Core Capabilities

- **Dual-PDF Ingestion & Geometry Verification**: Parses agency solicitations and draft proposals using PyMuPDF and `pdfplumber` to check font sizes (`>= 10pt`), page margins (`>= 0.75in`), mandatory sections, and extracted budget line items. Also supports **direct Admin Library selection** (`master_solicitation_id`) with two-way agency syncing so researchers don't need to upload a personal solicitation PDF every time, plus a 1-click **Sample Audit Test Kit**.
- **Google Gemini 1.5 Flash SRO Rubric Engine**: Evaluates proposals across *Intellectual Merit*, *Broader Impacts*, *Solicitation Alignment*, and *Budget Feasibility*, generating 0–100 section scorecards and side-by-side section critiques (with deterministic `SectionRubricScorer` fallback when running offline).
- **Context-Preserving Rewrite Playground & SHA-256 Section Cache**: Supports configurable word-trim targets (`-5%` to `-30%`), single-pass locked inline citation checks (`[1]`, `[2–4]`), quantitative metric preservation, and stateful `PATCH /api/v1/submissions/{id}/apply-rewrite` updates that invalidate only the edited section's SHA-256 cache entry and recalculate composite scores.
- **Multi-Tenant University OSP Portal & Reviewer Dashboard (`/institution`)**: Role-gated (`INSTITUTION_ADMIN`) review queue scoped strictly by `institution_id`, automated OSP Executive Risk Briefs, MTDC / F&A overhead cap verification, unified **Split-Screen Auditor** (`SplitScreenAuditor.jsx`) across submitted & draft manuscripts, submission lifecycle transitions (`DRAFT` → `SUBMITTED_TO_OSP` → `APPROVED` / `REVISION_REQUIRED`), and SHA-256 **Compliance Certificate** export (JSON, HTML, PDF).
- **System Super Admin & ChromaDB Vector RAG (`/admin`)**: Auto-seeds 4 standard agency calls (`NSF 24-500`, `NIH PA-25-301`, `DOE DE-FOA-0003450`, `HORIZON-CL4-2026`) on startup, supports custom Master Solicitation PDF indexing (600-character overlapping chunks, 100-char overlap) with offline deterministic SHA-256 hash embeddings, live SQL/cache telemetry, and user/role governance.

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
│   │   ├── budget_service.py                # Financial table & narrative budget reconciliation
│   │   ├── certificate_exporter.py          # SHA-256 tamper-evident dossier & PDF exporter
│   │   ├── chroma_service.py                # ChromaDB chunking (600/100), embeddings & RAG query
│   │   ├── context_rewriter.py              # Single-pass trim window & citation/metric lock verifier
│   │   ├── institutional_policy.py          # MTDC & institutional F&A overhead cap evaluator
│   │   ├── section_cache.py                 # Granular SHA-256 section cache invalidation
│   │   └── section_rubric_scorer.py         # Section parser, Chroma rule lookup & 0-100 rubric scorer
│   ├── scripts/
│   │   ├── generate_researcher_samples.py   # Sample NSF solicitation & compliant/flawed PDF builder
│   │   ├── seed_institution.py              # Idempotent NSU OSP tenant, admin & faculty seeder
│   │   └── seed_master_solicitations.py     # Idempotent 4-agency Master Solicitation & ChromaDB seeder
│   ├── tests/
│   │   ├── test_admin_portal_contract.py
│   │   ├── test_ai_rubric_scoring.py
│   │   ├── test_auth_and_rbac.py
│   │   ├── test_institution_workflow.py
│   │   ├── test_master_solicitation_selection.py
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
├── samples/                                 # Sample NSF 24-500 solicitation, compliant & flawed drafts
├── others/                                  # Reports, slides & demo presenter materials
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

Server startup (`main.py` lifespan) automatically seeds `superadmin@grantlens.dev` plus **4 default Admin Master Solicitations** (`NSF 24-500`, `NIH PA-25-301`, `DOE DE-FOA-0003450`, `HORIZON-CL4-2026`). Running `python scripts/seed_institution.py` idempotently provisions the **North South University — Office of Sponsored Projects** tenant (`52.0%` max F&A overhead cap) along with sample faculty submissions:

| Role | Email | Password | Portal Access |
| :--- | :--- | :--- | :--- |
| **System Super Admin (`SUPER_ADMIN`)** | `superadmin@grantlens.dev` | `GrantLens_Super_2026!` | `/admin` governance & ChromaDB indexer |
| **OSP Admin (`INSTITUTION_ADMIN`)** | `osp@grantlens.dev` | `NSU_OSP_Admin_2026!` | `/institution` queue, Reviewer Dashboard & sign-off |
| **Faculty Researcher** | `dr.rahman@northsouth.edu` | `NSU_Faculty_2026!` | Researcher audit workspace |
| **Faculty Researcher** | `dr.chowdhury@northsouth.edu` | `NSU_Faculty_2026!` | Researcher audit workspace |

---

## Key API Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register` | Register researcher (auto-links institution tenant by domain or `institution_id`) |
| `POST` | `/api/v1/auth/login` | Authenticate user and issue JWT tokens |
| `GET` | `/api/v1/auth/me` | Fetch active user profile |
| `POST` | `/api/v1/submissions/upload` | Ingest draft proposal with either uploaded `solicitation_file` or `master_solicitation_id` |
| `POST` | `/api/v1/submissions/{id}/ai-audit` | Run Gemini SRO rubric evaluation (`GET` retrieves stored review) |
| `POST` | `/api/v1/submissions/{id}/ai-rewrite` | Generate section rewrite with trim target & citation lock |
| `PATCH` | `/api/v1/submissions/{id}/apply-rewrite` | Persist accepted rewrite, invalidate section SHA-256 cache & recalculate score |
| `POST` | `/api/v1/submissions/{id}/submit-to-osp` | Transition draft to `SUBMITTED_TO_OSP` and generate OSP Executive Brief |
| `GET` | `/api/v1/institution/submissions` | List tenant-scoped faculty submissions (`INSTITUTION_ADMIN` only) |
| `GET` | `/api/v1/institution/submissions/{id}/dossier` | Fetch full hydrated audit/rubric/budget dossier for Split-Screen Reviewer Dashboard |
| `POST` | `/api/v1/institution/submissions/{id}/decision` | Record `APPROVED` or `REVISION_REQUIRED` OSP verdict |
| `GET` | `/api/v1/submissions/{id}/certificate` | Export SHA-256 Compliance Certificate (JSON, HTML, or PDF) |
| `GET` / `PATCH` | `/api/v1/admin/users` | Admin user directory & role/status updates (`SUPER_ADMIN` only) |
| `GET` | `/api/v1/admin/telemetry` | Live SQL user/submission counts, ChromaDB chunk count & cache hit rate |
| `GET` / `POST` | `/api/v1/admin/solicitations/master` | List or publish Master Solicitation guidelines into ChromaDB |
| `POST` | `/api/v1/rag/query` | Query solicitation guidelines with page-cited evidence chunks |

---

## Verification

**Backend test suite (38 tests):**

```bash
cd backend
python -m pytest -q --ignore=tests/test_ingestion_pipeline.py
```

**Frontend lint & production build:**

```bash
cd frontend
npm run lint && npm run build
```
demo link https://drive.google.com/drive/folders/1B4RhEDN6Byw0OBalczChbraDUnQKcX-v?usp=sharing
