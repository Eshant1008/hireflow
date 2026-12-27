import json
import logging
from typing import List, Optional, Dict
from app.models.job import JobRequirement
from app.models.evidence import CandidateEvidence, RequirementEvidenceLink
from app.models.interview import InterviewAnswer, InterviewQuestion
from app.schemas.interview_agent import (
    InterviewPlanOutput,
    SingleQuestionOutput,
    AnswerAnalysisOutput,
)
from app.services.gemini_service import (
    generate_structured_output,
    wrap_untrusted_content,
    redact_contact_pii,
    AIServiceError,
)
from app.agents.interview_analysis_agent import evaluate_interview_answer
from app.agents.followup_agent import determine_adaptive_follow_up

logger = logging.getLogger(__name__)

INTERVIEW_PLANNER_SYSTEM_INSTRUCTION = """
You are the lead Interview Intelligence Agent for HireFlow — an evidence-grounded recruitment platform.

YOUR OBJECTIVE:
Generate a targeted, evidence-grounded interview question plan for a candidate based strictly on job requirements, requirement coverage mapping statuses, candidate evidence claims, and missing aspects.

STRICT GROUNDING RULES:
1. NO GENERIC OR TRIVIA QUESTIONS.
2. QUESTION ALLOCATION BASED ON DURATION:
   - 30 minutes: 5-6 questions
   - 45 minutes: 7-9 questions
   - 60 minutes: 10-12 questions
3. PRIORITY SORTING ORDER:
   - Priority 1 (HIGH): Must-Have + 'Needs Validation'
   - Priority 2 (HIGH): Must-Have + 'Partially Evidenced'
   - Priority 3 (MEDIUM): Must-Have + 'Evidenced' (deep dive / trade-offs)
   - Priority 4 (MEDIUM): Preferred + 'Needs Validation'
   - Priority 5 (LOW): Preferred + 'Partially Evidenced'
   - Priority 6 (LOW): Preferred + 'Evidenced'
   - Priority 7 (LOW): 'Not Found in Submitted Material' (neutral clarification; NEVER assume lack of skill)
4. EXPLAINABILITY:
   - Provide 'purpose', 'rationale', and 'expected_evidence' for every question.
"""


def _safe_list(raw) -> List[str]:
    if not raw:
        return []
    if isinstance(raw, list):
        return [str(x) for x in raw]
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return [str(x) for x in parsed] if isinstance(parsed, list) else []
        except Exception:
            return []
    return []


def _sort_requirements_by_priority(
    requirements: List[JobRequirement],
    mappings_dict: Dict[str, RequirementEvidenceLink],
) -> List[tuple[JobRequirement, Optional[RequirementEvidenceLink], str, int]]:
    ranked = []
    for req in requirements:
        link = mappings_dict.get(req.id)
        status = link.status if link else "Not Found in Submitted Material"
        importance = getattr(req, "importance", "must_have") or "must_have"
        is_must_have = str(importance).lower() in {"must_have", "must-have", "high", "required"}

        if status == "Needs Validation" and is_must_have:
            rank, prio = 1, "HIGH"
        elif status == "Partially Evidenced" and is_must_have:
            rank, prio = 2, "HIGH"
        elif status == "Evidenced" and is_must_have:
            rank, prio = 3, "MEDIUM"
        elif status == "Needs Validation" and not is_must_have:
            rank, prio = 4, "MEDIUM"
        elif status == "Partially Evidenced" and not is_must_have:
            rank, prio = 5, "LOW"
        elif status == "Evidenced" and not is_must_have:
            rank, prio = 6, "LOW"
        else:
            rank, prio = 7, "LOW"

        ranked.append((req, link, prio, rank))

    ranked.sort(key=lambda x: x[3])
    return ranked


