import logging
from typing import Optional
from pydantic import BaseModel, Field

from app.models.job import JobRequirement
from app.models.interview import InterviewQuestion
from app.schemas.interview_agent import AnswerAnalysisOutput
from app.services.gemini_service import generate_structured_output, AIServiceError

logger = logging.getLogger(__name__)

MAX_FOLLOW_UP_DEPTH = 2

FOLLOW_UP_SYSTEM_INSTRUCTION = """
You are the Adaptive Follow-Up Agent for HireFlow — an evidence-grounded recruitment platform.

YOUR OBJECTIVE:
Given an analyzed interview answer and remaining missing aspects (or a detected contradiction),
decide whether an additional follow-up question should be asked and generate one neutral, targeted probe.

RULES:
- NEVER ask generic questions like "Can you tell me more?" or "Anything else?".
- Focus strictly on the specific missing aspect or contradiction.
- Keep tone neutral and professional — never accusatory.
- Respect the maximum follow-up depth cap (do not request follow-ups if depth >= 2).
"""


class FollowUpDecisionOutput(BaseModel):
    follow_up_needed: bool = Field(description="Whether a targeted follow-up question is required")
    follow_up_reason: Optional[str] = Field(default=None, description="Explanation of decision")
    suggested_follow_up: Optional[str] = Field(default=None, description="Specific, neutral follow-up question")


def determine_adaptive_follow_up(
    requirement: JobRequirement,
    question: InterviewQuestion,
    analysis: AnswerAnalysisOutput,
    follow_up_depth: int = 0,
    max_depth: int = MAX_FOLLOW_UP_DEPTH,
) -> AnswerAnalysisOutput:
    """
    Logical Agent #6 — Adaptive Follow-Up Agent.
    Applies follow-up policy, depth cap, and targeted follow-up generation on top of Interview Analysis.
    """
    if follow_up_depth >= max_depth:
        analysis.follow_up_needed = False
        analysis.suggested_follow_up = None
        analysis.follow_up_reason = f"Maximum follow-up depth reached ({follow_up_depth}/{max_depth})."
        return analysis

    needs_probe = (
        analysis.conflict_detected
        or analysis.evidence_sufficiency in {"insufficient", "unclear"}
        or analysis.answer_assessment in {"partially_validated", "unclear", "clarification_required"}
        or analysis.follow_up_needed
    )

    # Explicitly suppress repetitive probing only when the answer text/reason reflects
    # an explicit denial of experience or recall — NOT when a vague affirmative ("Yes, I used X")
    # was classified as `not_validated` by the LLM.
    reason_lower = (analysis.follow_up_reason or "").lower()
    summary_lower = (analysis.evidence_summary or "").lower()
    explicit_no_experience = any(
        marker in reason_lower or marker in summary_lower
        for marker in ("no experience", "no recall", "never used", "not familiar", "lack of familiarity")
    )
    if analysis.answer_assessment == "not_validated" and not analysis.conflict_detected and explicit_no_experience:
        analysis.follow_up_needed = False
        analysis.suggested_follow_up = None
        analysis.follow_up_reason = analysis.follow_up_reason or "Candidate indicated no experience; no repetitive probe needed."
        return analysis

    if not needs_probe:
        analysis.follow_up_needed = False
        analysis.suggested_follow_up = None
        return analysis

    analysis.follow_up_needed = True

    # If Interview Analysis already produced a concrete, non-generic question, keep it
    if analysis.suggested_follow_up and len(analysis.suggested_follow_up.strip()) >= 15:
        return analysis

    req_name = requirement.name or requirement.requirement_text
    missing_text = ", ".join(analysis.missing_aspects) if analysis.missing_aspects else req_name

    # Try Gemini for crisp targeted follow-up phrasing; fall back deterministically
    prompt = (
        f"REQUIREMENT: {req_name}\n"
        f"ORIGINAL QUESTION: {question.question_text}\n"
        f"ASSESSMENT: {analysis.answer_assessment} (sufficiency: {analysis.evidence_sufficiency})\n"
        f"MISSING ASPECTS: {missing_text}\n"
        f"CONFLICT DETECTED: {analysis.conflict_detected} ({analysis.conflict_details or 'none'})\n"
        f"FOLLOW-UP DEPTH: {follow_up_depth}/{max_depth}\n\n"
        f"Generate a targeted, neutral FollowUpDecisionOutput."
    )
    try:
        decision = generate_structured_output(
            prompt=prompt,
            response_schema=FollowUpDecisionOutput,
            system_instruction=FOLLOW_UP_SYSTEM_INSTRUCTION,
        )
        analysis.follow_up_needed = decision.follow_up_needed
        analysis.follow_up_reason = decision.follow_up_reason or analysis.follow_up_reason
        if decision.follow_up_needed and decision.suggested_follow_up:
            analysis.suggested_follow_up = decision.suggested_follow_up.strip()
        elif decision.follow_up_needed:
            analysis.suggested_follow_up = _deterministic_follow_up_question(req_name, missing_text, analysis.conflict_detected)
        return analysis
    except AIServiceError as exc:
        logger.warning("Adaptive Follow-Up Agent falling back deterministically (%s).", type(exc).__name__)
        analysis.suggested_follow_up = _deterministic_follow_up_question(req_name, missing_text, analysis.conflict_detected)
        analysis.follow_up_reason = analysis.follow_up_reason or "Deterministic follow-up targeting missing aspects."
        return analysis


def _deterministic_follow_up_question(req_name: str, missing_text: str, is_conflict: bool) -> str:
    if is_conflict:
        return (
            f"Could you clarify your specific individual responsibilities compared to other team members "
            f"on work involving {req_name}?"
        )
    return (
        f"To help validate {req_name}, could you walk through a specific example addressing "
        f"{missing_text}, including your exact role and technical decisions?"
    )
