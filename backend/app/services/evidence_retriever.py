import re
from typing import List, Set
from app.models.evidence import CandidateEvidence
from app.models.job import JobRequirement

_STOPWORDS = {
    "and", "or", "the", "a", "an", "in", "on", "with", "for", "to", "of", "at", "by",
    "from", "is", "are", "be", "experience", "required", "skills", "strong", "using",
    "years", "year", "plus", "good", "understanding", "knowledge", "preferred", "must",
    "have", "ability", "work", "team", "build", "building", "developing", "development",
}


def normalize_text_tokens(text: str) -> Set[str]:
    """Extract clean lowercase tokens preserving technical punctuation (c++, c#, .net, node.js)."""
    if not text:
        return set()
    words = re.findall(r"(?<![a-zA-Z0-9])[a-zA-Z0-9][a-zA-Z0-9+#.\-]*(?![a-zA-Z0-9])", text.lower())
    cleaned = {w.strip(".-") for w in words}
    return {w for w in cleaned if w and w not in _STOPWORDS and (len(w) > 1 or w in {"c", "r"})}


def _whole_term_match(term: str, text_lower: str) -> bool:
    escaped = re.escape(term)
    pattern = rf"(?<![a-z0-9]){escaped}(?![a-z0-9])"
    return re.search(pattern, text_lower) is not None


def retrieve_relevant_evidence_for_requirement(
    requirement: JobRequirement,
    all_candidate_evidence: List[CandidateEvidence],
    max_results: int = 6,
) -> List[CandidateEvidence]:
    """
    Stage 1: Deterministic retrieval of candidate evidence claims relevant to a requirement.
    Uses exact token overlap and word-boundary matching to avoid false positives (e.g. 'sql' in 'nosql' or 'go' in 'good').
    """
    if not all_candidate_evidence:
        return []

    req_text = f"{requirement.name or ''} {requirement.description or ''} {requirement.requirement_text or ''}".strip()
    req_tokens = normalize_text_tokens(req_text)

    if not req_tokens:
        return []

    scored_items = []
    for ev in all_candidate_evidence:
        ev_text = f"{ev.claim} {ev.source_text} {ev.source_location or ''}".strip()
        ev_text_lower = ev_text.lower()
        ev_tokens = normalize_text_tokens(ev_text)

        overlap = req_tokens.intersection(ev_tokens)
        score = len(overlap) * 2

        for token in req_tokens:
            if len(token) >= 2 and _whole_term_match(token, ev_text_lower):
                score += 3

        # Prefer evidence explicitly tagged to this requirement
        if getattr(ev, "job_requirement_id", None) == requirement.id:
            score += 10

        if score > 0:
            scored_items.append((score, ev))

    scored_items.sort(key=lambda x: x[0], reverse=True)
    return [item[1] for item in scored_items[:max_results]]
