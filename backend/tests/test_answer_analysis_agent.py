import pytest
from httpx import AsyncClient
from app.models.job import Job, JobRequirement
from app.models.candidate import Candidate
from app.models.evidence import CandidateEvidence
from app.models.interview import Interview, InterviewQuestion
from app.models.audit import AuditEvent
from app.agents.interview_agent import analyze_candidate_answer


@pytest.mark.asyncio
async def test_analyze_candidate_answer_cases():
    req_aws = JobRequirement(
        id="req_aws",
        job_id="job1",
        name="AWS Deployment",
        requirement_text="Experience deploying applications on AWS",
        category="technical_skill",
        importance="must_have",
        requirement_type="skill",
    )
    q_aws = InterviewQuestion(
        id="q1",
        interview_id="int1",
        job_requirement_id="req_aws",
        question_text="Can you describe a project where you deployed an application using AWS?",
        purpose="Evaluate hands-on AWS deployment experience",
        expected_evidence="EC2, S3, deployment configuration, monitoring",
        follow_up_depth=0,
    )
    res_ev_aws = CandidateEvidence(
        candidate_id="cand1",
        evidence_type="work_experience",
        claim="Led AWS deployment of backend infrastructure",
        source_text="Led deployment of AWS infrastructure for client projects.",
        confidence=0.9,
    )

    # CASE 1: SUFFICIENT ANSWER
    ans_sufficient = "We deployed our FastAPI backend on EC2, used S3 for uploaded files, configured environment variables on the server, and I handled the deployment and monitoring."
    res1 = analyze_candidate_answer(req_aws, q_aws, ans_sufficient, [res_ev_aws], follow_up_depth=0)
    assert res1.answer_assessment in ["validated", "partially_validated"]
    assert res1.evidence_sufficiency == "sufficient"
    assert res1.follow_up_needed is False

    # CASE 2: VAGUE ANSWER
    ans_vague = "Yes, I have used AWS in several projects."
    res2 = analyze_candidate_answer(req_aws, q_aws, ans_vague, [res_ev_aws], follow_up_depth=0)
    assert res2.answer_assessment in ["partially_validated", "not_validated", "unclear"]
    assert res2.evidence_sufficiency == "insufficient"
    assert res2.follow_up_needed is True
    assert res2.suggested_follow_up is not None

    # CASE 3: CONFLICT ANSWER
    ans_conflict = "I wasn't involved in the deployment; another team member handled it completely."
    res3 = analyze_candidate_answer(req_aws, q_aws, ans_conflict, [res_ev_aws], follow_up_depth=0)
    assert res3.conflict_detected is True
    assert res3.answer_assessment == "clarification_required"

    # CASE 4: DEPTH LIMIT REACHED
    res4 = analyze_candidate_answer(req_aws, q_aws, ans_vague, [res_ev_aws], follow_up_depth=2)
    assert res4.follow_up_needed is False
    assert res4.suggested_follow_up is None


    # CASE 5: LONG IRRELEVANT ANSWER MUST NOT BE VALIDATED SOLELY ON WORD COUNT
    ans_long_irrelevant = (
        "I really enjoy working in collaborative environments with passionate teammates who communicate clearly "
        "every single day and celebrate wins together across quarterly offsites and team lunches."
    )
    res5 = analyze_candidate_answer(req_aws, q_aws, ans_long_irrelevant, [res_ev_aws], follow_up_depth=0)
    assert res5.answer_assessment != "validated"
    assert res5.evidence_sufficiency != "sufficient"


@pytest.mark.asyncio
async def test_answer_analysis_api_e2e(async_client: AsyncClient, db):
    # 1. Setup DB Data
    if True:
        job = Job(title="Backend Developer", raw_description="Python & AWS required.")
        db.add(job)
        await db.flush()

        req = JobRequirement(
            job_id=job.id,
            name="AWS Cloud",
            requirement_text="AWS EC2 and S3 experience",
            category="technical_skill",
            importance="must_have",
            requirement_type="skill",
        )
        db.add(req)
        await db.flush()

        cand = Candidate(job_id=job.id, first_name="Charlie", last_name="Brown")
        db.add(cand)
        await db.flush()

        interview = Interview(
            candidate_id=cand.id,
            job_id=job.id,
            status="planned",
            planned_duration=45,
        )
        db.add(interview)
        await db.flush()

        question = InterviewQuestion(
            interview_id=interview.id,
            job_requirement_id=req.id,
            question_text="How have you used AWS in production?",
            purpose="Validate AWS skills",
            follow_up_depth=0,
            order_index=0,
        )
        db.add(question)
        await db.commit()

        job_id = job.id
        candidate_id = cand.id
        interview_id = interview.id
        question_id = question.id

    # 2. Submit Answer
    ans_resp = await async_client.post(
        f"/api/v1/interviews/{interview_id}/questions/{question_id}/answer",
        json={
            "answer_text": "I used EC2 to host our FastAPI server and S3 to store images. I personally configured environment variables and set up CloudWatch logs.",
            "source": "manual_notes",
            "notes": "Spoke confidently about AWS configuration.",
        },
    )
    assert ans_resp.status_code == 200
    data = ans_resp.json()
    assert "answer" in data
    assert "analysis" in data
    assert data["analysis"]["evidence_sufficiency"] in ["sufficient", "insufficient"]
    assert "progress" in data

    # 3. Recruiter Override
    override_resp = await async_client.post(
        f"/api/v1/interviews/{interview_id}/questions/{question_id}/override",
        json={"status": "VALIDATED", "recruiter_notes": "Verbally confirmed in depth."},
    )
    assert override_resp.status_code == 200
    assert override_resp.json()["status"] == "VALIDATED"

    # 4. Skip Question
    skip_resp = await async_client.post(
        f"/api/v1/interviews/{interview_id}/questions/{question_id}/skip",
    )
    assert skip_resp.status_code == 200
    assert skip_resp.json()["status"] == "SKIPPED"

    # 5. Get Workspace State
    ws_resp = await async_client.get(f"/api/v1/interviews/{interview_id}/workspace")
    assert ws_resp.status_code == 200
    ws_data = ws_resp.json()
    assert ws_data["progress"]["questions_total"] >= 1

    # 6. Verify Audit Events created
    from sqlalchemy import select
    audit_stmt = select(AuditEvent).where(AuditEvent.candidate_id == candidate_id)
    res = await db.execute(audit_stmt)
    audits = list(res.scalars().all())
    action_names = [a.action for a in audits]
    assert "ANSWER_RECORDED" in action_names
    assert "ANSWER_ANALYZED" in action_names
    assert "EVIDENCE_CREATED_FROM_INTERVIEW" in action_names
    assert "REQUIREMENT_COVERAGE_UPDATED" in action_names
