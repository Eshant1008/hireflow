import {
  AuthSessionResponse,
  AuthStatusResponse,
  HealthCheckResponse,
  Job,
  JobRequirement,
  Candidate,
  CandidateEvidence,
  RequirementEvidenceLinkResponse,
  CandidateCoverageSummary,
  JobCandidateGroupsResponse,
  PipelineStatusResponse,
  InterviewPlan,
  InterviewQuestion,
  SubmitAnswerResponse,
  InterviewWorkspaceProgress,
  EvaluationReport,
  CandidateSearchResponse,
  SearchSuggestionResponse,
  CandidateEvidenceChain,
  AuditItem,
  DemoSeedResponse,
} from "@/types";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";
const TOKEN_STORAGE_KEY = "hireflow_access_token";

let memoryToken: string | null = null;

export function setAuthToken(token: string | null): void {
  memoryToken = token;
  if (typeof window !== "undefined") {
    if (token) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  }
}

export function getAuthToken(): string | null {
  if (memoryToken) return memoryToken;
  if (typeof window !== "undefined") {
    return window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
  }
  return null;
}

async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = getAuthToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  return fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
    credentials: "include",
    cache: init.cache ?? "no-store",
  });
}

async function parseError(res: Response, fallback: string): Promise<string> {
  const data = await res.json().catch(() => ({}));
  return (data as { detail?: string }).detail || `${fallback} (${res.status})`;
}

// ── Authentication ────────────────────────────────────────────────────────────
export async function fetchAuthStatus(): Promise<AuthStatusResponse> {
  const res = await apiFetch("/auth/status");
  if (!res.ok) {
    throw new Error(await parseError(res, "Failed to check authentication status"));
  }
  return res.json();
}

export async function bootstrapAdmin(payload: {
  email: string;
  full_name: string;
  password: string;
}): Promise<AuthSessionResponse> {
  const res = await apiFetch("/auth/bootstrap", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(await parseError(res, "Failed to initialize administrator account"));
  }
  const data: AuthSessionResponse = await res.json();
  setAuthToken(data.access_token);
  return data;
}

export async function login(email: string, password: string): Promise<AuthSessionResponse> {
  const res = await apiFetch("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) {
    throw new Error(await parseError(res, "Invalid credentials"));
  }
  const data: AuthSessionResponse = await res.json();
  setAuthToken(data.access_token);
  return data;
}

export async function logout(): Promise<void> {
  await apiFetch("/auth/logout", { method: "POST" }).catch(() => {});
  setAuthToken(null);
}

// ── Health ────────────────────────────────────────────────────────────────────
export async function fetchHealth(): Promise<HealthCheckResponse> {
  const res = await apiFetch("/health");
  if (!res.ok) throw new Error(`Health check failed with status ${res.status}`);
  return res.json();
}

// ── Jobs ──────────────────────────────────────────────────────────────────────
export async function fetchJobs(): Promise<Job[]> {
  const res = await apiFetch("/jobs");
  if (!res.ok) throw new Error(await parseError(res, "Failed to fetch jobs"));
  return res.json();
}

export async function fetchJob(jobId: string): Promise<Job> {
  const res = await apiFetch(`/jobs/${jobId}`);
  if (!res.ok) throw new Error(await parseError(res, "Failed to fetch job details"));
  return res.json();
}

export async function fetchJobRequirements(jobId: string): Promise<JobRequirement[]> {
  const res = await apiFetch(`/jobs/${jobId}/requirements`);
  if (!res.ok) throw new Error(await parseError(res, "Failed to fetch job requirements"));
  return res.json();
}

export async function createJob(jobData: {
  title: string;
  company?: string;
  department?: string;
  raw_description: string;
}): Promise<Job> {
  const res = await apiFetch("/jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(jobData),
  });
  if (!res.ok) throw new Error(await parseError(res, "Failed to create job"));
  return res.json();
}

export async function deleteJob(jobId: string): Promise<void> {
  const res = await apiFetch(`/jobs/${jobId}`, { method: "DELETE" });
  if (!res.ok) throw new Error(await parseError(res, "Failed to delete job"));
}

