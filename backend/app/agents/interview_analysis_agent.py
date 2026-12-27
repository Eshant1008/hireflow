import logging
import re
from typing import List, Optional
from app.models.job import JobRequirement
from app.models.evidence import CandidateEvidence
from app.models.interview import InterviewAnswer, InterviewQuestion
from app.schemas.interview_agent import AnswerAnalysisOutput
from app.services.gemini_service import (
    generate_structured_output,
    wrap_untrusted_content,
    redact_contact_pii,
    AIServiceError,
)
from app.services.evidence_retriever import normalize_text_tokens

logger = logging.getLogger(__name__)

INTERVIEW_ANALYSIS_SYSTEM_INSTRUCTION = """
You are the Interview Analysis Agent for HireFlow — an evidence-grounded recruitment platform.

YOUR OBJECTIVE:
Analyze a candidate's verbal or written interview answer against ONE specific Job Requirement.
Extract factual evidence claims, assess evidence sufficiency, and detect explicit contradictions with submitted resume evidence.

CRITICAL EVALUATION RULES:
1. EVIDENCE SUFFICIENCY FOR REQUIREMENT ONLY:
   - Evaluate ONLY whether the answer provides concrete evidence for the target requirement.
   - NEVER evaluate candidate quality, intelligence, personality, or hire/reject suitability.
   - Longer answers are NOT automatically sufficient — irrelevant or vague verbose answers remain insufficient.

2. ALLOWED ENUM VALUES:
   - 'answer_assessment': one of ['validated', 'partially_validated', 'not_validated', 'unclear', 'clarification_required']
   - 'evidence_sufficiency': one of ['sufficient', 'insufficient', 'unclear']

3. CONTRADICTION DETECTION:
   - Compare answer against submitted resume evidence and any prior answers.
   - If the answer directly denies or contradicts a submitted resume claim, set:
     * 'conflict_detected': true
     * 'answer_assessment': 'clarification_required'
     * 'evidence_sufficiency': 'insufficient'
     * 'conflict_details': Neutral factual description of resume claim vs interview answer.
"""

_NEGATION_PATTERNS = (
    "don't remember", "do not remember", "don't know", "do not know",
    "never used", "no experience", "haven't used", "have not used",
    "not familiar", "not worked with",
)

_CONFLICT_PATTERNS = (
    "wasn't involved", "was not involved", "didn't handle", "did not handle",
    "another team member", "someone else handled", "not my responsibility",
    "i didn't do", "i did not do",
)

_CONCRETE_SIGNAL_WORDS = {
    "built", "deployed", "configured", "implemented", "designed", "managed", "created",
    "optimized", "monitored", "migrated", "maintained", "tested", "debugged", "led",
    "owned", "automated", "integrated", "scaled", "instrumented", "wrote", "architected",
}


