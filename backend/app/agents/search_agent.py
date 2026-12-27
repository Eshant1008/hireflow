import logging
import re
from typing import List
from app.schemas.search_agent import SearchPlan, CoverageFilter
from app.services.gemini_service import (
    generate_structured_output,
    wrap_untrusted_content,
    AIServiceError,
)

logger = logging.getLogger(__name__)

SEARCH_INTENT_SYSTEM_INSTRUCTION = """
You are the Search Intent Parser Agent for HireFlow — an evidence-grounded recruitment platform.

YOUR OBJECTIVE:
Translate a natural-language recruiter search query into a structured SearchPlan object.

STRICT NON-NEGOTIABLE SAFETY RULES:
1. DO NOT SELECT OR RANK CANDIDATES.
2. Parse structured filters accurately:
   - skills, technologies, experience_terms, project_terms, domains
   - education (degrees/fields), certifications
   - location (city/country if explicitly stated)
   - minimum_years_experience (numeric float if explicitly stated, e.g. "3+ years")
   - excluded_terms (terms preceded by NOT, without, excluding, except)
   - coverage_filters (allowed statuses: VALIDATED, PARTIALLY_VALIDATED, NEEDS_VALIDATION, CLARIFICATION_REQUIRED, UNRESOLVED, NOT_EVALUATED, EVIDENCED, PARTIALLY_EVIDENCED, NOT_FOUND)
   - evidence_source ('any', 'resume', or 'interview')
   - match_mode ('AND' or 'OR')
3. Always set retrieval_mode to 'structured_deterministic'.
"""

_KNOWN_SKILLS = [
    "python", "fastapi", "react", "node.js", "nodejs", "typescript", "javascript",
    "aws", "azure", "gcp", "docker", "kubernetes", "pytorch", "tensorflow",
    "scikit-learn", "java", "c++", "sql", "postgresql", "postgres", "redis",
    "machine learning", "computer vision", "nlp", "llm", "rag", "healthcare",
]

_KNOWN_CERTS = ["aws certified", "cka", "ckad", "gcp certified", "pmp", "azure certified"]
_KNOWN_EDU = ["b.tech", "b.sc", "m.tech", "m.sc", "bachelor", "master", "phd", "computer science"]


def parse_search_query(query: str) -> SearchPlan:
    """Parses a natural-language recruiter query into a structured SearchPlan."""
    wrapped = wrap_untrusted_content("recruiter_search_query", query)
    prompt = f"Parse the following recruiter search query into a structured SearchPlan:\n\n{wrapped}"

    try:
        plan = generate_structured_output(
            prompt=prompt,
            response_schema=SearchPlan,
            system_instruction=SEARCH_INTENT_SYSTEM_INSTRUCTION,
        )
        plan.query = query
        plan.retrieval_mode = "structured_deterministic"
        if not plan.interpretation_summary:
            plan.interpretation_summary = _build_interpretation_summary(plan)
        return plan
    except AIServiceError as e:
        logger.warning("Gemini Search Agent unavailable (%s). Using deterministic fallback parser.", type(e).__name__)
        return _fallback_search_plan(query)


def _build_interpretation_summary(plan: SearchPlan) -> str:
    parts = []
    if plan.skills:
        parts.append(f"Skills: {', '.join(plan.skills)}")
    if plan.technologies:
        parts.append(f"Tech: {', '.join(plan.technologies)}")
    if plan.education:
        parts.append(f"Education: {', '.join(plan.education)}")
    if plan.certifications:
        parts.append(f"Certs: {', '.join(plan.certifications)}")
    if plan.location:
        parts.append(f"Location: {plan.location}")
    if plan.minimum_years_experience is not None:
        parts.append(f"Min Years: {plan.minimum_years_experience:g}")
    if plan.excluded_terms:
        parts.append(f"Excluded (NOT): {', '.join(plan.excluded_terms)}")
    if plan.coverage_filters:
        cov_str = ", ".join([f"{c.requirement} ({c.status})" for c in plan.coverage_filters])
        parts.append(f"Coverage: {cov_str}")
    if plan.evidence_source != "any":
        parts.append(f"Source: {plan.evidence_source.upper()}")
    parts.append(f"Mode: {plan.match_mode}")
    parts.append("Retrieval: deterministic structured")
    return " | ".join(parts)


