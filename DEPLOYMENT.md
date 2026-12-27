# HireFlow — Deployment Guide

## 1. Prerequisites
- Docker Engine 24+ and Docker Compose v2+
- A valid Google Gemini API key
- A domain / reverse proxy with TLS (Caddy, Nginx, Traefik, or cloud load balancer)

## 2. Configure Environment
```bash
cp .env.example .env
```
Populate every placeholder value in `.env`:
- `POSTGRES_PASSWORD` — strong random database password
- `AUTH_SECRET_KEY` — 32+ random characters (`python -c "import secrets; print(secrets.token_urlsafe(48))"`)
- `GEMINI_API_KEY` — Google AI Studio / Vertex-compatible Gemini key
- `GEMINI_MODEL` — verify active model name against your Gemini account
- `NEXT_PUBLIC_API_URL` — public HTTPS URL of backend API (e.g., `https://api.example.com/api/v1`)
- `CORS_ORIGINS` — JSON array of trusted HTTPS frontend origins (no `localhost` or `*` in production)

## 3. Build & Launch (Portable Docker Compose)
```bash
docker compose build
docker compose up -d
```
Startup sequence:
1. `postgres` starts and passes `pg_isready`.
2. `migrate` runs `alembic upgrade head` against PostgreSQL and exits `0`.
3. `backend` starts non-root Uvicorn workers (2 workers), mounts `hireflow_uploads` volume, and passes `/api/v1/health/ready`.
4. `frontend` serves the standalone Next.js production build as non-root `nextjs` user.

## 4. Provision First Admin Account
Either visit the frontend URL to complete the one-time bootstrap form, or run:
```bash
docker compose exec backend python -m app.cli.create_user \
  --email admin@yourcompany.com --name "Workspace Admin" --role admin
```

## 5. Migrating Existing SQLite Data to PostgreSQL
1. Always back up the SQLite file first.
2. Ensure target PostgreSQL schema is upgraded: `alembic upgrade head`.
3. Run:
   ```bash
   python backend/scripts/migrate_sqlite_to_postgres.py \
     --source /path/to/hireflow.db \
     --target postgresql+asyncpg://user:pass@host:5432/hireflow \
     --backup-dir ./backups
   ```
4. Compare printed row counts (`source=X target=Y`) across every table.
5. Retain the original SQLite backup until verified in production.

## 6. Health Checks, Backups & Rollback
- **Liveness:** `GET /api/v1/health`
- **Readiness:** `GET /api/v1/health/ready` (verifies DB connectivity + storage writability + Gemini config flag)
- **PostgreSQL backup:**
  ```bash
  docker compose exec postgres pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" > backup_$(date +%Y%m%d).sql
  ```
- **Uploads backup:** back up the `hireflow_uploads` Docker volume regularly.
- **Upgrade / Rollback:** pull/build tagged images, run `docker compose run --rm migrate`, then `docker compose up -d`. To roll back schema, use `alembic downgrade -1` only after verifying data backup.

## 7. Reverse Proxy / TLS Note
Expose only port `443` publicly via Nginx/Caddy/Traefik forwarding to `frontend:3000` and `backend:8000`. Keep `SESSION_COOKIE_SECURE=true` in production. Apply request-body limits (`client_max_body_size 12m`) and rate limits on `/api/v1/auth/login`.

## 8. OCR & Alembic Migration `0002_non_llm_provenance`
- **Docker OCR:** `backend/Dockerfile` installs `tesseract-ocr` and `tesseract-ocr-eng` (`--no-install-recommends`) accessible to the non-root `hireflow` user (`tesseract 5.5.0`). No external API or GPU is required.
- **Windows Local Development:** Install Tesseract OCR (with English language data) and add its install directory (e.g., `C:\Program Files\Tesseract-OCR`) to `PATH` if testing scanned-PDF OCR outside Docker. When absent locally, native PDF/DOCX/TXT extraction continues working and scanned PDFs safely flag `needs_manual_review = true`.
- **OCR Environment Variables** (defaults in `.env.example` / `backend/.env.example`):
  - `OCR_ENABLED=true`, `OCR_LANGUAGES=eng`, `OCR_DPI=200`, `OCR_MAX_DPI=300`, `OCR_MAX_PIXELS=16000000`
  - `OCR_PAGE_TIMEOUT_SECONDS=15`, `OCR_TOTAL_TIMEOUT_SECONDS=90`, `OCR_MAX_CONCURRENCY=2`
  - `OCR_MIN_NATIVE_CHARS=40`, `OCR_MIN_IMAGE_COVERAGE=0.25`, `OCR_REVIEW_CONFIDENCE_THRESHOLD=0.70`
- **Schema Upgrade:** Back up the database first, then run `alembic upgrade head` (applies additive `0002_non_llm_provenance` on both PostgreSQL 16 and SQLite). To roll back on a backed-up DB, run `alembic downgrade 0001_initial_schema`.

## 9. Single-Project Vercel Services Deployment (`submission-v1`)
- **Production URL:** [https://hireflow-brown.vercel.app](https://hireflow-brown.vercel.app)
- **Project:** `eshantbhardwaj1-1526/hireflow` (`Hobby`, `$0/mo`)
- **Configuration:** Root [`vercel.json`](vercel.json) routes `/api/(.*)` → `backend` (Docker Container Runtime, `backend/Dockerfile`, `PORT=80`, `WEB_CONCURRENCY=1`, `OCR_MAX_CONCURRENCY=1`) and `/(.*)` → `frontend` (Next.js `16.5.3`, `NEXT_PUBLIC_API_URL=/api/v1`).
- **Managed Services:**
  - Neon PostgreSQL (`hireflow-db`, `free_v3`, `iad1`, Alembic `0002_non_llm_provenance`, `AUTO_CREATE_TABLES_ON_STARTUP=false`)
  - Private Vercel Blob (`hireflow-resumes`, `access="private"`, `iad1`, `STORAGE_BACKEND=vercel_blob`)
- **Upload Limit on Vercel:** `MAX_UPLOAD_SIZE_BYTES=4194304` (4 MiB, safely below Vercel's 4.5 MB request-body ceiling). Local Docker retains `10485760` (10 MB).
- **Promoting Changes:** Develop on `main`; cherry-pick or merge approved releases to `submission-v1`, then run `vercel deploy --prod`. Keep tag `hackathon-submission-v1` untouched as the original submission marker.
- **Note:** Connect GitHub Login Connection in Vercel Account Settings to enable automatic push-triggered builds from `submission-v1`.