def evaluate_interview_answer(
    requirement: JobRequirement,
    question: InterviewQuestion,
    answer_text: str,
    resume_evidence: List[CandidateEvidence],
    previous_answers: Optional[List[InterviewAnswer]] = None,
    follow_up_depth: int = 0,
) -> AnswerAnalysisOutput:
    """
    Logical Agent #7 — Interview Analysis Agent.
    Evaluates answer sufficiency, extracts supported/missing aspects, and detects conflicts.
    (Follow-up decisioning and question phrasing live in `followup_agent.py`.)
    """
    req_name = requirement.name or requirement.requirement_text
    req_desc = requirement.description or req_name

    res_claims = []
    for ev in resume_evidence:
        if ev.evidence_type != "interview_answer":
            res_claims.append(f"  - Claim: \"{redact_contact_pii(ev.claim)}\" (Source: \"{redact_contact_pii(ev.source_text)}\")")
    res_claims_str = "\n".join(res_claims) if res_claims else "  - No specific resume evidence claims."

    prev_ans_lines = []
    for idx, pa in enumerate(previous_answers or [], 1):
        prev_ans_lines.append(f"  - Prior Answer #{idx}: \"{redact_contact_pii(pa.raw_transcript[:400])}\"")
    prev_ans_str = "\n".join(prev_ans_lines) if prev_ans_lines else "  - None."

    wrapped_answer = wrap_untrusted_content("interview_answer", redact_contact_pii(answer_text))
    wrapped_resume = wrap_untrusted_content("resume_evidence", res_claims_str)

    prompt = (
        f"JOB REQUIREMENT TO EVALUATE:\n"
        f"Requirement ID: {requirement.id}\n"
        f"Name: {req_name}\n"
        f"Description: {req_desc}\n"
        f"Importance: {requirement.importance}\n\n"
        f"INTERVIEW QUESTION ASKED:\n"
        f"Question ID: {question.id}\n"
        f"Question Text: \"{question.question_text}\"\n"
        f"Purpose/Signals: {question.purpose or 'Evaluate hands-on depth'}\n"
        f"Expected Signals: {question.expected_evidence or 'Concrete project experience'}\n"
        f"Follow-up Depth: {follow_up_depth}\n\n"
        f"SUBMITTED RESUME EVIDENCE:\n{wrapped_resume}\n\n"
        f"PRIOR INTERVIEW ANSWERS IN THIS THREAD:\n{prev_ans_str}\n\n"
        f"CANDIDATE INTERVIEW ANSWER:\n{wrapped_answer}\n\n"
        f"Analyze the answer strictly for evidence sufficiency and produce AnswerAnalysisOutput JSON."
    )

    try:
        analysis = generate_structured_output(
            prompt=prompt,
            response_schema=AnswerAnalysisOutput,
            system_instruction=INTERVIEW_ANALYSIS_SYSTEM_INSTRUCTION,
        )
        analysis.question_id = question.id
        analysis.requirement_id = requirement.id
        # Normalize enum values safely
        allowed_assessments = {"validated", "partially_validated", "not_validated", "unclear", "clarification_required"}
        allowed_sufficiency = {"sufficient", "insufficient", "unclear"}
        if analysis.answer_assessment not in allowed_assessments:
            analysis.answer_assessment = "unclear"
        if analysis.evidence_sufficiency not in allowed_sufficiency:
            analysis.evidence_sufficiency = "unclear"
        return analysis
    except AIServiceError as exc:
        logger.error("Interview Analysis Agent failed (%s). Using conservative deterministic fallback.", type(exc).__name__)
        return _conservative_fallback_analysis(requirement, question, answer_text, resume_evidence)


