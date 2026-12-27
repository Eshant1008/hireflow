import json
import logging
from typing import Dict, Any, List
from app.schemas.report import (
    InterviewEvaluationReportOutput,
    KeyEvidenceItem,
)
from app.services.gemini_service import (
    generate_structured_output,
    wrap_untrusted_content,
    AIServiceError,
)
from app.services.requirement_evaluation_service import build_requirement_evaluations

logger = logging.getLogger(__name__)

REPORT_GENERATOR_SYSTEM_INSTRUCTION = """
You are the lead Interview Report Intelligence Agent for HireFlow — an evidence-grounded recruitment platform.

YOUR OBJECTIVE:
Synthesize all candidate evidence (resume evidence, job requirement mappings, interview questions, candidate answers, answer assessments, and interview evidence) into a structured, evidence-grounded evaluation report.

CRITICAL NON-NEGOTIABLE SAFETY & ETHICS RULES:
1. NO HIRE / REJECT RECOMMENDATIONS:
   - You MUST NEVER output hiring recommendations (e.g. "We recommend hiring", "Should be rejected").
   - You MUST NEVER include candidate scores, percentage match scores, ratings, or hiring probabilities.
   - Describe ONLY factual evidence, validated requirements, missing aspects, contradictions, and unanswered areas.

2. GROUNDING & PROVENANCE:
   - Cite only evidence IDs and requirement IDs present in the input context.

3. ALLOWED REQUIREMENT COVERAGE STATUS ENUM VALUES ONLY:
   ['VALIDATED', 'PARTIALLY_VALIDATED', 'NEEDS_VALIDATION', 'CLARIFICATION_REQUIRED', 'UNRESOLVED', 'NOT_EVALUATED']
   - 'NOT_EVALUATED' NEVER implies the candidate lacks the skill.

4. CONTRADICTIONS & CLARIFICATIONS:
   - State contradictions neutrally without assuming which source is truthful.
"""


def generate_interview_report_analysis(
    aggregated_context: Dict[str, Any],
) -> InterviewEvaluationReportOutput:
    """Generates a structured InterviewEvaluationReportOutput using Gemini AI or deterministic fallback."""
    interview_id = aggregated_context.get("interview_id", "")
    candidate_id = aggregated_context.get("candidate_id", "")
    job_id = aggregated_context.get("job_id", "")
    candidate_name = aggregated_context.get("candidate_name", "Candidate")
    job_title = aggregated_context.get("job_title", "Position")

    # Exclude raw previous recruiter notes/decision from AI generation so human decisions stay isolated
    ai_context = {
        k: v
        for k, v in aggregated_context.items()
        if k not in {"previous_recruiter_notes", "previous_recruiter_decision"}
    }

    wrapped_context = wrap_untrusted_content("aggregated_evidence", json.dumps(ai_context, indent=2, default=str))
    prompt = (
        f"CANDIDATE NAME: {candidate_name}\n"
        f"JOB TITLE: {job_title}\n"
        f"INTERVIEW ID: {interview_id}\n"
        f"CANDIDATE ID: {candidate_id}\n"
        f"JOB ID: {job_id}\n\n"
        f"AGGREGATED INTERVIEW & EVIDENCE CONTEXT:\n{wrapped_context}\n\n"
        f"Synthesize this context into a standardized InterviewEvaluationReportOutput."
    )

    try:
        report_output = generate_structured_output(
            prompt=prompt,
            response_schema=InterviewEvaluationReportOutput,
            system_instruction=REPORT_GENERATOR_SYSTEM_INSTRUCTION,
        )
        report_output.interview_id = interview_id
        report_output.candidate_id = candidate_id
        report_output.job_id = job_id
        # Always keep AI output neutral regarding human decision
        report_output.recruiter_decision = "NOT_DECIDED"
        report_output.recruiter_notes = []
        return report_output
    except AIServiceError as e:
        logger.warning("Gemini Report Agent unavailable (%s). Executing deterministic fallback.", type(e).__name__)
        return _deterministic_fallback_report(aggregated_context)


def _deterministic_fallback_report(
    context: Dict[str, Any],
) -> InterviewEvaluationReportOutput:
    """Schema-valid deterministic fallback built strictly from persisted evidence & evaluations."""
    interview_id = context.get("interview_id", "")
    candidate_id = context.get("candidate_id", "")
    job_id = context.get("job_id", "")
    candidate_name = context.get("candidate_name", "Candidate")
    job_title = context.get("job_title", "Position")

    requirements = context.get("requirements", [])
    coverage_links = context.get("coverage_links", [])
    interview_questions = context.get("interview_questions", [])
    resume_evidence = context.get("resume_evidence", [])
    interview_evidence = context.get("interview_evidence", [])

    req_evaluations, unanswered, contradictions = build_requirement_evaluations(
        requirements=requirements,
        coverage_links=coverage_links,
        interview_questions=interview_questions,
        interview_evidence=interview_evidence,
    )

    validated = [e.requirement_name for e in req_evaluations if e.status == "VALIDATED"]
    partially_validated = [e.requirement_name for e in req_evaluations if e.status == "PARTIALLY_VALIDATED"]
    needs_validation = [
        e.requirement_name for e in req_evaluations if e.status in {"NEEDS_VALIDATION", "CLARIFICATION_REQUIRED"}
    ]
    unresolved = [e.requirement_name for e in req_evaluations if e.status == "UNRESOLVED"]
    not_evaluated = [e.requirement_name for e in req_evaluations if e.status == "NOT_EVALUATED"]

    key_ev: List[KeyEvidenceItem] = []
    for ev in resume_evidence[:5]:
        key_ev.append(
            KeyEvidenceItem(
                claim=ev.get("claim", ""),
                source_type="resume",
                evidence_id=ev.get("id", ""),
                requirement_ids=[ev["job_requirement_id"]] if ev.get("job_requirement_id") else [],
            )
        )
    for ev in interview_evidence[:5]:
        key_ev.append(
            KeyEvidenceItem(
                claim=ev.get("claim", ""),
                source_type="interview",
                evidence_id=ev.get("id", ""),
                requirement_ids=[ev["job_requirement_id"]] if ev.get("job_requirement_id") else [],
            )
        )

    clarifications = [c.clarification_question for c in contradictions]

    exec_summary = (
        f"Evidence summary for {candidate_name} ({job_title}). "
        f"Interview validated: {len(validated)}; partially validated: {len(partially_validated)}; "
        f"requiring clarification/validation: {len(needs_validation)}; unresolved: {len(unresolved)}; "
        f"not evaluated: {len(not_evaluated)}."
    )
    int_summary = (
        f"Interview covered {len(interview_questions)} question(s) and recorded "
        f"{len(interview_evidence)} interview evidence item(s). "
        f"Report compiled deterministically from persisted evidence records."
    )

    return InterviewEvaluationReportOutput(
        interview_id=interview_id,
        candidate_id=candidate_id,
        job_id=job_id,
        version=1,
        executive_summary=exec_summary,
        requirement_evaluations=req_evaluations,
        validated_areas=validated,
        partially_validated_areas=partially_validated,
        needs_validation_areas=needs_validation,
        unresolved_areas=unresolved,
        not_evaluated_areas=not_evaluated,
        interview_summary=int_summary,
        key_evidence=key_ev,
        clarifications_required=clarifications,
        contradictions=contradictions,
        unanswered_evaluation_areas=unanswered,
        recruiter_notes=[],
        recruiter_decision="NOT_DECIDED",
        audit_metadata={"generation_mode": "deterministic_fallback"},
    )
