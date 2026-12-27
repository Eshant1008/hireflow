import pytest
from app.agents.search_agent import _fallback_search_plan
from app.services.demo_seed_service import seed_golden_demo_environment
from app.services.search_service import execute_candidate_search
from app.schemas.search_agent import SearchPlan


def test_search_intent_parsing_fallback():
    query = "Find candidates with Python and FastAPI who have validated AWS experience"
    plan: SearchPlan = _fallback_search_plan(query)

    assert plan.query == query
    assert any(s.lower() == "python" for s in plan.skills)
    assert any(s.lower() == "fastapi" for s in plan.skills)
    assert plan.match_mode == "AND"
    assert plan.retrieval_mode == "structured_deterministic"
    assert len(plan.coverage_filters) > 0
    assert plan.coverage_filters[0].status == "VALIDATED"

    dump = plan.model_dump()
    assert "ranking" not in dump
    assert "candidate_scores" not in dump


def test_search_intent_not_operator_and_metadata():
    plan = _fallback_search_plan("Candidates with Python NOT Kubernetes in San Francisco with 3+ years")
    assert "kubernetes" in plan.excluded_terms
    assert plan.minimum_years_experience == 3.0
    assert plan.location == "San Francisco"


def test_search_intent_parsing_interview_source():
    plan = _fallback_search_plan("Show candidates with interview evidence of Docker")
    assert plan.evidence_source == "interview"
    assert any(s.lower() == "docker" for s in plan.skills)


@pytest.mark.asyncio
async def test_search_service_executes_not_and_and_operators(db):
    await seed_golden_demo_environment(db)

    # AND query matching only Aarav (Python + FastAPI + validated AWS)
    res_and = await execute_candidate_search(db, "Candidates with Python and FastAPI and validated AWS")
    names_and = [r.candidate_name for r in res_and.results]
    assert "Aarav Sharma" in names_and
    assert "Meera Nair" not in names_and

    # NOT query excluding PyTorch should exclude Aarav and Meera, keeping Kabir
    res_not = await execute_candidate_search(db, "Candidates with Python NOT PyTorch")
    names_not = [r.candidate_name for r in res_not.results]
    assert "Kabir Patel" in names_not
    assert "Aarav Sharma" not in names_not
    assert "Meera Nair" not in names_not
