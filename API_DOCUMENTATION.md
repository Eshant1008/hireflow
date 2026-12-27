# HireFlow — API Reference (`/api/v1`)

All endpoints except `/health`, `/health/ready`, `/auth/status`, `/auth/bootstrap`, `/auth/login`, and `/auth/logout` require an authenticated session (`Authorization: Bearer <token>` or HttpOnly `hireflow_session` cookie).

## Health
- `GET /health` — Liveness probe
- `GET /health/ready` — Readiness probe (DB, storage, config flags)

## Authentication
- `GET /auth/status` — Discovery (`auth_enabled`, `bootstrap_required`, `authenticated`, `user`)
- `POST /auth/bootstrap` — One-time initial admin creation (blocked once any user exists)
- `POST /auth/login` — Email/password sign-in; sets session cookie + returns bearer token
- `POST /auth/logout` — Revokes active session and clears cookie
- `GET /auth/me` — Current authenticated user
- `POST /auth/users` *(admin)* — Provision recruiter/admin user
- `GET /auth/users` *(admin)* — List provisioned users

## Jobs
- `POST /jobs` — Create job
- `GET /jobs` — List jobs with requirements
- `GET /jobs/{job_id}` — Get job detail
- `DELETE /jobs/{job_id}` — Delete job, cascaded records, and stored candidate files
- `GET /jobs/{job_id}/requirements` — List structured requirements
- `POST /jobs/{job_id}/analyze` — Parse JD (text or `.pdf`/`.docx`/`.txt`) via Job Intelligence Agent

## Candidates, Mapping, Grouping & Search
- `POST /jobs/{job_id}/candidates/upload` — Upload one or more resumes (per-file error isolation; partial warnings returned in `X-Upload-Errors` header). Each `CandidateDocument` now includes `extraction_method`, `page_count`, `ocr_confidence`, `needs_manual_review`, `extractor_version`, and transient `extraction_warnings` (when applicable). If OCR fails or returns empty text for a scanned PDF, the original file is preserved and the candidate is stored with `status: "needs_manual_review"`.
- `GET /jobs/{job_id}/candidates` — List candidates for a job
- `GET /candidates/{candidate_id}` — Candidate detail + evidence
- `DELETE /candidates/{candidate_id}` — Delete candidate, documents, and stored files (anonymized audit retained)
- `GET /candidates/{candidate_id}/evidence` — Candidate evidence items
- `GET /candidates/{candidate_id}/evidence-chain` — Scoped end-to-end Evidence Graph per requirement
- `POST /jobs/{job_id}/candidates/{candidate_id}/analyze` — Run Requirement Mapping Agent
- `GET /jobs/{job_id}/candidates/{candidate_id}/requirements` — Mapped links (separate `status` and `interview_validation_status`)
- `GET /jobs/{job_id}/coverage` — Non-scoring coverage counts per candidate
- `GET /jobs/{job_id}/groups?group=...` — Multi-label evidence-based Candidate Grouping
- `GET /jobs/{job_id}/pipeline-status?candidate_id=...` — Real DB-backed pipeline status flags
- `POST /candidates/search` (alias `/search`) — Structured deterministic candidate search (`AND`/`OR`/`NOT`, skills, education, certs, location, min years, coverage, source)
- `GET /candidates/search/suggestions` (alias `/search/suggestions`) — Suggested queries

## Interviews & Reports
- `POST /interviews/jobs/{job_id}/candidates/{candidate_id}/interview-plan` (alias `/plan`) — Generate plan (preserves recruiter-modified/custom questions)
- `GET /interviews/candidates/{candidate_id}/plan` (alias `/candidate/{candidate_id}`) — Fetch active plan
- `GET /interviews/{interview_id}` — Get interview by ID
- `GET /interviews/{interview_id}/workspace` — Interview + live progress counts
- `POST /interviews/{interview_id}/regenerate` — Regenerate full plan (preserving recruiter questions)
- `POST /interviews/{interview_id}/questions` — Add custom question
- `PATCH /interviews/{interview_id}/questions/{question_id}` — Edit question
- `DELETE /interviews/{interview_id}/questions/{question_id}` — Delete question
- `POST /interviews/{interview_id}/questions/{question_id}/regenerate` — Regenerate single question
- `POST /interviews/{interview_id}/questions/{question_id}/answer` — Append answer revision, run Interview Analysis + Adaptive Follow-Up agents, create requirement-scoped interview evidence, update `interview_validation_status`
- `POST /interviews/{interview_id}/questions/{question_id}/override` — Recruiter status/note override
- `POST /interviews/{interview_id}/questions/{question_id}/skip` — Mark skipped
- `POST /interviews/{interview_id}/report` — Generate/regenerate reconciled versioned report (preserves notes & decision)
- `GET /interviews/{interview_id}/report` — Read-only latest report
- `GET /interviews/{interview_id}/reports` — List report versions
- `GET /interviews/reports/{report_id}` — Fetch specific version
- `POST /interviews/reports/{report_id}/notes` — Append recruiter note
- `POST /interviews/reports/{report_id}/decision` — Update human recruiter decision

## Audit & Demo
- `GET /audit/events` — Filtered audit timeline
- `POST /demo/seed` *(admin; disabled in production)* — Seed 3-candidate ML Engineer demo dataset
