import pytest
from unittest.mock import patch
from httpx import AsyncClient

from app.models.job import JobRequirement
from app.models.evidence import CandidateEvidence
from app.schemas.candidate_agent import (
    CandidateProfileOutput,
    SkillRecord,
    ExtractedEvidenceItem,
)
from app.schemas.mapping_agent import RequirementMappingResultItem, CandidateRequirementMappingBundle
from app.services.evidence_retriever import retrieve_relevant_evidence_for_requirement
from app.agents.mapping_agent import map_candidate_to_job_requirements

MOCK_CANDIDATE_PROFILE = CandidateProfileOutput(
    name="Rahul Sharma",
    headline="Backend Developer",
    skills=[SkillRecord(name="Python", category="programming_language")],
    evidence=[
        ExtractedEvidenceItem(
            evidence_type="skill",
            claim="Python programming skill",
            source_text="Skills: Python, FastAPI",
            source_location="Skills section",
            confidence=0.95,
        )
    ],
)

MOCK_MAPPING_BUNDLE = CandidateRequirementMappingBundle(
    candidate_id="cand_123",
    job_id="job_123",
    mappings=[
        RequirementMappingResultItem(
            requirement_id="req_python",
            requirement_name="Python Experience",
            status="Evidenced",
            confidence=0.95,
            reasoning_summary="Candidate explicitly developed backend services using Python.",
            evidence_ids=["ev_py"],
        ),
        RequirementMappingResultItem(
            requirement_id="req_aws",
            requirement_name="AWS Deployment",
            status="Needs Validation",
            confidence=0.8,
            reasoning_summary="AWS is listed in candidate skills, but no concrete deployment experience evidence found.",
            evidence_ids=["ev_aws_skill"],
            missing_aspects=["AWS deployment project experience"],
            validation_question="Can you describe an application you deployed using AWS?",
        ),
        RequirementMappingResultItem(
            requirement_id="req_k8s",
            requirement_name="Kubernetes",
            status="Not Found in Submitted Material",
            confidence=0.98,
            reasoning_summary="No supporting evidence for Kubernetes was found in the submitted candidate material.",
            evidence_ids=[],
            missing_aspects=["Kubernetes"],
            validation_question="Do you have experience with Kubernetes?",
        ),
    ],
)


def test_stage1_evidence_retriever():
    req = JobRequirement(id="req_1", category="Technical", requirement_text="Python & FastAPI backend API development", name="Python Backend")
    ev1 = CandidateEvidence(id="ev_1", candidate_id="cand_1", evidence_type="project", claim="Built REST API with FastAPI and Python", source_text="Built REST API with FastAPI and Python")
    ev2 = CandidateEvidence(id="ev_2", candidate_id="cand_1", evidence_type="education", claim="B.Tech Computer Science", source_text="B.Tech CS")

    retrieved = retrieve_relevant_evidence_for_requirement(req, [ev1, ev2])
    assert len(retrieved) > 0
    assert retrieved[0].id == "ev_1"


@patch("app.agents.mapping_agent.generate_structured_output")
def test_map_candidate_to_job_requirements_cases(mock_generate):
    req_python = JobRequirement(id="req_py", category="Technical", requirement_text="Python experience", name="Python")
    req_k8s = JobRequirement(id="req_k8s", category="DevOps", requirement_text="Kubernetes experience", name="Kubernetes")

    ev_python = CandidateEvidence(id="ev_py", candidate_id="c1", evidence_type="project", claim="Developed backend services using Python", source_text="Developed backend services using Python.")

    mock_generate.return_value = RequirementMappingResultItem(
        requirement_id="req_py",
        requirement_name="Python",
        status="Evidenced",
        confidence=0.95,
        reasoning_summary="Developed backend services using Python.",
        evidence_ids=["ev_py"],
    )

    bundle = map_candidate_to_job_requirements(
        job_id="j1",
        candidate_id="c1",
        requirements=[req_python, req_k8s],
        all_candidate_evidence=[ev_python],
    )

    assert len(bundle.mappings) == 2
    assert bundle.mappings[0].status == "Evidenced"
    assert bundle.mappings[1].status == "Not Found in Submitted Material"


