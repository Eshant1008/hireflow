"use client";

import { useEffect, useState } from "react";
import { EvaluationReport, RequirementEvaluation } from "@/types";
import {
  generateInterviewReport,
  fetchLatestInterviewReport,
  fetchInterviewReports,
  addReportRecruiterNote,
  updateReportRecruiterDecision,
  fetchCandidateInterviewPlan,
} from "@/lib/api-client";

interface ReportViewProps {
  jobId: string;
  candidateId: string;
  candidateName: string;
}

export default function ReportView({
  candidateId,
  candidateName,
}: ReportViewProps) {
  const [report, setReport] = useState<EvaluationReport | null>(null);
  const [allVersions, setAllVersions] = useState<EvaluationReport[]>([]);
  const [interviewId, setInterviewId] = useState<string | null>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [generating, setGenerating] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Recruiter Note Form State
  const [noteText, setNoteText] = useState<string>("");
  const [addingNote, setAddingNote] = useState<boolean>(false);

  // Requirement Detail Drawer State
  const [selectedReq, setSelectedReq] = useState<RequirementEvaluation | null>(null);

  useEffect(() => {
    let active = true;
    fetchCandidateInterviewPlan(candidateId)
      .then(async (plan) => {
        if (!active) return;
        if (plan && plan.id) {
          setInterviewId(plan.id);
          const [latestRep, versions] = await Promise.all([
            fetchLatestInterviewReport(plan.id),
            fetchInterviewReports(plan.id),
          ]);
          if (!active) return;
          setReport(latestRep);
          setAllVersions(versions);
        } else {
          setInterviewId(null);
          setReport(null);
          setAllVersions([]);
        }
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load evaluation report.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [candidateId]);

  const handleGenerateReport = async () => {
    if (!interviewId) return;
    setGenerating(true);
    setError(null);
    try {
      const newReport = await generateInterviewReport(interviewId);
      setReport(newReport);
      const versions = await fetchInterviewReports(interviewId);
      setAllVersions(versions);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to generate evaluation report.");
    } finally {
      setGenerating(false);
    }
  };

  const handleAddNote = async () => {
    if (!report || !noteText.trim()) return;
    setAddingNote(true);
    try {
      const updated = await addReportRecruiterNote(report.id, noteText.trim());
      setReport(updated);
      setAllVersions((prev) => prev.map((v) => (v.id === updated.id ? updated : v)));
      setNoteText("");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to add recruiter note.");
    } finally {
      setAddingNote(false);
    }
  };

  const handleUpdateDecision = async (decision: string) => {
    if (!report) return;
    try {
      const updated = await updateReportRecruiterDecision(report.id, decision);
      setReport(updated);
      setAllVersions((prev) => prev.map((v) => (v.id === updated.id ? updated : v)));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to update recruiter decision.");
    }
  };

  const getStatusBadgeClass = (status: string) => {
    switch (status) {
      case "VALIDATED":
        return "bg-emerald-50 text-emerald-700 border-emerald-200";
      case "PARTIALLY_VALIDATED":
        return "bg-amber-50 text-amber-700 border-amber-200";
      case "NEEDS_VALIDATION":
        return "bg-indigo-50 text-indigo-700 border-indigo-200";
      case "CLARIFICATION_REQUIRED":
        return "bg-rose-50 text-rose-700 border-rose-200 font-bold";
      case "UNRESOLVED":
        return "bg-purple-50 text-purple-700 border-purple-200";
      case "NOT_EVALUATED":
      default:
        return "bg-slate-100 text-slate-600 border-slate-200";
    }
  };

  if (loading) {
    return (
      <div className="bg-white p-12 rounded-xl border border-slate-200 text-center space-y-4">
        <div className="inline-block w-8 h-8 border-4 border-indigo-600 border-t-transparent rounded-full animate-spin" />
        <p className="text-sm font-medium text-slate-600">Loading evaluation report for {candidateName}...</p>
      </div>
    );
  }

  const repDetails = report?.report_json;

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-3">
            <h2 className="text-xl font-bold text-slate-900">
              Standardized Candidate Evaluation Report: {candidateName}
            </h2>
            {report && (
              <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-indigo-50 text-indigo-700 border border-indigo-200">
                Version {report.version} Active
              </span>
            )}
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Standardized, evidence-grounded evaluation summary • Traceable to resume & interview evidence provenance.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 shrink-0">
          {allVersions.length > 1 && (
            <div className="flex items-center space-x-2 text-xs font-semibold text-slate-700">
              <span>Report Version:</span>
              <select
                value={report?.id || ""}
                onChange={(e) => {
                  const found = allVersions.find((v) => v.id === e.target.value);
                  if (found) setReport(found);
                }}
                className="border border-slate-300 rounded px-2 py-1 bg-white text-slate-900"
              >
                {allVersions.map((v) => (
                  <option key={v.id} value={v.id}>
                    v{v.version} ({new Date(v.created_at).toLocaleDateString()})
                  </option>
                ))}
              </select>
            </div>
          )}

          <button
            type="button"
            onClick={handleGenerateReport}
            disabled={generating || !interviewId}
            className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 disabled:bg-slate-300 text-white text-xs font-bold rounded-lg transition-colors shadow-xs flex items-center space-x-2"
          >
            {generating ? (
              <>
                <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                <span>Synthesizing Report...</span>
              </>
            ) : (
              <span>{report ? "Regenerate Report" : "Generate Standardized Report"}</span>
            )}
          </button>
        </div>
      </div>

      {error && (
        <div className="p-4 bg-rose-50 border border-rose-200 rounded-lg text-xs font-medium text-rose-800">
          {error}
        </div>
      )}

      {/* Empty State when no report exists */}
      {!report && !generating && (
        <div className="bg-slate-50 p-12 rounded-xl border border-dashed border-slate-300 text-center space-y-4">
          <div className="w-12 h-12 bg-indigo-50 border border-indigo-200 text-indigo-600 rounded-full flex items-center justify-center mx-auto text-xl">
            📊
          </div>
          <div className="max-w-md mx-auto space-y-1">
            <h3 className="text-base font-bold text-slate-900">No Standardized Report Generated</h3>
            <p className="text-xs text-slate-600">
              {interviewId
                ? `Click "Generate Standardized Report" to synthesize ${candidateName}'s resume evidence, interview answers, and requirement coverage.`
                : "An active interview plan is required to generate an evaluation report."}
            </p>
          </div>
          {interviewId && (
            <button
              type="button"
              onClick={handleGenerateReport}
              className="px-5 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold rounded-lg transition-colors shadow-xs"
            >
              Generate Standardized Report
            </button>
          )}
        </div>
      )}

      {/* Active Report Dashboard */}
      {report && (
        <div className="space-y-6">
          {/* Executive Summary Card */}
          <div className="bg-gradient-to-r from-slate-900 to-indigo-950 text-white p-6 rounded-xl space-y-2 shadow-xs">
            <h3 className="text-xs font-bold uppercase tracking-wider text-indigo-300">
              Executive Evidence Summary
            </h3>
            <p className="text-xs text-slate-200 leading-relaxed font-medium">
              {repDetails?.executive_summary || report.executive_summary}
            </p>
            <div className="flex flex-wrap gap-4 pt-3 border-t border-slate-800 text-[11px] text-slate-300 font-semibold">
              <span className="text-emerald-400">Validated: {repDetails?.validated_areas?.length || 0}</span>
              <span className="text-amber-300">Partially Validated: {repDetails?.partially_validated_areas?.length || 0}</span>
              <span className="text-indigo-300">Needs Validation: {repDetails?.needs_validation_areas?.length || 0}</span>
              <span className="text-slate-400">Not Evaluated: {repDetails?.not_evaluated_areas?.length || 0}</span>
            </div>
          </div>

          {/* Requirement Coverage Matrix Table */}
          <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-slate-900">Requirement Coverage & Evidence Mapping</h3>
                <p className="text-xs text-slate-500">Click any requirement row to open the complete evidence provenance graph.</p>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-slate-700 font-bold uppercase tracking-wider text-[11px]">
                    <th className="p-3">Requirement</th>
                    <th className="p-3">Priority</th>
                    <th className="p-3">Status</th>
                    <th className="p-3">Evidence Summary</th>
                    <th className="p-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {repDetails?.requirement_evaluations?.map((req) => (
                    <tr
                      key={req.requirement_id}
                      onClick={() => setSelectedReq(req)}
                      className="hover:bg-indigo-50/50 cursor-pointer transition-colors"
                    >
                      <td className="p-3 font-bold text-slate-900">{req.requirement_name}</td>
                      <td className="p-3">
                        <span className="px-2 py-0.5 rounded text-[11px] font-semibold bg-slate-100 text-slate-700 uppercase">
                          {req.priority || "must_have"}
                        </span>
                      </td>
                      <td className="p-3">
                        <span className={`px-2.5 py-0.5 rounded border text-[11px] font-bold uppercase tracking-wider ${getStatusBadgeClass(req.status)}`}>
                          {req.status}
                        </span>
                      </td>
                      <td className="p-3 text-slate-600 font-medium max-w-md truncate">
                        {req.evidence_summary || req.interview_validation}
                      </td>
                      <td className="p-3 text-right">
                        <span className="text-indigo-600 hover:text-indigo-800 font-bold text-[11px]">
                          Inspect Provenance →
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Grid Layout: Interview Summary & Unanswered Areas */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Interview Summary Card */}
            <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-xs space-y-3">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700 border-b border-slate-100 pb-2">
                Interview Discussion Summary
              </h3>
              <p className="text-xs text-slate-700 leading-relaxed font-medium">
                {repDetails?.interview_summary || "Structured interview summary."}
              </p>
            </div>

            {/* Unanswered Evaluation Areas Card */}
            <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-xs space-y-3">
              <h3 className="text-xs font-bold uppercase tracking-wider text-amber-800 border-b border-amber-100 pb-2 flex items-center justify-between">
                <span>Unanswered Evaluation Areas</span>
                <span className="bg-amber-100 text-amber-900 px-2 py-0.5 rounded text-[10px]">
                  {repDetails?.unanswered_evaluation_areas?.length || 0} Areas
                </span>
              </h3>

              {repDetails?.unanswered_evaluation_areas && repDetails.unanswered_evaluation_areas.length > 0 ? (
                <div className="space-y-3">
                  {repDetails.unanswered_evaluation_areas.map((u, i) => (
                    <div key={i} className="bg-amber-50/60 p-3 rounded-lg border border-amber-200 space-y-1 text-xs">
                      <span className="font-bold text-amber-950 block">{u.requirement_name}</span>
                      <p className="text-amber-900 text-[11px] font-medium">{u.reason}</p>
                      <div className="text-[11px] text-slate-700 pt-1 border-t border-amber-200/50">
                        <span className="font-semibold text-slate-900">Recommended Validation: </span>
                        <span>{u.recommended_validation_method}</span>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-500 italic">All target requirements were evaluated during the interview.</p>
              )}
            </div>
          </div>

          {/* Clarifications & Contradictions */}
          {repDetails?.contradictions && repDetails.contradictions.length > 0 && (
            <div className="bg-rose-50 p-5 rounded-xl border border-rose-200 space-y-3">
              <h3 className="text-xs font-bold uppercase tracking-wider text-rose-900">
                ⚠️ Clarifications & Contradictions Detected
              </h3>
              <div className="space-y-2">
                {repDetails.contradictions.map((c, i) => (
                  <div key={i} className="bg-white p-3.5 rounded-lg border border-rose-200 text-xs space-y-1">
                    <p className="font-bold text-rose-950">{c.description}</p>
                    <p className="text-slate-700 text-[11px] font-medium">
                      <span className="font-semibold text-slate-900">Neutral Clarification Question: </span>
                      {c.clarification_question}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Recruiter Notes Section */}
          <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs space-y-4">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700 border-b border-slate-100 pb-2">
              Recruiter Notes & Observations (Separate from AI Analysis)
            </h3>

            {report.recruiter_notes_json && report.recruiter_notes_json.length > 0 && (
              <div className="space-y-2">
                {report.recruiter_notes_json.map((n, i) => (
                  <div key={i} className="bg-slate-50 p-3 rounded-lg border border-slate-200 text-xs">
                    <div className="flex justify-between items-center text-[10px] text-slate-500 font-semibold mb-1">
                      <span className="uppercase text-indigo-700 font-bold">{n.author_type} Note</span>
                      <span>{new Date(n.created_at).toLocaleString()}</span>
                    </div>
                    <p className="text-slate-800 font-medium">{n.note}</p>
                  </div>
                ))}
              </div>
            )}

            <div className="flex gap-2">
              <input
                type="text"
                value={noteText}
                onChange={(e) => setNoteText(e.target.value)}
                placeholder="Add recruiter observation note..."
                className="flex-1 border border-slate-300 rounded-lg p-2 text-xs text-slate-900 bg-white"
              />
              <button
                type="button"
                onClick={handleAddNote}
                disabled={addingNote || !noteText.trim()}
                className="px-4 py-2 bg-slate-800 hover:bg-slate-900 text-white rounded-lg text-xs font-bold disabled:bg-slate-300"
              >
                {addingNote ? "Adding..." : "Add Note"}
              </button>
            </div>
          </div>

          {/* Human Recruiter Decision Selector */}
          <div className="bg-indigo-50/60 p-6 rounded-xl border border-indigo-200 shadow-xs space-y-3">
            <div>
              <h3 className="text-xs font-bold uppercase tracking-wider text-indigo-950">
                Human Recruiter Decision (Recruiter Controlled)
              </h3>
              <p className="text-xs text-indigo-900">
                The final decision rests strictly with the hiring team. Current Status:{" "}
                <span className="font-bold underline">{report.recruiter_decision || "NOT_DECIDED"}</span>
              </p>
            </div>

            <div className="flex flex-wrap gap-2 pt-2">
              {[
                { label: "Proceed to Offer / Next Round", value: "PROCEED", class: "bg-emerald-600 text-white" },
                { label: "Hold / Under Review", value: "HOLD", class: "bg-amber-600 text-white" },
                { label: "Do Not Proceed", value: "DO_NOT_PROCEED", class: "bg-rose-600 text-white" },
                { label: "Request Additional Validation", value: "REQUEST_ADDITIONAL_VALIDATION", class: "bg-indigo-600 text-white" },
              ].map((item) => (
                <button
                  key={item.value}
                  type="button"
                  onClick={() => handleUpdateDecision(item.value)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all shadow-xs ${
                    report.recruiter_decision === item.value
                      ? `${item.class} ring-2 ring-indigo-900`
                      : "bg-white text-slate-700 border border-slate-300 hover:bg-slate-50"
                  }`}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Requirement Detail Drawer */}
      {selectedReq && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs flex justify-end z-50">
          <div className="w-full max-w-lg bg-white h-full shadow-2xl p-6 overflow-y-auto space-y-6">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <div>
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500">Evidence Provenance Graph</span>
                <h3 className="text-base font-bold text-slate-900">{selectedReq.requirement_name}</h3>
              </div>
              <button
                type="button"
                onClick={() => setSelectedReq(null)}
                className="text-slate-400 hover:text-slate-600 text-lg font-bold"
              >
                ✕
              </button>
            </div>

            <div className="space-y-4 text-xs">
              <div className="bg-slate-50 p-3 rounded-lg border border-slate-200">
                <span className="font-bold text-slate-700 block mb-1">Coverage Status:</span>
                <span className={`px-2.5 py-0.5 rounded border font-bold text-[11px] ${getStatusBadgeClass(selectedReq.status)}`}>
                  {selectedReq.status}
                </span>
              </div>

              <div>
                <span className="font-bold text-slate-800 block mb-1">Requirement Summary:</span>
                <p className="text-slate-700 bg-slate-50 p-3 rounded border border-slate-200 font-medium">
                  {selectedReq.evidence_summary}
                </p>
              </div>

              <div>
                <span className="font-bold text-slate-800 block mb-1">Interview Validation Details:</span>
                <p className="text-slate-700 bg-indigo-50/50 p-3 rounded border border-indigo-100 font-medium">
                  {selectedReq.interview_validation}
                </p>
              </div>

              {selectedReq.recommended_validation_method && (
                <div>
                  <span className="font-bold text-amber-900 block mb-1">Recommended Recruiter Probe:</span>
                  <p className="text-amber-900 bg-amber-50 p-3 rounded border border-amber-200 font-medium">
                    {selectedReq.recommended_validation_method}
                  </p>
                </div>
              )}
            </div>

            <div className="pt-4 border-t border-slate-200 flex justify-end">
              <button
                type="button"
                onClick={() => setSelectedReq(null)}
                className="px-4 py-2 bg-slate-800 hover:bg-slate-900 text-white rounded-lg text-xs font-bold"
              >
                Close Provenance Drawer
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
