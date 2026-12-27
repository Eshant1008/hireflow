import json
from typing import Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.interview import Interview, InterviewQuestion
from app.models.job import Job
from app.models.evidence import CandidateEvidence, RequirementEvidenceLink
from app.models.report import Report


def _safe_json_list(val: Any) -> List[Any]:
    if val is None:
        return []
    if isinstance(val, list):
        return val
    if isinstance(val, str):
        try:
            parsed = json.loads(val)
            return parsed if isinstance(parsed, list) else []
        except Exception:
            return []
    return []


async def aggregate_interview_context(
    db: AsyncSession,
    interview_id: str,
) -> Dict[str, Any]:
    """
    Collects complete, evidence-grounded context for report generation from persisted records.
    """
    stmt = (
        select(Interview)
        .where(Interview.id == interview_id)
        .options(
            selectinload(Interview.questions).selectinload(InterviewQuestion.answers),
            selectinload(Interview.candidate),
        )
    )
    result = await db.execute(stmt)
    interview = result.scalar_one_or_none()

    if not interview:
        raise ValueError(f"Interview with ID {interview_id} not found.")

    candidate = interview.candidate
    candidate_name = "Candidate"
    if candidate:
        full = f"{candidate.first_name or ''} {candidate.last_name or ''}".strip()
        candidate_name = full or "Candidate"

    job_stmt = select(Job).where(Job.id == interview.job_id).options(selectinload(Job.requirements))
    job_res = await db.execute(job_stmt)
    job = job_res.scalar_one_or_none()

    ev_stmt = select(CandidateEvidence).where(CandidateEvidence.candidate_id == interview.candidate_id)
    ev_res = await db.execute(ev_stmt)
    all_evidence = list(ev_res.scalars().all())

    link_stmt = select(RequirementEvidenceLink).where(RequirementEvidenceLink.candidate_id == interview.candidate_id)
    link_res = await db.execute(link_stmt)
    all_links = list(link_res.scalars().all())

    prev_rep_stmt = (
        select(Report)
        .where(Report.interview_id == interview_id)
        .order_by(Report.version.desc())
        .limit(1)
    )
    prev_rep_res = await db.execute(prev_rep_stmt)
    previous_report = prev_rep_res.scalar_one_or_none()

    reqs_data = []
    if job and job.requirements:
        for r in job.requirements:
            reqs_data.append({
                "id": r.id,
                "name": r.name or r.requirement_text,
                "description": r.description or r.requirement_text,
                "category": r.category or "technical_skill",
                "importance": r.importance or "must_have",
            })

    resume_ev_data = []
    interview_ev_data = []
    for ev in all_evidence:
        item = {
            "id": ev.id,
            "claim": ev.claim,
            "source_text": ev.source_text,
            "evidence_type": ev.evidence_type,
            "source_location": ev.source_location,
            "job_requirement_id": ev.job_requirement_id,
            "interview_question_id": ev.interview_question_id,
            "interview_answer_id": ev.interview_answer_id,
            "validation_status": ev.validation_status,
        }
        if ev.evidence_type == "interview_answer":
            interview_ev_data.append(item)
        else:
            resume_ev_data.append(item)

    links_data = []
    for l in all_links:
        links_data.append({
            "job_requirement_id": l.job_requirement_id,
            "status": l.status,
            "interview_validation_status": l.interview_validation_status,
            "reasoning": l.reasoning,
            "missing_aspects": _safe_json_list(l.missing_aspects_json),
            "evidence_ids": _safe_json_list(l.evidence_ids_json),
        })

    questions_data = []
    sorted_questions = sorted(interview.questions or [], key=lambda q: q.order_index)
    for q in sorted_questions:
        q_ans = []
        sorted_answers = sorted(q.answers or [], key=lambda a: (getattr(a, "revision_number", 1), a.created_at))
        for a in sorted_answers:
            assessment = None
            if a.assessment_json:
                try:
                    assessment = json.loads(a.assessment_json) if isinstance(a.assessment_json, str) else a.assessment_json
                except Exception:
                    assessment = None
            q_ans.append({
                "id": a.id,
                "revision_number": getattr(a, "revision_number", 1),
                "is_latest": getattr(a, "is_latest", True),
                "raw_transcript": a.raw_transcript,
                "summary": a.summary,
                "source": a.source,
                "notes": a.notes,
                "assessment": assessment,
            })

        questions_data.append({
            "id": q.id,
            "job_requirement_id": q.job_requirement_id,
            "parent_question_id": q.parent_question_id,
            "question_text": q.question_text,
            "purpose": q.purpose,
            "status": q.status,
            "follow_up_depth": q.follow_up_depth,
            "recruiter_notes": q.recruiter_notes,
            "answers": q_ans,
        })

    previous_notes = _safe_json_list(previous_report.recruiter_notes_json) if previous_report else []
    previous_decision = (previous_report.recruiter_decision or "NOT_DECIDED") if previous_report else "NOT_DECIDED"

    return {
        "interview_id": interview.id,
        "candidate_id": interview.candidate_id,
        "job_id": interview.job_id,
        "candidate_name": candidate_name,
        "job_title": job.title if job else "Position",
        "requirements": reqs_data,
        "resume_evidence": resume_ev_data,
        "interview_evidence": interview_ev_data,
        "coverage_links": links_data,
        "interview_questions": questions_data,
        "previous_recruiter_notes": previous_notes,
        "previous_recruiter_decision": previous_decision,
    }
