# HireFlow — Changelog

## Vercel Services Production Deployment (`submission-v1`, 2026-12-27)

### Added
- **Root [`vercel.json`](vercel.json)** defining single-project Vercel Services (`frontend` Next.js 16.5.3 + `backend` Docker Container Runtime with Tesseract `5.5.0`, `/api/(.*)` routed before `/(.*)`).
- **`VercelBlobStorageAdapter`** (`backend/app/services/storage_service.py`, `vercel-blob>=0.5.0`) enforcing `access="private"`, non-guessable pathnames, traversal guards, and authorized server-side download endpoint `GET /api/v1/candidates/{candidate_id}/documents/{document_id}/download`.
- **Neon PostgreSQL URL Normalization** (`config.py`, `database.py`, `alembic/env.py`) converting `postgres://` / `postgresql://` to `postgresql+asyncpg://` and translating `sslmode`/`channel_binding` query params cleanly into `asyncpg` `connect_args`.
- **Added `.vercelignore`** ensuring local `.env`, DBs, uploads, venvs, and `node_modules` are never uploaded during CLI deployments.
- **Live Cloud Deployment (`$0/mo` Hobby Plan):** Deployed **`https://hireflow-brown.vercel.app`** connected to Neon Free PostgreSQL (`hireflow-db`, `free_v3`, migrated to `0002_non_llm_provenance`) and Private Vercel Blob (`hireflow-resumes`, `private`). Verified `/api/v1/health`, `/api/v1/health/ready`, auth bootstrap/2nd-bootstrap-`403`/login/logout-revocation, disabled `/demo/seed` (`403`), private Blob anonymous GET denial (`403`), zero console errors in browser, and seeded 3-candidate deterministic Golden Demo (one-time admin bootstrap left ready for owner).

## Milestone 1 — Document Extraction, Page Spans & OCR Foundation (2026-12-27)

### Added
- **CPU-only OCR Adapter (`backend/app/services/ocr_service.py`):** Clean `OCREngine` ABC + `TesseractOCREngine` (`pytesseract==0.3.13`, `Pillow==13.0.0`, `eng` language), strict language-code validation, safe PyMuPDF rasterization (`OCR_MAX_DPI=300`, `OCR_MAX_PIXELS=16000000`), bounded concurrency semaphore (`OCR_MAX_CONCURRENCY=2`), per-page/total timeouts, and word-level arithmetic mean confidence calculation (excluding `-1` sentinels).
- **Structured Document Parser (`backend/app/services/doc_parser.py`):** `ParsedDocument` / `ParsedPage` with native-PDF-first strategy, conservative image-coverage OCR fallback for scanned/mixed PDFs, canonical 1-based page numbers (`None` for DOCX/TXT), deterministic 0-based exclusive character offsets (`PAGE_SEPARATOR = "\n\n"`), truncation clamping, and manual-review flagging. Legacy `parse_pdf_bytes`/`parse_docx_bytes`/`extract_text_from_file` preserved.
- **Additive Provenance Schema & Migration (`backend/alembic/versions/0002_non_llm_provenance_and_taxonomy.py`):** Added `extraction_method`, `page_count`, `ocr_confidence`, `needs_manual_review`, `extractor_version` to `candidate_documents`, and `page_number`, `char_start`, `char_end`, `section_name`, `extractor_name` to `candidate_evidences` (verified on both SQLite and PostgreSQL 16: upgrade, schema/FK checks, downgrade, re-upgrade).
- **Upload Integration & Minimal UI Badges:** Persisted extraction metadata on `CandidateDocument` and preserved original files with `needs_manual_review` status when OCR fails/returns empty text; added optional metadata fields to backend/frontend types and extraction/review badges in `CandidateDetailDrawer.tsx`.
- **Docker OCR Support:** Added `tesseract-ocr` and `tesseract-ocr-eng` (`--no-install-recommends`) to `backend/Dockerfile` runtime stage (verified `tesseract 5.5.0` running as non-root `hireflow` user).
- **Tests:** Created `backend/tests/test_ocr_and_spans.py` and extended `backend/tests/test_doc_parser.py` (24 passed, 0 failed, 0 skipped inside Docker with real Tesseract OCR; 34 passed, 2 host-skipped on Windows where Tesseract binary is absent).