export async function analyzeJob(
  jobId: string,
  options: { raw_description?: string; file?: File }
): Promise<Job> {
  let res: Response;
  if (options.file) {
    const formData = new FormData();
    formData.append("file", options.file);
    if (options.raw_description) {
      formData.append("raw_description_form", options.raw_description);
    }
    res = await apiFetch(`/jobs/${jobId}/analyze`, { method: "POST", body: formData });
  } else {
    res = await apiFetch(`/jobs/${jobId}/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ raw_description: options.raw_description }),
    });
  }
  if (!res.ok) throw new Error(await parseError(res, "Job analysis failed"));
  return res.json();
}

// ── Candidates, Mapping, Grouping, Pipeline Status ────────────────────────────
export async function uploadCandidateResumes(
  jobId: string,
  files: File[]
): Promise<{ candidates: Candidate[]; warnings: Array<{ file: string; error: string }> }> {
  const formData = new FormData();
  files.forEach((file) => formData.append("files", file));
  const res = await apiFetch(`/jobs/${jobId}/candidates/upload`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) throw new Error(await parseError(res, "Candidate resume upload failed"));
  const candidates: Candidate[] = await res.json();
  let warnings: Array<{ file: string; error: string }> = [];
  const warnHeader = res.headers.get("X-Upload-Errors");
  if (warnHeader) {
    try {
      warnings = JSON.parse(warnHeader);
    } catch {
      warnings = [];
    }
  }
  return { candidates, warnings };
}

export async function fetchJobCandidates(jobId: string): Promise<Candidate[]> {
  const res = await apiFetch(`/jobs/${jobId}/candidates`);
  if (!res.ok) throw new Error(await parseError(res, "Failed to fetch candidates"));
  return res.json();
}

export async function deleteCandidate(candidateId: string): Promise<void> {
  const res = await apiFetch(`/candidates/${candidateId}`, { method: "DELETE" });
  if (!res.ok) throw new Error(await parseError(res, "Failed to delete candidate"));
}

export async function fetchCandidateEvidence(candidateId: string): Promise<CandidateEvidence[]> {
  const res = await apiFetch(`/candidates/${candidateId}/evidence`);
  if (!res.ok) throw new Error(await parseError(res, "Failed to fetch candidate evidence"));
  return res.json();
}

export async function analyzeCandidateRequirementMapping(jobId: string, candidateId: string): Promise<unknown> {
  const res = await apiFetch(`/jobs/${jobId}/candidates/${candidateId}/analyze`, { method: "POST" });
  if (!res.ok) throw new Error(await parseError(res, "Requirement mapping failed"));
  return res.json();
}

export async function fetchCandidateRequirementMappings(
  jobId: string,
  candidateId: string
): Promise<RequirementEvidenceLinkResponse[]> {
  const res = await apiFetch(`/jobs/${jobId}/candidates/${candidateId}/requirements`);
  if (!res.ok) throw new Error(await parseError(res, "Failed to fetch requirement mappings"));
  return res.json();
}

export async function fetchJobCoverageSummary(jobId: string): Promise<CandidateCoverageSummary[]> {
  const res = await apiFetch(`/jobs/${jobId}/coverage`);
  if (!res.ok) throw new Error(await parseError(res, "Failed to fetch job coverage summary"));
  return res.json();
}

export async function fetchJobCandidateGroups(
  jobId: string,
  group?: string
): Promise<JobCandidateGroupsResponse> {
  const q = group && group !== "all" ? `?group=${encodeURIComponent(group)}` : "";
  const res = await apiFetch(`/jobs/${jobId}/groups${q}`);
  if (!res.ok) throw new Error(await parseError(res, "Failed to fetch candidate groups"));
  return res.json();
}

export async function fetchPipelineStatus(
  jobId: string,
  candidateId?: string
): Promise<PipelineStatusResponse> {
  const q = candidateId ? `?candidate_id=${encodeURIComponent(candidateId)}` : "";
  const res = await apiFetch(`/jobs/${jobId}/pipeline-status${q}`);
  if (!res.ok) throw new Error(await parseError(res, "Failed to fetch pipeline status"));
  return res.json();
}

// ── Interviews & Adaptive Follow-Up ───────────────────────────────────────────
export async function generateInterviewPlan(
  jobId: string,
  candidateId: string,
  plannedDuration: number = 45
): Promise<InterviewPlan> {
  const res = await apiFetch(`/interviews/jobs/${jobId}/candidates/${candidateId}/interview-plan`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ planned_duration: plannedDuration }),
  });
  if (!res.ok) throw new Error(await parseError(res, "Failed to generate interview plan"));
  return res.json();
}

export async function fetchCandidateInterviewPlan(candidateId: string): Promise<InterviewPlan | null> {
  const res = await apiFetch(`/interviews/candidates/${candidateId}/plan`);
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(await parseError(res, "Failed to fetch interview plan"));
  return res.json();
}

export async function updateInterviewQuestion(
  interviewId: string,
  questionId: string,
  updates: { question_text?: string; purpose?: string; priority?: string; order_index?: number }
): Promise<InterviewQuestion> {
  const res = await apiFetch(`/interviews/${interviewId}/questions/${questionId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(updates),
  });
  if (!res.ok) throw new Error(await parseError(res, "Failed to update question"));
  return res.json();
}

export async function deleteInterviewQuestion(interviewId: string, questionId: string): Promise<void> {
  const res = await apiFetch(`/interviews/${interviewId}/questions/${questionId}`, { method: "DELETE" });
  if (!res.ok) throw new Error(await parseError(res, "Failed to delete question"));
}

export async function addCustomInterviewQuestion(
  interviewId: string,
  questionData: { question_text: string; purpose?: string; priority?: string; job_requirement_id?: string }
): Promise<InterviewQuestion> {
  const res = await apiFetch(`/interviews/${interviewId}/questions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(questionData),
  });
  if (!res.ok) throw new Error(await parseError(res, "Failed to add custom question"));
  return res.json();
}

export async function regenerateInterviewQuestion(
  interviewId: string,
  questionId: string,
  customPrompt?: string
): Promise<InterviewQuestion> {
  const res = await apiFetch(`/interviews/${interviewId}/questions/${questionId}/regenerate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ custom_prompt: customPrompt }),
  });
  if (!res.ok) throw new Error(await parseError(res, "Failed to regenerate question"));
  return res.json();
}

