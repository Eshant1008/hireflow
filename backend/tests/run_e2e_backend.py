"""
Isolated E2E backend server runner for Playwright browser tests.
- Uses a fresh temporary SQLite database and temporary upload directory.
- Keeps AUTH_ENABLED=true to verify real admin bootstrap, login, RBAC, and logout.
- Intercepts ONLY the external Gemini API helper with deterministic synthetic responses
  so the complete FastAPI + DB + Storage + UI workflow runs live with zero quota/flakiness.
"""
import os
import sys
import tempfile
import uvicorn

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

_TMP = tempfile.TemporaryDirectory(prefix="hireflow_e2e_")
_DB_PATH = os.path.join(_TMP.name, "e2e_hireflow.db")
_UPLOAD_DIR = os.path.join(_TMP.name, "uploads")
os.makedirs(_UPLOAD_DIR, exist_ok=True)

os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_DB_PATH.replace(os.sep, '/')}"
os.environ["UPLOAD_DIR"] = _UPLOAD_DIR
os.environ["AUTH_ENABLED"] = "true"
os.environ["AUTH_SECRET_KEY"] = "e2e-test-only-secret-key-at-least-32-chars-2026"
os.environ["ENABLE_DEMO_ENDPOINT"] = "true"
os.environ["SESSION_COOKIE_SECURE"] = "false"
os.environ["CORS_ORIGINS"] = '["http://localhost:13100","http://127.0.0.1:13100"]'
os.environ["AUTO_CREATE_TABLES_ON_STARTUP"] = "true"

from app.schemas.job import JobAnalysisOutput, ExtractedRequirement  # noqa: E402
from app.schemas.candidate_agent import (  # noqa: E402
    CandidateProfileOutput,
    SkillRecord,
    WorkExperienceRecord,
    ExtractedEvidenceItem,
)
from app.schemas.mapping_agent import RequirementMappingResultItem  # noqa: E402
from app.schemas.interview_agent import InterviewPlanOutput, SingleQuestionOutput, AnswerAnalysisOutput  # noqa: E402
from app.schemas.report import InterviewEvaluationReportOutput  # noqa: E402
from app.schemas.search_agent import SearchPlan, CoverageFilter  # noqa: E402
from app.agents.followup_agent import FollowUpDecisionOutput  # noqa: E402
import app.services.gemini_service as gs  # noqa: E402
import app.agents.job_agent as job_agent  # noqa: E402
import app.agents.candidate_agent as candidate_agent  # noqa: E402
import app.agents.mapping_agent as mapping_agent  # noqa: E402
import app.agents.interview_agent as interview_agent  # noqa: E402
import app.agents.interview_analysis_agent as analysis_agent  # noqa: E402
import app.agents.followup_agent as followup_agent  # noqa: E402
import app.agents.interview_report_agent as report_agent  # noqa: E402
import app.agents.search_agent as search_agent  # noqa: E402


