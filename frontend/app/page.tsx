"use client";

import { useCallback, useEffect, useState } from "react";
import {
  fetchHealth,
  fetchJobs,
  fetchJobCandidates,
  fetchPipelineStatus,
  seedDemoData,
} from "@/lib/api-client";
import {
  AuthStatusResponse,
  Candidate,
  EvidenceStatus,
  HealthCheckResponse,
  Job,
  PipelineStatusResponse,
} from "@/types";
import AuthGate from "@/components/auth/AuthGate";
import JobAnalyzer from "@/components/jobs/JobAnalyzer";
import CandidateManager from "@/components/candidates/CandidateManager";
import RequirementMatrixView from "@/components/candidates/RequirementMatrixView";
import JobCoverageTable from "@/components/jobs/JobCoverageTable";
import InterviewPlanView from "@/components/interviews/InterviewPlanView";
import ReportView from "@/components/reports/ReportView";
import CandidateSearchDashboard from "@/components/candidates/CandidateSearchDashboard";
import PipelineStatusBanner from "@/components/system/PipelineStatusBanner";
import EvidenceChainView from "@/components/evidence/EvidenceChainView";
import AuditTimelineView from "@/components/audit/AuditTimelineView";

type WorkspaceTab =
  | "job_intelligence"
  | "candidate_intelligence"
  | "requirement_mapping"
  | "coverage_summary"
  | "interview_plan"
  | "evaluation_report"
  | "candidate_search"
  | "evidence_graph"
  | "audit_trail";

function EmptySelection({ message }: { message: string }) {
  return (
    <div className="bg-white p-10 rounded-xl border border-dashed border-slate-300 text-center space-y-2">
      <p className="text-sm font-semibold text-slate-700">{message}</p>
      <p className="text-xs text-slate-500">
        Create/select a job in Job Intelligence and upload candidate resumes in Candidate Profiles to continue.
      </p>
    </div>
  );
}