def generate_interview_plan(
    requirements: List[JobRequirement],
    evidence_links: List[RequirementEvidenceLink],
    all_evidence: List[CandidateEvidence],
    planned_duration: int = 45,
    candidate_name: str = "Candidate",
) -> InterviewPlanOutput:
    """Generates a personalized, evidence-grounded interview plan using Gemini or deterministic fallback."""
    mappings_dict = {link.job_requirement_id: link for link in evidence_links if link.job_requirement_id}
    evidence_by_id = {ev.id: ev for ev in all_evidence}
    ranked_reqs = _sort_requirements_by_priority(requirements, mappings_dict)

    req_context_blocks = []
    for idx, (req, link, prio_label, rank) in enumerate(ranked_reqs):
        status = link.status if link else "Not Found in Submitted Material"
        reasoning = link.reasoning if link else "No supporting evidence found in submitted materials."

        ev_quotes = []
        if link:
            for eid in _safe_list(link.evidence_ids_json):
                if eid in evidence_by_id:
                    ev = evidence_by_id[eid]
                    ev_quotes.append(
                        f"  - Quote [{eid}]: \"{redact_contact_pii(ev.source_text)}\" (Claim: {redact_contact_pii(ev.claim)})"
                    )
        quotes_str = "\n".join(ev_quotes) if ev_quotes else "  - No specific verbatim quotes available."

        m_list = _safe_list(link.missing_aspects_json) if link else []
        missing_str = f"  Missing Aspects: {', '.join(m_list)}\n" if m_list else ""

        req_context_blocks.append(
            f"Requirement #{idx} [ID: {req.id}]:\n"
            f"  Name: {req.name or req.requirement_text}\n"
            f"  Description: {req.description or req.requirement_text}\n"
            f"  Importance: {req.importance}\n"
            f"  Coverage State: {status}\n"
            f"  Priority Rank: {rank} ({prio_label})\n"
            f"  Mapping Reasoning: {reasoning}\n"
            f"{missing_str}"
            f"  Supporting Evidence:\n{quotes_str}\n"
        )

    wrapped_context = wrap_untrusted_content("evidence_context", "\n".join(req_context_blocks))
    prompt = (
        f"CANDIDATE: {candidate_name}\n"
        f"PLANNED INTERVIEW DURATION: {planned_duration} minutes\n\n"
        f"JOB REQUIREMENTS AND EVIDENCED MAPPINGS:\n{wrapped_context}\n\n"
        f"Generate a personalized, priority-ordered interview plan for a {planned_duration}-minute session."
    )

    try:
        plan_output = generate_structured_output(
            prompt=prompt,
            response_schema=InterviewPlanOutput,
            system_instruction=INTERVIEW_PLANNER_SYSTEM_INSTRUCTION,
        )
        valid_ev_ids = set(evidence_by_id.keys())
        for q in plan_output.questions:
            if 0 <= q.requirement_index < len(ranked_reqs):
                target_req, target_link, target_prio, _ = ranked_reqs[q.requirement_index]
                q.job_requirement_id = target_req.id
                q.priority = q.priority or target_prio
                q.coverage_state_at_generation = target_link.status if target_link else "Not Found in Submitted Material"
            q.evidence_ids = [eid for eid in (q.evidence_ids or []) if eid in valid_ev_ids]

        plan_output.planned_duration_minutes = planned_duration
        return plan_output

    except AIServiceError as e:
        logger.warning("Gemini Interview Agent unavailable (%s). Executing deterministic fallback.", type(e).__name__)
        return _deterministic_fallback_plan(ranked_reqs, planned_duration)


def _deterministic_fallback_plan(
    ranked_reqs: List[tuple[JobRequirement, Optional[RequirementEvidenceLink], str, int]],
    planned_duration: int,
) -> InterviewPlanOutput:
    max_questions = 6 if planned_duration <= 30 else (9 if planned_duration <= 45 else 12)
    selected_reqs = ranked_reqs[:max_questions]

    questions: List[SingleQuestionOutput] = []
    for idx, (req, link, prio_label, _rank) in enumerate(selected_reqs):
        status = link.status if link else "Not Found in Submitted Material"
        req_name = req.name or req.requirement_text

        if status == "Evidenced":
            q_text = f"Can you walk me through the architecture and key technical decisions behind your work with {req_name}?"
            q_type = "technical_deep_dive"
            purpose = f"Evaluate depth of experience and architectural trade-offs for {req_name}."
            rationale = "Candidate evidence confirms hands-on experience; probing architectural depth."
            expected = "Clear explanations of system design, trade-offs, and ownership."
        elif status == "Partially Evidenced":
            m = _safe_list(link.missing_aspects_json) if link else []
            missing = ", ".join(m) if m else "specific scope details"
            q_text = f"Your submitted material references {req_name}. How have you specifically handled {missing}?"
            q_type = "gap_validation"
            purpose = f"Validate missing aspect ({missing}) for '{req_name}'."
            rationale = f"Requirement is partially evidenced; validating missing aspect: {missing}."
            expected = "Concrete examples addressing the missing aspect with implementation detail."
        elif status == "Needs Validation":
            q_text = f"What hands-on experience do you have with {req_name}? Could you share a specific project where you applied it?"
            q_type = "gap_validation"
            purpose = f"Confirm concrete hands-on depth for {req_name}."
            rationale = "Requirement status is Needs Validation; direct verbal confirmation required."
            expected = "Specific project context, responsibilities, and outcomes."
        else:
            q_text = f"Do you have experience with {req_name}, and if so, in what project or team setting?"
            q_type = "clarification"
            purpose = f"Neutral clarification regarding experience with {req_name}."
            rationale = "No evidence found in submitted material; clarifying to avoid false negative assumptions."
            expected = "Direct confirmation of familiarity and context if applicable."

        ev_ids = _safe_list(link.evidence_ids_json) if link else []
        questions.append(
            SingleQuestionOutput(
                requirement_index=idx,
                job_requirement_id=req.id,
                question_text=q_text,
                purpose=purpose,
                rationale=rationale,
                question_type=q_type,
                priority=prio_label,
                coverage_state_at_generation=status,
                expected_evidence=expected,
                evidence_ids=ev_ids,
            )
        )

    summary = (
        f"Interview plan targeted at top {len(questions)} priority requirement(s). "
        f"Focuses on high-priority validation gaps and architectural deep dives."
    )
    return InterviewPlanOutput(
        focus_summary=summary,
        planned_duration_minutes=planned_duration,
        questions=questions,
    )


