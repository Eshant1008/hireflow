import pytest
from app.models.job import Job, JobRequirement
from app.models.candidate import Candidate
from app.models.evidence import CandidateEvidence, RequirementEvidenceLink
from app.models.interview import Interview, InterviewQuestion
from app.schemas.enums import EvidenceStatus, InterviewEvaluationStatus
from app.services.evidence_aggregation_service import aggregate_interview_context
from app.services.evidence_chain_service import get_candidate_evidence_chain
from app.services.interview_report_service import (
    generate_or_regenerate_report,
    add_report_note,
    update_report_decision,
)


@pytest.mark.asyncio
async def test_live_report_generation_versioning_and_note_preservation(db):
    """Regression test for .trim() crash, report_json mutation, and note/decision carry-forward."""
    job = Job(title="ML Engineer", raw_description="Python and AWS required.")
    db.add(job)
    await db.flush()

    req_py = JobRequirement(job_id=job.id, name="Python", requirement_text="Python APIs", category="technical_skill", importance="must_have")
    req_aws = JobRequirement(job_id=job.id, name="AWS", requirement_text="AWS EC2", category="technical_skill", importance="must_have")
    db.add_all([req_py, req_aws])
    await db.flush()

    cand = Candidate(job_id=job.id, first_name="Priya", last_name="Verma")
    db.add(cand)
    await db.flush()

    intv = Interview(candidate_id=cand.id, job_id=job.id, status="in_progress")
    db.add(intv)
    await db.flush()

    q_py = InterviewQuestion(interview_id=intv.id, job_requirement_id=req_py.id, question_text="Describe your Python API.", status="VALIDATED", order_index=0)
    db.add(q_py)
    await db.flush()

    ev_py_intv = CandidateEvidence(
        candidate_id=cand.id,
        job_requirement_id=req_py.id,
        interview_question_id=q_py.id,
        evidence_type="interview_answer",
        claim="Explained FastAPI async architecture.",
        source_text="Built async endpoints with SQLAlchemy.",
        source_location="Interview Q1",
        validation_status=InterviewEvaluationStatus.VALIDATED.value,
    )
    db.add(ev_py_intv)
    await db.flush()

    db.add(RequirementEvidenceLink(
        candidate_id=cand.id,
        job_requirement_id=req_py.id,
        status=EvidenceStatus.EVIDENCED.value,
        interview_validation_status=InterviewEvaluationStatus.VALIDATED.value,
        reasoning="Python verified.",
        evidence_ids_json=[ev_py_intv.id],
    ))
    await db.commit()

    # 1. Context aggregation must NOT crash with AttributeError (.trim())
    ctx = await aggregate_interview_context(db, intv.id)
    assert ctx["candidate_name"] == "Priya Verma"

    # 2. Generate v1 report
    r1 = await generate_or_regenerate_report(db, intv.id)
    assert r1.version == 1
    assert r1.report_json["id"] == r1.id

    # 3. Verify scoped evidence graph: AWS trace must NOT contain Python interview evidence!
    chain = await get_candidate_evidence_chain(db, cand.id)
    by_req = {t["requirement"]["name"]: t for t in chain["requirement_traces"]}
    assert len(by_req["Python"]["interview_evidence"]) == 1
    assert len(by_req["AWS"]["interview_evidence"]) == 0

    # 4. Add recruiter note & decision on v1
    await add_report_note(db, r1.id, "Recruiter verified architecture clarity.")
    await update_report_decision(db, r1.id, "REQUEST_ADDITIONAL_VALIDATION")

    # 5. Regenerate -> v2 must preserve v1's recruiter note and decision!
    r2 = await generate_or_regenerate_report(db, intv.id)
    assert r2.version == 2
    assert r2.id != r1.id
    assert r2.recruiter_decision == "REQUEST_ADDITIONAL_VALIDATION"
    assert any("architecture clarity" in n["note"] for n in (r2.recruiter_notes_json or []))
