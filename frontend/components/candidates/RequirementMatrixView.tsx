"use client";

import { useEffect, useState } from "react";
import {
  fetchCandidateRequirementMappings,
  analyzeCandidateRequirementMapping,
  fetchJobRequirements,
  fetchCandidateEvidence,
} from "@/lib/api-client";
import {
  RequirementEvidenceLinkResponse,
  JobRequirement,
  CandidateEvidence,
  EvidenceStatus,
} from "@/types";

interface RequirementMatrixViewProps {
  jobId: string;
  candidateId: string;
  candidateName: string;
}

export default function RequirementMatrixView({
  jobId,
  candidateId,
  candidateName,
}: RequirementMatrixViewProps) {
  const [mappings, setMappings] = useState<RequirementEvidenceLinkResponse[]>([]);
  const [jobRequirements, setJobRequirements] = useState<JobRequirement[]>([]);
  const [candidateEvidences, setCandidateEvidences] = useState<CandidateEvidence[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [analyzing, setAnalyzing] = useState<boolean>(false);
  const [activeFilter, setActiveFilter] = useState<string>("all");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Requirement Detail Modal State
  const [selectedMapping, setSelectedMapping] = useState<RequirementEvidenceLinkResponse | null>(null);

  const loadData = async () => {
    try {
      const [linksData, reqsData, evsData] = await Promise.all([
        fetchCandidateRequirementMappings(jobId, candidateId),
        fetchJobRequirements(jobId),
        fetchCandidateEvidence(candidateId),
      ]);
      setMappings(linksData);
      setJobRequirements(reqsData);
      setCandidateEvidences(evsData);
    } catch (err: unknown) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to load mapping data.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    Promise.all([
      fetchCandidateRequirementMappings(jobId, candidateId),
      fetchJobRequirements(jobId),
      fetchCandidateEvidence(candidateId),
    ])
      .then(([linksData, reqsData, evsData]) => {
        if (active) {
          setMappings(linksData);
          setJobRequirements(reqsData);
          setCandidateEvidences(evsData);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setErrorMessage(err instanceof Error ? err.message : "Failed to load mapping data.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [jobId, candidateId]);

  const handleRunMapping = async () => {
    setAnalyzing(true);
    setErrorMessage(null);
    try {
      await analyzeCandidateRequirementMapping(jobId, candidateId);
      await loadData();
    } catch (err: unknown) {
      setErrorMessage(err instanceof Error ? err.message : "Requirement mapping analysis failed.");
    } finally {
      setAnalyzing(false);
    }
  };

  // Filter mappings
  const filteredMappings = mappings.filter((m) => {
    if (activeFilter === "all") return true;
    return m.status === activeFilter;
  });

  const getStatusBadge = (status: EvidenceStatus) => {
    switch (status) {
      case "Evidenced":
        return "bg-emerald-50 text-emerald-700 border-emerald-200";
      case "Partially Evidenced":
        return "bg-amber-50 text-amber-700 border-amber-200";
      case "Needs Validation":
        return "bg-indigo-50 text-indigo-700 border-indigo-200";
      case "Not Found in Submitted Material":
        return "bg-slate-100 text-slate-600 border-slate-200";
      default:
        return "bg-slate-100 text-slate-600 border-slate-200";
    }
  };

  const statusCounts = {
    Evidenced: mappings.filter((m) => m.status === "Evidenced").length,
    "Partially Evidenced": mappings.filter((m) => m.status === "Partially Evidenced").length,
    "Needs Validation": mappings.filter((m) => m.status === "Needs Validation").length,
    "Not Found in Submitted Material": mappings.filter((m) => m.status === "Not Found in Submitted Material").length,
  };

  return (
    <div className="space-y-6">
      {/* Header Bar */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2">
            <span className="text-xs font-bold uppercase tracking-wider text-indigo-600">Requirement ↔ Evidence Intelligence</span>
          </div>
          <h2 className="text-xl font-bold text-slate-900">{candidateName} Coverage Matrix</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Stage 1 Evidence Retrieval + Stage 2 Gemini Requirement Mapping Agent.
          </p>
        </div>

        <button
          type="button"
          onClick={handleRunMapping}
          disabled={analyzing}
          className="py-2.5 px-6 bg-indigo-600 hover:bg-indigo-700 text-white font-semibold text-xs rounded-lg shadow-xs transition-colors disabled:opacity-50 flex items-center space-x-2 shrink-0"
        >
          {analyzing ? (
            <>
              <svg className="animate-spin h-4 w-4 text-white" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
              </svg>
              <span>Analyzing Evidence Mappings...</span>
            </>
          ) : (
            <span>Run AI Requirement Mapping</span>
          )}
        </button>
      </div>

      {errorMessage && (
        <div className="p-3 bg-rose-50 border border-rose-200 text-rose-700 text-xs rounded-xl font-medium">
          ⚠️ {errorMessage}
        </div>
      )}

      {/* Filter Tabs */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 pb-3">
        {[
          { id: "all", label: `All (${mappings.length})` },
          { id: "Evidenced", label: `Evidenced (${statusCounts.Evidenced})` },
          { id: "Partially Evidenced", label: `Partially Evidenced (${statusCounts["Partially Evidenced"]})` },
          { id: "Needs Validation", label: `Needs Validation (${statusCounts["Needs Validation"]})` },
          { id: "Not Found in Submitted Material", label: `Not Found (${statusCounts["Not Found in Submitted Material"]})` },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveFilter(tab.id)}
            className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors ${
              activeFilter === tab.id
                ? "bg-indigo-600 text-white shadow-xs"
                : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Mapping Cards Grid */}
      {loading ? (
        <p className="text-xs text-slate-500 py-6">Loading requirement evidence mappings...</p>
      ) : mappings.length === 0 ? (
        <div className="p-8 text-center border-2 border-dashed border-slate-200 rounded-xl space-y-3 bg-white">
          <p className="text-sm font-semibold text-slate-700">No Requirement Mappings Executed Yet</p>
          <p className="text-xs text-slate-500">
            Click &ldquo;Run AI Requirement Mapping&rdquo; above to map candidate evidence to job requirements.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filteredMappings.map((link) => {
            const reqObj = jobRequirements.find((r) => r.id === link.job_requirement_id);
            const reqName = reqObj?.name || reqObj?.requirement_text || "Job Requirement";

            return (
              <div
                key={link.id}
                className="bg-white p-5 rounded-xl border border-slate-200 hover:border-indigo-300 shadow-xs transition-all flex flex-col justify-between space-y-4"
              >
                <div className="space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Requirement</span>
                      <h3 className="font-bold text-sm text-slate-900 leading-snug">{reqName}</h3>
                    </div>
                    <div className="flex flex-col items-end gap-1 shrink-0">
                      <span className={`text-[11px] px-2.5 py-0.5 rounded-full font-bold border ${getStatusBadge(link.status)}`}>
                        Resume: {link.status}
                      </span>
                      {link.interview_validation_status && (
                        <span className="text-[10px] px-2 py-0.5 rounded-full font-bold border bg-purple-50 text-purple-700 border-purple-200">
                          Interview: {link.interview_validation_status}
                        </span>
                      )}
                    </div>
                  </div>

                  <p className="text-xs text-slate-600 leading-relaxed font-sans">{link.reasoning}</p>
                </div>

                <div className="flex items-center justify-between pt-2 border-t border-slate-100">
                  <span className="text-[11px] text-slate-400 font-mono">
                    {Math.round(link.confidence * 100)}% Mapping Confidence
                  </span>
                  <button
                    type="button"
                    onClick={() => setSelectedMapping(link)}
                    className="text-xs font-semibold text-indigo-600 hover:text-indigo-800 transition-colors"
                  >
                    Inspect Detail & Probe &rarr;
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Requirement Detail Modal */}
      {selectedMapping && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4 animate-fade-in">
          <div className="w-full max-w-2xl bg-white rounded-2xl shadow-2xl border border-slate-200 p-6 space-y-5 max-h-[90vh] overflow-y-auto">
            <div className="flex items-start justify-between border-b border-slate-100 pb-4">
              <div>
                <span className="text-xs font-bold uppercase tracking-wider text-indigo-600">Requirement Mapping Intelligence</span>
                <h3 className="text-lg font-bold text-slate-900">
                  {jobRequirements.find((r) => r.id === selectedMapping.job_requirement_id)?.name || "Job Requirement"}
                </h3>
              </div>
              <button
                onClick={() => setSelectedMapping(null)}
                className="text-slate-400 hover:text-slate-600 font-bold p-1"
              >
                ✕
              </button>
            </div>

            {/* Status & Reasoning */}
            <div className="space-y-2">
              <div className="flex items-center space-x-3">
                <span className={`text-xs px-3 py-1 rounded-full font-bold border ${getStatusBadge(selectedMapping.status)}`}>
                  {selectedMapping.status}
                </span>
                <span className="text-xs font-mono text-slate-400">
                  {Math.round(selectedMapping.confidence * 100)}% Evaluation Decision Confidence
                </span>
              </div>
              <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-700 leading-relaxed">
                <span className="font-bold text-slate-900 block mb-1">Reasoning Summary:</span>
                {selectedMapping.reasoning}
              </div>
            </div>

            {/* Referenced Supporting Evidence Claims */}
            {selectedMapping.evidence_ids_json && selectedMapping.evidence_ids_json.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                  Referenced Candidate Evidence Claims ({selectedMapping.evidence_ids_json.length})
                </h4>
                <div className="space-y-2">
                  {selectedMapping.evidence_ids_json.map((evId) => {
                    const evObj = candidateEvidences.find((e) => e.id === evId);
                    return (
                      <div key={evId} className="p-3 rounded-lg border border-slate-200 bg-white text-xs space-y-1">
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-slate-900">{evObj?.claim || `Evidence ID: ${evId}`}</span>
                          <span className="text-[10px] text-indigo-600 font-semibold">{evObj?.source_location || "Resume"}</span>
                        </div>
                        {evObj?.source_text && (
                          <p className="text-slate-600 italic font-mono text-[11px] bg-slate-50 p-2 rounded-md">
                            &ldquo;{evObj.source_text}&rdquo;
                          </p>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Missing Aspects */}
            {selectedMapping.missing_aspects_json && selectedMapping.missing_aspects_json.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-xs font-bold uppercase tracking-wider text-amber-700">Missing / Unverified Aspects</h4>
                <ul className="list-disc list-inside text-xs text-slate-700 space-y-1 bg-amber-50/50 p-3 rounded-xl border border-amber-100">
                  {selectedMapping.missing_aspects_json.map((aspect, idx) => (
                    <li key={idx}>{aspect}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Suggested Validation Question */}
            {selectedMapping.validation_question && (
              <div className="p-4 rounded-xl bg-indigo-50 border border-indigo-100 text-xs space-y-1">
                <span className="font-bold text-indigo-900 block">Suggested Recruiter Validation Question:</span>
                <p className="text-indigo-800 italic">&ldquo;{selectedMapping.validation_question}&rdquo;</p>
              </div>
            )}

            <div className="pt-2 text-right">
              <button
                type="button"
                onClick={() => setSelectedMapping(null)}
                className="py-2 px-4 bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold text-xs rounded-lg transition-colors"
              >
                Close Inspection
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