@pytest.mark.asyncio
@patch("app.api.v1.candidates.analyze_candidate_resume")
@patch("app.api.v1.candidates.map_candidate_to_job_requirements")
async def test_requirement_mapping_api_and_coverage_summary(mock_map_agent, mock_cand_agent, async_client: AsyncClient):
    mock_cand_agent.return_value = MOCK_CANDIDATE_PROFILE

    # 1. Create job WITH real persisted requirements & candidate
    job_resp = await async_client.post(
        "/api/v1/jobs",
        json={
            "title": "Senior AI Dev",
            "raw_description": "Python, AWS, and Kubernetes.",
            "requirements": [
                {"name": "Python Experience", "category": "technical_skill", "requirement_text": "Python backend", "importance": "must_have"},
                {"name": "AWS Deployment", "category": "technical_skill", "requirement_text": "AWS EC2", "importance": "must_have"},
                {"name": "Kubernetes", "category": "technical_skill", "requirement_text": "Kubernetes clusters", "importance": "preferred"},
            ],
        },
    )
    assert job_resp.status_code == 201
    job_data = job_resp.json()
    job_id = job_data["id"]
    req_ids = {r["name"]: r["id"] for r in job_data["requirements"]}

    cand_resp = await async_client.post(
        f"/api/v1/jobs/{job_id}/candidates/upload",
        files=[("files", ("test.txt", b"Skills: Python, FastAPI", "text/plain"))],
    )
    assert cand_resp.status_code == 201
    cand_data = cand_resp.json()[0]
    cand_id = cand_data["id"]
    real_ev_id = cand_data["evidence_items"][0]["id"]

    mock_map_agent.return_value = CandidateRequirementMappingBundle(
        candidate_id=cand_id,
        job_id=job_id,
        mappings=[
            RequirementMappingResultItem(
                requirement_id=req_ids["Python Experience"],
                requirement_name="Python Experience",
                status="Evidenced",
                confidence=0.95,
                reasoning_summary="Candidate explicitly developed backend services using Python.",
                evidence_ids=[real_ev_id],
            ),
            RequirementMappingResultItem(
                requirement_id=req_ids["AWS Deployment"],
                requirement_name="AWS Deployment",
                status="Needs Validation",
                confidence=0.8,
                reasoning_summary="AWS requires verbal validation.",
                evidence_ids=[],
                missing_aspects=["AWS deployment project experience"],
                validation_question="Can you describe an application you deployed using AWS?",
            ),
            RequirementMappingResultItem(
                requirement_id=req_ids["Kubernetes"],
                requirement_name="Kubernetes",
                status="Not Found in Submitted Material",
                confidence=0.98,
                reasoning_summary="No supporting evidence for Kubernetes was found in the submitted candidate material.",
                evidence_ids=[],
                missing_aspects=["Kubernetes"],
                validation_question="Do you have experience with Kubernetes?",
            ),
        ],
    )

    # 2. Execute candidate requirement analysis API
    analyze_resp = await async_client.post(f"/api/v1/jobs/{job_id}/candidates/{cand_id}/analyze")
    assert analyze_resp.status_code == 200
    bundle = analyze_resp.json()
    assert len(bundle["mappings"]) == 3
    assert bundle["mappings"][0]["status"] == "Evidenced"

    # 3. GET candidate mapped requirements
    reqs_resp = await async_client.get(f"/api/v1/jobs/{job_id}/candidates/{cand_id}/requirements")
    assert reqs_resp.status_code == 200
    links = reqs_resp.json()
    assert len(links) == 3

    # 4. GET Requirement Coverage Summary across candidates for job (Non-scoring!)
    coverage_resp = await async_client.get(f"/api/v1/jobs/{job_id}/coverage")
    assert coverage_resp.status_code == 200
    summary = coverage_resp.json()
    assert len(summary) == 1
    assert summary[0]["evidenced_count"] == 1
    assert summary[0]["needs_validation_count"] == 1
    assert summary[0]["not_found_count"] == 1
    assert "score" not in summary[0]
    assert "ranking" not in summary[0]