def _deterministic_gemini(prompt: str, response_schema, system_instruction: str = "", model=None):
    name = response_schema.__name__
    p_low = prompt.lower()

    if name == "JobAnalysisOutput":
        return JobAnalysisOutput(
            job_title="ML Engineer",
            summary="Design and deploy Python/FastAPI ML services on AWS with Docker.",
            requirements=[
                ExtractedRequirement(name="Python", description="Strong Python backend development", category="technical_skill", priority="must_have", requirement_type="skill"),
                ExtractedRequirement(name="FastAPI", description="Async REST inference APIs with FastAPI", category="technical_skill", priority="must_have", requirement_type="skill"),
                ExtractedRequirement(name="AWS", description="Deploying ML APIs on AWS EC2/ECS", category="technical_skill", priority="must_have", requirement_type="skill"),
                ExtractedRequirement(name="Docker", description="Containerized deployments with Docker", category="technical_skill", priority="preferred", requirement_type="skill"),
            ],
        )

    if name == "CandidateProfileOutput":
        if "alex rivera" in p_low:
            return CandidateProfileOutput(
                name="Alex Rivera",
                headline="Senior ML Engineer | Python & FastAPI",
                professional_summary="5 years building Python/FastAPI ML services and AWS deployments.",
                location="San Francisco, CA",
                skills=[SkillRecord(name="Python", category="programming_language"), SkillRecord(name="FastAPI", category="framework"), SkillRecord(name="AWS", category="cloud"), SkillRecord(name="Docker", category="devops")],
                work_experience=[WorkExperienceRecord(job_title="ML Engineer", company="SynthTech", start_date="2021", end_date="Present", description="Built FastAPI inference APIs on AWS.", technologies=["Python", "FastAPI", "AWS", "Docker"])],
                evidence=[
                    ExtractedEvidenceItem(evidence_type="experience", claim="5 years Python backend and FastAPI ML inference API development.", source_text="5 years Python and FastAPI inference APIs.", source_location="Work Experience", confidence=0.95),
                    ExtractedEvidenceItem(evidence_type="skill", claim="Lists AWS in skills without detailed scaling architecture.", source_text="Skills: AWS, Docker", source_location="Skills", confidence=0.85),
                ],
            )
        if "samira khan" in p_low:
            return CandidateProfileOutput(
                name="Samira Khan",
                headline="ML Researcher | PyTorch",
                professional_summary="3 years training models in PyTorch; learning cloud APIs.",
                location="Austin, TX",
                skills=[SkillRecord(name="Python", category="programming_language"), SkillRecord(name="PyTorch", category="machine_learning")],
                work_experience=[WorkExperienceRecord(job_title="ML Researcher", company="LabOne", start_date="2023", end_date="Present", description="Trained models in Python.", technologies=["Python"])],
                evidence=[
                    ExtractedEvidenceItem(evidence_type="experience", claim="Trained ML models in Python.", source_text="Trained ML models in Python.", source_location="Work Experience", confidence=0.92),
                ],
            )
        return CandidateProfileOutput(
            name="Devon Brooks",
            headline="Junior Analyst",
            professional_summary="2 years working with spreadsheets and SQL reporting.",
            location="Chicago, IL",
            skills=[SkillRecord(name="SQL", category="database")],
            evidence=[
                ExtractedEvidenceItem(evidence_type="skill", claim="SQL reporting experience.", source_text="SQL reporting experience.", source_location="Summary", confidence=0.9),
            ],
        )

    if name == "RequirementMappingResultItem":
        import re
        ev_ids = re.findall(r"Evidence ID \[([^\]]+)\]:", prompt)
        req_match = re.search(r"Name: ([^\n]+)", prompt)
        req_name = req_match.group(1).strip() if req_match else "Requirement"
        req_id_match = re.search(r"ID: ([^\n]+)", prompt)
        req_id = req_id_match.group(1).strip() if req_id_match else ""
        if req_name.lower() in {"aws", "docker"} and ev_ids:
            return RequirementMappingResultItem(
                requirement_id=req_id,
                requirement_name=req_name,
                status="Needs Validation",
                confidence=0.8,
                reasoning_summary=f"{req_name} appears in skills section without concrete deployment context.",
                evidence_ids=ev_ids[:1],
                missing_aspects=[f"{req_name} deployment ownership"],
                validation_question=f"How did you deploy services with {req_name}?",
            )
        return RequirementMappingResultItem(
            requirement_id=req_id,
            requirement_name=req_name,
            status="Evidenced" if ev_ids else "Not Found in Submitted Material",
            confidence=0.95 if ev_ids else 0.9,
            reasoning_summary=(
                f"Direct evidence found supporting {req_name}."
                if ev_ids
                else f"No evidence found for {req_name} in submitted material."
            ),
            evidence_ids=ev_ids[:1],
        )

    if name == "InterviewPlanOutput":
        import re
        req_blocks = re.findall(r"Requirement #(\d+) \[ID: ([^\]]+)\]:\s*\n\s*Name: ([^\n]+)", prompt)
        qs = []
        for idx_s, rid, rname in req_blocks[:4]:
            qs.append(
                SingleQuestionOutput(
                    requirement_index=int(idx_s),
                    job_requirement_id=rid,
                    question_text=f"Walk me through your concrete production experience with {rname}.",
                    purpose=f"Validate hands-on {rname} implementation depth.",
                    rationale=f"Grounded in {rname} evidence coverage.",
                    question_type="gap_validation",
                    priority="HIGH" if rname.lower() == "aws" else "MEDIUM",
                    coverage_state_at_generation="Needs Validation" if rname.lower() == "aws" else "Evidenced",
                    expected_evidence=f"Specific architecture, ownership, and outcomes for {rname}.",
                )
            )
        return InterviewPlanOutput(
            focus_summary="Prioritize AWS deployment validation and verify Python/FastAPI architectural ownership.",
            planned_duration_minutes=45,
            questions=qs,
        )

    if name == "AnswerAnalysisOutput":
        import re
        ans_match = re.search(r'<untrusted_document_content source="interview_answer">(.*?)</untrusted_document_content>', prompt, re.DOTALL | re.IGNORECASE)
        ans_text = (ans_match.group(1) if ans_match else prompt).lower()
        if "ec2" in ans_text or "load balancer" in ans_text or "auto scaling" in ans_text:
            return AnswerAnalysisOutput(
                answer_assessment="validated",
                evidence_sufficiency="sufficient",
                confidence=0.95,
                supported_aspects=["AWS EC2", "Application Load Balancer", "Auto Scaling Groups"],
                missing_aspects=[],
                evidence_summary="Candidate detailed concrete AWS EC2 deployment with ALB and auto-scaling ownership.",
                follow_up_needed=False,
                conflict_detected=False,
                new_evidence_claims=["Deployed FastAPI service on AWS EC2 behind ALB with Auto Scaling Groups."],
            )
        return AnswerAnalysisOutput(
            answer_assessment="partially_validated",
            evidence_sufficiency="insufficient",
            confidence=0.85,
            supported_aspects=["General AWS mention"],
            missing_aspects=["Specific AWS services", "Deployment ownership"],
            evidence_summary="Candidate gave a brief AWS mention without architecture or ownership details.",
            follow_up_needed=True,
            follow_up_reason="Answer lacked concrete AWS deployment details.",
            suggested_follow_up="Which specific AWS services (e.g., EC2, ECS, ALB) did you configure personally?",
            conflict_detected=False,
        )

    if name == "FollowUpDecisionOutput":
        return FollowUpDecisionOutput(
            follow_up_needed=True,
            follow_up_reason="Missing concrete AWS service ownership.",
            suggested_follow_up="Which specific AWS services did you configure personally and how did you handle scaling?",
        )

    if name == "InterviewEvaluationReportOutput":
        return InterviewEvaluationReportOutput(
            interview_id="",
            candidate_id="",
            job_id="",
            executive_summary="Synthetic evidence-grounded evaluation summary synthesized from persisted resume and interview records.",
            interview_summary="Candidate answered targeted AWS probing with an adaptive follow-up clarification.",
        )

    if name == "SearchPlan":
        cov = [CoverageFilter(requirement="AWS", status="VALIDATED")] if "validated" in p_low else []
        skills = [s for s in ["AWS", "Python", "FastAPI"] if s.lower() in p_low]
        return SearchPlan(
            query="",
            skills=skills,
            coverage_filters=cov,
            evidence_source="any",
            match_mode="AND",
            retrieval_mode="structured_deterministic",
            interpretation_summary="Parsed skills and validated coverage filters (deterministic E2E mode).",
        )

    raise RuntimeError(f"Unhandled schema in E2E stub: {name}")


# Patch the LLM gateway across all agent modules
gs.generate_structured_output = _deterministic_gemini
job_agent.generate_structured_output = _deterministic_gemini
candidate_agent.generate_structured_output = _deterministic_gemini
mapping_agent.generate_structured_output = _deterministic_gemini
interview_agent.generate_structured_output = _deterministic_gemini
analysis_agent.generate_structured_output = _deterministic_gemini
followup_agent.generate_structured_output = _deterministic_gemini
report_agent.generate_structured_output = _deterministic_gemini
search_agent.generate_structured_output = _deterministic_gemini

from app.main import app  # noqa: E402

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=18100, log_level="warning")