def regenerate_single_question(
    requirement: JobRequirement,
    evidence_link: Optional[RequirementEvidenceLink],
    evidence_items: List[CandidateEvidence],
    current_question_text: str,
    custom_instruction: Optional[str] = None,
) -> SingleQuestionOutput:
    status = evidence_link.status if evidence_link else "Not Found in Submitted Material"
    reasoning = evidence_link.reasoning if evidence_link else "No evidence found."
    req_name = requirement.name or requirement.requirement_text

    prompt = (
        f"JOB REQUIREMENT: {req_name} (Description: {requirement.description or req_name})\n"
        f"EVIDENCE STATUS: {status}\n"
        f"EVIDENCE REASONING: {reasoning}\n"
        f"PREVIOUS QUESTION: \"{current_question_text}\"\n"
        f"RECRUITER REGENERATION INSTRUCTION: {custom_instruction or 'Refine question for clarity, precision, and deeper probing.'}\n\n"
        f"Generate a revised SingleQuestionOutput for this requirement."
    )

    try:
        q_output = generate_structured_output(
            prompt=prompt,
            response_schema=SingleQuestionOutput,
            system_instruction="You are refining a single interview question for HireFlow. Produce a precise SingleQuestionOutput.",
        )
        q_output.job_requirement_id = requirement.id
        q_output.coverage_state_at_generation = status
        valid_ids = {e.id for e in evidence_items}
        q_output.evidence_ids = [eid for eid in (q_output.evidence_ids or []) if eid in valid_ids]
        return q_output
    except AIServiceError:
        return SingleQuestionOutput(
            requirement_index=0,
            job_requirement_id=requirement.id,
            question_text=(
                f"Regarding {req_name}, can you elaborate on your specific technical role and key outcomes?"
                + (f" ({custom_instruction})" if custom_instruction else "")
            ),
            purpose=f"Refined probe for {req_name}.",
            rationale=f"Regenerated question for requirement {req_name}.",
            question_type="gap_validation",
            priority="HIGH",
            coverage_state_at_generation=status,
            expected_evidence="Detailed project role, technologies used, and outcomes.",
            evidence_ids=[],
        )


def analyze_candidate_answer(
    requirement: JobRequirement,
    question: InterviewQuestion,
    answer_text: str,
    resume_evidence: List[CandidateEvidence],
    previous_answers: Optional[List[InterviewAnswer]] = None,
    follow_up_depth: int = 0,
) -> AnswerAnalysisOutput:
    """
    Backward-compatible orchestration helper invoking the two distinct logical agents:
      1. Interview Analysis Agent (`interview_analysis_agent.evaluate_interview_answer`)
      2. Adaptive Follow-Up Agent (`followup_agent.determine_adaptive_follow_up`)
    """
    analysis = evaluate_interview_answer(
        requirement=requirement,
        question=question,
        answer_text=answer_text,
        resume_evidence=resume_evidence,
        previous_answers=previous_answers,
        follow_up_depth=follow_up_depth,
    )
    return determine_adaptive_follow_up(
        requirement=requirement,
        question=question,
        analysis=analysis,
        follow_up_depth=follow_up_depth,
    )