def _extract_excluded_terms(query: str) -> List[str]:
    excluded: List[str] = []
    for match in re.finditer(r"\b(?:not|without|excluding|except)\s+([a-zA-Z0-9+#.\-]+)", query, re.IGNORECASE):
        term = match.group(1).strip().lower()
        if term and term not in {"a", "an", "the", "any", "having"}:
            excluded.append(term)
    return list(dict.fromkeys(excluded))


def _fallback_search_plan(query: str) -> SearchPlan:
    q_lower = query.lower()
    excluded_terms = _extract_excluded_terms(query)
    excluded_set = set(excluded_terms)

    skills: List[str] = []
    for k in _KNOWN_SKILLS:
        if k in excluded_set:
            continue
        pattern = rf"(?<![a-z0-9]){re.escape(k)}(?![a-z0-9])"
        if re.search(pattern, q_lower):
            label = k.upper() if len(k) <= 3 else k.capitalize()
            if k == "fastapi":
                label = "FastAPI"
            skills.append(label)

    education = [e for e in _KNOWN_EDU if e in q_lower and e not in excluded_set]
    certifications = [c for c in _KNOWN_CERTS if c in q_lower and c not in excluded_set]

    min_years = None
    yr_match = re.search(r"\b(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\b", q_lower)
    if yr_match:
        min_years = float(yr_match.group(1))

    location = None
    loc_match = re.search(r"\bin\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?)", query)
    if loc_match:
        cand_loc = loc_match.group(1).strip()
        if cand_loc.lower() not in {"python", "production", "docker", "aws", "healthcare", "interview", "resume"}:
            location = cand_loc

    cov_filters: List[CoverageFilter] = []
    # Match coverage keywords paired with nearest skill when possible
    if "needs validation" in q_lower or "need validation" in q_lower or "needing" in q_lower:
        status_target = "NEEDS_VALIDATION"
    elif "partially validated" in q_lower:
        status_target = "PARTIALLY_VALIDATED"
    elif "clarification" in q_lower:
        status_target = "CLARIFICATION_REQUIRED"
    elif "unresolved" in q_lower:
        status_target = "UNRESOLVED"
    elif "not evaluated" in q_lower:
        status_target = "NOT_EVALUATED"
    elif "validated" in q_lower:
        status_target = "VALIDATED"
    else:
        status_target = None

    if status_target and skills:
        # Prefer the skill closest after the status keyword if present
        target_skill = skills[-1]
        kw_pos = max(q_lower.find("validated"), q_lower.find("needing"), q_lower.find("needs validation"))
        if kw_pos >= 0:
            after = [s for s in skills if q_lower.find(s.lower()) > kw_pos]
            if after:
                target_skill = after[0]
        cov_filters.append(CoverageFilter(requirement=target_skill, status=status_target))

    src = "any"
    if "interview" in q_lower:
        src = "interview"
    elif "resume" in q_lower:
        src = "resume"

    mode = "OR" if re.search(r"\bor\b", q_lower) and not re.search(r"\band\b", q_lower) else "AND"

    plan = SearchPlan(
        query=query,
        skills=skills,
        technologies=[],
        experience_terms=[],
        project_terms=[],
        domains=[],
        requirements=skills,
        excluded_terms=excluded_terms,
        coverage_filters=cov_filters,
        minimum_years_experience=min_years,
        location=location,
        education=education,
        certifications=certifications,
        evidence_source=src,
        match_mode=mode,
        retrieval_mode="structured_deterministic",
    )
    plan.interpretation_summary = _build_interpretation_summary(plan)
    return plan
