# HireFlow — Remaining Work & Known Limitations

## Completed Verification (2026-12-27)
- [x] **Milestone 1 (Document Extraction, Page Spans & OCR Foundation):** `ocr_service.py`, structured `doc_parser.py`, Alembic `0002_non_llm_provenance` (verified on SQLite & PostgreSQL 16), `tesseract-ocr 5.5.0` (`eng`) in `backend/Dockerfile`, 24/24 real-OCR tests passing inside Docker (`hireflow-backend:m1-test`), local pytest 34 passed / 2 host-skipped, frontend `tsc` + `eslint` clean.
- [x] **Milestone 1.1 (Live Integration & Runtime Verification):** Backed up live PG (`31,310` bytes), preserved rollback tags, rebuilt `backend`/`migrate`/`frontend`, applied `0002_non_llm_provenance`, verified all 3 services healthy, passed real OCR smoke tests inside active `backend` container (native/scanned/mixed/low-conf/offsets), verified SQLite & `.env` hashes unchanged. *(Interactive admin login check & visual `CandidateDetailDrawer` badge check deferred — no existing candidates in DB and admin password not provided.)*
- [x] Created clean Python 3.11.6 environment at `backend/.venv-release` (`sqlalchemy[asyncio]`/`greenlet` packaging bug fixed).
- [x] **Full backend regression suite PASSED:** `35 passed, 0 failed, 2 skipped (opt-in live)` (`exit 0`).
- [x] **npm security audit cleared to 0 vulnerabilities** (down from 13: 2 critical, 3 high, 8 moderate) via `npm audit fix` + `next@16.5.3` & `eslint-config-next@16.5.3`.
- [x] **Frontend checks PASSED:** `npm ci`, `npm audit` (0 vulns), `npx tsc --noEmit` (`0`), `npm run lint` (`0 errors, 0 warnings`), `npm run build` (`Next.js 16.5.3`, standalone).
- [x] **Playwright 24-step browser E2E PASSED** (`1 passed` in `4.1s`, `exit 0`, isolated temp SQLite + synthetic candidates, zero unexpected HTTP/console errors).
- [x] **Live Gemini verified (`gemini-3.6-flash`):** HTTP 200 structured JSON verified for Job Intelligence, Search Intent, Interview Analysis & Adaptive Follow-Up; `HTTP 429` exponential backoff with jitter verified live.
- [x] **Final RC Docker Compose stack verified (`hireflow_rc`):** `postgres:16-alpine`, Alembic `0001_initial_schema`, non-root backend & standalone Next.js 16.5.3 frontend, `/health`, `/health/ready`, auth/RBAC, disabled `/demo/seed`, restart persistence, delete, logout revocation, and clean teardown.
- [x] Confirmed original SQLite databases (`hireflow.db`, `backend/hireflow.db`) remain bit-for-bit unchanged (matching SHA-256).

## Remaining Items (Non-Blocking for Private Staging / Controlled Production)
- [ ] Run `RUN_LIVE_GEMINI_TESTS=true pytest tests/test_live_gemini_extended.py -v` once daily free-tier Gemini quota resets (or with a billed key) to finish live smoke coverage for Candidate Intelligence, Requirement Mapping, Interview Planning, and Report Generation.
- [ ] Remove any real personal candidate resumes from local `backend/uploads/resumes/` and reconcile pre-existing SQLite DBs before sharing/publishing.
- [ ] Optional polish: have `GET /plan` & `GET /report` return `200 null` instead of `404` when uncreated to avoid expected 404 console noise in DevTools.
- [ ] Note `fitz` deprecation warning (`PyMuPDF` recommends `import pymupdf`) and `pytest-asyncio` `asyncio_default_fixture_loop_scope` warning.
- [ ] Complete `S3StorageAdapter` (`boto3`) for multi-replica cloud deployments.
- [ ] Add automated retention-policy cleanup job (`DATA_RETENTION_DAYS`).
- [ ] Configure TLS termination and edge rate limiting on `/auth/login` and AI-invoking endpoints before public exposure.
- [ ] Obtain independent legal/security compliance review before processing regulated hiring data at scale.
