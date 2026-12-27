import pytest
from app.agents.interview_report_agent import generate_interview_report_analysis, _deterministic_fallback_report
from app.schemas.report import InterviewEvaluationReportOutput


@pytest.mark.asyncio
async def test_fallback_report_generation():
    context = {
        "interview_id": "test_intv_123",
        "candidate_id": "test_cand_123",
        "job_id": "test_job_123",
        "candidate_name": "Aarav Sharma",
        "job_title": "AI/ML Engineer",
        "requirements": [
            {"id": "req_1", "name": "Python", "importance": "must_have"},
            {"id": "req_2", "name": "Kubernetes", "importance": "must_have"}
        ],
        "interview_questions": [
            {
                "id": "q_1",
                "job_requirement_id": "req_1",
                "question_text": "Walk me through Python API architecture.",
                "status": "VALIDATED",
                "answers": [{"raw_transcript": "I built FastAPI microservices with AsyncIO."}]
            },
            {
                "id": "q_2",
                "job_requirement_id": "req_2",
                "question_text": "How do you scale Kubernetes pods?",
                "status": "SKIPPED",
                "answers": []
            }
        ],
        "resume_evidence": [
            {"id": "ev_1", "claim": "5 years Python experience", "source_text": "Python senior dev at TechCorp"}
        ],
        "coverage_links": []
    }

    report_output: InterviewEvaluationReportOutput = _deterministic_fallback_report(context)

    assert report_output.interview_id == "test_intv_123"
    assert report_output.candidate_id == "test_cand_123"
    assert report_output.version == 1
    assert "Aarav Sharma" in report_output.executive_summary
    assert "Python" in report_output.validated_areas
    assert "Kubernetes" in report_output.not_evaluated_areas

    # Verify unanswered evaluation areas
    assert len(report_output.unanswered_evaluation_areas) >= 1
    unans = report_output.unanswered_evaluation_areas[0]
    assert unans.requirement_id == "req_2"
    assert "skipped" in unans.reason.lower() or "not evaluated" in unans.reason.lower()

    # CRITICAL SAFETY CHECK: Verify no score or hire recommendation fields exist
    dump = report_output.model_dump()
    assert "score" not in dump
    assert "recommendation" not in dump
    assert "hire" not in dump
