import pytest
from app.services.demo_seed_service import seed_golden_demo_environment
from app.services.evidence_chain_service import get_candidate_evidence_chain
from app.services.search_service import execute_candidate_search
from app.models.job import Job
from app.models.candidate import Candidate
from app.models.interview import Interview
from app.models.report import Report
from app.models.audit import AuditEvent
from sqlalchemy import select


@pytest.mark.asyncio
async def test_golden_demo_workflow_end_to_end(db):
    seed_result = await seed_golden_demo_environment(db)
    assert seed_result["status"] == "success"
    job_id = seed_result["job_id"]
    candidate_id = seed_result["candidate_id"]
    interview_id = seed_result["interview_id"]
    report_id = seed_result["report_id"]

    job = (await db.execute(select(Job).where(Job.id == job_id))).scalar_one()
    assert "AI/ML Senior Engineer" in job.title

    cands = list((await db.execute(select(Candidate).where(Candidate.job_id == job_id))).scalars().all())
    assert len(cands) == 3

    interview = (await db.execute(select(Interview).where(Interview.id == interview_id))).scalar_one()
    assert interview.status == "completed"

    report = (await db.execute(select(Report).where(Report.id == report_id))).scalar_one()
    assert report.version == 1
    assert report.recruiter_decision == "NOT_DECIDED"

    # Evidence graph scoping: AWS trace contains AWS interview evidence; Kubernetes does NOT
    chain = await get_candidate_evidence_chain(db, candidate_id)
    assert len(chain["requirement_traces"]) == 6
    by_req = {t["requirement"]["name"]: t for t in chain["requirement_traces"]}
    assert len(by_req["AWS"]["interview_evidence"]) == 1
    assert len(by_req["Kubernetes"]["interview_evidence"]) == 0
    assert by_req["AWS"]["interview_validation_status"] == "Validated"

    search_resp = await execute_candidate_search(
        db=db,
        query="Find candidates with Python and FastAPI who have validated AWS experience",
    )
    assert search_resp.total >= 1
    assert search_resp.results[0].candidate_name == "Aarav Sharma"

    audit_events = list((await db.execute(select(AuditEvent).where(AuditEvent.job_id == job_id))).scalars().all())
    actions = {a.action for a in audit_events}
    assert "JOB_CREATED" in actions
    assert "REQUIREMENT_MAPPING_COMPLETED" in actions
    assert "INTERVIEW_REPORT_GENERATED" in actions

    rep_dump = report.report_json
    assert "score" not in rep_dump
    assert "hire_recommendation" not in rep_dump
    assert "winner" not in rep_dump