def _conservative_fallback_analysis(
    requirement: JobRequirement,
    question: InterviewQuestion,
    answer_text: str,
    resume_evidence: List[CandidateEvidence],
) -> AnswerAnalysisOutput:
    """
    Conservative deterministic fallback when Gemini is unavailable.
    NEVER marks an answer 'validated' solely based on word count — requires explicit
    requirement term relevance + concrete action/ownership signals!
    """
    req_name = requirement.name or requirement.requirement_text
    req_tokens = normalize_text_tokens(f"{req_name} {requirement.description or ''} {question.expected_evidence or ''}")
    ans_clean = (answer_text or "").strip()
    ans_lower = ans_clean.lower()
    ans_tokens = normalize_text_tokens(ans_clean)

    has_resume_claim = any(
        ev.evidence_type != "interview_answer"
        and len(req_tokens.intersection(normalize_text_tokens(f"{ev.claim} {ev.source_text}"))) > 0
        for ev in resume_evidence
    )

    if any(p in ans_lower for p in _CONFLICT_PATTERNS):
        return AnswerAnalysisOutput(
            question_id=question.id,
            requirement_id=requirement.id,
            answer_assessment="clarification_required",
            evidence_sufficiency="insufficient",
            confidence=0.65,
            supported_aspects=[],
            missing_aspects=["Candidate direct ownership / role"],
            evidence_summary=f"Candidate indicated limited direct involvement in {req_name}."
            + (" This may conflict with submitted material." if has_resume_claim else ""),
            follow_up_needed=True,
            follow_up_reason="Direct ownership disclaimer detected.",
            suggested_follow_up=None,
            conflict_detected=has_resume_claim,
            conflict_details=(
                f"Interview answer indicates candidate was not directly involved in {req_name}, "
                f"while submitted material references related experience."
                if has_resume_claim
                else None
            ),
            new_evidence_claims=[],
        )

    if any(p in ans_lower for p in _NEGATION_PATTERNS):
        return AnswerAnalysisOutput(
            question_id=question.id,
            requirement_id=requirement.id,
            answer_assessment="not_validated",
            evidence_sufficiency="insufficient",
            confidence=0.7,
            supported_aspects=[],
            missing_aspects=[req_name],
            evidence_summary=f"Candidate stated lack of familiarity or recall regarding {req_name}.",
            follow_up_needed=False,
            follow_up_reason="Candidate explicitly indicated no recall or experience.",
            suggested_follow_up=None,
            conflict_detected=False,
            conflict_details=None,
            new_evidence_claims=[],
        )

    # Check BOTH requirement relevance AND concrete action/ownership signals (never word count alone!)
    overlap = req_tokens.intersection(ans_tokens)
    has_action_signal = bool(_CONCRETE_SIGNAL_WORDS.intersection(ans_tokens))
    has_first_person_ownership = bool(re.search(r"\b(i|we|my)\b", ans_lower))

    if overlap and has_action_signal and has_first_person_ownership:
        # Even in fallback, require >= 2 relevant concept/action hits before marking validated
        if len(overlap) >= 2:
            return AnswerAnalysisOutput(
                question_id=question.id,
                requirement_id=requirement.id,
                answer_assessment="validated",
                evidence_sufficiency="sufficient",
                confidence=0.6,
                supported_aspects=sorted(list(overlap))[:5],
                missing_aspects=[],
                evidence_summary=(
                    f"[Fallback analysis] Answer referenced concrete actions and requirement terms "
                    f"({', '.join(sorted(list(overlap))[:4])}) for {req_name}. Recruiter review recommended."
                ),
                follow_up_needed=False,
                follow_up_reason="Relevant requirement terms and concrete action signals present.",
                suggested_follow_up=None,
                conflict_detected=False,
                conflict_details=None,
                new_evidence_claims=[f"Candidate described hands-on work involving {req_name}."],
            )
        return AnswerAnalysisOutput(
            question_id=question.id,
            requirement_id=requirement.id,
            answer_assessment="partially_validated",
            evidence_sufficiency="insufficient",
            confidence=0.55,
            supported_aspects=sorted(list(overlap))[:5],
            missing_aspects=[f"Deeper implementation specifics for {req_name}"],
            evidence_summary=f"[Fallback analysis] Answer mentioned {req_name} but lacked enough requirement-specific depth.",
            follow_up_needed=True,
            follow_up_reason="Partial requirement coverage in fallback evaluation.",
            suggested_follow_up=None,
            conflict_detected=False,
            conflict_details=None,
            new_evidence_claims=[],
        )

    # Irrelevant or vague answer (regardless of length!)
    return AnswerAnalysisOutput(
        question_id=question.id,
        requirement_id=requirement.id,
        answer_assessment="unclear",
        evidence_sufficiency="insufficient",
        confidence=0.45,
        supported_aspects=sorted(list(overlap))[:3],
        missing_aspects=[f"Concrete project context and ownership addressing {req_name}"],
        evidence_summary=(
            f"[Fallback analysis] Answer did not provide verifiable requirement-specific evidence "
            f"for {req_name}. Follow-up clarification or manual recruiter review needed."
        ),
        follow_up_needed=True,
        follow_up_reason="Answer lacked requirement-specific terminology or concrete ownership signals.",
        suggested_follow_up=None,
        conflict_detected=False,
        conflict_details=None,
        new_evidence_claims=[],
    )
