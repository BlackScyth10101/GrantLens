# GrantLens

**GrantLens** is a full-stack, multi-tenant pre-submission compliance, chapter-level rubric evaluation, citation-locked rewriting, and institutional sign-off platform for academic research grants.

Built for **CSE299 (Section 3, Group 3)** at **North South University** by **Hasin Anzum Inan** (`2323133042`), **Anas Ibne Majbha** (`2322846642`), and **Tazreen Alam** (`2321506042`).

GrantLens catches formatting disqualifiers (fonts, margins, missing mandatory sections), reconciles budget tables against written justification to `$0.00` variance, scores individual proposal chapters against agency guidelines indexed in ChromaDB, rewrites overlength paragraphs without dropping citations or numbers, and routes clean drafts through a university-isolated Office of Sponsored Projects (OSP) review queue for tamper-evident `GL-CERT` certification.

**Project Deliverables & Links**
- **Demo Videos & Artifacts Folder (Google Drive):** [Open Shared Demo Folder](https://drive.google.com/drive/folders/1B4RhEDN6Byw0OBalczChbraDUnQKcX-v?usp=sharing)
- **Final Technical Report:** [`others/GrantLens_Final_Project_Report.pdf`](others/GrantLens_Final_Project_Report.pdf)
- **Final Presentation:** [`others/GrantLens_Final_Presentation.pptx`](others/GrantLens_Final_Presentation.pptx)
- **Walkthrough Video (15 Min):** [`others/GrantLens_15Min_Demo.mp4`](others/GrantLens_15Min_Demo.mp4)

---

## Read This First

After cloning this repository, do not expect `node_modules/`, `.venv/`, local `.env` files, uploaded PDFs, or runtime databases to already exist. Every developer installs local dependencies on their own machine.

Two built-in design choices make GrantLens easy to run locally right away:
1. **No Docker required for local dev:** If `DATABASE_URL` is not set, FastAPI falls back automatically to local async SQLite (`backend/grantlens.db`) alongside local persistent ChromaDB (`backend/storage/chromadb`). Use Docker Compose whenever you want the full PostgreSQL 16 + FastAPI container stack.
2. **Works with or without a live Gemini API key:** If `GEMINI_API_KEY` is omitted (or `MOCK_GEMINI_FALLBACK=true`), section scoring, OSP risk briefs, and citation-locked rewriting automatically run deterministic offline heuristics so you can demo and test every screen without spending API quota.

If you are using an AI coding assistant after cloning, tell it:

```text
Read README.md first and help me set up and run GrantLens exactly as described. Do not add features or modify code unless I ask.
```

---

## Three Role-Based Portals

GrantLens separates faculty authoring, institutional oversight, and platform governance into three connected workspaces backed by shared PostgreSQL/SQLite state and ChromaDB rule storage:

| Portal | Route | Primary Users | Core Capabilities |
| :--- | :--- | :--- | :--- |
| **1. Researcher Workspace** | `/` | Faculty / Principal Investigators | Upload solicitation + proposal PDFs or pick from 4 pre-loaded Admin agencies, load the 1-click **Sample Audit Test Kit**, run PyMuPDF/`pdfplumber` formatting & `$0.00` budget checks, inspect `0–100` chapter scorecards, trim dense text safely while locking `[1]` citations and metrics, and submit drafts to University OSP. |
| **2. University OSP Portal** | `/institution` | Sponsored Projects Officers (`INSTITUTION_ADMIN`) | View a strict single-university queue filtered by status, review 3-bullet OSP Executive Risk Briefs, enforce university F&A indirect cost caps (`52.0%` MTDC default for NSU), inspect drafts in the side-by-side **Split-Screen Auditor**, and approve or request revisions with mandatory human confirmation. |
| **3. System Super Admin Portal** | `/admin` | Platform Administrators (`SUPER_ADMIN`) | Monitor user/submission counts and ChromaDB vector counts, search/filter accounts, switch roles or toggle active status with immediate live DB enforcement, and upload master agency solicitation PDFs into `master_solicitations`. |

For quick demonstrations, the **Role Switcher Bar** (`RoleSwitcherBar.jsx`) can be toggled with **`Ctrl+Shift+D`** or by opening `?demo=1` in the browser.

---

## Required Software

Install these tools before setting up GrantLens:

- **Git**
- **Node.js 20 or newer** (includes `npm`)
- **Python 3.11, 3.12, or 3.13** *(Recommended: **Python 3.12**)*
- **Docker Desktop** *(optional for SQLite mode; required for PostgreSQL 16 container mode)*
- **VS Code** or another editor

> **Python Version Note:** Avoid Python `3.14` for now because several native AI and PDF dependencies (`chromadb`, `PyMuPDF`, `pydantic`) may lack prebuilt binary wheels.

---

## Project Structure

```text
GrantLens/
├── backend/
│   ├── main.py                              # FastAPI v5.0.0 entrypoint, lifespan DDL + default seeding
│   ├── routes.py                            # Auth, dual-PDF upload, AI audit/rewrite & history routes
│   ├── auth.py                              # bcrypt password hashing, JWT creation & RBAC guards
│   ├── database.py                          # Async SQLAlchemy engine (PostgreSQL or SQLite fallback)
│   ├── schemas.py                           # Document geometry & extraction Pydantic schemas
│   ├── api_schemas.py                       # Request/response DTOs for /api/v1 endpoints
│   ├── ingestion_service.py                 # PyMuPDF layout geometry + pdfplumber table extractor
│   ├── gemini_service.py                    # Week 3 Gemini narrative review & heuristic advisor
│   ├── Dockerfile                           # Backend container image definition
│   ├── requirements.txt                     # Pinned Python dependencies
│   ├── models/
│   │   ├── core.py                          # Users, submissions, documents, audits, budgets, AI reviews
│   │   └── institution.py                   # Institutions, InstitutionalReviews & 4-state FSM
│   ├── routers/
│   │   ├── admin_router.py                  # Admin RBAC/telemetry, Chroma RAG, budget & scoring APIs
│   │   ├── certificate_router.py            # /export-certificate (JSON, print HTML, PDF + SHA-256)
│   │   └── institution_router.py            # OSP queue, dossier, decisions & stateful /apply-rewrite
│   ├── services/
│   │   ├── _gemini_client.py                # Shared google-genai client & offline fallback guard
│   │   ├── budget_service.py                # Deterministic budget table vs. narrative reconciliation
│   │   ├── certificate_exporter.py          # GL-CERT dossier builder & SHA-256 certificate generator
│   │   ├── chroma_service.py                # ChromaDB chunking (600/100), hash vectors & RAG query
│   │   ├── context_rewriter.py              # Single-pass trim window + locked citation/metric verifier
│   │   ├── institutional_policy.py          # MTDC indirect cost (F&A) cap evaluator & OSP risk brief
│   │   ├── section_cache.py                 # Granular per-section SHA-256 cache & invalidation
│   │   └── section_rubric_scorer.py         # Canonical chapter parser, top-3 RAG lookup & 0-100 scorer
│   ├── scripts/
│   │   ├── generate_researcher_samples.py   # Builds sample NSF solicitation & compliant/flawed PDFs
│   │   ├── seed_institution.py              # Idempotent NSU OSP tenant, admin, faculty & draft seeder
│   │   └── seed_master_solicitations.py     # Auto-seeds 4 agency calls (NSF, NIH, DOE, Horizon Europe)
│   └── tests/                               # 9 automated pytest suites (38 offline unit + E2E tests)
├── frontend/
│   ├── src/
│   │   ├── App.jsx                          # Landing page & role-aware portal routing
│   │   ├── apiConfig.js                     # API_BASE (VITE_API_BASE_URL) & API error parser
│   │   ├── components/
│   │   │   ├── AdminPortal.jsx              # Super Admin telemetry, RBAC table & RAG PDF indexer
│   │   │   ├── CertificatePreviewModal.jsx  # Official GL-CERT preview, SHA-256 copy & PDF download
│   │   │   ├── InstitutionPortal.jsx        # University OSP review queue & F&A sign-off drawer
│   │   │   ├── RewriterPlayground.jsx       # Trim slider (-5% to -30%), citation lock & apply rewrite
│   │   │   ├── RoleSwitcherBar.jsx          # Demo session switcher bar (?demo=1 / Ctrl+Shift+D)
│   │   │   ├── SectionScoreBreakdown.jsx    # Expandable 0-100 chapter scorecard & rule drawers
│   │   │   ├── SplitScreenAuditor.jsx       # Synchronized page text vs. rubrics/budgets inspector
│   │   │   ├── landing/                     # Public HomePage & product overview sections
│   │   │   └── portal/                      # AuthPortal, SubmissionPortal & GeminiAdvisor
│   │   └── public/samples/                  # Static NSF 24-500 sample kit served to frontend
│   └── package.json
├── samples/                                 # Sample NSF solicitation, compliant & flawed proposal PDFs
├── others/                                  # Final report PDF, final presentation PPTX, weekly & demo files
└── docker-compose.yml                       # PostgreSQL 16 + FastAPI container stack
```

---

## Step-by-Step Setup

### 1. Clone The Repository

```powershell
git clone https://github.com/BlackScyth10101/GrantLens.git
cd GrantLens
```

### 2. Environment Files (Optional for Local Dev)

Local development works without custom `.env` files (defaulting to local SQLite and offline deterministic AI fallback). To customize secrets, connect PostgreSQL manually, or enable live cloud Gemini calls, create `backend\.env` and optionally `frontend\.env`.

Example `backend\.env`:

```env
DATABASE_URL=sqlite+aiosqlite:///./grantlens.db
JWT_SECRET_KEY=replace_with_a_long_random_secret_string
GEMINI_API_KEY=AIzaSy_demo_grantlens_key
GEMINI_MODEL=gemini-1.5-flash
MOCK_GEMINI_FALLBACK=true
```

To enable real Google Gemini responses instead of deterministic fallback, set `GEMINI_API_KEY` to a valid Google AI Studio key and set `MOCK_GEMINI_FALLBACK=false`.

Optional `frontend\.env` (only needed if the backend is not running on `http://127.0.0.1:8000`):

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

> **Important:** Never commit `.env` files, `.db` databases, or API keys to GitHub.

### 3. Backend Setup (Local Python + SQLite Mode)

From the project root:

```powershell
cd backend
py -3.12 -m venv .venv
```

If Python `3.12` is not your default, list installed Python versions with `py -0p` (or `python --version`) and create the virtual environment with `3.11`, `3.12`, or `3.13`.

Activate the virtual environment and install dependencies:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Seed the North South University OSP tenant, demo faculty accounts, and sample submitted proposals:

```powershell
python scripts/seed_institution.py
```

Start the FastAPI backend:

```powershell
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

Verify the backend:
- **Backend URL:** `http://127.0.0.1:8000`
- **Health check:** `http://127.0.0.1:8000/api/v1/health`
- **Expected response:**

```json
{"status":"online","service":"GrantLens Dual-Engine FastAudit Core","version":"3.0.0","ai_engine":"Google Gemini 1.5 Flash"}
```

- **Interactive Swagger API docs:** `http://127.0.0.1:8000/docs`

On first boot, `main.py` automatically initializes tables and seeds `superadmin@grantlens.dev` plus **4 pre-loaded agency solicitations** (`NSF 24-500`, `NIH PA-25-301`, `DOE DE-FOA-0003450`, and `HORIZON-CL4-2026`).

### 4. Frontend Setup

Open a second terminal from the project root:

```powershell
cd frontend
npm install
npm run dev
```

Open the application in your browser at:
- **Frontend URL:** `http://localhost:5173` (or `http://127.0.0.1:5173`)

### 5. Docker Compose Setup (PostgreSQL 16 + FastAPI Container Mode)

Open **Docker Desktop** first and wait until the engine status shows running.

From the project root:

```powershell
docker compose up --build -d
```

This starts two services on `grantlens_network`:
- **`grantlens_postgres_db`** — PostgreSQL 16 Alpine on port `5432` (with `pg_isready` healthcheck)
- **`grantlens_fastapi_web`** — FastAPI backend on port `8000`

Seed the North South University OSP tenant and demo faculty proposals inside the running backend container:

```powershell
docker exec -it grantlens_fastapi_web python scripts/seed_institution.py
```

Useful Docker commands:

```powershell
docker ps                  # Check running containers
docker compose logs -f web # Tail backend logs
docker compose down        # Stop containers (add -v only if resetting postgres volume)
```

Note: `docker-compose.yml` runs the database and backend API; start `frontend/` in another terminal (`cd frontend; npm run dev`) to access the React UI at `http://localhost:5173`.

### 6. Normal Daily Startup

After completing first-time setup, daily startup takes two terminals from the repository root:

**Terminal 1 (Backend):**

```powershell
cd GrantLens\backend
.\.venv\Scripts\Activate.ps1
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

*(Or run `docker compose up -d` from `GrantLens\` if using PostgreSQL containers.)*

**Terminal 2 (Frontend):**

```powershell
cd GrantLens\frontend
npm run dev
```

---

## Seeded Demo Accounts & Pre-Loaded Agency Manuals

| Role | Email | Password | Portal Access |
| :--- | :--- | :--- | :--- |
| **System Super Admin (`SUPER_ADMIN`)** | `superadmin@grantlens.dev` | `GrantLens_Super_2026!` | `/admin` telemetry, RBAC governance & ChromaDB indexer |
| **OSP Officer (`INSTITUTION_ADMIN`)** | `osp@grantlens.dev` | `NSU_OSP_Admin_2026!` | `/institution` NSU queue, F&A guard & Split-Screen Reviewer |
| **Faculty Researcher (`RESEARCHER`)** | `dr.rahman@northsouth.edu` | `NSU_Faculty_2026!` | `/` Researcher audit workspace, rewriter & submit-to-OSP |
| **Faculty Researcher (`RESEARCHER`)** | `dr.chowdhury@northsouth.edu` | `NSU_Faculty_2026!` | `/` Researcher audit workspace |

**Pre-Loaded Agency Solicitations (`Admin` Library & Portal 1 Selector):**
`NSF 24-500` (National Science Foundation) · `NIH PA-25-301` (National Institutes of Health) · `DOE DE-FOA-0003450` (Department of Energy) · `HORIZON-CL4-2026` (Horizon Europe Pillar II).

---

## What Each Team Member Or Evaluator Needs

Every developer or evaluator cloning the project needs:
- Git, Node.js `20+`, and Python `3.11–3.13` (`3.12` recommended)
- Frontend dependencies installed (`cd frontend; npm install`)
- Backend dependencies installed (`cd backend; pip install -r requirements.txt`) and `python scripts/seed_institution.py` run once
- Docker Desktop **only** if testing PostgreSQL 16 instead of local SQLite

The project lead provides separately if running live cloud inference in staging:
- A real Google AI Studio `GEMINI_API_KEY` (with `MOCK_GEMINI_FALLBACK=false`)
- Production `JWT_SECRET_KEY` and PostgreSQL `DATABASE_URL` credentials

---

## Tech Stack & Key API Endpoints

### Current Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 19, Vite 8, Tailwind CSS 3, Recharts 3, Lucide React, Oxlint |
| **Backend API & Auth** | FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.0 Async, Alembic, PyJWT, `bcrypt` / `passlib` |
| **AI, RAG & PDF Pipeline** | Google GenAI SDK (`google-genai`, `gemini-1.5-flash`), ChromaDB, PyMuPDF (`fitz`), `pdfplumber` |
| **Database & QA** | PostgreSQL 16 (`asyncpg` via Docker Compose), SQLite (`aiosqlite` local fallback), Pytest (`pytest-asyncio`), `httpx` |

### Key REST Endpoints (`/api/v1`)

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Service health probe (`{"status": "online", ...}`) |
| `POST` | `/api/v1/auth/register` | Register researcher (auto-links institution by domain or `institution_id`) |
| `POST` | `/api/v1/auth/login` | Issue JWT access and refresh tokens |
| `GET` | `/api/v1/auth/me` | Fetch active user profile (checked live against `is_active` in DB) |
| `POST` | `/api/v1/submissions/upload` | Ingest draft proposal PDF with uploaded `solicitation_file` or `master_solicitation_id` |
| `POST` / `GET` | `/api/v1/submissions/{id}/ai-audit` | Run or fetch SRO rubric evaluation across 5 proposal chapters |
| `POST` | `/api/v1/submissions/{id}/score-sections` | Trigger calibrated `0–100` section scoring with top-3 ChromaDB RAG rules |
| `POST` | `/api/v1/submissions/{id}/reconcile-budget` | Run deterministic tabular budget vs. narrative reconciliation (`$0.00` variance check) |
| `POST` | `/api/v1/submissions/{id}/ai-rewrite` | Generate citation-locked prose rewrite (`context-rewrite` also exposed) |
| `PATCH` | `/api/v1/submissions/{id}/apply-rewrite` | Persist accepted rewrite, invalidate only that section's SHA-256 cache, and rescore |
| `POST` | `/api/v1/submissions/{id}/submit-to-osp` | Transition `DRAFT` to `SUBMITTED_TO_OSP` and build Executive Risk Brief |
| `GET` | `/api/v1/institution/submissions` | List university-scoped submissions (`INSTITUTION_ADMIN` only) |
| `GET` | `/api/v1/institution/submissions/{id}/dossier` | Fetch hydrated dossier for the Split-Screen Reviewer Dashboard |
| `POST` | `/api/v1/institution/submissions/{id}/decision` | Record `APPROVED` or `REVISION_REQUIRED` OSP decision |
| `GET` | `/api/v1/submissions/{id}/export-certificate` | Export `GL-CERT` Compliance Certificate (`?format=json\|html\|pdf` with SHA-256 digest) |
| `GET` / `PATCH` | `/api/v1/admin/users` | List users or update role / active status (`SUPER_ADMIN` only) |
| `GET` | `/api/v1/admin/telemetry` | Live SQL user/submission counts, Chroma chunk totals & cache metrics |
| `GET` / `POST` | `/api/v1/admin/solicitations/master` | List or publish Master Solicitation PDFs into ChromaDB |
| `POST` | `/api/v1/rag/query` | Query indexed agency manuals and return page-cited chunks |

---

## Automated Tests & Build Checks

**Backend test suite (38 offline tests across 8 suites):**

```powershell
cd backend
python -m pytest -q --ignore=tests/test_ingestion_pipeline.py
```

*(Note: `tests/test_ingestion_pipeline.py` is an interactive script targeting a live running server at `127.0.0.1:8000` rather than an isolated fixture.)*

**Frontend lint and production build:**

```powershell
cd frontend
npm run lint
npm run build
```

---

## Common Problems

- **Docker pipe error on Windows (`open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified`):**
  Open **Docker Desktop**, wait until the engine icon shows it is running, then run `docker compose up --build -d` again.
- **PowerShell blocks `.venv` activation (`.\.venv\Scripts\Activate.ps1`):**
  Run PowerShell as a normal user and execute:
  `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`
  Then run `.\.venv\Scripts\Activate.ps1` again.
- **Backend packages fail to compile on `pip install`:**
  Use **Python 3.12** (or `3.11` / `3.13`). Newer pre-release or `3.14` interpreters may lack binary wheels for `chromadb` or `PyMuPDF`.
- **Frontend cannot reach backend API (`localhost` vs `127.0.0.1`):**
  `frontend/src/apiConfig.js` intentionally defaults to IPv4 `http://127.0.0.1:8000` to avoid Windows IPv6 (`::1`) mismatches. Make sure Uvicorn binds `--host 127.0.0.1 --port 8000` (or `0.0.0.0`).
- **Gemini responses say fallback mode:**
  If `GEMINI_API_KEY` is unset, starts with `AIzaSy_demo` / `AIzaSy_placeholder`, or `MOCK_GEMINI_FALLBACK=true`, GrantLens uses deterministic offline evaluation by design so all features keep working without a paid key.
- **`npm` is not recognized:**
  Install **Node.js 20+** from the official Node website and restart your terminal.

---

## Git Rules

Do not commit:
- `.env` or `.env.*` secrets
- `node_modules/`
- `.venv/` or `venv/`
- Generated local databases (`*.db`, `*.sqlite3`) or runtime `storage/` uploads
- Local API keys or credentials

Keep commits clear and scoped:
- `feat: ...` · `fix: ...` · `refactor: ...` · `docs: ...` · `test: ...`

---

## Current Project Status

### Implemented & Verified Today
- **Role-Based Portals & UI:** Researcher Workspace (`/`), University OSP Portal (`/institution`), Split-Screen Auditor (`SplitScreenAuditor.jsx`), and System Admin Console (`/admin`).
- **PDF Ingestion & Deterministic Guardrails:** PyMuPDF layout geometry checks (`>= 10 pt`, `>= 0.75 in` margins), `pdfplumber` budget table reconciliation (`$0.00` variance), and `52.0%` MTDC F&A cap validation.
- **Scoring, Rewrite & Caching Pipeline:** Canonical chapter splitting, ChromaDB rule retrieval, `0–100` calibrated scorecard, regex-locked citation/metric rewriting (`-5%` to `-30%`), and per-section SHA-256 caching.
- **Institutional Workflow & Certificates:** University-isolated OSP queues, Executive Risk Briefs, mandatory F&A checkbox guard, and `GL-CERT` export in JSON, HTML, and PDF with SHA-256 verification digest.
- **Docker & Sample Kit:** Working `docker-compose.yml` PostgreSQL 16 + FastAPI stack and seeded NSF/NIH/DOE/Horizon samples.

### Mode-Dependent / Partial Behavior
- **Cloud Gemini vs. Deterministic Offline Fallback:** Runs live `gemini-1.5-flash` only with a real `GEMINI_API_KEY` and `MOCK_GEMINI_FALLBACK=false`; otherwise executes built-in deterministic evaluation.
- **Selectable Digital PDFs Only:** Reads digital text PDFs directly; image-scanned PDFs require external OCR first.
- **ChromaDB Offline Embeddings & Admin Telemetry Baselines:** Local offline mode uses lightweight deterministic hash embeddings (`DeterministicHashEmbeddingFunction`), and Admin telemetry mixes live SQL/Chroma counts with formula baseline estimates for latency (`420.0 ms`) and token counts.
- **Fixed `48.5%` Overhead Rate on Researcher Submit-to-OSP:** Submitting from Portal 1 currently sends the default `48.5%` F&A rate rather than an editable researcher form input.

### Planned Future Work
- OCR ingestion support for scanned PDF proposals
- Editable F&A indirect-cost entry during researcher submission and live API token telemetry logging
- Live DOI & bibliography validation against scholarly APIs
- Campus SAML / EduGAIN SSO backend integration (currently a UI button stub on the Sign-In screen) and direct external sponsor portal export
