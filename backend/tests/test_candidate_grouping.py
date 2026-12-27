import pytest
from app.services.demo_seed_service import seed_golden_demo_environment
from app.services.candidate_grouping_service import get_job_candidate_groups
from app.schemas.enums import CandidateGroupName


@pytest.mark.asyncio
async def test_candidate_grouping_multi_label_and_non_scoring(db):
    seed = await seed_golden_demo_environment(db)
    job_id = seed["job_id"]

    res = await get_job_candidate_groups(db, job_id)
    assert res.job_id == job_id
    assert len(res.candidates) == 3

    by_name = {c.candidate_name: c for c in res.candidates}
    aarav = by_name["Aarav Sharma"]
    meera = by_name["Meera Nair"]
    kabir = by_name["Kabir Patel"]

    # Aarav has 4/4 must-haves evidenced/validated -> Strong Relevant Evidence AND Missing Information (K8s)
    assert CandidateGroupName.STRONG_RELEVANT_EVIDENCE.value in aarav.groups
    assert CandidateGroupName.MISSING_INFORMATION.value in aarav.groups

    # Meera has ambiguous AWS/Docker -> Needs Validation + Partial Coverage
    assert CandidateGroupName.NEEDS_VALIDATION.value in meera.groups
    assert CandidateGroupName.PARTIAL_REQUIREMENT_COVERAGE.value in meera.groups

    # Kabir has sparse material -> Missing Information & Needs Validation
    assert CandidateGroupName.MISSING_INFORMATION.value in kabir.groups
    assert CandidateGroupName.NEEDS_VALIDATION.value in kabir.groups

    # Non-scoring / non-autonomous invariant
    dumped = res.model_dump()
    assert "score" not in dumped
    assert "ranking" not in dumped
    assert "hire_recommendation" not in dumped


@pytest.mark.asyncio
async def test_candidate_grouping_api_filter(async_client, db):
    seed = await seed_golden_demo_environment(db)
    job_id = seed["job_id"]

    resp = await async_client.get(
        f"/api/v1/jobs/{job_id}/groups",
        params={"group": CandidateGroupName.STRONG_RELEVANT_EVIDENCE.value},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["active_filter"] == CandidateGroupName.STRONG_RELEVANT_EVIDENCE.value
    assert any(c["candidate_name"] == "Aarav Sharma" for c in data["candidates"])
