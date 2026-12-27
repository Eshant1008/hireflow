import logging
from app.schemas.candidate_agent import CandidateProfileOutput
from app.services.gemini_service import (
    generate_structured_output,
    wrap_untrusted_content,
    AIServiceError,
)

logger = logging.getLogger(__name__)

CANDIDATE_INTELLIGENCE_SYSTEM_INSTRUCTION = """
You are the lead Candidate Intelligence Agent for HireFlow — an evidence-grounded recruitment platform.

YOUR OBJECTIVE:
Analyze the provided Candidate Resume text and extract a structured Candidate Profile and individual, verifiable Evidence Objects.

STRICT GROUNDING & NO-HALLUCINATION RULES:
1. ONLY EXTRACT EXPLICITLY SUPPORTED INFORMATION:
   - Do NOT infer or invent employment dates, unlisted technologies, degree details, seniority, salary, candidate competence, or hiring suitability.
   - If a field (e.g., location, phone, end date) is not present in the text, leave it as null or an empty list.

2. SENSITIVE PERSONAL INFORMATION FILTER:
   - Do NOT extract or infer sensitive personal attributes (race, religion, ethnicity, political affiliation, health status, sexual orientation, age, gender, or family status). Keep evaluation strictly professional.

3. SKILL NORMALIZATION:
   - Normalize obvious duplicate skill names (e.g., "Python programming" -> "Python", "Fast API" -> "FastAPI", "react.js" -> "React").
   - Categorize skills cleanly: programming_language, framework, database, cloud, devops, machine_learning, frontend, backend, soft_skill, other.

4. EVIDENCE OBJECT EXTRACTION (CRUCIAL):
   - Extract individual, verifiable evidence objects for every significant claim in the resume (skills, projects, work experience, education, certifications, achievements).
   - For every evidence item:
     - 'evidence_type': skill, experience, project, education, certification, achievement, responsibility, technology, or other.
     - 'claim': Concise statement of the candidate claim.
     - 'source_text': EXACT verbatim text quote copied directly from the resume supporting this claim.
     - 'source_location': Resume section header or page location where found (e.g., "Projects section", "Work Experience", "Skills").
     - 'confidence': Extraction accuracy confidence (0.0 to 1.0) indicating how explicitly the source text supports the claim. (NOTE: Confidence measures extraction accuracy, NOT candidate quality).
"""


def _filter_groundable_evidence(result: CandidateProfileOutput, resume_text: str) -> CandidateProfileOutput:
    """
    Slightly lower confidence when quoted source_text cannot be matched verbatim in normalized resume_text
    (never silently deletes valid paraphrased items, never fabricates new ones).
    """
    norm_resume = " ".join(resume_text.lower().split())
    for item in result.evidence:
        quote_norm = " ".join((item.source_text or "").lower().split()).strip("\"'` ")
        if quote_norm and len(quote_norm) >= 12 and quote_norm not in norm_resume:
            item.confidence = min(item.confidence, 0.6)
    return result


def analyze_candidate_resume(resume_text: str) -> CandidateProfileOutput:
    """
    Invokes the Candidate Intelligence Agent on raw resume text.
    Never fabricates a candidate profile when the AI provider is unavailable — raises AIServiceError explicitly.
    """
    if not resume_text or not resume_text.strip():
        raise ValueError("Resume text cannot be empty.")

    wrapped = wrap_untrusted_content("candidate_resume", resume_text)
    prompt = f"Analyze the following Candidate Resume and extract structured profile and verifiable evidence:\n\n{wrapped}"

    logger.info("Executing Candidate Intelligence Agent analysis...")
    result = generate_structured_output(
        prompt=prompt,
        response_schema=CandidateProfileOutput,
        system_instruction=CANDIDATE_INTELLIGENCE_SYSTEM_INSTRUCTION,
    )
    result = _filter_groundable_evidence(result, resume_text)
    logger.info("Candidate Intelligence extracted %d evidence item(s).", len(result.evidence))
    return result
