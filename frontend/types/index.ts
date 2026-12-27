export type EvidenceStatus =
  | "Evidenced"
  | "Partially Evidenced"
  | "Needs Validation"
  | "Not Found in Submitted Material";

export type InterviewEvaluationStatus =
  | "Validated"
  | "Partially Validated"
  | "Clarification Required"
  | "Unresolved"
  | "Not Evaluated";

export type RequirementImportance = "must_have" | "preferred" | "nice_to_have";

export type RequirementCategory =
  | "technical_skill"
  | "soft_skill"
  | "experience"
  | "education"
  | "certification"
  | "domain_knowledge"
  | "tool"
  | "responsibility"
  | "other";

export type RequirementPriority = "must_have" | "preferred";

export type RequirementType =
  | "skill"
  | "experience"
  | "education"
  | "certification"
  | "responsibility"
  | "knowledge"
  | "other";

export type DocumentType = "resume" | "portfolio" | "transcript" | "other";

export type EvidenceType =
  | "skill"
  | "experience"
  | "project"
  | "education"
  | "certification"
  | "achievement"
  | "responsibility"
  | "technology"
  | "resume_claim"
  | "work_experience"
  | "interview_answer"
  | "other";

export type InterviewStatus = "planned" | "in_progress" | "completed";

// Authentication Types
export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  role: "admin" | "recruiter" | string;
  organization: string;
  is_active: boolean;
  created_at: string;
}

export interface AuthSessionResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: AuthUser;
}

export interface AuthStatusResponse {
  auth_enabled: boolean;
  bootstrap_required: boolean;
  authenticated: boolean;
  organization: string;
  user?: AuthUser | null;
}

export interface HealthCheckResponse {
  status: string;
  service: string;
  environment: string;
  version: string;
}

export interface JobRequirement {
  id: string;
  job_id: string;
  name: string;
  description?: string;
  category: RequirementCategory | string;
  requirement_text: string;
  importance: RequirementImportance | string;
  priority?: RequirementPriority | string;
  requirement_type: RequirementType | string;
  weight: number;
  created_at: string;
  updated_at: string;
}

export interface Job {
  id: string;
  title: string;
  company?: string;
  department?: string;
  raw_description: string;
  summary?: string;
  status: string;
  created_at: string;
  updated_at: string;
  requirements: JobRequirement[];
}

export interface EducationRecord {
  degree?: string;
  field?: string;
  institution?: string;
  start_year?: number;
  end_year?: number;
}

export interface WorkExperienceRecord {
  job_title?: string;
  company?: string;
  start_date?: string;
  end_date?: string;
  description?: string;
  technologies: string[];
}

export interface ProjectRecord {
  name?: string;
  description?: string;
  technologies: string[];
  role?: string;
  outcomes: string[];
}

export interface SkillRecord {
  name: string;
  category: string;
}

export interface CandidateDocument {
  id: string;
  candidate_id: string;
  file_name: string;
  file_path: string;
  file_hash?: string;
  document_type: DocumentType;
  raw_text?: string;
  extraction_method?: string | null;
  page_count?: number | null;
  ocr_confidence?: number | null;
  needs_manual_review?: boolean;
  extractor_version?: string | null;
  extraction_warnings?: string[] | null;
  parsed_at?: string;
  created_at: string;
}

export interface CandidateEvidence {
  id: string;
  candidate_id: string;
  document_id?: string;
  job_requirement_id?: string | null;
  interview_question_id?: string | null;
  interview_answer_id?: string | null;
  evidence_type: EvidenceType | string;
  claim: string;
  source_text: string;
  source_location?: string;
  page_number?: number | null;
  char_start?: number | null;
  char_end?: number | null;
  section_name?: string | null;
  extractor_name?: string | null;
  confidence: number;
  validation_status?: string | null;
  created_at: string;
}

export interface Candidate {
  id: string;
  job_id: string;
  first_name: string;
  last_name: string;
  headline?: string;
  professional_summary?: string;
  email?: string;
  phone?: string;
  location?: string;
  status: string;
  skills_json?: SkillRecord[];
  experience_json?: WorkExperienceRecord[];
  education_json?: EducationRecord[];
  projects_json?: ProjectRecord[];
  certifications_json?: string[];
  achievements_json?: string[];
  created_at: string;
  updated_at: string;
  documents?: CandidateDocument[];
  evidence_items?: CandidateEvidence[];
  evidence_count?: number;
}

export interface RequirementEvidenceLinkResponse {
  id: string;
  candidate_id: string;
  job_requirement_id: string;
  candidate_evidence_id?: string;
  candidate_evidence?: CandidateEvidence;
  status: EvidenceStatus;
  interview_validation_status?: InterviewEvaluationStatus | string | null;
  confidence: number;
  reasoning: string;
  missing_aspects_json?: string[];
  validation_question?: string;
  evidence_ids_json?: string[];
  created_at: string;
  updated_at: string;
}

