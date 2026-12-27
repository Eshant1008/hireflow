import asyncio
import json
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.deps import Principal, require_recruiter_or_admin
from app.models.job import JobRequirement
from app.models.candidate import Candidate
from app.models.evidence import (
    CandidateEvidence,
    RequirementEvidenceLink,
    RequirementEvidenceAssociation,
)
from app.models.interview import Interview, InterviewQuestion, InterviewAnswer
from app.models.audit import AuditEvent
from app.schemas.enums import EvidenceStatus, InterviewEvaluationStatus
from app.schemas.interview import (
    InterviewResponse,
    InterviewQuestionResponse,
    InterviewQuestionCreate,
    InterviewQuestionUpdate,
    GenerateInterviewPlanRequest,
    RegenerateQuestionRequest,
    SubmitAnswerRequest,
    RecruiterOverrideRequest,
    SubmitAnswerResponse,
    InterviewWorkspaceProgress,
)
from app.agents.interview_agent import (
    generate_interview_plan,
    regenerate_single_question,
    analyze_candidate_answer,
)
from app.agents.mapping_agent import map_candidate_to_job_requirements
from app.models.report import Report
from app.schemas.report import (
    ReportResponse,
    AddRecruiterNoteRequest,
    UpdateRecruiterDecisionRequest,
)
from app.services.interview_report_service import (
    generate_or_regenerate_report,
    get_interview_report,
    get_all_interview_reports,
    add_report_note,
    update_report_decision,
)