### M1.1 Live Integration & Runtime Verification (2026-12-27)
- Backed up active PostgreSQL database (`pg_dump`, `31,310` bytes) externally before migration and tagged rollback images (`hireflowai-backend:pre-m1-1-rollback`, `hireflowai-frontend:pre-m1-1-rollback`).
- Rebuilt Compose `backend`, `migrate`, and `frontend` images with M1 source (`tesseract 5.5.0`, `eng`, non-root `uid=999(hireflow)`).
- Applied Alembic `0002_non_llm_provenance` via `docker compose run --rm migrate` (all 10 new columns, 16 tables, 6 FKs, `users=1`, `audit_events=3` preserved). Note: Compose recreated the `postgres` container during `depends_on` resolution while preserving the `hireflowai_postgres_data` volume.
- Recreated only `backend` and `frontend` (`--no-deps`); all 3 services healthy (`/health` `200`, `/health/ready` `200`, `/auth/status` `bootstrap_required=false`, unauth `/jobs` `401`, frontend `200`).
- Ran real synthetic OCR smoke tests inside the active `backend` container: native PDF (`pymupdf_native`), scanned PDF (`tesseract_ocr`, `conf=0.9143`), mixed 3-page PDF (`mixed_pdf_ocr`, `conf=0.9433`), offset checks, and low-confidence manual-review flag (`0.45 < 0.70`) — all passed.
- Verified unchanged SHA-256 hashes for `hireflow.db`, `backend/hireflow.db`, `.env`, and `backend/.env`, plus unchanged upload counts (`3` root, `22` backend).

### Known Limitations
- Tesseract binary is not installed on the local Windows host (real OCR verified inside Docker image `hireflowai-backend:latest` and `hireflow-backend:m1-test`).
- Visual UI verification of `CandidateDetailDrawer.tsx` extraction badges on a live candidate record is deferred to M2 (active DB has `0` candidates and M2 replaces the Gemini-dependent Candidate Intelligence agent).
- Authenticated admin sign-in could not be exercised automatically without the existing admin password; verified `users=1`, `bootstrap_required=false`, and unauth `401` enforcement.

## v1.0.0 — Production Readiness & Engineering Release (2026-12-27)

### Fixed (Critical & High)
- Fixed live report generation crash (`AttributeError: .trim()` → `.strip()`) in `backend/app/services/evidence_aggregation_service.py`.
- Fixed destructive `backend/tests/conftest.py` fixture to run on an isolated temporary SQLite database with dependency override and hard safety guard.
- Separated resume `EvidenceStatus` (4 states) from `InterviewEvaluationStatus` (5 states via new `requirement_evidence_links.interview_validation_status` column), eliminating the `"Clarification Required"` Pydantic 500 error.
- Scoped interview-derived `CandidateEvidence` to exact `job_requirement_id`, `interview_question_id`, and `interview_answer_id`, fixing duplicate interview evidence in `evidence_chain_service.py`.
- Added explicit relational `requirement_evidence_associations` junction table.
- Fixed `report_version_service.py` in-place JSON mutation (`flag_modified` + dict copy) and carried forward recruiter notes and human decisions on report regeneration.
- Removed DB write side effect (`REPORT_VIEWED`) from `GET /interviews/{id}/report`.
- Fixed `PipelineStatusBanner` to read live database state from `GET /jobs/{id}/pipeline-status`.
- Fixed stale `selectedCandidate` state when switching jobs in `frontend/app/page.tsx`.
- Fixed literal `$\rightarrow$` rendering and substring filter bug (`VALIDATED` matching `PARTIALLY_VALIDATED`).
- Replaced word-count-only answer validation fallback with conservative term-overlap + action + ownership checks.
- Fixed AND-mode boolean bypass, evidence deduplication, and filter auto-rerun in candidate search.
- Fixed relative DB/upload path proliferation by defaulting to absolute `BACKEND_DIR`-rooted paths.
- Fixed `JobAnalyzer` leaving orphan `"Analyzing Job..."` rows when initial analysis fails.
- Removed unsupported `.doc` extension from UI and backend validator.

