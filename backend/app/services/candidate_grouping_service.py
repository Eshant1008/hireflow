from typing import Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.candidate import Candidate
from app.models.evidence import RequirementEvidenceLink
from app.models.job import JobRequirement
from app.schemas.enums import CandidateGroupName, EvidenceStatus, InterviewEvaluationStatus
from app.schemas.grouping import CandidateGroupAssignment, JobCandidateGroupsResponse

ALL_GROUPS = [
    CandidateGroupName.STRONG_RELEVANT_EVIDENCE.value,
    CandidateGroupName.NEEDS_VALIDATION.value,
    CandidateGroupName.PARTIAL_REQUIREMENT_COVERAGE.value,
    CandidateGroupName.MISSING_INFORMATION.value,
]


def _is_must_have(req: Optional[JobRequirement]) -> bool:
    if not req:
        return False
    imp = str(req.importance or "").strip().lower()
    return imp in {"must_have", "must-have", "required", "high"}


def compute_candidate_group_assignment(
    candidate: Candidate,
    requirements: List[JobRequirement],
    links: List[RequirementEvidenceLink],
) -> CandidateGroupAssignment:
    """
    Deterministic multi-label evidence-based grouping for a single candidate.
    NEVER produces numeric candidate-quality scores or HIRE/REJECT decisions.
    """
    req_by_id = {r.id: r for r in requirements}
    links_by_req = {l.job_requirement_id: l for l in links if l.job_requirement_id in req_by_id}

    resume_counts = {
        EvidenceStatus.EVIDENCED.value: 0,
        EvidenceStatus.PARTIALLY_EVIDENCED.value: 0,
        EvidenceStatus.NEEDS_VALIDATION.value: 0,
        EvidenceStatus.NOT_FOUND.value: 0,
    }
    interview_counts = {
        InterviewEvaluationStatus.VALIDATED.value: 0,
        InterviewEvaluationStatus.PARTIALLY_VALIDATED.value: 0,
        InterviewEvaluationStatus.CLARIFICATION_REQUIRED.value: 0,
        InterviewEvaluationStatus.UNRESOLVED.value: 0,
        InterviewEvaluationStatus.NOT_EVALUATED.value: 0,
    }

    must_have_reqs = [r for r in requirements if _is_must_have(r)]
    must_have_strong = 0
    must_have_needs_val = 0
    must_have_partial = 0
    must_have_missing = 0
    any_clarification_or_unresolved = 0
    any_needs_val = 0
    any_partial = 0
    any_missing = 0

    for req in requirements:
        link = links_by_req.get(req.id)
        is_mh = _is_must_have(req)

        if not link:
            resume_counts[EvidenceStatus.NOT_FOUND.value] += 1
            interview_counts[InterviewEvaluationStatus.NOT_EVALUATED.value] += 1
            any_missing += 1
            if is_mh:
                must_have_missing += 1
            continue

        r_status = link.status or EvidenceStatus.NEEDS_VALIDATION.value
        if r_status in resume_counts:
            resume_counts[r_status] += 1

        i_status = link.interview_validation_status or InterviewEvaluationStatus.NOT_EVALUATED.value
        if i_status in interview_counts:
            interview_counts[i_status] += 1

        # Combine resume + interview evidence states neutrally (interview validation overrides ambiguity when present)
        effective_strong = (
            i_status == InterviewEvaluationStatus.VALIDATED.value
            or (r_status == EvidenceStatus.EVIDENCED.value and i_status in {InterviewEvaluationStatus.NOT_EVALUATED.value, None})
        )
        effective_partial = (
            i_status == InterviewEvaluationStatus.PARTIALLY_VALIDATED.value
            or (r_status == EvidenceStatus.PARTIALLY_EVIDENCED.value and i_status != InterviewEvaluationStatus.VALIDATED.value)
        )
        effective_needs_val = (
            i_status in {InterviewEvaluationStatus.CLARIFICATION_REQUIRED.value, InterviewEvaluationStatus.UNRESOLVED.value}
            or (r_status == EvidenceStatus.NEEDS_VALIDATION.value and i_status not in {InterviewEvaluationStatus.VALIDATED.value})
        )
        effective_missing = (
            r_status == EvidenceStatus.NOT_FOUND.value
            and i_status in {InterviewEvaluationStatus.NOT_EVALUATED.value, None}
        )

        if i_status in {InterviewEvaluationStatus.CLARIFICATION_REQUIRED.value, InterviewEvaluationStatus.UNRESOLVED.value}:
            any_clarification_or_unresolved += 1

        if effective_strong and is_mh:
            must_have_strong += 1
        if effective_partial:
            any_partial += 1
            if is_mh:
                must_have_partial += 1
        if effective_needs_val:
            any_needs_val += 1
            if is_mh:
                must_have_needs_val += 1
        if effective_missing:
            any_missing += 1
            if is_mh:
                must_have_missing += 1

    groups: List[str] = []
    reasons: Dict[str, str] = {}

    total_reqs = len(requirements)
    total_strong = resume_counts[EvidenceStatus.EVIDENCED.value] + interview_counts[InterviewEvaluationStatus.VALIDATED.value]

    # 1. Strong Relevant Evidence: majority of must-haves (or >=2 when must-haves exist) are evidenced/validated
    if must_have_reqs:
        if must_have_strong == len(must_have_reqs) or (len(must_have_reqs) >= 2 and must_have_strong >= (len(must_have_reqs) + 1) // 2):
            g = CandidateGroupName.STRONG_RELEVANT_EVIDENCE.value
            groups.append(g)
            reasons[g] = (
                f"{must_have_strong} of {len(must_have_reqs)} must-have requirement(s) are directly evidenced "
                f"in submitted material or validated during interview."
            )
    elif total_reqs > 0 and total_strong > 0:
        g = CandidateGroupName.STRONG_RELEVANT_EVIDENCE.value
        groups.append(g)
        reasons[g] = "Direct supporting evidence or interview validation recorded for job requirements."

    # 2. Needs Validation: any requirement needs verbal probe, clarification, or remains unresolved
    if any_needs_val > 0 or any_clarification_or_unresolved > 0:
        g = CandidateGroupName.NEEDS_VALIDATION.value
        groups.append(g)
        parts = []
        if any_needs_val:
            parts.append(f"{any_needs_val} requirement(s) need validation")
        if interview_counts[InterviewEvaluationStatus.CLARIFICATION_REQUIRED.value]:
            parts.append(f"{interview_counts[InterviewEvaluationStatus.CLARIFICATION_REQUIRED.value]} require clarification")
        if interview_counts[InterviewEvaluationStatus.UNRESOLVED.value]:
            parts.append(f"{interview_counts[InterviewEvaluationStatus.UNRESOLVED.value]} unresolved")
        reasons[g] = "; ".join(parts) + "."

    # 3. Partial Requirement Coverage: partial evidence exists, or a mix of evidenced and unverified requirements
    if any_partial > 0 or (0 < must_have_strong < len(must_have_reqs)):
        g = CandidateGroupName.PARTIAL_REQUIREMENT_COVERAGE.value
        groups.append(g)
        reasons[g] = (
            f"Partial evidence recorded ({any_partial} partially covered; "
            f"{must_have_strong}/{len(must_have_reqs)} must-have requirements strongly evidenced)."
        )

    # 4. Missing Information: no requirements mapped yet or at least one requirement has no submitted evidence
    if total_reqs == 0 or not links_by_req or any_missing > 0:
        g = CandidateGroupName.MISSING_INFORMATION.value
        groups.append(g)
        if total_reqs == 0:
            reasons[g] = "Job has no extracted requirements yet."
        elif not links_by_req:
            reasons[g] = "Candidate evidence has not been mapped to job requirements yet."
        else:
            reasons[g] = (
                f"{any_missing} requirement(s) have no evidence in submitted material "
                f"({must_have_missing} must-have). Absence of evidence is NOT proof of lack of skill."
            )

    last_updated = max((l.updated_at for l in links if l.updated_at), default=candidate.updated_at)

    return CandidateGroupAssignment(
        candidate_id=candidate.id,
        candidate_name=f"{candidate.first_name} {candidate.last_name}".strip(),
        headline=candidate.headline,
        groups=groups,
        reasons=reasons,
        resume_status_counts=resume_counts,
        interview_status_counts=interview_counts,
        must_have_count=len(must_have_reqs),
        total_requirements=total_reqs,
        updated_at=last_updated.isoformat() if last_updated else None,
    )


async def get_job_candidate_groups(
    db: AsyncSession,
    job_id: str,
    group_filter: Optional[str] = None,
) -> JobCandidateGroupsResponse:
    """Compute live multi-label evidence groups across all candidates for a job (single batched load)."""
    req_res = await db.execute(select(JobRequirement).where(JobRequirement.job_id == job_id))
    requirements = list(req_res.scalars().all())

    cand_res = await db.execute(
        select(Candidate)
        .options(selectinload(Candidate.requirement_links))
        .where(Candidate.job_id == job_id)
        .order_by(Candidate.first_name, Candidate.last_name)
    )
    candidates = list(cand_res.scalars().all())

    assignments: List[CandidateGroupAssignment] = []
    counts: Dict[str, int] = {g: 0 for g in ALL_GROUPS}

    for cand in candidates:
        assignment = compute_candidate_group_assignment(cand, requirements, list(cand.requirement_links))
        for g in assignment.groups:
            counts[g] = counts.get(g, 0) + 1
        assignments.append(assignment)

    if group_filter and group_filter.strip() and group_filter.strip().lower() != "all":
        norm_filter = group_filter.strip().lower()
        assignments = [a for a in assignments if any(g.lower() == norm_filter for g in a.groups)]

    return JobCandidateGroupsResponse(
        job_id=job_id,
        group_counts=counts,
        candidates=assignments,
        active_filter=group_filter if group_filter and group_filter.lower() != "all" else None,
    )
