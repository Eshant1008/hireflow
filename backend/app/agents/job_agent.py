import logging
from app.schemas.job import JobAnalysisOutput
from app.services.gemini_service import (
    generate_structured_output,
    wrap_untrusted_content,
    AIServiceError,
)

logger = logging.getLogger(__name__)

JOB_INTELLIGENCE_SYSTEM_INSTRUCTION = """
You are the lead Job Intelligence Agent for HireFlow — an evidence-grounded recruitment platform.

YOUR OBJECTIVE:
Analyze the provided Job Description text and extract structured, high-quality requirements and role metadata.

RULES FOR EXTRACTION:
1. PRESERVE MEANINGFUL SEMANTICS:
   - Do NOT treat every single tech keyword as an isolated requirement.
   - Group related tools/frameworks into cohesive, meaningful requirements where appropriate.

2. PRIORITY DETERMINATION (must_have vs preferred):
   - Priority MUST be 'must_have' when the JD uses words like: "Required", "Must have", "Essential", "Minimum", "Basic qualifications".
   - Priority MUST be 'preferred' when the JD uses words like: "Preferred", "Nice to have", "Plus", "Bonus", "Desired", "Optional".
   - If priority is ambiguous, default conservatively to 'preferred' unless clearly implied as mandatory. Do not invent priority.

3. CATEGORIZATION:
   - Map each requirement to one of: technical_skill, soft_skill, experience, education, certification, domain_knowledge, tool, responsibility, other.

4. REQUIREMENT TYPE:
   - Map each requirement to one of: skill, experience, education, certification, responsibility, knowledge, other.

5. ACCURACY & EVIDENCE GROUNDING:
   - Do NOT invent or extrapolate requirements that are not supported by the job description text.
   - Infer an accurate, professional job title and a 2-3 sentence executive summary of the position.
"""


def analyze_job_description(raw_description_text: str) -> JobAnalysisOutput:
    """
    Invokes the Job Intelligence Agent on raw job description text.
    Never fabricates structured requirements when the AI provider fails — raises AIServiceError explicitly.
    """
    if not raw_description_text or not raw_description_text.strip():
        raise ValueError("Job description text cannot be empty.")

    wrapped = wrap_untrusted_content("job_description", raw_description_text)
    prompt = f"Analyze the following Job Description and extract structured requirements:\n\n{wrapped}"

    logger.info("Executing Job Intelligence Agent analysis...")
    result = generate_structured_output(
        prompt=prompt,
        response_schema=JobAnalysisOutput,
        system_instruction=JOB_INTELLIGENCE_SYSTEM_INSTRUCTION,
    )

    logger.info("Job Intelligence extracted %d requirement(s).", len(result.requirements))
    return result