function WorkspaceInner({
  auth,
  onLogout,
}: {
  auth: AuthStatusResponse;
  onLogout: () => Promise<void>;
}) {
  const [health, setHealth] = useState<HealthCheckResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [selectedJob, setSelectedJob] = useState<Job | null>(null);
  const [jobCandidates, setJobCandidates] = useState<Candidate[]>([]);
  const [selectedCandidate, setSelectedCandidate] = useState<{ id: string; name: string } | null>(null);
  const [pipeline, setPipeline] = useState<PipelineStatusResponse | null>(null);
  const [seeding, setSeeding] = useState<boolean>(false);
  const [bannerError, setBannerError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<WorkspaceTab>("job_intelligence");

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then((healthData) => {
        if (active) {
          setHealth(healthData);
          setHealthError(null);
        }
      })
      .catch((err: unknown) => {
        if (active) setHealthError(err instanceof Error ? err.message : "Failed to connect to backend");
      });

    fetchJobs()
      .then((jobsData) => {
        if (active) {
          setJobs(jobsData);
          setSelectedJob((prev) => {
            if (prev && jobsData.some((j) => j.id === prev.id)) {
              return jobsData.find((j) => j.id === prev.id) || null;
            }
            return jobsData[0] || null;
          });
        }
      })
      .catch(() => {});

    return () => {
      active = false;
    };
  }, []);

  const refreshJobState = useCallback(async (jobId: string) => {
    try {
      const cands = await fetchJobCandidates(jobId);
      setJobCandidates(cands);
      // Always verify selected candidate belongs to the ACTIVE job
      setSelectedCandidate((prev) => {
        if (prev && cands.some((c) => c.id === prev.id)) {
          return prev;
        }
        if (cands.length > 0) {
          return { id: cands[0].id, name: `${cands[0].first_name} ${cands[0].last_name}`.trim() };
        }
        return null;
      });
    } catch {
      setJobCandidates([]);
      setSelectedCandidate(null);
    }
  }, []);

  useEffect(() => {
    let active = true;
    const jobId = selectedJob?.id;
    if (!jobId) {
      return () => {
        active = false;
      };
    }
    fetchJobCandidates(jobId)
      .then((cands) => {
        if (!active) return;
        setJobCandidates(cands);
        setSelectedCandidate((prev) => {
          if (prev && cands.some((c) => c.id === prev.id)) return prev;
          if (cands.length > 0) {
            return { id: cands[0].id, name: `${cands[0].first_name} ${cands[0].last_name}`.trim() };
          }
          return null;
        });
      })
      .catch(() => {
        if (!active) return;
        setJobCandidates([]);
        setSelectedCandidate(null);
      });
    return () => {
      active = false;
    };
  }, [selectedJob?.id]);

  const refreshPipeline = useCallback(async () => {
    if (!selectedJob) {
      setPipeline(null);
      return;
    }
    try {
      const ps = await fetchPipelineStatus(selectedJob.id, selectedCandidate?.id);
      setPipeline(ps);
    } catch {
      setPipeline(null);
    }
  }, [selectedJob, selectedCandidate]);

  useEffect(() => {
    let active = true;
    const jobId = selectedJob?.id;
    if (!jobId) {
      return () => {
        active = false;
      };
    }
    fetchPipelineStatus(jobId, selectedCandidate?.id)
      .then((ps) => {
        if (active) setPipeline(ps);
      })
      .catch(() => {
        if (active) setPipeline(null);
      });
    return () => {
      active = false;
    };
  }, [selectedJob?.id, selectedCandidate?.id, activeTab]);

  const handleSeedGoldenDemo = async () => {
    setSeeding(true);
    setBannerError(null);
    try {
      const res = await seedDemoData();
      const jobsData = await fetchJobs();
      setJobs(jobsData);
      const seededJob = jobsData.find((j) => j.id === res.job_id) || jobsData[0] || null;
      setSelectedJob(seededJob);
      setSelectedCandidate({ id: res.candidate_id, name: res.candidate_name });
      setActiveTab("coverage_summary");
    } catch (err: unknown) {
      setBannerError(err instanceof Error ? err.message : "Failed to seed demo environment.");
    } finally {
      setSeeding(false);
    }
  };

  const handleJobUpdated = (updatedJob: Job) => {
    setSelectedJob(updatedJob);
    setJobs((prev) => {
      const idx = prev.findIndex((j) => j.id === updatedJob.id);
      if (idx >= 0) {
        const copy = [...prev];
        copy[idx] = updatedJob;
        return copy;
      }
      return [updatedJob, ...prev];
    });
    refreshPipeline();
  };

  const handleJobDeleted = (deletedJobId: string) => {
    setJobs((prev) => {
      const next = prev.filter((j) => j.id !== deletedJobId);
      setSelectedJob(next[0] || null);
      return next;
    });
  };

  const handleInspectMatrix = (candidateId: string, candidateName: string) => {
    setSelectedCandidate({ id: candidateId, name: candidateName });
    setActiveTab("requirement_mapping");
  };

  const evidenceStates: Array<{ status: EvidenceStatus; color: string; desc: string }> = [
    { status: "Evidenced", color: "bg-emerald-50 text-emerald-700 border-emerald-200", desc: "Explicit source quote proof found" },
    { status: "Partially Evidenced", color: "bg-amber-50 text-amber-700 border-amber-200", desc: "Partial match requiring confirmation" },
    { status: "Needs Validation", color: "bg-indigo-50 text-indigo-700 border-indigo-200", desc: "Ambiguous or needs interview probe" },
    { status: "Not Found in Submitted Material", color: "bg-slate-100 text-slate-600 border-slate-200", desc: "No proof in resume (not proof of missing skill)" },
  ];

  const tabs: Array<{ id: WorkspaceTab; label: string }> = [
    { id: "job_intelligence", label: "1. Job Intelligence" },
    { id: "candidate_intelligence", label: "2. Candidate Profiles" },
    { id: "requirement_mapping", label: "3. Requirement Matrix" },
    { id: "coverage_summary", label: "4. Groups & Coverage" },
    { id: "interview_plan", label: "5. Interview Workspace" },
    { id: "evaluation_report", label: "6. Evaluation Report" },
    { id: "candidate_search", label: "7. Candidate Search" },
    { id: "evidence_graph", label: "8. Evidence Graph" },
    { id: "audit_trail", label: "9. Audit Trail" },
  ];

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">HireFlow Intelligence Workspace</h1>
          <p className="text-sm text-slate-600 mt-1">
            Evidence-grounded screening &amp; interview intelligence • Zero candidate scores • Human recruiter decides.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 shrink-0">
          {auth.user?.role === "admin" && health?.environment !== "production" && (
            <button
              type="button"
              onClick={handleSeedGoldenDemo}
              disabled={seeding}
              className="px-4 py-2 bg-amber-600 hover:bg-amber-700 disabled:opacity-50 text-white text-xs font-bold rounded-lg transition-colors shadow-xs"
            >
              {seeding ? "Seeding Demo..." : "Seed Golden Demo (3 Candidates)"}
            </button>
          )}

          <div className="flex items-center space-x-2 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2">
            <div className={`w-2.5 h-2.5 rounded-full ${health ? "bg-emerald-500" : "bg-rose-500"}`} />
            <div>
              <p className="text-[11px] font-semibold text-slate-700">API Status</p>
              <p className="text-[10px] text-slate-500">
                {health ? `Connected (v${health.version})` : healthError ? "Offline" : "Checking..."}
              </p>
            </div>
          </div>

          {auth.auth_enabled && auth.user && (
            <div className="flex items-center space-x-2 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs">
              <div>
                <p className="font-semibold text-slate-800">{auth.user.full_name}</p>
                <p className="text-[10px] uppercase tracking-wider text-indigo-700 font-bold">{auth.user.role}</p>
              </div>
              <button
                type="button"
                onClick={onLogout}
                className="ml-2 px-2.5 py-1 bg-white border border-slate-300 hover:bg-slate-100 rounded text-[11px] font-semibold text-slate-700"
              >
                Sign Out
              </button>
            </div>
          )}
        </div>
      </div>

      {bannerError && (
        <div className="p-3 bg-rose-50 border border-rose-200 text-rose-700 text-xs rounded-lg font-medium">
          {bannerError}
        </div>
      )}

      {/* Real DB-backed Pipeline Status Banner */}
      <PipelineStatusBanner
        hasJob={Boolean(pipeline?.has_job)}
        hasRequirements={Boolean(pipeline?.has_requirements)}
        hasCandidate={Boolean(pipeline?.has_candidate)}
        hasMapping={Boolean(pipeline?.has_mapping)}
        hasInterviewPlan={Boolean(pipeline?.has_interview_plan)}
        hasAnswers={Boolean(pipeline?.has_answers)}
        hasReport={Boolean(pipeline?.has_report)}
        hasDecision={Boolean(pipeline?.has_decision)}
      />

      {/* Evidence States Legend */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs space-y-2">
        <h2 className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
          Resume Evidence Status Legend (Distinct from Interview Validation)
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
          {evidenceStates.map((item) => (
            <div key={item.status} className={`p-2.5 rounded-lg border ${item.color}`}>
              <span className="font-semibold text-[11px] uppercase tracking-wider block">{item.status}</span>
              <p className="text-[11px] mt-0.5 opacity-90">{item.desc}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Navigation Tabs + Job/Candidate Selectors */}
      <div className="space-y-6">
        <div className="flex flex-col gap-3 border-b border-slate-200 pb-3">
          <div className="flex flex-wrap gap-2" role="tablist" aria-label="HireFlow Workspace Tabs">
            {tabs.map((tab) => (
              <button
                key={tab.id}
                role="tab"
                aria-selected={activeTab === tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`py-2 px-3 text-xs font-bold rounded-lg transition-colors ${
                  activeTab === tab.id
                    ? "bg-indigo-600 text-white shadow-xs"
                    : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {jobs.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <label className="font-semibold text-slate-600" htmlFor="active-job-select">Active Job:</label>
              <select
                id="active-job-select"
                value={selectedJob?.id || ""}
                onChange={(e) => {
                  const found = jobs.find((j) => j.id === e.target.value);
                  setSelectedJob(found || null);
                }}
                className="border border-slate-300 rounded-lg p-1.5 font-medium bg-white text-slate-800"
              >
                {jobs.map((j) => (
                  <option key={j.id} value={j.id}>
                    {j.title} ({j.requirements?.length || 0} reqs)
                  </option>
                ))}
              </select>

              <button
                type="button"
                onClick={() => {
                  setSelectedJob(null);
                  setJobCandidates([]);
                  setSelectedCandidate(null);
                  setPipeline(null);
                  setActiveTab("job_intelligence");
                }}
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 font-semibold"
              >
                + New Job
              </button>

              {jobCandidates.length > 0 && (
                <>
                  <label className="font-semibold text-slate-600 ml-2" htmlFor="active-cand-select">Candidate:</label>
                  <select
                    id="active-cand-select"
                    value={selectedCandidate?.id || ""}
                    onChange={(e) => {
                      const found = jobCandidates.find((c) => c.id === e.target.value);
                      if (found) {
                        setSelectedCandidate({
                          id: found.id,
                          name: `${found.first_name} ${found.last_name}`.trim(),
                        });
                      }
                    }}
                    className="border border-slate-300 rounded-lg p-1.5 font-medium bg-white text-slate-800"
                  >
                    {jobCandidates.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.first_name} {c.last_name}
                      </option>
                    ))}
                  </select>
                </>
              )}
            </div>
          )}
        </div>

        {activeTab === "job_intelligence" && (
          <JobAnalyzer
            key={selectedJob?.id || "new"}
            initialJob={selectedJob}
            onJobUpdated={handleJobUpdated}
            onJobDeleted={handleJobDeleted}
          />
        )}

        {activeTab === "candidate_intelligence" &&
          (selectedJob ? (
            <CandidateManager
              jobId={selectedJob.id}
              onCandidatesChanged={() => refreshJobState(selectedJob.id)}
            />
          ) : (
            <EmptySelection message="No job selected." />
          ))}

        {activeTab === "requirement_mapping" &&
          (selectedJob && selectedCandidate ? (
            <RequirementMatrixView
              jobId={selectedJob.id}
              candidateId={selectedCandidate.id}
              candidateName={selectedCandidate.name}
            />
          ) : (
            <EmptySelection message="Select a job and candidate to inspect the requirement matrix." />
          ))}

        {activeTab === "coverage_summary" &&
          (selectedJob ? (
            <JobCoverageTable jobId={selectedJob.id} onSelectCandidate={handleInspectMatrix} />
          ) : (
            <EmptySelection message="Select a job to view candidate groups and coverage." />
          ))}

        {activeTab === "interview_plan" &&
          (selectedJob && selectedCandidate ? (
            <InterviewPlanView
              jobId={selectedJob.id}
              candidateId={selectedCandidate.id}
              candidateName={selectedCandidate.name}
            />
          ) : (
            <EmptySelection message="Select a job and candidate to open the interview workspace." />
          ))}

        {activeTab === "evaluation_report" &&
          (selectedJob && selectedCandidate ? (
            <ReportView
              jobId={selectedJob.id}
              candidateId={selectedCandidate.id}
              candidateName={selectedCandidate.name}
            />
          ) : (
            <EmptySelection message="Select a job and candidate to view evaluation reports." />
          ))}

        {activeTab === "candidate_search" && (
          <CandidateSearchDashboard
            activeJobId={selectedJob?.id}
            onSelectCandidate={(candId, candName) => {
              setSelectedCandidate({ id: candId, name: candName });
              setActiveTab("evidence_graph");
            }}
          />
        )}

        {activeTab === "evidence_graph" &&
          (selectedCandidate ? (
            <EvidenceChainView
              candidateId={selectedCandidate.id}
              candidateName={selectedCandidate.name}
            />
          ) : (
            <EmptySelection message="Select a candidate to inspect their evidence provenance graph." />
          ))}

        {activeTab === "audit_trail" && (
          <AuditTimelineView jobId={selectedJob?.id} candidateId={selectedCandidate?.id} />
        )}
      </div>
    </div>
  );
}

export default function Home() {
  return (
    <AuthGate>
      {(auth, onLogout) => <WorkspaceInner auth={auth} onLogout={onLogout} />}
    </AuthGate>
  );
}