export interface CandidateCoverageSummary {
  candidate_id: string;
  candidate_name: string;
  headline?: string;
  status: string;
  evidenced_count: number;
  partially_evidenced_count: number;
  needs_validation_count: number;
  not_found_count: number;
  interview_validated_count?: number;
  clarification_required_count?: number;
  total_mapped: number;
}

export interface CandidateGroupAssignment {
  candidate_id: string;
  candidate_name: string;
  headline?: string | null;
  groups: string[];
  reasons: Record<string, string>;
  resume_status_counts: Record<string, number>;
  interview_status_counts: Record<string, number>;
  must_have_count: number;
  total_requirements: number;
  updated_at?: string | null;
}

export interface JobCandidateGroupsResponse {
  job_id: string;
  group_counts: Record<string, number>;
  candidates: CandidateGroupAssignment[];
  active_filter?: string | null;
  note: string;
}

export interface PipelineStatusResponse {
  has_job: boolean;
  has_requirements: boolean;
  has_candidate: boolean;
  has_mapping: boolean;
  has_interview_plan: boolean;
  has_answers: boolean;
  has_report: boolean;
  has_decision: boolean;
  counts: {
    requirements: number;
    candidates: number;
    mappings: number;
    interviews: number;
    answers: number;
    reports: number;
  };
}

export interface InterviewAnswer {
  id: string;
  interview_question_id: string;
  revision_number?: number;
  is_latest?: boolean;
  raw_transcript: string;
  summary?: string;
  source: string;
  notes?: string;
  assessment_json?: string;
  created_at: string;
  updated_at?: string;
}

export interface InterviewQuestion {
  id: string;
  interview_id: string;
  job_requirement_id?: string;
  parent_question_id?: string;
  question_text: string;
  purpose?: string;
  rationale?: string;
  question_type?: string;
  priority?: "HIGH" | "MEDIUM" | "LOW" | string;
  coverage_state_at_generation?: EvidenceStatus | InterviewEvaluationStatus | string;
  expected_evidence?: string;
  evidence_ids_json?: string;
  generated_by_ai: boolean;
  recruiter_modified: boolean;
  status?: "UNASKED" | "ASKED" | "ANSWERED" | "VALIDATED" | "NEEDS_FOLLOWUP" | "SKIPPED" | string;
  follow_up_depth?: number;
  recruiter_notes?: string;
  order_index: number;
  answers?: InterviewAnswer[];
  created_at: string;
}

export interface InterviewPlan {
  id: string;
  candidate_id: string;
  job_id: string;
  status: InterviewStatus | string;
  planned_duration: number;
  focus_summary?: string;
  generated_at?: string;
  questions: InterviewQuestion[];
  created_at: string;
  updated_at: string;
}

export interface AnswerAnalysisOutput {
  question_id?: string;
  requirement_id?: string;
  answer_assessment: "validated" | "partially_validated" | "not_validated" | "unclear" | "clarification_required" | string;
  evidence_sufficiency: "sufficient" | "insufficient" | "unclear" | string;
  confidence: number;
  supported_aspects: string[];
  missing_aspects: string[];
  evidence_summary: string;
  follow_up_needed: boolean;
  follow_up_reason?: string;
  suggested_follow_up?: string;
  conflict_detected: boolean;
  conflict_details?: string;
  new_evidence_claims: string[];
}

export interface InterviewWorkspaceProgress {
  questions_total: number;
  questions_completed: number;
  requirements_validated: number;
  needs_validation_count: number;
  unresolved_count: number;
  skipped_count: number;
}

export interface SubmitAnswerResponse {
  answer: InterviewAnswer;
  analysis: AnswerAnalysisOutput;
  follow_up?: InterviewQuestion;
  progress: InterviewWorkspaceProgress;
}

export interface RequirementEvaluation {
  requirement_id: string;
  requirement_name: string;
  category?: string;
  priority?: string;
  status: "VALIDATED" | "PARTIALLY_VALIDATED" | "NEEDS_VALIDATION" | "CLARIFICATION_REQUIRED" | "UNRESOLVED" | "NOT_EVALUATED" | string;
  resume_evidence_ids: string[];
  interview_evidence_ids: string[];
  evidence_summary: string;
  interview_validation: string;
  missing_aspects: string[];
  clarification_needed: boolean;
  recommended_validation_method?: string;
}

export interface UnansweredEvaluationArea {
  requirement_id: string;
  requirement_name: string;
  reason: string;
  recommended_validation_method: string;
}

