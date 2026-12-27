"use client";

import { useEffect, useState } from "react";
import { CandidateEvidenceChain } from "@/types";
import { fetchCandidateEvidenceChain } from "@/lib/api-client";

interface EvidenceChainViewProps {
  candidateId: string;
  candidateName: string;
}

export default function EvidenceChainView({
  candidateId,
  candidateName,
}: EvidenceChainViewProps) {
  const [chain, setChain] = useState<CandidateEvidenceChain | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [activeFilter, setActiveFilter] = useState<string>("ALL");

  useEffect(() => {
    let active = true;
    fetchCandidateEvidenceChain(candidateId)
      .then((data) => {
        if (active) {
          setChain(data);
          setError(null);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load evidence chain.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [candidateId]);

  const getStatusBadgeClass = (status: string) => {
    switch (status) {
      case "Evidenced":
      case "VALIDATED":
        return "bg-emerald-50 text-emerald-700 border-emerald-200";
      case "Partially Evidenced":
      case "PARTIALLY_VALIDATED":
        return "bg-amber-50 text-amber-700 border-amber-200";
      case "Needs Validation":
      case "NEEDS_VALIDATION":
        return "bg-indigo-50 text-indigo-700 border-indigo-200";
      case "CLARIFICATION_REQUIRED":
        return "bg-rose-50 text-rose-700 border-rose-200 font-bold";
      case "NOT_EVALUATED":
      case "Not Found in Submitted Material":
      default:
        return "bg-slate-100 text-slate-600 border-slate-200";
    }
  };

  if (loading) {
    return (
      <div className="bg-white p-12 rounded-xl border border-slate-200 text-center space-y-4">
        <div className="inline-block w-8 h-8 border-4 border-indigo-600 border-t-transparent rounded-full animate-spin" />
        <p className="text-sm font-medium text-slate-600">Loading evidence provenance graph for {candidateName}...</p>
      </div>
    );
  }

  const filteredTraces = (chain?.requirement_traces || []).filter((tr) => {
    if (activeFilter === "ALL") return true;
    const statusNorm = tr.coverage_status.toUpperCase().replace(/[\s-]+/g, "_");
    return statusNorm === activeFilter;
  });

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900">
            Evidence Graph & Traceability: {candidateName}
          </h2>
          <p className="text-xs text-slate-500 mt-1">
            Complete provenance graph linking Job Requirements → Resume Evidence → Questions → Answers → Coverage.
          </p>
        </div>

        {/* Filter Pills */}
        <div className="flex flex-wrap gap-2 text-xs">
          {["ALL", "VALIDATED", "PARTIALLY_VALIDATED", "CLARIFICATION_REQUIRED", "NEEDS_VALIDATION", "NOT_EVALUATED"].map((f) => (
            <button
              key={f}
              type="button"
              onClick={() => setActiveFilter(f)}
              className={`px-3 py-1.5 rounded-lg font-bold transition-colors ${
                activeFilter === f
                  ? "bg-indigo-600 text-white shadow-xs"
                  : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
              }`}
            >
              {f.replace("_", " ")}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="p-4 bg-rose-50 border border-rose-200 rounded-lg text-xs font-medium text-rose-800">
          {error}
        </div>
      )}

      {/* Requirement Traces List */}
      <div className="space-y-6">
        {filteredTraces.map((tr) => (
          <div
            key={tr.requirement.id}
            className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs space-y-4 hover:border-slate-300 transition-colors"
          >
            {/* Top Requirement Bar */}
            <div className="flex flex-wrap items-center justify-between border-b border-slate-100 pb-3 gap-2">
              <div className="flex items-center space-x-3">
                <span className="w-2.5 h-2.5 rounded-full bg-indigo-600" />
                <h3 className="text-base font-bold text-slate-900">{tr.requirement.name}</h3>
                <span className="px-2 py-0.5 rounded text-[11px] font-semibold bg-slate-100 text-slate-700 uppercase">
                  {tr.requirement.importance}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {tr.resume_evidence_status && (
                  <span className={`px-2.5 py-1 rounded border text-[11px] font-bold uppercase tracking-wider ${getStatusBadgeClass(tr.resume_evidence_status)}`}>
                    Resume: {tr.resume_evidence_status}
                  </span>
                )}
                <span className={`px-3 py-1 rounded border text-xs font-bold uppercase tracking-wider ${getStatusBadgeClass(tr.coverage_status)}`}>
                  Coverage: {tr.coverage_status}
                </span>
              </div>
            </div>

            {/* Evidence Chain Vertical Timeline */}
            <div className="relative pl-6 border-l-2 border-indigo-100 space-y-6 my-2 text-xs">
              {/* Node 1: Resume Evidence */}
              <div className="relative">
                <div className="absolute -left-[31px] top-0 w-4 h-4 rounded-full bg-indigo-600 border-2 border-white ring-2 ring-indigo-100" />
                <div className="bg-slate-50 p-3.5 rounded-lg border border-slate-200 space-y-2">
                  <span className="font-bold text-slate-700 uppercase tracking-wider text-[10px] block">
                    📄 STEP 1: RESUME EVIDENCE
                  </span>
                  {tr.resume_evidence.length > 0 ? (
                    tr.resume_evidence.map((rev) => (
                      <div key={rev.evidence_id} className="space-y-1">
                        <p className="font-semibold text-slate-900">&quot;{rev.claim}&quot;</p>
                        <p className="text-[11px] text-slate-500 italic">Source text: &quot;{rev.source_text}&quot; ({rev.source_location})</p>
                      </div>
                    ))
                  ) : (
                    <p className="text-slate-500 italic">No resume evidence quote found for this requirement.</p>
                  )}
                  <p className="text-[11px] text-slate-600 pt-1 border-t border-slate-200/60 font-medium">
                    <span className="font-semibold text-slate-800">Mapping Reasoning: </span>
                    {tr.mapping_reasoning}
                  </p>
                </div>
              </div>

              {/* Node 2: Interview Questions & Answers */}
              <div className="relative">
                <div className="absolute -left-[31px] top-0 w-4 h-4 rounded-full bg-purple-600 border-2 border-white ring-2 ring-purple-100" />
                <div className="bg-purple-50/50 p-3.5 rounded-lg border border-purple-100 space-y-3">
                  <span className="font-bold text-purple-900 uppercase tracking-wider text-[10px] block">
                    🎙️ STEP 2: INTERVIEW QUESTION & CANDIDATE ANSWER
                  </span>
                  {tr.interview_questions.length > 0 ? (
                    tr.interview_questions.map((q) => (
                      <div key={q.question_id} className="space-y-2 bg-white p-3 rounded-lg border border-purple-200">
                        <div>
                          <span className="font-bold text-slate-900">Q: {q.question_text}</span>
                          {q.purpose && <p className="text-[11px] text-slate-500">Purpose: {q.purpose}</p>}
                        </div>
                        {q.answers.length > 0 ? (
                          q.answers.map((ans) => (
                            <div key={ans.answer_id} className="bg-slate-50 p-2.5 rounded border border-slate-200 space-y-1">
                              <span className="font-semibold text-slate-800 block">Candidate Answer:</span>
                              <p className="text-slate-700 italic">&quot;{ans.raw_transcript}&quot;</p>
                            </div>
                          ))
                        ) : (
                          <span className="text-[11px] text-amber-700 font-semibold italic">Answer pending / Question asked.</span>
                        )}
                      </div>
                    ))
                  ) : (
                    <p className="text-slate-500 italic">No interview questions asked for this requirement yet.</p>
                  )}
                </div>
              </div>

              {/* Node 3: Interview Evidence & Final Coverage */}
              <div className="relative">
                <div className="absolute -left-[31px] top-0 w-4 h-4 rounded-full bg-emerald-600 border-2 border-white ring-2 ring-emerald-100" />
                <div className="bg-emerald-50/50 p-3.5 rounded-lg border border-emerald-200 space-y-2">
                  <span className="font-bold text-emerald-950 uppercase tracking-wider text-[10px] block">
                    ✅ STEP 3: INTERVIEW EVIDENCE & FINAL COVERAGE STATE
                  </span>
                  {tr.interview_evidence.length > 0 ? (
                    tr.interview_evidence.map((iev) => (
                      <div key={iev.evidence_id} className="bg-white p-2.5 rounded border border-emerald-200">
                        <p className="font-semibold text-emerald-950">&quot;{iev.claim}&quot;</p>
                        <p className="text-[11px] text-emerald-800">Source: {iev.source_location}</p>
                      </div>
                    ))
                  ) : (
                    <p className="text-slate-600 font-medium">Interview evidence state evaluated based on answer transcript.</p>
                  )}
                  <div className="pt-2 flex items-center justify-between border-t border-emerald-200/80">
                    <span className="font-bold text-slate-900">Final Coverage State:</span>
                    <span className={`px-3 py-1 rounded border text-xs font-bold uppercase tracking-wider ${getStatusBadgeClass(tr.coverage_status)}`}>
                      {tr.coverage_status}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