### Added
- **Candidate Grouping** (`candidate_grouping_service.py`, `GET /jobs/{id}/groups`, UI cohort cards & filter in `JobCoverageTable.tsx`).
- **Authentication & RBAC** (`users`, `user_sessions`, `scrypt` hashing, revocable sessions, one-time `/auth/bootstrap`, `/auth/login`, `/auth/logout`, `/auth/users`, CLI provisioning tool, `AuthGate.tsx`).
- **Separated Agent Modules:** `interview_analysis_agent.py` and `followup_agent.py` (re-exported via `interview_agent.py`).
- **File Upload Security & Storage Abstraction:** `storage_service.py` (local UUID keys + S3 stub), extension/MIME/magic-byte/size/ZIP-bomb checks, authorized `DELETE /jobs/{id}` and `DELETE /candidates/{id}` with file cleanup and anonymized audits.
- **Natural-Language Search Enhancements:** `NOT` / `excluded_terms`, `location`, `minimum_years_experience`, `education`, `certifications`, explicit `retrieval_mode: "structured_deterministic"`.
- **Gemini Resilience & Hardening:** Env-configurable `GEMINI_MODEL`/`GEMINI_TIMEOUT_SECONDS`/`GEMINI_MAX_RETRIES`/`GEMINI_MAX_CONCURRENCY`, non-blocking `asyncio.to_thread` + semaphore + jittered exponential backoff, `<untrusted_document_content>` prompt-injection delimiters, optional contact PII redaction.
- **Observability:** Structured JSON redacting logger, `X-Request-ID` middleware, security headers, `GET /api/v1/health/ready` readiness probe.
- **Database & Deployment:** Alembic migration `0001_initial_schema.py`, `scripts/migrate_sqlite_to_postgres.py`, `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.gitignore`, `.env.example`.
- **Golden Demo Upgrade:** Seeds 3 intentionally distinct ML Engineer candidates (`Aarav Sharma`, `Meera Nair`, `Kabir Patel`).
- **Regression Tests:** `test_candidate_grouping.py`, `test_evidence_graph_and_report_integrity.py`, `test_security_and_auth.py`, `test_live_gemini.py` (opt-in).

### Release Verification Fixes (2026-12-27)
- Fixed missing `greenlet` dependency in `backend/requirements.txt` (`sqlalchemy>=2.0.28` → `sqlalchemy[asyncio]>=2.0.28`).
- Fixed `import app.models` shadowing the FastAPI `app` instance in `backend/tests/conftest.py` and added `test_engine.dispose()` cleanup for Windows SQLite temp-dir teardown.
- Updated `test_interview_agent.py` and `test_answer_analysis_agent.py` to use the isolated `db` fixture instead of importing `AsyncSessionLocal` directly.
- Fixed `followup_agent.py` suppressing adaptive follow-ups when vague affirmative answers were classified as `not_validated` by Gemini.
- Updated `test_candidate_agent.py` and `test_mapping_agent.py` to respect quote-grounding confidence downgrade and FK enforcement (plus added ungrounded-quote regression test).
- Fixed all 13 React 19 `react-hooks/set-state-in-effect` ESLint errors and 13 warnings across `frontend/app/page.tsx` and workspace components (`eslint` exits `0`).
- Added `required: false` for `env_file` entries in `docker-compose.yml` so config validation and CI runs work with explicit env vars / `--env-file`.

### Final QA, Security & E2E Hardening (2026-12-27)
- Resolved **all 13 npm vulnerabilities** (`2 critical, 3 high, 8 moderate` → **`0 total`**) via compatible `npm audit fix` plus non-breaking upgrade of `next` and `eslint-config-next` from `16.3.5` to `16.5.3`.
- Added Playwright browser E2E suite (`frontend/playwright.config.ts`, `frontend/tests/e2e/recruiter-workflow.spec.ts`, `backend/tests/run_e2e_backend.py`) covering the complete 24-step recruiter workflow on isolated synthetic data (**PASSED** in `4.1s`).
- Added extended opt-in live Gemini chain test (`backend/tests/test_live_gemini_extended.py`).
- Executed full backend regression suite (`35 passed, 0 failed, 2 skipped` opt-in live).
- Rebuilt & verified final RC Docker Compose stack (`hireflow_rc`) with Next.js `16.5.3`, PostgreSQL 16, Alembic `0001_initial_schema`, auth/RBAC, restart persistence, delete, and logout revocation.