export interface ContradictionItem {
  type: string;
  description: string;
  resume_evidence_ids: string[];
  interview_evidence_ids: string[];
  clarification_question: string;
}

export interface KeyEvidenceItem {
  claim: string;
  source_type: "resume" | "interview" | string;
  evidence_id: string;
  requirement_ids: string[];
}

export interface RecruiterNoteItem {
  author_type: string;
  note: string;
  created_at: string;
}

export interface EvaluationReport {
  id: string;
  interview_id?: string;
  candidate_id: string;
  job_id: string;
  version: number;
  executive_summary: string;
  requirements_coverage_summary?: Record<string, unknown>;
  key_strengths?: string[];
  key_gaps?: string[];
  recommended_next_steps?: string[];
  report_json?: {
    id?: string;
    interview_id: string;
    candidate_id: string;
    job_id: string;
    generated_at: string;
    version: number;
    executive_summary: string;
    requirement_evaluations: RequirementEvaluation[];
    validated_areas: string[];
    partially_validated_areas: string[];
    needs_validation_areas: string[];
    unresolved_areas: string[];
    not_evaluated_areas: string[];
    interview_summary: string;
    key_evidence: KeyEvidenceItem[];
    clarifications_required: string[];
    contradictions: ContradictionItem[];
    unanswered_evaluation_areas: UnansweredEvaluationArea[];
    recruiter_notes: RecruiterNoteItem[];
    recruiter_decision: string;
    audit_metadata?: Record<string, unknown>;
  };
  recruiter_notes_json?: RecruiterNoteItem[];
  recruiter_decision?: string;
  created_at: string;
  updated_at: string;
}

export interface CoverageFilter {
  requirement: string;
  status: string;
}

export interface SearchPlan {
  query: string;
  skills: string[];
  technologies: string[];
  experience_terms: string[];
  project_terms: string[];
  domains: string[];
  requirements: string[];
  excluded_terms: string[];
  coverage_filters: CoverageFilter[];
  minimum_years_experience?: number;
  location?: string | null;
  education: string[];
  certifications: string[];
  evidence_source: "any" | "resume" | "interview" | string;
  match_mode: "AND" | "OR" | string;
  retrieval_mode: string;
  interpretation_summary: string;
}

export interface MatchedEvidenceItem {
  evidence_id: string;
  claim: string;
  source_type: "resume" | "interview" | string;
  source_location?: string;
}

export interface MatchedCoverageItem {
  requirement_name: string;
  status: string;
  interview_validation_status?: string | null;
}

export interface CandidateSearchResult {
  candidate_id: string;
  candidate_name: string;
  candidate_email?: string;
  matched_criteria: string[];
  evidence: MatchedEvidenceItem[];
  coverage_matches: MatchedCoverageItem[];
  source_types: string[];
  match_explanation: string;
}

export interface CandidateSearchResponse {
  query: string;
  search_plan: SearchPlan;
  results: CandidateSearchResult[];
  total: number;
  page: number;
  page_size: number;
}

export interface SearchSuggestionResponse {
  suggestions: string[];
}

export interface ResumeEvidenceTraceItem {
  evidence_id: string;
  claim: string;
  source_text: string;
  source_location: string;
}

export interface InterviewQuestionTraceItem {
  question_id: string;
  question_text: string;
  purpose?: string;
  status: string;
  follow_up_depth: number;
  answers: Array<{
    answer_id: string;
    revision_number?: number;
    is_latest?: boolean;
    raw_transcript: string;
    notes?: string;
    assessment?: Record<string, unknown> | null;
  }>;
}

export interface RequirementTraceItem {
  requirement: {
    id: string;
    name: string;
    description: string;
    importance: string;
  };
  resume_evidence: ResumeEvidenceTraceItem[];
  resume_evidence_status?: string;
  interview_questions: InterviewQuestionTraceItem[];
  interview_evidence: ResumeEvidenceTraceItem[];
  interview_validation_status?: string;
  coverage_status: string;
  mapping_reasoning: string;
}

export interface CandidateEvidenceChain {
  candidate_id: string;
  candidate_name: string;
  job_id: string;
  job_title: string;
  interview_id?: string;
  report_version?: number;
  requirement_traces: RequirementTraceItem[];
}

export interface AuditItem {
  id: string;
  candidate_id?: string;
  job_id?: string;
  actor_type: "system" | "recruiter" | string;
  actor_id?: string;
  action: string;
  details?: Record<string, unknown>;
  timestamp: string;
}

export interface DemoSeedResponse {
  status: string;
  message: string;
  job_id: string;
  job_title: string;
  candidate_id: string;
  candidate_name: string;
  candidates?: Array<{ id: string; name: string }>;
}
