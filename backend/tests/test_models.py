import pytest
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.models import (
    Base, Job, JobRequirement, Candidate, CandidateDocument, CandidateEvidence,
    RequirementEvidenceLink, Interview, InterviewQuestion, InterviewAnswer,
    EvaluationArea, Report, AuditEvent
)

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture
async def test_session():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with async_session() as session:
        yield session

    await engine.dispose()


@pytest.mark.asyncio
async def test_evidence_graph_and_core_models(test_session: AsyncSession):
    # 1. Job & JobRequirement
    job = Job(title="Senior AI Engineer", company="Tech Corp", raw_description="Looking for Python & FastAPI expert")
    test_session.add(job)
    await test_session.flush()

    req1 = JobRequirement(job_id=job.id, category="Backend", requirement_text="5+ years Python", importance="must_have")
    req2 = JobRequirement(job_id=job.id, category="AI", requirement_text="Gemini API experience", importance="nice_to_have")
    test_session.add_all([req1, req2])
    await test_session.flush()

    # 2. Candidate & Document
    candidate = Candidate(job_id=job.id, first_name="Jane", last_name="Doe", email="jane@example.com")
    test_session.add(candidate)
    await test_session.flush()

    doc = CandidateDocument(candidate_id=candidate.id, file_name="jane_resume.pdf", file_path="/uploads/jane_resume.pdf", raw_text="Senior Engineer with 6 years Python experience.")
    test_session.add(doc)
    await test_session.flush()

    # 3. CandidateEvidence & RequirementEvidenceLink (Evidence Graph)
    evidence1 = CandidateEvidence(
        candidate_id=candidate.id,
        document_id=doc.id,
        evidence_type="resume_claim",
        claim="6 years of Python engineering experience at previous tech firm",
        source_text="Senior Engineer with 6 years Python experience.",
        source_location="Page 1, Experience",
        confidence=0.95
    )
    test_session.add(evidence1)
    await test_session.flush()

    link1 = RequirementEvidenceLink(
        candidate_id=candidate.id,
        job_requirement_id=req1.id,
        candidate_evidence_id=evidence1.id,
        status="Evidenced",
        reasoning="Candidate resume explicitly lists 6 years of Python experience exceeding 5 year requirement."
    )
    link2 = RequirementEvidenceLink(
        candidate_id=candidate.id,
        job_requirement_id=req2.id,
        candidate_evidence_id=None,
        status="Not Found in Submitted Material",
        reasoning="No mention of Gemini API found in submitted resume."
    )
    test_session.add_all([link1, link2])
    await test_session.flush()

    # 4. Interview, Question & Answer
    interview = Interview(candidate_id=candidate.id, job_id=job.id, status="planned")
    test_session.add(interview)
    await test_session.flush()

    question = InterviewQuestion(interview_id=interview.id, job_requirement_id=req2.id, question_text="Have you worked with Gemini API before?")
    test_session.add(question)
    await test_session.flush()

    answer = InterviewAnswer(interview_question_id=question.id, raw_transcript="Yes, I built a prototype with Gemini Structured Outputs last month.")
    test_session.add(answer)
    await test_session.flush()

    # 5. EvaluationArea & Report
    eval_area = EvaluationArea(candidate_id=candidate.id, job_id=job.id, area_name="AI Capabilities", summary_notes="Validated during interview", status="Evidenced")
    report = Report(
        candidate_id=candidate.id,
        job_id=job.id,
        executive_summary="Strong candidate with proven backend and validated AI skills.",
        requirements_coverage_summary={"Evidenced": 2, "Partially Evidenced": 0, "Needs Validation": 0, "Not Found": 0},
        key_strengths=["6 years Python", "Gemini API experience"],
        key_gaps=[],
        recommended_next_steps=["Proceed to technical interview"]
    )
    test_session.add_all([eval_area, report])
    await test_session.flush()

    # 6. AuditEvent
    audit = AuditEvent(candidate_id=candidate.id, job_id=job.id, actor_type="system", action="MAPPED_REQUIREMENTS", details={"mapped_count": 2})
    test_session.add(audit)
    await test_session.commit()

    assert job.id is not None
    assert link1.status == "Evidenced"
    assert link2.status == "Not Found in Submitted Material"
    assert link2.candidate_evidence_id is None
    assert audit.action == "MAPPED_REQUIREMENTS"
