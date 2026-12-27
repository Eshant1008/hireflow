import pytest
from unittest.mock import patch
from httpx import AsyncClient

from app.schemas.job import JobAnalysisOutput, ExtractedRequirement
from app.agents.job_agent import analyze_job_description
from app.services.gemini_service import AIServiceError

MOCK_JOB_ANALYSIS = JobAnalysisOutput(
    job_title="Machine Learning Engineer",
    summary="We are looking for an ML Engineer to build production models.",
    requirements=[
        ExtractedRequirement(
            name="Python Programming",
            description="Strong Python programming skills for model evaluation and API development.",
            category="technical_skill",
            priority="must_have",
            requirement_type="skill",
        ),
        ExtractedRequirement(
            name="PyTorch or TensorFlow",
            description="Experience with deep learning frameworks PyTorch or TensorFlow.",
            category="technical_skill",
            priority="must_have",
            requirement_type="skill",
        ),
        ExtractedRequirement(
            name="FastAPI Experience",
            description="Experience building REST APIs with FastAPI.",
            category="technical_skill",
            priority="preferred",
            requirement_type="skill",
        ),
    ],
)


@patch("app.agents.job_agent.generate_structured_output")
def test_analyze_job_description(mock_generate):
    mock_generate.return_value = MOCK_JOB_ANALYSIS
    result = analyze_job_description("Sample ML engineer job description...")

    assert result.job_title == "Machine Learning Engineer"
    assert len(result.requirements) == 3
    assert result.requirements[0].name == "Python Programming"
    assert result.requirements[0].priority.value == "must_have"
    assert result.requirements[2].priority.value == "preferred"


def test_empty_jd_text_raises_error():
    with pytest.raises(ValueError):
        analyze_job_description("")


@pytest.mark.asyncio
@patch("app.api.v1.jobs.analyze_job_description")
async def test_job_analysis_api_and_idempotency(mock_agent, async_client: AsyncClient):
    mock_agent.return_value = MOCK_JOB_ANALYSIS

    # 1. Create a job first
    create_resp = await async_client.post(
        "/api/v1/jobs",
        json={
            "title": "ML Engineer",
            "company": "AI Labs",
            "raw_description": "We need a Python & PyTorch expert with optional FastAPI skills.",
        },
    )
    assert create_resp.status_code == 201
    job_id = create_resp.json()["id"]

    # 2. First analysis call
    analyze_resp1 = await async_client.post(f"/api/v1/jobs/{job_id}/analyze")
    assert analyze_resp1.status_code == 200
    data1 = analyze_resp1.json()
    assert data1["summary"] == "We are looking for an ML Engineer to build production models."
    assert len(data1["requirements"]) == 3

    # Verify requirements GET endpoint
    reqs_resp = await async_client.get(f"/api/v1/jobs/{job_id}/requirements")
    assert reqs_resp.status_code == 200
    assert len(reqs_resp.json()) == 3

    # 3. Idempotent Re-analysis call (Run analysis second time)
    analyze_resp2 = await async_client.post(f"/api/v1/jobs/{job_id}/analyze")
    assert analyze_resp2.status_code == 200
    data2 = analyze_resp2.json()

    # Must NOT create duplicate requirements! Still 3 requirements
    assert len(data2["requirements"]) == 3


@pytest.mark.asyncio
@patch("app.api.v1.jobs.analyze_job_description")
async def test_gemini_failure_returns_502(mock_agent, async_client: AsyncClient):
    mock_agent.side_effect = AIServiceError("Gemini schema validation failed")

    create_resp = await async_client.post(
        "/api/v1/jobs",
        json={"title": "DevOps", "raw_description": "Kubernetes experience needed."},
    )
    job_id = create_resp.json()["id"]

    analyze_resp = await async_client.post(f"/api/v1/jobs/{job_id}/analyze")
    assert analyze_resp.status_code == 502
    assert "Gemini" in analyze_resp.json()["detail"]
