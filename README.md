# HireFlow — AI Candidate Screening & Interview Intelligence

> **Evidence, not guesswork. Human decisions, not autonomous hiring.**
>
> **Live Production Demo (Vercel Services):** [https://hireflow-brown.vercel.app](https://hireflow-brown.vercel.app)  
> **GitHub Repository:** [https://github.com/Eshant1008/hireflow](https://github.com/Eshant1008/hireflow) (production branch: `submission-v1`)

HireFlow is an evidence-grounded recruitment intelligence platform that organizes candidate evidence, maps evidence against structured job requirements, groups candidates into non-scoring evidence cohorts, prepares personalized interviews, performs adaptive follow-up probing, generates versioned evaluation reports, and maintains an end-to-end Evidence Graph and Audit Trail.

The human recruiter always retains the final hiring decision. HireFlow never generates autonomous HIRE/REJECT recommendations or opaque candidate-quality scores.

## Core Capabilities

- **Job Intelligence:** Upload (`.pdf`, `.docx`, `.txt`) or paste job descriptions to extract structured Must-Have / Preferred requirements.
- **Candidate Intelligence:** Multi-resume ingestion with SHA-256 deduplication, strict upload validation, CPU-based Tesseract OCR fallback for scanned/mixed PDFs, page/character provenance metadata, structured profile extraction, and verbatim `source_text` provenance quotes.
- **Requirement-to-Evidence Mapping:** Two-stage deterministic word-boundary retrieval + Gemini reasoning producing the 4-state `EvidenceStatus` contract (`Evidenced`, `Partially Evidenced`, `Needs Validation`, `Not Found in Submitted Material`).
- **Candidate Grouping:** Deterministic multi-label cohorts (`Strong Relevant Evidence`, `Needs Validation`, `Partial Requirement Coverage`, `Missing Information`) with human-readable explanations and zero ranking scores.
- **Interview Intelligence & Live Workspace:** Personalized priority-ordered interview planning (full recruiter CRUD, custom questions preserved on regeneration), separate **Interview Analysis** and **Adaptive Follow-Up** agents (depth cap 2, contradiction detection), and versioned answer revisions.
- **Standardized Evaluation Reports:** Reconciled against persisted evidence, versioned, carrying forward recruiter notes and human decisions separately from AI output.
- **Natural-Language Candidate Search:** Gemini-parsed `SearchPlan` executed via deterministic structured retrieval supporting `AND`, `OR`, `NOT`, skills, education, certifications, location, minimum years of experience, coverage status, and source filters. *(No vector/embedding search is configured in this release.)*
- **Evidence Graph & Audit Trail:** Requirement-scoped resume and interview evidence linked via `requirement_evidence_associations`, plus timestamped system and recruiter audit events.
- **Security & Auth:** Standard-library `scrypt` password hashing, DB-backed revocable sessions, HttpOnly cookies + Bearer tokens, one-time admin bootstrap (no public signup), RBAC (`admin` / `recruiter`), upload signature validation, random UUID storage filenames, and authorized deletion with file cleanup.

## Technology Stack

- **Frontend:** Next.js 16.5.3 (App Router, standalone output), React 19, TypeScript 5, Tailwind CSS v4
- **Backend:** FastAPI, SQLAlchemy 2.0 async, Alembic (`0002_non_llm_provenance`), Pydantic v2, PyMuPDF, python-docx, pytesseract + Tesseract OCR 5.5.0 (`eng`, CPU-only)
- **Database:** SQLite (`aiosqlite`) for local dev & isolated testing; PostgreSQL (`asyncpg`) for production
- **AI (Transitional — NOT yet LLM-free):** Google Gemini via `google-genai` SDK (`GEMINI_MODEL` env-configurable, default `gemini-3.6-flash`). Document extraction & OCR (Milestone 1) are already 100% LLM-free; replacing remaining Gemini-dependent agents is scheduled for Milestones 2–7.
- **Deployment:** Multi-stage non-root Dockerfiles + Docker Compose with PostgreSQL 16

## Current Implementation Status & Limitations

- **Milestone 1 (Document Intelligence & OCR) Implemented & Live:** Native-first PyMuPDF extraction, CPU-only Tesseract `5.5.0` (`eng`) OCR fallback for scanned/mixed PDFs, canonical 1-based page numbers & 0-based exclusive character offsets, OCR confidence & `needs_manual_review` flags, and Alembic revision `0002_non_llm_provenance` (verified on both SQLite and PostgreSQL 16).
- **Gemini-Dependent Agents Still Active:** Job Intelligence, Candidate Intelligence, Requirement Mapping, Interview Planning, Adaptive Follow-Up, Interview Analysis, Report Generation synthesis, and Search Intent parsing still use Google Gemini (with deterministic fallbacks on 6 of 8). **HireFlow is not yet fully LLM-free.**
- **Known Limitations:** Tesseract is bundled in the Docker backend image (not required on Windows for native PDF/DOCX/TXT); **Vercel production upload cap is set to 4 MiB** (below Vercel's 4.5 MB request-body ceiling; local Docker retains 10 MB); `GEMINI_API_KEY` is not configured in the `$0` hackathon demo deployment, so the live demo uses the pre-seeded deterministic 3-candidate Golden Demo dataset; vector/embedding search (`pgvector`) is not configured (search uses structured deterministic retrieval); single-organization scope only; no automated data-retention job yet.

## Local Development

### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # Set GEMINI_API_KEY and AUTH_SECRET_KEY
uvicorn app.main:app --reload --port 8000
```

First-time workspace setup: open the UI and create the initial administrator via the one-time bootstrap screen (or run `python -m app.cli.create_user --email admin@company.com --name "Admin" --role admin`).

### Frontend
```bash
cd frontend
npm ci
npm run dev
```

### Tests
```bash
cd backend
pytest -v
# Windows local OCR note: install Tesseract OCR (eng) on PATH to run scanned-PDF OCR locally;
# Docker backend image already includes tesseract-ocr + tesseract-ocr-eng.
pytest tests/test_doc_parser.py tests/test_ocr_and_spans.py -v
```
Tests run against an isolated temporary SQLite database and never touch `hireflow.db`.

## Documentation

- [PROJECT.md](PROJECT.md) — Product scope and non-autonomous principles
- [ARCHITECTURE.md](ARCHITECTURE.md) — System design, 9 logical agent responsibilities, Evidence Graph
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md) — REST endpoints and auth model
- [SECURITY.md](SECURITY.md) — Security controls, privacy, and deployment safeguards
- [DEPLOYMENT.md](DEPLOYMENT.md) — Docker Compose, PostgreSQL migrations, backups, rollback
- [CHANGELOG.md](CHANGELOG.md) — Engineering release log
- [TODO.md](TODO.md) — Known follow-ups and host verification items
