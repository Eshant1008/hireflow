import re
from datetime import datetime
from typing import List, Optional, Set, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.candidate import Candidate
from app.models.evidence import RequirementEvidenceLink
from app.models.interview import Interview, InterviewQuestion
from app.models.audit import AuditEvent
from app.schemas.search_agent import (
    SearchPlan,
    CoverageFilter,
    CandidateSearchResult,
    CandidateSearchResponse,
    MatchedEvidenceItem,
    MatchedCoverageItem,
)
from app.agents.search_agent import parse_search_query


def _norm_status(val: Optional[str]) -> str:
    return (val or "").strip().upper().replace(" ", "_").replace("-", "_")


def _estimate_years_experience(candidate: Candidate) -> Optional[float]:
    """
    Estimate explicit years of experience conservatively from structured experience dates
    or explicit mentions in resume evidence. Returns None when unknown (never fabricates).
    """
    exp_list = candidate.experience_json or []
    spans: List[Tuple[int, int]] = []
    current_year = datetime.now().year
    if isinstance(exp_list, list):
        for entry in exp_list:
            if not isinstance(entry, dict):
                continue
            start_raw = str(entry.get("start_date") or entry.get("duration") or "")
            end_raw = str(entry.get("end_date") or entry.get("duration") or "")
            start_match = re.search(r"\b(19|20)\d{2}\b", start_raw)
            if not start_match:
                continue
            start_yr = int(start_match.group(0))
            end_years = re.findall(r"\b(?:19|20)\d{2}\b", end_raw)
            if "present" in end_raw.lower() or "current" in end_raw.lower():
                end_yr = current_year
            elif end_years:
                end_yr = int(end_years[-1])
            else:
                end_yr = start_yr
            if start_yr <= end_yr <= current_year + 1:
                spans.append((start_yr, end_yr))

    if spans:
        spans.sort()
        merged: List[Tuple[int, int]] = [spans[0]]
        for s, e in spans[1:]:
            ps, pe = merged[-1]
            if s <= pe:
                merged[-1] = (ps, max(pe, e))
            else:
                merged.append((s, e))
        return float(sum(max(0, e - s) for s, e in merged))

    # Fallback: explicit "N+ years" mention in candidate summary/evidence
    corpus = " ".join(
        [candidate.professional_summary or ""]
        + [ev.claim for ev in (candidate.evidence_items or [])]
        + [ev.source_text for ev in (candidate.evidence_items or [])]
    )
    matches = [float(m) for m in re.findall(r"\b(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\b", corpus.lower())]
    return max(matches) if matches else None


