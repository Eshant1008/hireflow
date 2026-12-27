"""
Extended opt-in live Gemini integration tests covering remaining agent responsibilities:
- Candidate Intelligence
- Requirement Mapping
- Interview Planning
- Interview Analysis
- Report Generation
- Deterministic Candidate Grouping (separate verification)

Run manually with:
  $env:RUN_LIVE_GEMINI_TESTS="true"
  python -m pytest -v tests/test_live_gemini_extended.py
"""
import os
import pytest
from app.core.config import settings
from app.agents.candidate_agent import analyze_candidate_resume
from app.agents.mapping_agent import map_candidate_to_job_requirements
from app.agents.interview_agent import generate_interview_plan
from app.agents.interview_analysis_agent import evaluate_interview_answer
from app.agents.followup_agent import determine_adaptive_follow_up
from app.agents.interview_report_agent import generate_interview_report_analysis
from app.services.candidate_grouping_service import compute_candidate_group_assignment
from app.models.job import Job, JobRequirement
from app.models.candidate import Candidate
from app.models.evidence import CandidateEvidence, RequirementEvidenceLink
from app.models.interview import InterviewQuestion
from app.schemas.enums import EvidenceStatus

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LIVE_GEMINI_TESTS", "").lower() != "true" or not settings.effective_gemini_api_key,
    reason="Opt-in live Gemini extended suite (set RUN_LIVE_GEMINI_TESTS=true and GEMINI_API_KEY).",
)

SYNTHETIC_RESUME = """
TAYLOR CHEN
Backend & ML Engineer
Austin, TX

SUMMARY:
Backend engineer with 4 years building Python and FastAPI microservices.

WORK EXPERIENCE:
Backend Engineer — Synthetic Cloud Labs (2022 - Present)
- Built async REST inference APIs in Python and FastAPI serving ML models.
- Mentioned AWS in deployment pipeline notes.

SKILLS:
Python, FastAPI, PyTorch, AWS, Docker
"""


def test_live_gemini_full_agent_chain():
    # 1. Candidate Intelligence (live Gemini)
    profile = analyze_candidate_resume(SYNTHETIC_RESUME)
    assert profile.name
    assert len(profile.evidence) >= 1
    assert any("python" in (s.name or "").lower() for s in profile.skills)

    # Construct in-memory synthetic entities for downstream agents
    cand = Candidate(id="cand_live_1", job_id="job_live_1", first_name="Taylor", last_name="Chen")
    req_py = JobRequirement(id="req_py", job_id="job_live_1", name="Python", requirement_text="Production Python APIs", category="technical_skill", importance="must_have")
    req_aws = JobRequirement(id="req_aws", job_id="job_live_1", name="AWS", requirement_text="AWS EC2/ECS deployment", category="technical_skill", importance="must_have")
    ev_items = [
        CandidateEvidence(
            id=f"ev_{i}",
            candidate_id=cand.id,
            evidence_type=e.evidence_type,
            claim=e.claim,
            source_text=e.source_text,
            source_location=e.source_location,
            confidence=e.confidence,
        )
        for i, e in enumerate(profile.evidence[:5])
    ]
    valid_ev_ids = {ev.id for ev in ev_items}

    # 2. Requirement Mapping (live Gemini + ID integrity check)
    bundle = map_candidate_to_job_requirements(
        job_id="job_live_1",
        candidate_id=cand.id,
        requirements=[req_py, req_aws],
        all_candidate_evidence=ev_items,
    )
    assert len(bundle.mappings) == 2
    links = []
    for m in bundle.mappings:
        assert m.status in {e.value for e in EvidenceStatus}
        assert all(eid in valid_ev_ids for eid in m.evidence_ids)
        links.append(
            RequirementEvidenceLink(
                candidate_id=cand.id,
                job_requirement_id=m.requirement_id,
                status=m.status,
                confidence=m.confidence,
                reasoning=m.reasoning_summary,
                missing_aspects_json=m.missing_aspects,
                evidence_ids_json=m.evidence_ids,
            )
        )

    # 3. Deterministic Candidate Grouping (non-AI, verified separately)
    group_res = compute_candidate_group_assignment(cand, [req_py, req_aws], links)
    assert len(group_res.groups) >= 1

    # 4. Interview Planning (live Gemini)
    plan = generate_interview_plan([req_py, req_aws], links, ev_items, planned_duration=30, candidate_name="Taylor Chen")
    assert len(plan.questions) >= 1
    assert all(q.job_requirement_id in {"req_py", "req_aws"} for q in plan.questions)

    # 5. Interview Analysis + Adaptive Follow-Up (live Gemini)
    q_aws = InterviewQuestion(
        id="q_aws",
        interview_id="intv_live_1",
        job_requirement_id=req_aws.id,
        question_text="Walk me through a service you personally deployed on AWS.",
        purpose="Validate AWS deployment ownership.",
        expected_evidence="EC2/ECS, load balancer, scaling, monitoring",
        follow_up_depth=0,
    )
    raw_analysis = evaluate_interview_answer(
        requirement=req_aws,
        question=q_aws,
        answer_text="I deployed our FastAPI service on AWS EC2 behind an ALB, configured environment variables, and owned monitoring alerts.",
        resume_evidence=ev_items,
        previous_answers=[],
        follow_up_depth=0,
    )
    final_analysis = determine_adaptive_follow_up(req_aws, q_aws, raw_analysis, follow_up_depth=0)
    assert final_analysis.answer_assessment in {
        "validated", "partially_validated", "not_validated", "unclear", "clarification_required"
    }

    # 6. Report Generation (live Gemini)
    report = generate_interview_report_analysis({
        "interview_id": "intv_live_1",
        "candidate_id": cand.id,
        "job_id": "job_live_1",
        "candidate_name": "Taylor Chen",
        "job_title": "Backend & ML Engineer",
        "requirements": [
            {"id": req_py.id, "name": req_py.name, "importance": "must_have"},
            {"id": req_aws.id, "name": req_aws.name, "importance": "must_have"},
        ],
        "resume_evidence": [{"id": e.id, "claim": e.claim, "source_text": e.source_text} for e in ev_items],
        "interview_evidence": [],
        "coverage_links": [
            {"job_requirement_id": l.job_requirement_id, "status": l.status, "reasoning": l.reasoning, "evidence_ids": l.evidence_ids_json}
            for l in links
        ],
        "interview_questions": [{
            "id": q_aws.id,
            "job_requirement_id": req_aws.id,
            "question_text": q_aws.question_text,
            "status": "VALIDATED",
            "answers": [{"raw_transcript": "Deployed FastAPI on EC2 with ALB and monitoring."}],
        }],
    })
    assert report.executive_summary
    assert report.recruiter_decision == "NOT_DECIDED"
    dump = report.model_dump()
    assert "score" not in dump
    assert "hire_recommendation" not in dump
