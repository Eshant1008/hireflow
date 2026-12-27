import logging
from typing import List
from app.models.job import JobRequirement
from app.models.evidence import CandidateEvidence
from app.schemas.mapping_agent import RequirementMappingResultItem, CandidateRequirementMappingBundle
from app.services.gemini_service import (
    generate_structured_output,
    wrap_untrusted_content,
    redact_contact_pii,
    AIServiceError,
)
from app.services.evidence_retriever import retrieve_relevant_evidence_for_requirement

logger = logging.getLogger(__name__)

REQUIREMENT_MAPPING_SYSTEM_INSTRUCTION = """
You are the lead Requirement Mapping Agent for HireFlow — an evidence-grounded recruitment intelligence platform.

YOUR OBJECTIVE:
Evaluate whether submitted candidate evidence supports a specific Job Requirement.

CRITICAL RULES:
1. NO HIRING RECOMMENDATIONS:
   - You are NOT evaluating whether the candidate is a good hire or candidate quality.
   - You are ONLY evaluating whether the submitted candidate evidence supports the specific requirement.

2. ABSENCE OF EVIDENCE IS NOT PROOF OF ABSENCE:
   - Status 'Not Found in Submitted Material' means ONLY that no supporting evidence was found in submitted material. It NEVER means the candidate lacks the skill.

3. STRICT STATUS LOGIC:
   - 'Evidenced': Direct, explicit evidence exists with concrete project or work experience context.
   - 'Partially Evidenced': Relevant evidence exists, but only some aspects of the requirement are supported.
   - 'Needs Validation': Keyword or claim exists, but evidence is too weak or ambiguous to establish concrete experience.
   - 'Not Found in Submitted Material': No relevant evidence items exist in the submitted resume.

4. EVIDENCE ID INTEGRITY:
   - ONLY reference Evidence IDs that were explicitly provided in the input bundle. Never invent IDs.

5. REASONING SUMMARY GROUNDING:
   - Write a concise, recruiter-readable explanation describing the EVIDENCE.
   - NEVER make unsupported competency judgments.

6. MISSING ASPECTS & VALIDATION QUESTIONS:
   - For 'Partially Evidenced' or 'Needs Validation', list specific missing aspects and generate a targeted interview follow-up question.
"""


def map_candidate_to_job_requirements(
    job_id: str,
    candidate_id: str,
    requirements: List[JobRequirement],
    all_candidate_evidence: List[CandidateEvidence],
) -> CandidateRequirementMappingBundle:
    """
    Executes 2-stage requirement mapping for a candidate against all job requirements.
    Stage 1: Deterministic token/word-boundary retrieval of relevant evidence.
    Stage 2: Gemini reasoning per requirement -> Pydantic-validated mapping with ID verification.
    """
    mappings: List[RequirementMappingResultItem] = []

    for req in requirements:
        relevant_evidence = retrieve_relevant_evidence_for_requirement(req, all_candidate_evidence)

        if not relevant_evidence:
            mappings.append(
                RequirementMappingResultItem(
                    requirement_id=req.id,
                    requirement_name=req.name or req.requirement_text,
                    status="Not Found in Submitted Material",
                    confidence=0.95,
                    reasoning_summary=(
                        f"No supporting evidence for '{req.name or req.requirement_text}' was found in the submitted "
                        f"candidate material. Absence of evidence does not confirm lack of skill."
                    ),
                    evidence_ids=[],
                    missing_aspects=[req.name or req.requirement_text],
                    validation_question=f"Do you have experience with {req.name or req.requirement_text}?",
                )
            )
            continue

        evidence_bundle_text = ""
        valid_evidence_ids = set()
        for ev in relevant_evidence:
            valid_evidence_ids.add(ev.id)
            safe_quote = redact_contact_pii(ev.source_text)
            safe_claim = redact_contact_pii(ev.claim)
            evidence_bundle_text += (
                f"Evidence ID [{ev.id}]:\n"
                f"  Type: {ev.evidence_type}\n"
                f"  Claim: {safe_claim}\n"
                f"  Verbatim Quote: \"{safe_quote}\"\n"
                f"  Location: {ev.source_location or 'Resume'}\n\n"
            )

        wrapped_evidence = wrap_untrusted_content("candidate_evidence_bundle", evidence_bundle_text)
        prompt = (
            f"JOB REQUIREMENT TO EVALUATE:\n"
            f"ID: {req.id}\n"
            f"Name: {req.name or req.requirement_text}\n"
            f"Description: {req.description or req.requirement_text}\n"
            f"Importance: {req.importance}\n\n"
            f"CANDIDATE RETRIEVED EVIDENCE:\n"
            f"{wrapped_evidence}\n"
            f"Evaluate the evidence against this job requirement and produce the structured JSON mapping."
        )

        try:
            mapping_result = generate_structured_output(
                prompt=prompt,
                response_schema=RequirementMappingResultItem,
                system_instruction=REQUIREMENT_MAPPING_SYSTEM_INSTRUCTION,
            )
            mapping_result.requirement_id = req.id
            mapping_result.requirement_name = req.name or req.requirement_text
            # Strictly validate Gemini-returned evidence IDs against the retrieved evidence set
            mapping_result.evidence_ids = [
                eid for eid in (mapping_result.evidence_ids or []) if eid in valid_evidence_ids
            ]
            # If Gemini claimed Evidenced/Partially Evidenced without valid IDs, downgrade conservatively
            if not mapping_result.evidence_ids and mapping_result.status in {"Evidenced", "Partially Evidenced"}:
                mapping_result.status = "Needs Validation"
                mapping_result.confidence = min(mapping_result.confidence, 0.5)
            mappings.append(mapping_result)
        except AIServiceError as ase:
            logger.error("Gemini mapping failed for requirement %s: %s", req.id, type(ase).__name__)
            mappings.append(
                RequirementMappingResultItem(
                    requirement_id=req.id,
                    requirement_name=req.name or req.requirement_text,
                    status="Needs Validation",
                    confidence=0.5,
                    reasoning_summary=(
                        f"Relevant evidence retrieved ({len(relevant_evidence)} item(s)), "
                        f"but automated evaluation could not be completed. Manual review or interview validation required."
                    ),
                    evidence_ids=[e.id for e in relevant_evidence],
                    missing_aspects=["Detailed verbal verification"],
                    validation_question=f"Can you explain your experience regarding {req.name or req.requirement_text}?",
                )
            )

    return CandidateRequirementMappingBundle(
        candidate_id=candidate_id,
        job_id=job_id,
        mappings=mappings,
    )