def _whole_match(term: str, text_lower: str) -> bool:
    escaped = re.escape(term.strip().lower())
    if not escaped:
        return False
    return re.search(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", text_lower) is not None


async def execute_candidate_search(
    db: AsyncSession,
    query: str,
    page: int = 1,
    page_size: int = 20,
    source_filter: Optional[str] = None,
    coverage_filter: Optional[str] = None,
    job_id: Optional[str] = None,
    actor_id: Optional[str] = None,
) -> CandidateSearchResponse:
    """
    Executes deterministic, evidence-backed candidate retrieval using a parsed SearchPlan.
    Supports: skills, technologies, experience, projects, domains, education, certifications,
    location, minimum_years_experience, coverage states, evidence source, AND / OR / NOT operators.
    Does NOT perform embedding/vector search and NEVER ranks candidates by hiring quality.
    """
    search_plan: SearchPlan = parse_search_query(query)
    search_plan.retrieval_mode = "structured_deterministic"

    if source_filter and source_filter in {"resume", "interview", "any"}:
        search_plan.evidence_source = source_filter

    # Work on a local copy so we don't mutate search_plan.coverage_filters unintentionally
    effective_cov_filters: List[CoverageFilter] = list(search_plan.coverage_filters)

    stmt = (
        select(Candidate)
        .options(
            selectinload(Candidate.evidence_items),
            selectinload(Candidate.requirement_links).selectinload(RequirementEvidenceLink.job_requirement),
            selectinload(Candidate.interviews).selectinload(Interview.questions).selectinload(InterviewQuestion.answers),
        )
        .order_by(Candidate.first_name, Candidate.last_name)
    )
    if job_id:
        stmt = stmt.where(Candidate.job_id == job_id)

    result = await db.execute(stmt)
    candidates = list(result.scalars().all())

    positive_terms = list(
        dict.fromkeys(
            t.strip().lower()
            for t in (
                search_plan.skills
                + search_plan.technologies
                + search_plan.experience_terms
                + search_plan.project_terms
                + search_plan.domains
            )
            if t and t.strip()
        )
    )
    excluded_terms = list(dict.fromkeys(t.strip().lower() for t in search_plan.excluded_terms if t and t.strip()))
    edu_terms = list(dict.fromkeys(t.strip().lower() for t in search_plan.education if t and t.strip()))
    cert_terms = list(dict.fromkeys(t.strip().lower() for t in search_plan.certifications if t and t.strip()))

    explicit_cov_norm = _norm_status(coverage_filter) if coverage_filter and coverage_filter.lower() != "all" else None

    matched_results: List[CandidateSearchResult] = []

    for cand in candidates:
        matched_criteria: List[str] = []
        matched_evidence: List[MatchedEvidenceItem] = []
        seen_evidence_ids: Set[str] = set()
        matched_coverage: List[MatchedCoverageItem] = []
        source_types_set: Set[str] = set()

        # Build full searchable profile text for NOT exclusions & metadata checks
        full_profile_parts = [
            cand.headline or "",
            cand.professional_summary or "",
            cand.location or "",
            str(cand.skills_json or ""),
            str(cand.experience_json or ""),
            str(cand.projects_json or ""),
            str(cand.education_json or ""),
            str(cand.certifications_json or ""),
        ]
        all_ev_texts = []
        for ev in cand.evidence_items:
            all_ev_texts.append(f"{ev.claim} {ev.source_text}")
        full_corpus_lower = " ".join(full_profile_parts + all_ev_texts).lower()

        # 0. Apply NOT / excluded terms strictly
        if excluded_terms and any(_whole_match(ex, full_corpus_lower) for ex in excluded_terms):
            continue

        # 0b. Location filter
        if search_plan.location:
            loc_target = search_plan.location.strip().lower()
            cand_loc = (cand.location or "").lower()
            if not cand_loc or loc_target not in cand_loc:
                continue
            matched_criteria.append(f"Location: {cand.location}")

        # 0c. Minimum years of experience filter
        if search_plan.minimum_years_experience is not None:
            est_years = _estimate_years_experience(cand)
            if est_years is None or est_years < search_plan.minimum_years_experience:
                continue
            matched_criteria.append(f"Experience: ~{est_years:g} yrs")

        # 0d. Education filter
        if edu_terms:
            edu_text = str(cand.education_json or "").lower() + " " + " ".join(
                ev.claim.lower() for ev in cand.evidence_items if ev.evidence_type == "education"
            )
            matched_edu = [et for et in edu_terms if _whole_match(et, edu_text)]
            if search_plan.match_mode == "AND" and len(matched_edu) < len(edu_terms):
                continue
            if search_plan.match_mode == "OR" and not matched_edu:
                continue
            for et in matched_edu:
                matched_criteria.append(f"Education: {et}")

        # 0e. Certification filter
        if cert_terms:
            cert_text = str(cand.certifications_json or "").lower() + " " + " ".join(
                ev.claim.lower() for ev in cand.evidence_items if ev.evidence_type == "certification"
            )
            matched_certs = [ct for ct in cert_terms if _whole_match(ct, cert_text)]
            if search_plan.match_mode == "AND" and len(matched_certs) < len(cert_terms):
                continue
            if search_plan.match_mode == "OR" and not matched_certs:
                continue
            for ct in matched_certs:
                matched_criteria.append(f"Certification: {ct}")

        # 1. Match Evidence Items (deduplicated)
        terms_hit: Set[str] = set()
        for ev in cand.evidence_items:
            ev_text = f"{ev.claim} {ev.source_text}".lower()
            src_type = "interview" if ev.evidence_type == "interview_answer" else "resume"

            if search_plan.evidence_source == "resume" and src_type == "interview":
                continue
            if search_plan.evidence_source == "interview" and src_type == "resume":
                continue

            ev_matched_any = False
            for term in positive_terms:
                if _whole_match(term, ev_text):
                    terms_hit.add(term)
                    ev_matched_any = True
                    label = term.upper() if len(term) <= 3 else term.capitalize()
                    if label not in matched_criteria:
                        matched_criteria.append(label)

            if ev_matched_any and ev.id not in seen_evidence_ids:
                seen_evidence_ids.add(ev.id)
                source_types_set.add(src_type)
                matched_evidence.append(
                    MatchedEvidenceItem(
                        evidence_id=ev.id,
                        claim=ev.claim,
                        source_type=src_type,
                        source_location=ev.source_location or f"{src_type.capitalize()} evidence",
                    )
                )

        # 2. Match Interview Answers directly when searching interview/any
        if search_plan.evidence_source in {"interview", "any"}:
            for intv in cand.interviews:
                for q in intv.questions:
                    for ans in q.answers:
                        if not getattr(ans, "is_latest", True):
                            continue
                        ans_text = f"{q.question_text} {ans.raw_transcript} {ans.notes or ''}".lower()
                        ans_hit = False
                        for term in positive_terms:
                            if _whole_match(term, ans_text):
                                terms_hit.add(term)
                                ans_hit = True
                                label = term.upper() if len(term) <= 3 else term.capitalize()
                                if label not in matched_criteria:
                                    matched_criteria.append(label)
                        ans_ev_id = f"intv_ans_{ans.id}"
                        if ans_hit and ans_ev_id not in seen_evidence_ids:
                            seen_evidence_ids.add(ans_ev_id)
                            source_types_set.add("interview")
                            matched_evidence.append(
                                MatchedEvidenceItem(
                                    evidence_id=ans_ev_id,
                                    claim=f"Q: {q.question_text[:60]} — A: {ans.raw_transcript[:100]}",
                                    source_type="interview",
                                    source_location=f"Interview Q#{q.order_index + 1}",
                                )
                            )

        # 3. Coverage Filters (checks BOTH resume status and interview_validation_status!)
        cov_filters_satisfied = 0
        for cov in effective_cov_filters:
            cov_req = cov.requirement.strip().lower()
            target_status = _norm_status(cov.status)
            satisfied = False
            for link in cand.requirement_links:
                r_name = (link.job_requirement.name if link.job_requirement else "").lower()
                if not r_name or (cov_req not in r_name and r_name not in cov_req):
                    continue
                r_stat = _norm_status(link.status)
                i_stat = _norm_status(link.interview_validation_status)
                if target_status == "ALL" or target_status == r_stat or target_status == i_stat:
                    satisfied = True
                    cov_label = link.job_requirement.name if link.job_requirement else cov.requirement
                    matched_coverage.append(
                        MatchedCoverageItem(
                            requirement_name=cov_label,
                            status=link.status,
                            interview_validation_status=link.interview_validation_status,
                        )
                    )
                    badge = link.interview_validation_status or link.status
                    crit = f"{cov_label} ({badge})"
                    if crit not in matched_criteria:
                        matched_criteria.append(crit)
            if satisfied:
                cov_filters_satisfied += 1

        # Optional explicit UI coverage dropdown filter
        if explicit_cov_norm:
            ui_cov_ok = False
            for link in cand.requirement_links:
                r_stat = _norm_status(link.status)
                i_stat = _norm_status(link.interview_validation_status)
                if explicit_cov_norm in {r_stat, i_stat}:
                    ui_cov_ok = True
                    cov_label = link.job_requirement.name if link.job_requirement else "Requirement"
                    matched_coverage.append(
                        MatchedCoverageItem(
                            requirement_name=cov_label,
                            status=link.status,
                            interview_validation_status=link.interview_validation_status,
                        )
                    )
            if not ui_cov_ok:
                continue

        # 4. Evaluate Boolean Match Mode strictly (no AND bypass bug!)
        has_any_criteria = bool(positive_terms or effective_cov_filters)
        if not has_any_criteria:
            is_matched = True
        elif search_plan.match_mode.upper() == "AND":
            terms_ok = len(terms_hit) == len(positive_terms) if positive_terms else True
            cov_ok = cov_filters_satisfied == len(effective_cov_filters) if effective_cov_filters else True
            is_matched = terms_ok and cov_ok
        else:  # OR mode
            is_matched = bool(terms_hit or cov_filters_satisfied > 0)

        if is_matched:
            expl_parts = []
            if matched_criteria:
                expl_parts.append(f"Matched criteria: {', '.join(matched_criteria)}.")
            if matched_evidence:
                expl_parts.append(
                    f"Supported by {len(matched_evidence)} evidence item(s) from {', '.join(sorted(source_types_set))}."
                )
            if matched_coverage:
                cov_desc = ", ".join(
                    f"{c.requirement_name}: {c.interview_validation_status or c.status}"
                    for c in matched_coverage[:5]
                )
                expl_parts.append(f"Coverage: {cov_desc}.")

            matched_results.append(
                CandidateSearchResult(
                    candidate_id=cand.id,
                    candidate_name=f"{cand.first_name} {cand.last_name}".strip(),
                    candidate_email=cand.email,
                    matched_criteria=matched_criteria,
                    evidence=matched_evidence[:10],
                    coverage_matches=matched_coverage,
                    source_types=sorted(source_types_set),
                    match_explanation=" ".join(expl_parts) or "Candidate matches structured filters.",
                )
            )

    # Neutral deterministic sort (by evidence criteria count, then alphabetical name — NOT a hiring score)
    matched_results.sort(key=lambda r: (-len(r.matched_criteria), r.candidate_name.lower()))

    total = len(matched_results)
    start_idx = (page - 1) * page_size
    paginated_results = matched_results[start_idx : start_idx + page_size]

    db.add(
        AuditEvent(
            job_id=job_id,
            actor_type="recruiter",
            actor_id=actor_id or "recruiter",
            action="CANDIDATE_SEARCH_EXECUTED",
            details={
                "query": query[:200],
                "retrieval_mode": search_plan.retrieval_mode,
                "result_count": total,
                "match_mode": search_plan.match_mode,
                "source_filter": search_plan.evidence_source,
                "excluded_terms": excluded_terms,
            },
        )
    )
    await db.commit()

    return CandidateSearchResponse(
        query=query,
        search_plan=search_plan,
        results=paginated_results,
        total=total,
        page=page,
        page_size=page_size,
    )
