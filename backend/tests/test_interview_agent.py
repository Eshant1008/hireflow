import pytest
from httpx import AsyncClient
from app.models.job import Job, JobRequirement
from app.models.candidate import Candidate
from app.models.evidence import CandidateEvidence, RequirementEvidenceLink
from app.models.audit import AuditEvent
from app.agents.interview_agent import generate_interview_plan


@pytest.mark.asyncio
async def test_generate_interview_plan_unit(db):
    if True:
        db_session = db
        # Setup test job & requirements
        job = Job(title="Senior Backend Engineer", raw_description="Looking for Python & PostgreSQL expert.")
        db_session.add(job)
        await db_session.flush()

        req1 = JobRequirement(
            job_id=job.id,
            name="Python FastAPI",
            requirement_text="5+ years Python and FastAPI",
            category="technical_skill",
            importance="must_have",
            requirement_type="skill",
        )
        req2 = JobRequirement(
            job_id=job.id,
            name="PostgreSQL Partitioning",
            requirement_text="High-throughput database partitioning",
            category="technical_skill",
            importance="must_have",
            requirement_type="skill",
        )
        db_session.add_all([req1, req2])
        await db_session.flush()

        cand = Candidate(job_id=job.id, first_name="Alice", last_name="Smith")
        db_session.add(cand)
        await db_session.flush()

        ev1 = CandidateEvidence(
            candidate_id=cand.id,
            evidence_type="work_experience",
            claim="Built FastAPI backend microservices",
            source_text="Developed async FastAPI microservices handling 10k rps.",
            confidence=0.9,
        )
        db_session.add(ev1)
        await db_session.flush()

        link1 = RequirementEvidenceLink(
            candidate_id=cand.id,
            job_requirement_id=req1.id,
            status="Evidenced",
            reasoning="FastAPI experience directly mentioned in resume.",
        )
        link2 = RequirementEvidenceLink(
            candidate_id=cand.id,
            job_requirement_id=req2.id,
            status="Needs Validation",
            reasoning="PostgreSQL mentioned in skills section but partitioning context missing.",
            missing_aspects_json='["Partitioning experience"]',
        )
        db_session.add_all([link1, link2])
        await db_session.commit()

        # Generate plan
        plan = generate_interview_plan(
            requirements=[req1, req2],
            evidence_links=[link1, link2],
            all_evidence=[ev1],
            planned_duration=45,
            candidate_name="Alice Smith",
        )

        assert len(plan.questions) > 0
        assert plan.planned_duration_minutes == 45
        # Verify priority: Needs Validation (req2) should come first
        first_q = plan.questions[0]
        assert first_q.job_requirement_id == req2.id
        assert first_q.priority == "HIGH"
        assert first_q.coverage_state_at_generation == "Needs Validation"
        assert "partitioning" in first_q.question_text.lower() or "postgresql" in first_q.question_text.lower()


@pytest.mark.asyncio
async def test_interview_plan_api_e2e(async_client: AsyncClient, db):
    # Setup Job, Candidate, and Requirement in DB directly
    if True:
        db_session = db
        job = Job(title="ML Engineer", raw_description="PyTorch & MLOps experience.")
        db_session.add(job)
        await db_session.flush()

        req = JobRequirement(
            job_id=job.id,
            name="PyTorch",
            requirement_text="3+ years PyTorch",
            category="technical_skill",
            importance="must_have",
            requirement_type="skill",
        )
        db_session.add(req)
        await db_session.flush()

        cand = Candidate(job_id=job.id, first_name="Bob", last_name="Developer")
        db_session.add(cand)
        await db_session.commit()
        job_id = job.id
        candidate_id = cand.id

    # Generate Plan E2E
    plan_resp = await async_client.post(
        f"/api/v1/interviews/jobs/{job_id}/candidates/{candidate_id}/interview-plan",
        json={"planned_duration": 30},
    )
    assert plan_resp.status_code == 201
    plan_data = plan_resp.json()
    assert plan_data["candidate_id"] == candidate_id
    assert plan_data["planned_duration"] == 30
    assert len(plan_data["questions"]) > 0

    interview_id = plan_data["id"]
    question_id = plan_data["questions"][0]["id"]

    # Get Plan E2E
    get_resp = await async_client.get(f"/api/v1/interviews/candidates/{candidate_id}/plan")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == interview_id

    # PATCH question
    patch_resp = await async_client.patch(
        f"/api/v1/interviews/{interview_id}/questions/{question_id}",
        json={"question_text": "Updated custom question text for Bob?", "purpose": "Updated purpose"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["question_text"] == "Updated custom question text for Bob?"
    assert patch_resp.json()["recruiter_modified"] is True

    # POST custom question
    custom_q_resp = await async_client.post(
        f"/api/v1/interviews/{interview_id}/questions",
        json={"question_text": "What is your experience with Docker?", "purpose": "Test containerization skills"},
    )
    assert custom_q_resp.status_code == 201
    assert custom_q_resp.json()["generated_by_ai"] is False

    # POST regenerate question
    regen_resp = await async_client.post(
        f"/api/v1/interviews/{interview_id}/questions/{question_id}/regenerate",
        json={"custom_prompt": "Focus specifically on model deployment trade-offs."},
    )
    assert regen_resp.status_code == 200
    assert regen_resp.json()["generated_by_ai"] is True
    assert regen_resp.json()["recruiter_modified"] is False

    # DELETE question
    del_resp = await async_client.delete(f"/api/v1/interviews/{interview_id}/questions/{question_id}")
    assert del_resp.status_code == 200

    # Verify audit events were created
    from sqlalchemy import select
    audit_stmt = select(AuditEvent).where(AuditEvent.candidate_id == candidate_id)
    res = await db.execute(audit_stmt)
    audits = list(res.scalars().all())
    assert len(audits) >= 2
