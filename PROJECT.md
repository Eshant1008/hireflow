# HireFlow — Project Overview & Scope

## Mission
HireFlow assists human recruiters in screening candidates and conducting structured, evidence-grounded interviews.

## Core Workflow
```text
Job Description
  → Structured Requirements
  → Candidate Resume Ingestion
  → Candidate Evidence Extraction
  → Requirement Mapping (4-state EvidenceStatus)
  → Candidate Grouping (4 multi-label cohorts)
  → Interview Planning
  → Adaptive Follow-Up (depth ≤ 2)
  → Interview Analysis (5-state InterviewEvaluationStatus)
  → Standardized Evaluation Report (versioned)
  → Natural-Language Candidate Search (deterministic structured)
  → Evidence Graph & Audit Trail
```

## Non-Negotiable Product Rules
1. No autonomous `HIRE` / `REJECT` decisions.
2. No opaque candidate-quality scores or rankings.
3. Missing evidence (`Not Found in Submitted Material` / `Not Evaluated`) never proves lack of skill.
4. Resume evidence states and interview evaluation states remain separate.
5. Every important AI insight references real persisted evidence IDs or states uncertainty explicitly.
6. Human recruiter notes and decisions are stored separately from AI output and preserved across report regeneration.

## Status Summary (v1.0.0 + Non-LLM M1)
All 11 original MVP requirements and all 9 logical agent responsibilities remain operational. **Milestone 1 (Document Extraction, Page Spans & OCR Foundation)** is complete: native-first PDF extraction, CPU-based Tesseract OCR fallback (`eng`) for scanned/mixed PDFs, canonical zero-based character offsets, OCR confidence & manual-review flags, and additive Alembic migration `0002_non_llm_provenance` (verified on both SQLite and PostgreSQL 16). Milestones 2–7 (skill taxonomy, non-LLM agents, Gemini removal) have not started yet. See `CHANGELOG.md` and `TODO.md`.
