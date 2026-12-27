import json
from typing import Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.candidate import Candidate
from app.models.job import Job
from app.models.evidence import CandidateEvidence, RequirementEvidenceLink
from app.models.interview import Interview, InterviewQuestion
from app.models.report import Report


def _safe_id_list(raw: Any) -> List[str]:
    if not raw:
        return []
    if isinstance(raw, list):
        return [str(x) for x in raw]
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return [str(x) for x in parsed] if isinstance(parsed, list) else []
        except Exception:
            return []
    return []


async def get_candidate_evidence_chain(
    db: AsyncSession,
    candidate_id: str,
) -> Dict[str, Any]:
    """
    Constructs the end-to-end evidence provenance graph for a candidate across all requirements.
    Interview-derived evidence is STRICTLY scoped to its matching requirement/question.
    """
    cand_stmt = select(Candidate).where(Candidate.id == candidate_id)
    cand_res = await db.execute(cand_stmt)
    candidate = cand_res.scalar_one_or_none()
    if not candidate:
        raise ValueError(f"Candidate {candidate_id} not found.")

    job_stmt = select(Job).where(Job.id == candidate.job_id).options(selectinload(Job.requirements))
    job_res = await db.execute(job_stmt)
    job = job_res.scalar_one_or_none()

    ev_stmt = select(CandidateEvidence).where(CandidateEvidence.candidate_id == candidate_id)
    ev_res = await db.execute(ev_stmt)
    all_evidence = list(ev_res.scalars().all())
    ev_map = {e.id: e for e in all_evidence}

    link_stmt = (
        select(RequirementEvidenceLink)
        .options(selectinload(RequirementEvidenceLink.evidence_associations))
        .where(RequirementEvidenceLink.candidate_id == candidate_id)
    )
    link_res = await db.execute(link_stmt)
    all_links = list(link_res.scalars().all())
    link_map = {l.job_requirement_id: l for l in all_links}

    intv_stmt = (
        select(Interview)
        .where(Interview.candidate_id == candidate_id)
        .options(selectinload(Interview.questions).selectinload(InterviewQuestion.answers))
        .order_by(Interview.created_at.desc())
    )
    intv_res = await db.execute(intv_stmt)
    interview = intv_res.scalars().first()

    report = None
    if interview:
        rep_stmt = (
            select(Report)
            .where(Report.interview_id == interview.id)
            .order_by(Report.version.desc())
            .limit(1)
        )
        rep_res = await db.execute(rep_stmt)
        report = rep_res.scalars().first()

    requirement_traces: List[Dict[str, Any]] = []

    if job and job.requirements:
        for req in job.requirements:
            link = link_map.get(req.id)

            # Collect associated evidence IDs from relational junction + legacy JSON list
            assoc_resume_ids = set()
            assoc_interview_ids = set()
            if link:
                for assoc in (link.evidence_associations or []):
                    if assoc.source_phase == "interview":
                        assoc_interview_ids.add(assoc.candidate_evidence_id)
                    else:
                        assoc_resume_ids.add(assoc.candidate_evidence_id)
                for eid in _safe_id_list(link.evidence_ids_json):
                    if eid in ev_map:
                        if ev_map[eid].evidence_type == "interview_answer":
                            assoc_interview_ids.add(eid)
                        else:
                            assoc_resume_ids.add(eid)
                if link.candidate_evidence_id and link.candidate_evidence_id in ev_map:
                    ev0 = ev_map[link.candidate_evidence_id]
                    if ev0.evidence_type == "interview_answer":
                        assoc_interview_ids.add(ev0.id)
                    else:
                        assoc_resume_ids.add(ev0.id)

            # 1. Resume evidence strictly associated with this requirement
            resume_ev_items = []
            for eid in assoc_resume_ids:
                e_obj = ev_map.get(eid)
                if e_obj and e_obj.evidence_type != "interview_answer":
                    resume_ev_items.append({
                        "evidence_id": e_obj.id,
                        "claim": e_obj.claim,
                        "source_text": e_obj.source_text,
                        "source_location": e_obj.source_location or "Resume",
                    })

            # 2. Interview Questions & Answers strictly for this requirement
            req_questions = []
            req_question_ids = set()
            req_answer_ids = set()
            if interview and interview.questions:
                for q in sorted(interview.questions, key=lambda item: item.order_index):
                    if q.job_requirement_id == req.id:
                        req_question_ids.add(q.id)
                        ans_list = []
                        for a in sorted(q.answers or [], key=lambda item: (getattr(item, "revision_number", 1), item.created_at)):
                            req_answer_ids.add(a.id)
                            assessment = None
                            if a.assessment_json:
                                try:
                                    assessment = json.loads(a.assessment_json) if isinstance(a.assessment_json, str) else a.assessment_json
                                except Exception:
                                    assessment = None
                            ans_list.append({
                                "answer_id": a.id,
                                "revision_number": getattr(a, "revision_number", 1),
                                "is_latest": getattr(a, "is_latest", True),
                                "raw_transcript": a.raw_transcript,
                                "notes": a.notes,
                                "assessment": assessment,
                            })
                        req_questions.append({
                            "question_id": q.id,
                            "question_text": q.question_text,
                            "purpose": q.purpose,
                            "status": q.status,
                            "follow_up_depth": q.follow_up_depth,
                            "answers": ans_list,
                        })

            # 3. Interview-derived evidence STRICTLY scoped to THIS requirement/question/answer
            req_interview_ev = []
            seen_intv_ids = set()
            for e_obj in all_evidence:
                if e_obj.evidence_type != "interview_answer":
                    continue
                belongs = (
                    e_obj.job_requirement_id == req.id
                    or e_obj.interview_question_id in req_question_ids
                    or e_obj.interview_answer_id in req_answer_ids
                    or e_obj.id in assoc_interview_ids
                )
                if belongs and e_obj.id not in seen_intv_ids:
                    seen_intv_ids.add(e_obj.id)
                    req_interview_ev.append({
                        "evidence_id": e_obj.id,
                        "claim": e_obj.claim,
                        "source_text": e_obj.source_text,
                        "source_location": e_obj.source_location or "Interview answer",
                    })

            # 4. Separate Resume Evidence status vs Interview Validation status
            resume_status = link.status if link else "Not Found in Submitted Material"
            interview_status = link.interview_validation_status if link else "Not Evaluated"
            final_status = interview_status or resume_status

            if report and isinstance(report.report_json, dict):
                for reval in report.report_json.get("requirement_evaluations", []):
                    if reval.get("requirement_id") == req.id:
                        final_status = reval.get("status", final_status)
                        break

            requirement_traces.append({
                "requirement": {
                    "id": req.id,
                    "name": req.name or req.requirement_text,
                    "description": req.description or req.requirement_text,
                    "importance": req.importance or "must_have",
                },
                "resume_evidence": resume_ev_items,
                "resume_evidence_status": resume_status,
                "interview_questions": req_questions,
                "interview_evidence": req_interview_ev,
                "interview_validation_status": interview_status or "Not Evaluated",
                "coverage_status": final_status,
                "mapping_reasoning": link.reasoning if link else "No evidence mapping recorded.",
            })

    return {
        "candidate_id": candidate.id,
        "candidate_name": f"{candidate.first_name} {candidate.last_name}".strip(),
        "job_id": candidate.job_id,
        "job_title": job.title if job else "Position",
        "interview_id": interview.id if interview else None,
        "report_version": report.version if report else None,
        "requirement_traces": requirement_traces,
    }
