# HireFlow — Security & Privacy Policy

## Authentication & Authorization
- **Password Hashing:** Standard-library memory-hard `scrypt` (`n=16384, r=8, p=1`) with per-user random salt and constant-time `hmac.compare_digest`.
- **Sessions:** Cryptographically random 48-byte tokens stored as SHA-256 hashes in `user_sessions` with expiry and explicit server-side revocation on logout. Delivered via `HttpOnly`, `SameSite=Lax` cookie (`Secure` in production) and `Authorization: Bearer`.
- **Controlled Provisioning:** No unrestricted public signup. `POST /api/v1/auth/bootstrap` works **only** when zero users exist. Subsequent accounts require `admin` role (`POST /api/v1/auth/users`) or CLI (`python -m app.cli.create_user`).
- **RBAC:** `admin` and `recruiter` roles. `/demo/seed` and `/auth/users` require `admin`; `/demo/seed` is hard-disabled when `ENVIRONMENT=production`.
- **Single-Organization Scope:** v1.0 targets a single organization deployment (`ORGANIZATION_NAME`). Do not treat it as multi-tenant SaaS without row-level tenant isolation.

## Production Configuration Guards
When `ENVIRONMENT=production`, startup validation fails unless:
- `DEBUG=false` and `SQL_ECHO=false`
- `AUTH_ENABLED=true`
- `AUTH_SECRET_KEY` length ≥ 32
- `CORS_ORIGINS` excludes `localhost`, `127.0.0.1`, and `*`
- `DATABASE_URL` is non-SQLite (PostgreSQL)

## File Upload Security
- Allowlist: `.pdf`, `.docx`, `.txt` only (legacy binary `.doc` rejected).
- Maximum upload size: `MAX_UPLOAD_SIZE_BYTES` (default 10 MB).
- MIME validation + magic-byte checks (`%PDF-`, `PK\x03\x04` with `word/document.xml` and ZIP expansion limit, null-byte check for TXT).
- PDF page limit (`40` pages) and extracted text truncation (`250,000` chars).
- Files are stored under random UUID filenames outside any public static directory; display filenames are sanitized with `os.path.basename` + regex allowlist.

## OCR Security & Resource Controls
- CPU-only local Tesseract execution (`tesseract-ocr`, `eng`) with zero external AI calls for document parsing.
- `OCR_LANGUAGES` strictly validated against `^[a-zA-Z0-9_+]+$` to prevent CLI flag injection; zero `shell=True` calls.
- Rendered page ceilings enforced **before** pixmap allocation (`OCR_MAX_DPI=300`, `OCR_MAX_PIXELS=16000000`).
- Bounded concurrency (`OCR_MAX_CONCURRENCY=2`) and per-page / total document timeouts (`15s` / `90s`).
- Non-root `hireflow` user execution inside Docker; temporary streams closed promptly with zero temp-file leaks.
- Uncertain/low-confidence/failed OCR outputs never fabricate text and are explicitly flagged `needs_manual_review = true`.

## AI Prompt Injection & PII Minimization
- External document content (JDs, resumes, interview answers, search queries) is wrapped in `<untrusted_document_content>` delimiter tags with explicit system-instruction boundaries.
- Every LLM output is strictly Pydantic-validated; returned `evidence_ids` are checked against retrieved DB records.
- `REDACT_PII_BEFORE_AI=true` redacts email addresses and phone numbers before sending text to mapping, interview analysis, and follow-up prompts.
- **External AI Disclosure:** Submitted resume and interview content is sent to Google Gemini when AI analysis is invoked. Configure provider data-processing terms appropriately for your organization.

## Privacy, Logging & Deletion
- Structured JSON logs automatically redact API keys, bearer tokens, and email addresses. Raw resume text is never logged.
- `DELETE /api/v1/candidates/{id}` and `DELETE /api/v1/jobs/{id}` delete stored files and cascaded DB rows, recording anonymized audit entries without deleted candidate PII.
- **Compliance Disclaimer:** No claim of GDPR, SOC 2, EEOC, or other regulatory compliance is made without independent legal and security audit.

## Pre-Deployment Checklist
- [ ] Generate strong `AUTH_SECRET_KEY` and `POSTGRES_PASSWORD`.
- [ ] Remove any real candidate files from local `uploads/resumes/`.
- [ ] Put TLS termination (reverse proxy / load balancer) in front of frontend and backend.
- [ ] Configure rate limiting on `/api/v1/auth/login` and AI routes at the reverse proxy/edge.