router = APIRouter(prefix="/interviews", tags=["Interviews"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@router.post("/jobs/{job_id}/candidates/{candidate_id}/plan", response_model=InterviewResponse, status_code=status.HTTP_201_CREATED)
@router.post("/jobs/{job_id}/candidates/{candidate_id}/interview-plan", response_model=InterviewResponse, status_code=status.HTTP_201_CREATED)
async def generate_candidate_interview_plan(
    job_id: str,
    candidate_id: str,
    body: Optional[GenerateInterviewPlanRequest] = None,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    duration = body.planned_duration if body else 45

    cand_res = await db.execute(select(Candidate).where(Candidate.id == candidate_id, Candidate.job_id == job_id))
    candidate = cand_res.scalar_one_or_none()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found under this job.")

    req_res = await db.execute(select(JobRequirement).where(JobRequirement.job_id == job_id))
    requirements = list(req_res.scalars().all())
    if not requirements:
        raise HTTPException(status_code=400, detail="Job has no extracted requirements. Run Job Intelligence Agent first.")

    ev_res = await db.execute(
        select(CandidateEvidence).where(
            CandidateEvidence.candidate_id == candidate_id,
            CandidateEvidence.evidence_type != "interview_answer",
        )
    )
    all_evidence = list(ev_res.scalars().all())

    link_stmt = select(RequirementEvidenceLink).where(RequirementEvidenceLink.candidate_id == candidate_id)
    evidence_links = list((await db.execute(link_stmt)).scalars().all())

    if not evidence_links:
        bundle = await asyncio.to_thread(
            map_candidate_to_job_requirements, job_id, candidate_id, requirements, all_evidence
        )
        valid_ev_ids = {e.id for e in all_evidence}
        for m_item in bundle.mappings:
            checked_ids = [eid for eid in (m_item.evidence_ids or []) if eid in valid_ev_ids]
            new_link = RequirementEvidenceLink(
                candidate_id=candidate_id,
                job_requirement_id=m_item.requirement_id,
                candidate_evidence_id=checked_ids[0] if checked_ids else None,
                status=m_item.status,
                confidence=m_item.confidence,
                reasoning=m_item.reasoning_summary,
                missing_aspects_json=list(m_item.missing_aspects or []),
                validation_question=m_item.validation_question,
                evidence_ids_json=checked_ids,
            )
            db.add(new_link)
            await db.flush()
            for eid in checked_ids:
                db.add(
                    RequirementEvidenceAssociation(
                        requirement_link_id=new_link.id,
                        candidate_evidence_id=eid,
                        source_phase="resume",
                    )
                )
        await db.commit()
        evidence_links = list((await db.execute(link_stmt)).scalars().all())

    candidate_full_name = f"{candidate.first_name} {candidate.last_name}".strip() or "Candidate"
    plan_result = await asyncio.to_thread(
        generate_interview_plan,
        requirements,
        evidence_links,
        all_evidence,
        duration,
        candidate_full_name,
    )

    int_stmt = (
        select(Interview)
        .where(Interview.candidate_id == candidate_id, Interview.job_id == job_id)
        .options(selectinload(Interview.questions).selectinload(InterviewQuestion.answers))
        .order_by(Interview.created_at.desc())
    )
    existing_interview = (await db.execute(int_stmt)).scalars().first()

    preserved_custom_questions: List[InterviewQuestion] = []
    if existing_interview:
        interview = existing_interview
        interview.planned_duration = duration
        interview.focus_summary = plan_result.focus_summary
        interview.generated_at = _utcnow()
        interview.status = "planned"

        # Protect recruiter-modified and custom questions on regeneration!
        for q in (existing_interview.questions or []):
            if q.recruiter_modified or not q.generated_by_ai:
                preserved_custom_questions.append(q)
        preserved_ids = {q.id for q in preserved_custom_questions}

        delete_stmt = delete(InterviewQuestion).where(InterviewQuestion.interview_id == interview.id)
        if preserved_ids:
            delete_stmt = delete_stmt.where(InterviewQuestion.id.notin_(preserved_ids))
        await db.execute(delete_stmt)
        await db.flush()
    else:
        interview = Interview(
            candidate_id=candidate_id,
            job_id=job_id,
            status="planned",
            planned_duration=duration,
            focus_summary=plan_result.focus_summary,
            generated_at=_utcnow(),
        )
        db.add(interview)
        await db.flush()

    for idx, q_out in enumerate(plan_result.questions):
        ev_ids_str = json.dumps(q_out.evidence_ids) if q_out.evidence_ids else None
        db.add(
            InterviewQuestion(
                interview_id=interview.id,
                job_requirement_id=q_out.job_requirement_id,
                question_text=q_out.question_text,
                purpose=q_out.purpose,
                rationale=q_out.rationale,
                question_type=q_out.question_type,
                priority=q_out.priority,
                coverage_state_at_generation=q_out.coverage_state_at_generation,
                expected_evidence=q_out.expected_evidence,
                evidence_ids_json=ev_ids_str,
                generated_by_ai=True,
                recruiter_modified=False,
                order_index=idx,
            )
        )

    base_order = len(plan_result.questions)
    for offset, pq in enumerate(preserved_custom_questions):
        pq.order_index = base_order + offset

    db.add(
        AuditEvent(
            candidate_id=candidate_id,
            job_id=job_id,
            actor_type="recruiter",
            actor_id=user.id,
            action="INTERVIEW_PLAN_GENERATED",
            details={
                "planned_duration": duration,
                "question_count": len(plan_result.questions),
                "preserved_recruiter_questions": len(preserved_custom_questions),
            },
        )
    )
    await db.commit()
    return await _get_interview_with_questions(interview.id, db)


@router.get("/candidate/{candidate_id}", response_model=InterviewResponse)
@router.get("/candidates/{candidate_id}/plan", response_model=InterviewResponse)
async def get_candidate_interview_plan(
    candidate_id: str,
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(Interview)
        .where(Interview.candidate_id == candidate_id)
        .order_by(Interview.created_at.desc())
        .limit(1)
    )
    interview = (await db.execute(stmt)).scalars().first()
    if not interview:
        raise HTTPException(status_code=404, detail="No interview plan found for this candidate.")
    return await _get_interview_with_questions(interview.id, db)


@router.get("/{interview_id}", response_model=InterviewResponse)
async def get_interview_by_id(
    interview_id: str,
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    return await _get_interview_with_questions(interview_id, db)


@router.patch("/{interview_id}/questions/{question_id}", response_model=InterviewQuestionResponse)
async def update_interview_question(
    interview_id: str,
    question_id: str,
    body: InterviewQuestionUpdate,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    question = (
        await db.execute(
            select(InterviewQuestion).where(InterviewQuestion.id == question_id, InterviewQuestion.interview_id == interview_id)
        )
    ).scalar_one_or_none()
    if not question:
        raise HTTPException(status_code=404, detail="Question not found.")

    interview = (await db.execute(select(Interview).where(Interview.id == interview_id))).scalar_one_or_none()

    if body.question_text is not None:
        question.question_text = body.question_text
    if body.purpose is not None:
        question.purpose = body.purpose
    if body.rationale is not None:
        question.rationale = body.rationale
    if body.priority is not None:
        question.priority = body.priority
    if body.order_index is not None:
        question.order_index = body.order_index

    question.recruiter_modified = True

    db.add(
        AuditEvent(
            candidate_id=interview.candidate_id if interview else None,
            job_id=interview.job_id if interview else None,
            actor_type="recruiter",
            actor_id=user.id,
            action="INTERVIEW_QUESTION_UPDATED",
            details={"question_id": question_id},
        )
    )
    await db.commit()
    return await _get_question_with_answers(question_id, db)


@router.delete("/{interview_id}/questions/{question_id}")
async def delete_interview_question(
    interview_id: str,
    question_id: str,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    question = (
        await db.execute(
            select(InterviewQuestion).where(InterviewQuestion.id == question_id, InterviewQuestion.interview_id == interview_id)
        )
    ).scalar_one_or_none()
    if not question:
        raise HTTPException(status_code=404, detail="Question not found.")

    interview = (await db.execute(select(Interview).where(Interview.id == interview_id))).scalar_one_or_none()
    await db.delete(question)

    db.add(
        AuditEvent(
            candidate_id=interview.candidate_id if interview else None,
            job_id=interview.job_id if interview else None,
            actor_type="recruiter",
            actor_id=user.id,
            action="INTERVIEW_QUESTION_DELETED",
            details={"question_id": question_id},
        )
    )
    await db.commit()
    return {"message": "Question deleted successfully", "id": question_id}


@router.post("/{interview_id}/questions", response_model=InterviewQuestionResponse, status_code=status.HTTP_201_CREATED)
async def add_custom_interview_question(
    interview_id: str,
    body: InterviewQuestionCreate,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    interview = (await db.execute(select(Interview).where(Interview.id == interview_id))).scalar_one_or_none()
    if not interview:
        raise HTTPException(status_code=404, detail="Interview not found.")

    db_q = InterviewQuestion(
        interview_id=interview_id,
        job_requirement_id=body.job_requirement_id,
        question_text=body.question_text,
        purpose=body.purpose or "Custom recruiter question.",
        rationale=body.rationale or "Manually added by recruiter.",
        question_type=body.question_type or "gap_validation",
        priority=body.priority or "HIGH",
        coverage_state_at_generation=body.coverage_state_at_generation or "Needs Validation",
        expected_evidence=body.expected_evidence or "Clear verbal confirmation from candidate.",
        evidence_ids_json=body.evidence_ids_json,
        generated_by_ai=False,
        recruiter_modified=True,
        order_index=body.order_index or 99,
    )
    db.add(db_q)

    db.add(
        AuditEvent(
            candidate_id=interview.candidate_id,
            job_id=interview.job_id,
            actor_type="recruiter",
            actor_id=user.id,
            action="INTERVIEW_QUESTION_ADDED",
            details={"question_text": body.question_text[:120]},
        )
    )
    await db.commit()
    return await _get_question_with_answers(db_q.id, db)


@router.post("/{interview_id}/questions/{question_id}/regenerate", response_model=InterviewQuestionResponse)
async def regenerate_single_interview_question(
    interview_id: str,
    question_id: str,
    body: Optional[RegenerateQuestionRequest] = None,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    question = (
        await db.execute(
            select(InterviewQuestion).where(InterviewQuestion.id == question_id, InterviewQuestion.interview_id == interview_id)
        )
    ).scalar_one_or_none()
    if not question:
        raise HTTPException(status_code=404, detail="Question not found.")

    interview = (await db.execute(select(Interview).where(Interview.id == interview_id))).scalar_one_or_none()

    req = None
    if question.job_requirement_id:
        req = (await db.execute(select(JobRequirement).where(JobRequirement.id == question.job_requirement_id))).scalar_one_or_none()

    if not req:
        req = JobRequirement(
            id=question.job_requirement_id or "general",
            job_id=interview.job_id if interview else "",
            name="General Qualification",
            requirement_text=question.question_text,
            category="general",
            importance="must_have",
            requirement_type="skill",
        )

    evidence_link = None
    if question.job_requirement_id and interview:
        evidence_link = (
            await db.execute(
                select(RequirementEvidenceLink).where(
                    RequirementEvidenceLink.candidate_id == interview.candidate_id,
                    RequirementEvidenceLink.job_requirement_id == question.job_requirement_id,
                )
            )
        ).scalar_one_or_none()

    evidence_items = list(
        (await db.execute(select(CandidateEvidence).where(CandidateEvidence.candidate_id == interview.candidate_id))).scalars().all()
    )

    custom_instruction = body.custom_prompt if body else None
    q_out = await asyncio.to_thread(
        regenerate_single_question,
        req,
        evidence_link,
        evidence_items,
        question.question_text,
        custom_instruction,
    )

    question.question_text = q_out.question_text
    question.purpose = q_out.purpose
    question.rationale = q_out.rationale
    question.expected_evidence = q_out.expected_evidence
    question.question_type = q_out.question_type
    question.generated_by_ai = True
    question.recruiter_modified = False

    db.add(
        AuditEvent(
            candidate_id=interview.candidate_id if interview else None,
            job_id=interview.job_id if interview else None,
            actor_type="recruiter",
            actor_id=user.id,
            action="INTERVIEW_QUESTION_REGENERATED",
            details={"question_id": question_id, "custom_instruction": custom_instruction},
        )
    )
    await db.commit()
    return await _get_question_with_answers(question_id, db)


@router.post("/{interview_id}/regenerate", response_model=InterviewResponse)
async def regenerate_full_interview_plan(
    interview_id: str,
    body: Optional[GenerateInterviewPlanRequest] = None,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    interview = (await db.execute(select(Interview).where(Interview.id == interview_id))).scalar_one_or_none()
    if not interview:
        raise HTTPException(status_code=404, detail="Interview not found.")
    return await generate_candidate_interview_plan(
        job_id=interview.job_id,
        candidate_id=interview.candidate_id,
        body=body,
        user=user,
        db=db,
    )


@router.post("/{interview_id}/questions/{question_id}/answer", response_model=SubmitAnswerResponse)
async def submit_question_answer(
    interview_id: str,
    question_id: str,
    body: SubmitAnswerRequest,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    Submits a candidate answer as a versioned revision (never overwrites prior transcript).
    Executes Interview Analysis Agent + Adaptive Follow-Up Agent.
    Stores properly scoped interview CandidateEvidence (linked to requirement, question, answer).
    Updates `RequirementEvidenceLink.interview_validation_status` WITHOUT corrupting the 4-state resume `status`.
    """
    interview = (
        await db.execute(select(Interview).where(Interview.id == interview_id).options(selectinload(Interview.questions)))
    ).scalar_one_or_none()
    if not interview:
        raise HTTPException(status_code=404, detail="Interview not found.")

    question = (
        await db.execute(
            select(InterviewQuestion)
            .where(InterviewQuestion.id == question_id, InterviewQuestion.interview_id == interview_id)
            .options(selectinload(InterviewQuestion.answers))
        )
    ).scalar_one_or_none()
    if not question:
        raise HTTPException(status_code=404, detail="Question not found.")

    # Mark previous answers as non-latest and append a new revision
    prev_answers = list(question.answers or [])
    next_revision = max((getattr(a, "revision_number", 1) for a in prev_answers), default=0) + 1
    for prev_a in prev_answers:
        prev_a.is_latest = False

    answer = InterviewAnswer(
        interview_question_id=question_id,
        revision_number=next_revision,
        is_latest=True,
        raw_transcript=body.answer_text,
        source=body.source or "manual_notes",
        notes=body.notes,
    )
    db.add(answer)
    await db.flush()

    # Load real JobRequirement (keep real_req_id None when question isn't tied to a requirement)
    real_req = None
    if question.job_requirement_id:
        real_req = (
            await db.execute(select(JobRequirement).where(JobRequirement.id == question.job_requirement_id))
        ).scalar_one_or_none()

    analysis_req = real_req or JobRequirement(
        id="general",
        job_id=interview.job_id,
        name="General Qualification",
        requirement_text=question.question_text,
        category="general",
        importance="must_have",
        requirement_type="skill",
    )

    resume_evidence = list(
        (
            await db.execute(
                select(CandidateEvidence).where(
                    CandidateEvidence.candidate_id == interview.candidate_id,
                    CandidateEvidence.evidence_type != "interview_answer",
                )
            )
        ).scalars().all()
    )

    analysis = await asyncio.to_thread(
        analyze_candidate_answer,
        analysis_req,
        question,
        body.answer_text,
        resume_evidence,
        prev_answers,
        question.follow_up_depth,
    )

    answer.assessment_json = json.dumps(analysis.model_dump())
    answer.summary = analysis.evidence_summary

    # Separate interview evaluation status enum (NEVER written to resume `status` column!)
    intv_status_map = {
        "validated": InterviewEvaluationStatus.VALIDATED.value,
        "partially_validated": InterviewEvaluationStatus.PARTIALLY_VALIDATED.value,
        "clarification_required": InterviewEvaluationStatus.CLARIFICATION_REQUIRED.value,
        "not_validated": InterviewEvaluationStatus.UNRESOLVED.value,
        "unclear": InterviewEvaluationStatus.UNRESOLVED.value,
    }
    new_intv_status = intv_status_map.get(analysis.answer_assessment, InterviewEvaluationStatus.UNRESOLVED.value)

    ev_claim_text = f"Interview Evidence ({analysis_req.name or analysis_req.requirement_text}): {analysis.evidence_summary}"
    interview_ev = CandidateEvidence(
        candidate_id=interview.candidate_id,
        job_requirement_id=real_req.id if real_req else None,
        interview_question_id=question.id,
        interview_answer_id=answer.id,
        evidence_type="interview_answer",
        claim=ev_claim_text,
        source_text=body.answer_text,
        source_location=f"Interview Q: {question.question_text[:60]}",
        confidence=analysis.confidence,
        validation_status=new_intv_status,
    )
    db.add(interview_ev)
    await db.flush()

    if real_req:
        link = (
            await db.execute(
                select(RequirementEvidenceLink)
                .options(selectinload(RequirementEvidenceLink.evidence_associations))
                .where(
                    RequirementEvidenceLink.candidate_id == interview.candidate_id,
                    RequirementEvidenceLink.job_requirement_id == real_req.id,
                )
            )
        ).scalar_one_or_none()

        if link:
            # Keep resume `link.status` strictly within the 4-state EvidenceStatus enum!
            link.interview_validation_status = new_intv_status
            existing_ids = link.evidence_ids_json
            if isinstance(existing_ids, str):
                try:
                    existing_ids = json.loads(existing_ids)
                except Exception:
                    existing_ids = []
            merged_ids = list(existing_ids or [])
            if interview_ev.id not in merged_ids:
                merged_ids.append(interview_ev.id)
            link.evidence_ids_json = merged_ids
        else:
            link = RequirementEvidenceLink(
                candidate_id=interview.candidate_id,
                job_requirement_id=real_req.id,
                candidate_evidence_id=interview_ev.id,
                status=EvidenceStatus.NOT_FOUND.value,  # No resume material existed; only interview evidence!
                interview_validation_status=new_intv_status,
                confidence=analysis.confidence,
                reasoning=f"No submitted resume material mapped; interview evidence recorded: {analysis.evidence_summary}",
                missing_aspects_json=list(analysis.missing_aspects or []),
                evidence_ids_json=[interview_ev.id],
            )
            db.add(link)
            await db.flush()

        db.add(
            RequirementEvidenceAssociation(
                requirement_link_id=link.id,
                candidate_evidence_id=interview_ev.id,
                source_phase="interview",
            )
        )

    follow_up_q_model = None
    if analysis.follow_up_needed and analysis.suggested_follow_up and question.follow_up_depth < 2:
        question.status = "NEEDS_FOLLOWUP"
        interview.status = "in_progress"

        follow_up_q = InterviewQuestion(
            interview_id=interview.id,
            job_requirement_id=real_req.id if real_req else None,
            parent_question_id=question.id,
            question_text=analysis.suggested_follow_up,
            purpose=f"Follow-up probe for missing aspect: {', '.join(analysis.missing_aspects) if analysis.missing_aspects else 'clarification'}",
            rationale=analysis.follow_up_reason or f"Follow-up depth {question.follow_up_depth + 1}",
            question_type="gap_validation",
            priority="HIGH",
            coverage_state_at_generation=new_intv_status,
            expected_evidence=f"Clarification for: {', '.join(analysis.missing_aspects) if analysis.missing_aspects else analysis_req.name}",
            generated_by_ai=True,
            recruiter_modified=False,
            status="UNASKED",
            follow_up_depth=question.follow_up_depth + 1,
            order_index=question.order_index + 1,
        )
        db.add(follow_up_q)
        await db.flush()
        db.add(
            AuditEvent(
                candidate_id=interview.candidate_id,
                job_id=interview.job_id,
                actor_type="system",
                actor_id="followup_agent",
                action="FOLLOWUP_GENERATED",
                details={"parent_question_id": question.id, "depth": follow_up_q.follow_up_depth},
            )
        )
        follow_up_q_model = await _get_question_with_answers(follow_up_q.id, db)
    else:
        question.status = "VALIDATED" if analysis.answer_assessment == "validated" else "ANSWERED"
        interview.status = "in_progress"

    db.add(AuditEvent(candidate_id=interview.candidate_id, job_id=interview.job_id, actor_type="recruiter", actor_id=user.id, action="ANSWER_RECORDED", details={"question_id": question_id, "revision": next_revision}))
    db.add(AuditEvent(candidate_id=interview.candidate_id, job_id=interview.job_id, actor_type="system", actor_id="interview_analysis_agent", action="ANSWER_ANALYZED", details={"assessment": analysis.answer_assessment, "sufficiency": analysis.evidence_sufficiency}))
    db.add(AuditEvent(candidate_id=interview.candidate_id, job_id=interview.job_id, actor_type="system", actor_id="interview_analysis_agent", action="EVIDENCE_CREATED_FROM_INTERVIEW", details={"evidence_id": interview_ev.id, "job_requirement_id": real_req.id if real_req else None}))
    if real_req:
        db.add(AuditEvent(candidate_id=interview.candidate_id, job_id=interview.job_id, actor_type="system", actor_id="interview_analysis_agent", action="REQUIREMENT_COVERAGE_UPDATED", details={"requirement_id": real_req.id, "interview_validation_status": new_intv_status}))

    await db.commit()

    progress = await _compute_interview_progress(interview.id, db)
    answer_obj = (await db.execute(select(InterviewAnswer).where(InterviewAnswer.id == answer.id))).scalar_one()

    return SubmitAnswerResponse(
        answer=answer_obj,
        analysis=analysis,
        follow_up=follow_up_q_model,
        progress=progress,
    )


@router.post("/{interview_id}/questions/{question_id}/override", response_model=InterviewQuestionResponse)
async def recruiter_override_question(
    interview_id: str,
    question_id: str,
    body: RecruiterOverrideRequest,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    question = (
        await db.execute(
            select(InterviewQuestion).where(InterviewQuestion.id == question_id, InterviewQuestion.interview_id == interview_id)
        )
    ).scalar_one_or_none()
    if not question:
        raise HTTPException(status_code=404, detail="Question not found.")

    interview = (await db.execute(select(Interview).where(Interview.id == interview_id))).scalar_one_or_none()

    if body.status:
        question.status = body.status
    if body.recruiter_notes is not None:
        question.recruiter_notes = body.recruiter_notes
    question.recruiter_modified = True

    db.add(
        AuditEvent(
            candidate_id=interview.candidate_id if interview else None,
            job_id=interview.job_id if interview else None,
            actor_type="recruiter",
            actor_id=user.id,
            action="RECRUITER_OVERRIDE",
            details={"question_id": question_id, "new_status": body.status},
        )
    )
    await db.commit()
    return await _get_question_with_answers(question_id, db)


@router.post("/{interview_id}/questions/{question_id}/skip", response_model=InterviewQuestionResponse)
async def skip_interview_question(
    interview_id: str,
    question_id: str,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    question = (
        await db.execute(
            select(InterviewQuestion).where(InterviewQuestion.id == question_id, InterviewQuestion.interview_id == interview_id)
        )
    ).scalar_one_or_none()
    if not question:
        raise HTTPException(status_code=404, detail="Question not found.")

    interview = (await db.execute(select(Interview).where(Interview.id == interview_id))).scalar_one_or_none()
    question.status = "SKIPPED"

    db.add(
        AuditEvent(
            candidate_id=interview.candidate_id if interview else None,
            job_id=interview.job_id if interview else None,
            actor_type="recruiter",
            actor_id=user.id,
            action="QUESTION_SKIPPED",
            details={"question_id": question_id},
        )
    )
    await db.commit()
    return await _get_question_with_answers(question_id, db)


@router.get("/{interview_id}/workspace")
async def get_interview_workspace(
    interview_id: str,
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    interview = await _get_interview_with_questions(interview_id, db)
    progress = await _compute_interview_progress(interview_id, db)
    return {"interview": interview, "progress": progress}


async def _compute_interview_progress(interview_id: str, db: AsyncSession) -> InterviewWorkspaceProgress:
    interview = (
        await db.execute(select(Interview).where(Interview.id == interview_id).options(selectinload(Interview.questions)))
    ).scalar_one_or_none()
    if not interview:
        return InterviewWorkspaceProgress(
            questions_total=0, questions_completed=0, requirements_validated=0,
            needs_validation_count=0, unresolved_count=0, skipped_count=0,
        )

    total_q = len(interview.questions)
    completed_q = sum(1 for q in interview.questions if q.status in {"VALIDATED", "ANSWERED", "COMPLETED"})
    skipped_q = sum(1 for q in interview.questions if q.status == "SKIPPED")

    links = list(
        (await db.execute(select(RequirementEvidenceLink).where(RequirementEvidenceLink.candidate_id == interview.candidate_id))).scalars().all()
    )

    validated_reqs = sum(
        1 for l in links
        if l.interview_validation_status == InterviewEvaluationStatus.VALIDATED.value
        or (not l.interview_validation_status and l.status == EvidenceStatus.EVIDENCED.value)
    )
    needs_val_reqs = sum(
        1 for l in links
        if l.interview_validation_status == InterviewEvaluationStatus.CLARIFICATION_REQUIRED.value
        or (not l.interview_validation_status and l.status == EvidenceStatus.NEEDS_VALIDATION.value)
    )
    unresolved_reqs = sum(
        1 for l in links
        if l.interview_validation_status in {InterviewEvaluationStatus.UNRESOLVED.value, InterviewEvaluationStatus.PARTIALLY_VALIDATED.value}
        or (not l.interview_validation_status and l.status in {EvidenceStatus.PARTIALLY_EVIDENCED.value, EvidenceStatus.NOT_FOUND.value})
    )

    return InterviewWorkspaceProgress(
        questions_total=total_q,
        questions_completed=completed_q,
        requirements_validated=validated_reqs,
        needs_validation_count=needs_val_reqs,
        unresolved_count=unresolved_reqs,
        skipped_count=skipped_q,
    )


async def _get_question_with_answers(question_id: str, db: AsyncSession) -> InterviewQuestion:
    q = (
        await db.execute(
            select(InterviewQuestion).where(InterviewQuestion.id == question_id).options(selectinload(InterviewQuestion.answers))
        )
    ).scalar_one_or_none()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found.")
    return q


async def _get_interview_with_questions(interview_id: str, db: AsyncSession) -> Interview:
    interview = (
        await db.execute(
            select(Interview)
            .where(Interview.id == interview_id)
            .options(selectinload(Interview.questions).selectinload(InterviewQuestion.answers))
        )
    ).scalar_one_or_none()
    if not interview:
        raise HTTPException(status_code=404, detail="Interview not found.")
    interview.questions.sort(key=lambda q: q.order_index)
    return interview


@router.post("/{interview_id}/report", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
async def generate_interview_report_endpoint(
    interview_id: str,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await generate_or_regenerate_report(db, interview_id, actor_id=user.id)
    except ValueError as err:
        raise HTTPException(status_code=404, detail=str(err))


@router.get("/{interview_id}/report", response_model=ReportResponse)
async def get_latest_interview_report_endpoint(
    interview_id: str,
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    report = await get_interview_report(db, interview_id)
    if not report:
        raise HTTPException(status_code=404, detail="No report found for this interview. Please generate a report first.")
    return report


@router.get("/{interview_id}/reports", response_model=List[ReportResponse])
async def list_interview_reports_endpoint(
    interview_id: str,
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    return await get_all_interview_reports(db, interview_id)


@router.get("/reports/{report_id}", response_model=ReportResponse)
async def get_report_by_id_endpoint(
    report_id: str,
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    report = (await db.execute(select(Report).where(Report.id == report_id))).scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail=f"Report {report_id} not found.")
    return report


@router.post("/reports/{report_id}/notes", response_model=ReportResponse)
async def add_report_note_endpoint(
    report_id: str,
    body: AddRecruiterNoteRequest,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await add_report_note(db, report_id, body.note, actor_id=user.id)
    except ValueError as err:
        raise HTTPException(status_code=404, detail=str(err))


@router.post("/reports/{report_id}/decision", response_model=ReportResponse)
async def update_report_decision_endpoint(
    report_id: str,
    body: UpdateRecruiterDecisionRequest,
    user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await update_report_decision(db, report_id, body.decision, actor_id=user.id)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))
