"use client";

import { useCallback, useEffect, useState } from "react";
import { fetchJobCandidateGroups, fetchJobCoverageSummary } from "@/lib/api-client";
import { CandidateCoverageSummary, JobCandidateGroupsResponse } from "@/types";

interface JobCoverageTableProps {
  jobId: string;
  onSelectCandidate: (candidateId: string, candidateName: string) => void;
}

const GROUP_STYLES: Record<string, string> = {
  "Strong Relevant Evidence": "bg-emerald-50 text-emerald-700 border-emerald-200",
  "Needs Validation": "bg-indigo-50 text-indigo-700 border-indigo-200",
  "Partial Requirement Coverage": "bg-amber-50 text-amber-700 border-amber-200",
  "Missing Information": "bg-slate-100 text-slate-700 border-slate-300",
};

export default function JobCoverageTable({ jobId, onSelectCandidate }: JobCoverageTableProps) {
  const [summaries, setSummaries] = useState<CandidateCoverageSummary[]>([]);
  const [groupsData, setGroupsData] = useState<JobCandidateGroupsResponse | null>(null);
  const [activeGroup, setActiveGroup] = useState<string>("all");
  const [loading, setLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const loadData = useCallback(async (groupFilter: string = "all") => {
    setLoading(true);
    setErrorMessage(null);
    try {
      const [covData, grpData] = await Promise.all([
        fetchJobCoverageSummary(jobId),
        fetchJobCandidateGroups(jobId, groupFilter),
      ]);
      setSummaries(covData);
      setGroupsData(grpData);
    } catch (err: unknown) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to load coverage & grouping data.");
    } finally {
      setLoading(false);
    }
  }, [jobId]);

  useEffect(() => {
    let active = true;
    Promise.all([
      fetchJobCoverageSummary(jobId),
      fetchJobCandidateGroups(jobId, activeGroup),
    ])
      .then(([covData, grpData]) => {
        if (active) {
          setSummaries(covData);
          setGroupsData(grpData);
          setErrorMessage(null);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setErrorMessage(err instanceof Error ? err.message : "Failed to load coverage & grouping data.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [jobId, activeGroup]);

  const groupNames = [
    "Strong Relevant Evidence",
    "Needs Validation",
    "Partial Requirement Coverage",
    "Missing Information",
  ];

  const visibleCandidates = groupsData?.candidates || [];
  const summaryById = new Map(summaries.map((s) => [s.candidate_id, s]));

  return (
    <div className="space-y-6">
      {/* Evidence-Based Candidate Grouping Cohort Cards */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-slate-900">Evidence-Based Candidate Groups</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Multi-label cohorts derived directly from requirement evidence and interview validation. Zero ranking or scores.
            </p>
          </div>
          <button
            type="button"
            onClick={() => loadData(activeGroup)}
            className="text-xs px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold transition-colors"
          >
            Refresh Groups &amp; Coverage
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <button
            type="button"
            onClick={() => setActiveGroup("all")}
            className={`p-3 rounded-lg border text-left transition-all ${
              activeGroup === "all"
                ? "bg-slate-900 text-white border-slate-900"
                : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
            }`}
          >
            <span className="text-[11px] font-bold uppercase tracking-wider block">All Candidates</span>
            <span className="text-lg font-extrabold mt-0.5 block">{summaries.length}</span>
          </button>

          {groupNames.map((gName) => {
            const count = groupsData?.group_counts?.[gName] ?? 0;
            const selected = activeGroup === gName;
            return (
              <button
                key={gName}
                type="button"
                onClick={() => setActiveGroup(gName)}
                className={`p-3 rounded-lg border text-left transition-all ${
                  selected
                    ? "ring-2 ring-indigo-600 " + (GROUP_STYLES[gName] || "")
                    : (GROUP_STYLES[gName] || "bg-slate-50 border-slate-200") + " hover:opacity-90"
                }`}
              >
                <span className="text-[11px] font-bold uppercase tracking-wider block leading-tight">{gName}</span>
                <span className="text-lg font-extrabold mt-0.5 block">{count}</span>
              </button>
            );
          })}
        </div>

        {groupsData?.note && (
          <p className="text-[11px] text-slate-500 italic">{groupsData.note}</p>
        )}
      </div>

      {/* Candidate Coverage & Group Reasons Table */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-base font-bold text-slate-900">
              {activeGroup === "all" ? "All Candidates — Coverage & Group Breakdown" : `Cohort: ${activeGroup}`}
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Non-scoring breakdown of resume evidence status counts and interview validation progress.
            </p>
          </div>
        </div>

        {errorMessage && (
          <div className="p-3 bg-rose-50 border border-rose-200 text-rose-700 text-xs rounded-xl font-medium">
            {errorMessage}
          </div>
        )}

        {loading ? (
          <p className="text-xs text-slate-500 py-6">Loading candidate groups and coverage...</p>
        ) : visibleCandidates.length === 0 ? (
          <p className="text-xs text-slate-500 py-6 text-center">
            No candidates match this cohort filter yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 font-semibold uppercase tracking-wider text-[11px]">
                  <th className="py-3 px-4">Candidate</th>
                  <th className="py-3 px-4">Assigned Groups</th>
                  <th className="py-3 px-4">Evidenced</th>
                  <th className="py-3 px-4">Partial</th>
                  <th className="py-3 px-4">Validation Needed</th>
                  <th className="py-3 px-4">Not Found</th>
                  <th className="py-3 px-4">Interview Validated</th>
                  <th className="py-3 px-4 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visibleCandidates.map((assignment) => {
                  const item = summaryById.get(assignment.candidate_id);
                  return (
                    <tr key={assignment.candidate_id} className="hover:bg-slate-50/80 transition-colors align-top">
                      <td className="py-3.5 px-4 font-bold text-slate-900">
                        {assignment.candidate_name}
                        {assignment.headline && (
                          <p className="text-[11px] text-slate-500 font-normal mt-0.5">{assignment.headline}</p>
                        )}
                      </td>
                      <td className="py-3.5 px-4 space-y-1.5 min-w-[240px]">
                        <div className="flex flex-wrap gap-1">
                          {assignment.groups.map((g) => (
                            <span
                              key={g}
                              className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${GROUP_STYLES[g] || "bg-slate-100 border-slate-200"}`}
                            >
                              {g}
                            </span>
                          ))}
                        </div>
                        {activeGroup !== "all" && assignment.reasons[activeGroup] && (
                          <p className="text-[11px] text-slate-600 font-medium">{assignment.reasons[activeGroup]}</p>
                        )}
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 font-bold border border-emerald-200">
                          {item?.evidenced_count ?? assignment.resume_status_counts["Evidenced"] ?? 0}
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="px-2.5 py-1 rounded-full bg-amber-50 text-amber-700 font-bold border border-amber-200">
                          {item?.partially_evidenced_count ?? assignment.resume_status_counts["Partially Evidenced"] ?? 0}
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="px-2.5 py-1 rounded-full bg-indigo-50 text-indigo-700 font-bold border border-indigo-200">
                          {item?.needs_validation_count ?? assignment.resume_status_counts["Needs Validation"] ?? 0}
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="px-2.5 py-1 rounded-full bg-slate-100 text-slate-600 font-bold border border-slate-200">
                          {item?.not_found_count ?? assignment.resume_status_counts["Not Found in Submitted Material"] ?? 0}
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="px-2.5 py-1 rounded-full bg-purple-50 text-purple-700 font-bold border border-purple-200">
                          {item?.interview_validated_count ?? assignment.interview_status_counts["Validated"] ?? 0}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-right whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => onSelectCandidate(assignment.candidate_id, assignment.candidate_name)}
                          className="py-1.5 px-3 bg-indigo-50 hover:bg-indigo-600 hover:text-white text-indigo-700 font-semibold rounded-lg transition-colors text-xs border border-indigo-200 shadow-xs"
                        >
                          Inspect Matrix →
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