export async function regenerateFullInterviewPlan(
  interviewId: string,
  plannedDuration: number = 45
): Promise<InterviewPlan> {
  const res = await apiFetch(`/interviews/${interviewId}/regenerate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ planned_duration: plannedDuration }),
  });
  if (!res.ok) throw new Error(await parseError(res, "Failed to regenerate full interview plan"));
  return res.json();
}

export async function submitQuestionAnswer(
  interviewId: string,
  questionId: string,
  answerData: { answer_text: string; source?: string; notes?: string }
): Promise<SubmitAnswerResponse> {
  const res = await apiFetch(`/interviews/${interviewId}/questions/${questionId}/answer`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(answerData),
  });
  if (!res.ok) throw new Error(await parseError(res, "Failed to submit answer"));
  return res.json();
}

export async function overrideQuestionStatus(
  interviewId: string,
  questionId: string,
  overrideData: { status?: string; recruiter_notes?: string }
): Promise<InterviewQuestion> {
  const res = await apiFetch(`/interviews/${interviewId}/questions/${questionId}/override`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(overrideData),
  });
  if (!res.ok) throw new Error(await parseError(res, "Failed to override question status"));
  return res.json();
}

export async function skipQuestion(interviewId: string, questionId: string): Promise<InterviewQuestion> {
  const res = await apiFetch(`/interviews/${interviewId}/questions/${questionId}/skip`, { method: "POST" });
  if (!res.ok) throw new Error(await parseError(res, "Failed to skip question"));
  return res.json();
}

export async function fetchInterviewWorkspace(
  interviewId: string
): Promise<{ interview: InterviewPlan; progress: InterviewWorkspaceProgress }> {
  const res = await apiFetch(`/interviews/${interviewId}/workspace`);
  if (!res.ok) throw new Error(await parseError(res, "Failed to fetch interview workspace"));
  return res.json();
}

// ── Reports ───────────────────────────────────────────────────────────────────
export async function generateInterviewReport(interviewId: string): Promise<EvaluationReport> {
  const res = await apiFetch(`/interviews/${interviewId}/report`, { method: "POST" });
  if (!res.ok) throw new Error(await parseError(res, "Failed to generate report"));
  return res.json();
}

export async function fetchLatestInterviewReport(interviewId: string): Promise<EvaluationReport | null> {
  const res = await apiFetch(`/interviews/${interviewId}/report`);
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(await parseError(res, "Failed to fetch report"));
  return res.json();
}

export async function fetchInterviewReports(interviewId: string): Promise<EvaluationReport[]> {
  const res = await apiFetch(`/interviews/${interviewId}/reports`);
  if (!res.ok) throw new Error(await parseError(res, "Failed to fetch report versions"));
  return res.json();
}

export async function addReportRecruiterNote(reportId: string, note: string): Promise<EvaluationReport> {
  const res = await apiFetch(`/interviews/reports/${reportId}/notes`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ note }),
  });
  if (!res.ok) throw new Error(await parseError(res, "Failed to add recruiter note"));
  return res.json();
}

export async function updateReportRecruiterDecision(reportId: string, decision: string): Promise<EvaluationReport> {
  const res = await apiFetch(`/interviews/reports/${reportId}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision }),
  });
  if (!res.ok) throw new Error(await parseError(res, "Failed to update recruiter decision"));
  return res.json();
}

