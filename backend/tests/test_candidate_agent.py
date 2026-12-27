import io
import fitz
import docx
import pytest
from unittest.mock import patch
from httpx import AsyncClient

from app.schemas.candidate_agent import (
    CandidateProfileOutput,
    EducationRecord,
    WorkExperienceRecord,
    ProjectRecord,
    SkillRecord,
    ExtractedEvidenceItem,
)
from app.agents.candidate_agent import analyze_candidate_resume

MOCK_CANDIDATE_PROFILE = CandidateProfileOutput(
    name="Rahul Sharma",
    headline="Machine Learning / Backend Developer",
    professional_summary="Experienced developer specializing in PyTorch and FastAPI.",
    email="rahul.sharma@example.com",
    phone="+91 9876543210",
    location="Bengaluru, India",
    education=[
        EducationRecord(
            degree="B.Tech",
            field="Computer Science",
            institution="ABC University",
            start_year=2023,
            end_year=2027,
        )
    ],
    work_experience=[
        WorkExperienceRecord(
            job_title="Backend Developer Intern",
            company="ABC Technologies",
            start_date="2025",
            end_date="2026",
            description="Built microservices using Python and FastAPI.",
            technologies=["Python", "FastAPI"],
        )
    ],
    projects=[
        ProjectRecord(
            name="AgroSense",
            description="AI-based plant disease detection platform.",
            technologies=["Python", "FastAPI", "PyTorch"],
            role="Lead Developer",
        )
    ],
    skills=[
        SkillRecord(name="Python", category="programming_language"),
        SkillRecord(name="FastAPI", category="framework"),
        SkillRecord(name="PyTorch", category="machine_learning"),
    ],
    certifications=["AWS Certified Developer"],
    achievements=["1st Place in College Hackathon"],
    evidence=[
        ExtractedEvidenceItem(
            evidence_type="project",
            claim="Developed AgroSense plant disease detection system using PyTorch and FastAPI",
            source_text="AgroSense: AI-based plant disease detection platform using PyTorch and FastAPI.",
            source_location="Projects section",
            confidence=0.95,
        ),
        ExtractedEvidenceItem(
            evidence_type="skill",
            claim="Python programming skill",
            source_text="Skills: Python, FastAPI, PyTorch, PostgreSQL",
            source_location="Skills section",
            confidence=0.98,
        ),
    ],
)


@patch("app.agents.candidate_agent.generate_structured_output")
def test_analyze_candidate_resume(mock_generate):
    mock_generate.return_value = MOCK_CANDIDATE_PROFILE.model_copy(deep=True)
    resume_text = (
        "Rahul Sharma Resume. Skills: Python, FastAPI, PyTorch, PostgreSQL. "
        "AgroSense: AI-based plant disease detection platform using PyTorch and FastAPI."
    )
    result = analyze_candidate_resume(resume_text)

    assert result.name == "Rahul Sharma"
    assert len(result.skills) == 3
    assert len(result.evidence) == 2
    assert result.evidence[0].claim.startswith("Developed AgroSense")
    assert result.evidence[0].confidence == 0.95


@patch("app.agents.candidate_agent.generate_structured_output")
def test_analyze_candidate_resume_downgrades_ungrounded_quote(mock_generate):
    mock_generate.return_value = MOCK_CANDIDATE_PROFILE.model_copy(deep=True)
    result = analyze_candidate_resume("Completely unrelated short text.")
    # Non-verbatim quoted source_text must be downgraded conservatively
    assert result.evidence[0].confidence <= 0.6


def test_empty_resume_raises_error():
    with pytest.raises(ValueError):
        analyze_candidate_resume("")


@pytest.mark.asyncio
@patch("app.api.v1.candidates.analyze_candidate_resume")
async def test_candidate_upload_api_and_deduplication(mock_agent, async_client: AsyncClient):
    mock_agent.return_value = MOCK_CANDIDATE_PROFILE

    # 1. Create a job posting first
    job_resp = await async_client.post(
        "/api/v1/jobs",
        json={"title": "ML Engineer", "raw_description": "PyTorch & FastAPI required."},
    )
    assert job_resp.status_code == 201
    job_id = job_resp.json()["id"]

    # Create dummy PDF file bytes for upload
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 50), "Rahul Sharma Resume. Python, FastAPI, PyTorch.")
    pdf_bytes = doc.write()
    doc.close()

    # 2. Upload Candidate Resume
    files = [("files", ("rahul_resume.pdf", pdf_bytes, "application/pdf"))]
    upload_resp = await async_client.post(
        f"/api/v1/jobs/{job_id}/candidates/upload",
        files=files,
    )
    assert upload_resp.status_code == 201
    candidates = upload_resp.json()
    assert len(candidates) == 1
    cand_id = candidates[0]["id"]
    assert candidates[0]["first_name"] == "Rahul"
    assert candidates[0]["last_name"] == "Sharma"
    assert candidates[0]["evidence_count"] == 2

    # 3. Verify Candidate Details Endpoint
    cand_resp = await async_client.get(f"/api/v1/candidates/{cand_id}")
    assert cand_resp.status_code == 200
    assert cand_resp.json()["headline"] == "Machine Learning / Backend Developer"

    # 4. Verify Candidate Evidence Listing Endpoint
    ev_resp = await async_client.get(f"/api/v1/candidates/{cand_id}/evidence")
    assert ev_resp.status_code == 200
    ev_items = ev_resp.json()
    assert len(ev_items) == 2
    assert ev_items[0]["evidence_type"] == "project"

    # 5. Verify Candidate Listing for Job
    list_resp = await async_client.get(f"/api/v1/jobs/{job_id}/candidates")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    # 6. Test Deduplication (Re-upload exact same document bytes)
    files_dup = [("files", ("rahul_resume.pdf", pdf_bytes, "application/pdf"))]
    dup_resp = await async_client.post(
        f"/api/v1/jobs/{job_id}/candidates/upload",
        files=files_dup,
    )
    assert dup_resp.status_code == 201
    # Returns existing candidate without duplicating rows
    assert len(dup_resp.json()) == 1
    assert dup_resp.json()[0]["id"] == cand_id
