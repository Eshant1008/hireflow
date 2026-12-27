# HireFlow — System Architecture

## High-Level Architecture
```text
Browser / Recruiter UI (Next.js 16, React 19, TypeScript)
  └─ frontend/app/page.tsx (9-tab workspace wrapped in AuthGate)
  └─ frontend/lib/api-client.ts (credentials + Bearer token)
          │
          ▼ HTTP/JSON + multipart/form-data
FastAPI Backend (backend/app/main.py)
  ├─ Middleware: X-Request-ID correlation, security headers, restricted CORS
  ├─ Auth: scrypt + DB-backed revocable sessions (users, user_sessions)
  ├─ Routers (app/api/v1/): health, auth, jobs, candidates, interviews, audit, demo
  ├─ Storage Adapter (app/services/storage_service.py): local (UUID keys) | s3 stub
  ├─ Document Parser (app/services/doc_parser.py): PyMuPDF native-first + page/char offsets, python-docx, TXT + magic bytes
  ├─ OCR Adapter (app/services/ocr_service.py): CPU-only Tesseract (`pytesseract`, `eng`), DPI/pixel/concurrency/timeout guards
  ├─ Services: candidate_grouping, evidence_retriever, evidence_aggregation,
  │            requirement_evaluation, report_version, interview_report,
  │            evidence_chain, search_service, demo_seed
  └─ Gemini Gateway (app/services/gemini_service.py)
       ├─ Env-configured model, timeout, retries, concurrency semaphore
       ├─ Non-blocking asyncio.to_thread + exponential backoff with jitter
       ├─ Prompt-injection boundary tags (<untrusted_document_content>)
       └─ Optional contact PII redaction before external AI calls
          │
          ▼ SQLAlchemy 2.0 Async + Alembic
SQLite (dev / isolated tests)  |  PostgreSQL 16 (production)
```

## Nine Logical Agent Responsibilities
| # | Responsibility | Implementation | AI / Deterministic | Fallback |
|---|---|---|---|---|
| 1 | Job Intelligence | `app/agents/job_agent.py` | Gemini structured output | Explicit `AIServiceError` (never fabricates requirements) |
| 2 | Candidate Intelligence | `app/agents/candidate_agent.py` | Gemini structured output + verbatim quote check | Explicit `AIServiceError` (never fabricates profiles) |
| 3 | Requirement Mapping | `app/agents/mapping_agent.py` + `evidence_retriever.py` | Word-boundary retriever + Gemini + ID validation | Safe `Needs Validation` with retrieved IDs |
| 4 | Candidate Grouping | `app/services/candidate_grouping_service.py` | Deterministic multi-label Python | Always deterministic |
| 5 | Interview Planning | `app/agents/interview_agent.py` | Gemini priority-ordered planner | `_deterministic_fallback_plan` |
| 6 | Adaptive Follow-Up | `app/agents/followup_agent.py` | Policy + Gemini targeted probe (depth cap 2) | Deterministic missing-aspect probe |
| 7 | Interview Analysis | `app/agents/interview_analysis_agent.py` | Gemini sufficiency & contradiction analysis (uses prior answers) | Conservative term+action+ownership check (never word-count-only) |
| 8 | Report Generation | `app/agents/interview_report_agent.py` + `interview_report_service.py` | Gemini synthesis + DB reconciliation | Schema-valid deterministic report |
| 9 | Candidate Search | `app/agents/search_agent.py` + `search_service.py` | Gemini `SearchPlan` + deterministic structured retrieval | Regex/keyword `SearchPlan` parser |

## Evidence Graph Schema & State Separation
- **`candidate_documents` (extended in `0002_non_llm_provenance`):** Adds `extraction_method`, `page_count`, `ocr_confidence` (0.0–1.0 arithmetic mean of valid word confidences excluding `-1`), `needs_manual_review` (default `false`), and `extractor_version`.
- **`candidate_evidences`:** Stores resume and interview evidence with explicit nullable FKs (`document_id`, `job_requirement_id`, `interview_question_id`, `interview_answer_id`), `validation_status`, plus nullable provenance span columns added in `0002_non_llm_provenance` (`page_number`, `char_start`, `char_end`, `section_name`, `extractor_name`).

## Document Extraction & Canonical Offset Convention
- `page_number` is **1-based** for PDF pages and `null` for non-paginated formats (`.docx`, `.txt`).
- `document_char_start` (inclusive) and `document_char_end` (exclusive) are **0-based** indexes into `ParsedDocument.full_text`.
- Non-empty page texts are joined with the deterministic separator `"\n\n"` so `full_text[start:end] == page.text` holds identically for every page prior to max-character truncation.
- OCR runs conservatively **only** on PDF pages with low native alphanumeric text (`< OCR_MIN_NATIVE_CHARS`) and embedded image coverage (`>= OCR_MIN_IMAGE_COVERAGE` or `< 15` alphanumeric chars). Blank pages and text-sufficient pages skip OCR.
- OCR confidence below `OCR_REVIEW_CONFIDENCE_THRESHOLD` (`0.70`), empty OCR output, timeouts, unavailable OCR binaries, oversized pages, or corrupted pages set `needs_manual_review = true` while preserving the original file.
- **`requirement_evidence_links`:**
  - `status`: **strictly** `EvidenceStatus` (`Evidenced`, `Partially Evidenced`, `Needs Validation`, `Not Found in Submitted Material`).
  - `interview_validation_status`: **separately** stores `InterviewEvaluationStatus` (`Validated`, `Partially Validated`, `Clarification Required`, `Unresolved`, `Not Evaluated`).
  - Unique constraint on `(candidate_id, job_requirement_id)`.
- **`requirement_evidence_associations`:** Explicit relational many-to-many junction table linking each `requirement_evidence_links` row to all supporting `candidate_evidences` items tagged with `source_phase` (`resume` | `interview`).
- **`interview_answers`:** Append-only revisions (`revision_number`, `is_latest`) preserving answer history.
- **`reports`:** Immutable versioned rows preserving `recruiter_notes_json` and `recruiter_decision` separately from AI output.

## Search Mode Disclosure
`SearchPlan.retrieval_mode` is explicitly set to `"structured_deterministic"`. Vector/embedding search (`pgvector`) is **not** implemented in v1.0.0.

## Vercel Services Cloud Architecture (`submission-v1`)
- **Single Vercel Project (`hireflow`):** [https://hireflow-brown.vercel.app](https://hireflow-brown.vercel.app) (defined in root [`vercel.json`](vercel.json))
  - **`frontend` service (`frontend/`):** Native Next.js 16.5.3 runtime with `NEXT_PUBLIC_API_URL=/api/v1` (same-origin).
  - **`backend` service (`backend/`):** Vercel Container Runtime (`backend/Dockerfile`, non-root `uid=999(hireflow)`, `tesseract 5.5.0` `eng`, `PORT=80`, `WEB_CONCURRENCY=1`, `OCR_MAX_CONCURRENCY=1`).
  - **Rewrites:** `/api/(.*)` → `backend`; `/(.*)` → `frontend`.
- **Database:** Neon PostgreSQL (`free_v3`, `iad1`, Alembic `0002_non_llm_provenance`) via Vercel Marketplace; URL normalized automatically to `postgresql+asyncpg://` with `ssl="require"` in `config.py` / `database.py`.
- **Storage:** Private Vercel Blob store (`hireflow-resumes`, `access="private"`, `iad1`) via `VercelBlobStorageAdapter` (`vercel-blob>=0.5.0`); authorized server-side download endpoint `GET /api/v1/candidates/{candidate_id}/documents/{document_id}/download`.
