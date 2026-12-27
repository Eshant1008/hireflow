"""
Opt-in live Gemini integration smoke tests.
Skipped automatically unless RUN_LIVE_GEMINI_TESTS=true and GEMINI_API_KEY is configured.
Never required by normal deterministic CI runs.
"""
import os
import pytest
from app.core.config import settings
from app.agents.job_agent import analyze_job_description
from app.agents.search_agent import parse_search_query

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LIVE_GEMINI_TESTS", "").lower() != "true" or not settings.effective_gemini_api_key,
    reason="Opt-in live Gemini test (set RUN_LIVE_GEMINI_TESTS=true and GEMINI_API_KEY).",
)


def test_live_gemini_job_analysis():
    out = analyze_job_description(
        "Title: Backend Engineer\nRequired: 3+ years Python and FastAPI.\nPreferred: Docker."
    )
    assert out.job_title
    assert len(out.requirements) >= 1


def test_live_gemini_search_intent():
    plan = parse_search_query("Candidates with Python and FastAPI NOT Kubernetes")
    assert plan.retrieval_mode == "structured_deterministic"
    assert any("python" in s.lower() for s in plan.skills)
