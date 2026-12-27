# HireFlow Development Rules

## Project
HireFlow is an evidence-grounded AI recruitment intelligence platform for the Agentic AI Hackathon.

Problem Statement:
HireFlow — AI Candidate Screening & Interview Intelligence Agent.

## Core Product Principle

HireFlow is NOT an autonomous hiring decision system.

The system organizes candidate evidence, maps evidence to job requirements, identifies uncertainty, prepares interviews, analyzes interview evidence, and generates recruiter-facing insights.

The final hiring decision always remains with the human recruiter/hiring team.

## Core Workflow

Job Description
→ Requirement Extraction
→ Candidate Resume Processing
→ Evidence Extraction
→ Requirement/Evidence Mapping
→ Candidate Intelligence
→ Interview Planning
→ Adaptive Follow-up
→ Interview Evidence
→ Requirement Coverage
→ Evaluation Report
→ Audit Trail

## Technical Architecture

Frontend:
- Next.js
- TypeScript
- Tailwind CSS
- shadcn/ui

Backend:
- Python
- FastAPI

Database:
- PostgreSQL / Supabase
- pgvector where useful

AI:
- Gemini API
- Structured JSON outputs
- Agent-based workflow

Document Processing:
- PyMuPDF for native PDF text extraction + page rasterization
- Tesseract OCR (`pytesseract`, `eng`, CPU-only) fallback for scanned/mixed PDF pages
- python-docx for DOCX, UTF-8 parser for TXT
- Canonical 1-based page numbers (`null` for DOCX/TXT) and 0-based exclusive char offsets

## Engineering Principles

1. Prefer simple, reliable implementations over unnecessary complexity.
2. Build the MVP first.
3. Do not introduce microservices unless absolutely necessary.
4. Keep frontend and backend clearly separated.
5. Use typed schemas for API requests/responses.
6. Use Pydantic models for backend AI outputs.
7. Never trust raw LLM output without schema validation.
8. Preserve evidence provenance.
9. Every important AI insight should be traceable to source evidence.
10. Never treat absence of resume evidence as proof that a candidate lacks a skill.
11. Distinguish:
   - Evidenced
   - Partially Evidenced
   - Needs Validation
   - Not Found in Submitted Material
12. Do not create an autonomous hire/reject recommendation.
13. Keep sensitive or irrelevant personal information out of evaluation logic.
14. Do not hard-code candidate data into the application.
15. Use environment variables for API keys and secrets.
16. Never expose API keys to the frontend.

## Evidence Model

Evidence is a first-class entity.

Evidence should contain:
- candidate_id
- source_document_id
- evidence_type
- claim
- source_text
- source_location where available
- confidence
- validation_status

Requirement/evidence relationships must be persisted.

## AI Architecture

Use specialized logical agents:

- Job Intelligence Agent
- Candidate Intelligence Agent
- Requirement Mapping Agent
- Candidate Grouping Agent
- Interview Planner Agent
- Adaptive Follow-up Agent
- Interview Analysis Agent
- Report Generation Agent
- Candidate Search Agent

Do not implement every agent as an independent server.

Use a shared state/orchestration architecture.

## UI Principles

The UI should look like a modern professional recruitment SaaS product.

Prioritize:
- clarity
- evidence
- requirement mapping
- recruiter workflow
- explainability

Avoid:
- excessive gradients
- unnecessary animations
- generic AI-chatbot UI
- fake metrics
- meaningless percentage scores

## Development Workflow

Before implementing a major feature:
1. Inspect the existing code.
2. Explain the implementation plan.
3. Implement the smallest complete version.
4. Run tests/type checks.
5. Verify the feature in the browser where appropriate.
6. Fix errors before moving on.

Do not rewrite working modules unnecessarily.

## Hackathon Priority

The most important working flow is:

JD
→ Requirements
→ Resume
→ Evidence
→ Requirement Mapping
→ Interview Questions
→ Adaptive Follow-up
→ Interview Report

Build this before secondary features.