// ── Search ────────────────────────────────────────────────────────────────────
export async function searchCandidates(
  query: string,
  page: number = 1,
  pageSize: number = 20,
  sourceFilter?: string,
  coverageFilter?: string,
  jobId?: string
): Promise<CandidateSearchResponse> {
  const res = await apiFetch("/candidates/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      query,
      page,
      page_size: pageSize,
      source_filter: sourceFilter || undefined,
      coverage_filter: coverageFilter || undefined,
      job_id: jobId || undefined,
    }),
  });
  if (!res.ok) throw new Error(await parseError(res, "Candidate search failed"));
  return res.json();
}

export async function fetchSearchSuggestions(): Promise<SearchSuggestionResponse> {
  const res = await apiFetch("/candidates/search/suggestions");
  if (!res.ok) throw new Error(await parseError(res, "Failed to fetch search suggestions"));
  return res.json();
}

// ── Evidence Graph, Audit Trail & Demo Seed ───────────────────────────────────
export async function fetchCandidateEvidenceChain(candidateId: string): Promise<CandidateEvidenceChain> {
  const res = await apiFetch(`/candidates/${candidateId}/evidence-chain`);
  if (!res.ok) throw new Error(await parseError(res, "Failed to fetch evidence chain"));
  return res.json();
}

export async function fetchAuditEvents(filters?: {
  jobId?: string;
  candidateId?: string;
  actorType?: string;
  action?: string;
  limit?: number;
}): Promise<AuditItem[]> {
  const params = new URLSearchParams();
  if (filters?.jobId) params.append("job_id", filters.jobId);
  if (filters?.candidateId) params.append("candidate_id", filters.candidateId);
  if (filters?.actorType) params.append("actor_type", filters.actorType);
  if (filters?.action) params.append("action", filters.action);
  if (filters?.limit) params.append("limit", filters.limit.toString());

  const queryString = params.toString() ? `?${params.toString()}` : "";
  const res = await apiFetch(`/audit/events${queryString}`);
  if (!res.ok) throw new Error(await parseError(res, "Failed to fetch audit events"));
  return res.json();
}

export async function seedDemoData(): Promise<DemoSeedResponse> {
  const res = await apiFetch("/demo/seed", { method: "POST" });
  if (!res.ok) throw new Error(await parseError(res, "Failed to seed demo environment"));
  return res.json();
}
