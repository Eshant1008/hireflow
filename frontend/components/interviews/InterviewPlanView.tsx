"use client";

import { useEffect, useState } from "react";
import { InterviewPlan, InterviewQuestion } from "@/types";
import {
  fetchCandidateInterviewPlan,
  generateInterviewPlan,
  updateInterviewQuestion,
  deleteInterviewQuestion,
  addCustomInterviewQuestion,
  regenerateInterviewQuestion,
  regenerateFullInterviewPlan,
} from "@/lib/api-client";
import InterviewWorkspaceView from "./InterviewWorkspaceView";

interface InterviewPlanViewProps {
  jobId: string;
  candidateId: string;
  candidateName: string;
}

export default function InterviewPlanView({
  jobId,
  candidateId,
  candidateName,
}: InterviewPlanViewProps) {
  const [viewMode, setViewMode] = useState<"plan" | "workspace">("plan");
  const [interview, setInterview] = useState<InterviewPlan | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [generating, setGenerating] = useState<boolean>(false);
  const [plannedDuration, setPlannedDuration] = useState<number>(45);
  const [error, setError] = useState<string | null>(null);

  // Edit state
  const [editingQuestionId, setEditingQuestionId] = useState<string | null>(null);
  const [editForm, setEditForm] = useState<{ question_text: string; purpose: string }>({
    question_text: "",
    purpose: "",
  });

  // Regenerate single state
  const [regenQuestionId, setRegenQuestionId] = useState<string | null>(null);
  const [customPrompt, setCustomPrompt] = useState<string>("");
  const [isRegeneratingSingle, setIsRegeneratingSingle] = useState<boolean>(false);

  // Add custom state
  const [isAddingCustom, setIsAddingCustom] = useState<boolean>(false);
  const [customForm, setCustomForm] = useState<{ question_text: string; purpose: string; priority: string }>({
    question_text: "",
    purpose: "",
    priority: "HIGH",
  });

  // Explainability drawer toggle
  const [expandedExplainId, setExpandedExplainId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchCandidateInterviewPlan(candidateId)
      .then((plan) => {
        if (active) {
          setInterview(plan);
          setError(null);
          if (plan?.planned_duration) setPlannedDuration(plan.planned_duration);
        }
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load interview plan");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [candidateId]);

  const handleGeneratePlan = async () => {
    setGenerating(true);
    setError(null);
    try {
      let plan: InterviewPlan;
      if (interview) {
        plan = await regenerateFullInterviewPlan(interview.id, plannedDuration);
      } else {
        plan = await generateInterviewPlan(jobId, candidateId, plannedDuration);
      }
      setInterview(plan);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to generate interview plan");
    } finally {
      setGenerating(false);
    }
  };

  const handleStartEdit = (q: InterviewQuestion) => {
    setEditingQuestionId(q.id);
    setEditForm({
      question_text: q.question_text,
      purpose: q.purpose || "",
    });
  };

  const handleSaveEdit = async (questionId: string) => {
    if (!interview) return;
    try {
      const updated = await updateInterviewQuestion(interview.id, questionId, {
        question_text: editForm.question_text,
        purpose: editForm.purpose,
      });
      setInterview((prev) =>
        prev
          ? {
              ...prev,
              questions: prev.questions.map((q) => (q.id === questionId ? updated : q)),
            }
          : null
      );
      setEditingQuestionId(null);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to update question");
    }
  };

  const handleDelete = async (questionId: string) => {
    if (!interview) return;
    try {
      await deleteInterviewQuestion(interview.id, questionId);
      setInterview((prev) =>
        prev
          ? {
              ...prev,
              questions: prev.questions.filter((q) => q.id !== questionId),
            }
          : null
      );
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to delete question");
    }
  };

  const handleAddCustom = async () => {
    if (!interview || !customForm.question_text.trim()) return;
    try {
      const newQ = await addCustomInterviewQuestion(interview.id, {
        question_text: customForm.question_text.trim(),
        purpose: customForm.purpose.trim() || undefined,
        priority: customForm.priority,
      });
      setInterview((prev) =>
        prev
          ? {
              ...prev,
              questions: [...prev.questions, newQ],
            }
          : null
      );
      setIsAddingCustom(false);
      setCustomForm({ question_text: "", purpose: "", priority: "HIGH" });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to add custom question");
    }
  };

  const handleRegenerateSingle = async () => {
    if (!interview || !regenQuestionId) return;
    setIsRegeneratingSingle(true);
    try {
      const updated = await regenerateInterviewQuestion(interview.id, regenQuestionId, customPrompt.trim() || undefined);
      setInterview((prev) =>
        prev
          ? {
              ...prev,
              questions: prev.questions.map((q) => (q.id === regenQuestionId ? updated : q)),
            }
          : null
      );
      setRegenQuestionId(null);
      setCustomPrompt("");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to regenerate question");
    } finally {
      setIsRegeneratingSingle(false);
    }
  };

  const getPriorityBadgeClass = (priority?: string) => {
    switch (priority?.toUpperCase()) {
      case "HIGH":
        return "bg-rose-50 text-rose-700 border-rose-200 font-bold";
      case "MEDIUM":
        return "bg-amber-50 text-amber-700 border-amber-200 font-semibold";
      case "LOW":
        return "bg-slate-100 text-slate-700 border-slate-200 font-medium";
      default:
        return "bg-slate-100 text-slate-600 border-slate-200";
    }
  };

  const getCoverageBadgeClass = (status?: string) => {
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

  if (loading) {
    return (
      <div className="bg-white p-12 rounded-xl border border-slate-200 text-center space-y-4">
        <div className="inline-block w-8 h-8 border-4 border-indigo-600 border-t-transparent rounded-full animate-spin" />
        <p className="text-sm font-medium text-slate-600">Loading interview intelligence plan for {candidateName}...</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header Controls */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-3">
            <h2 className="text-xl font-bold text-slate-900">
              Interview Intelligence Plan: {candidateName}
            </h2>
            {interview && (
              <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                Plan Active ({interview.questions.length} questions)
              </span>
            )}
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Personalized, evidence-grounded interview questions prioritized by gap validation and architectural depth.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 shrink-0">
          <div className="flex items-center space-x-2 bg-slate-50 border border-slate-200 rounded-lg p-1.5 text-xs font-medium text-slate-700">
            <span>Planned Duration:</span>
            <select
              value={plannedDuration}
              onChange={(e) => setPlannedDuration(Number(e.target.value))}
              disabled={generating}
              className="bg-white border border-slate-300 rounded px-2 py-1 text-slate-900 font-semibold focus:outline-hidden"
            >
              <option value={30}>30 mins (~5-6 Qs)</option>
              <option value={45}>45 mins (~7-9 Qs)</option>
              <option value={60}>60 mins (~10-12 Qs)</option>
            </select>
          </div>

          <button
            type="button"
            onClick={handleGeneratePlan}
            disabled={generating}
            className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 disabled:bg-indigo-300 text-white text-xs font-bold rounded-lg transition-colors shadow-xs flex items-center space-x-2"
          >
            {generating ? (
              <>
                <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                <span>Generating with Gemini...</span>
              </>
            ) : (
              <span>{interview ? "Regenerate Full Plan" : "Generate Interview Plan"}</span>
            )}
          </button>
        </div>
      </div>

      {/* View Mode Sub-tabs */}
      <div className="flex border-b border-slate-200 space-x-2">
        <button
          type="button"
          onClick={() => setViewMode("plan")}
          className={`py-2 px-4 text-xs font-bold border-b-2 transition-colors ${
            viewMode === "plan"
              ? "border-indigo-600 text-indigo-600"
              : "border-transparent text-slate-500 hover:text-slate-700"
          }`}
        >
          📋 Questions & Plan Overview
        </button>
        <button
          type="button"
          onClick={() => setViewMode("workspace")}
          className={`py-2 px-4 text-xs font-bold border-b-2 transition-colors ${
            viewMode === "workspace"
              ? "border-indigo-600 text-indigo-600"
              : "border-transparent text-slate-500 hover:text-slate-700"
          }`}
        >
          🎙️ Live Interview Workspace & Adaptive Follow-up
        </button>
      </div>

      {viewMode === "workspace" ? (
        <InterviewWorkspaceView
          jobId={jobId}
          candidateId={candidateId}
          candidateName={candidateName}
        />
      ) : (
        <>
          {error && (
            <div className="p-4 bg-rose-50 border border-rose-200 rounded-lg text-xs font-medium text-rose-800">
              {error}
            </div>
          )}

      {/* Empty State when no plan exists */}
      {!interview && !generating && (
        <div className="bg-slate-50 p-12 rounded-xl border border-dashed border-slate-300 text-center space-y-4">
          <div className="w-12 h-12 bg-indigo-50 border border-indigo-200 text-indigo-600 rounded-full flex items-center justify-center mx-auto text-xl">
            📋
          </div>
          <div className="max-w-md mx-auto space-y-1">
            <h3 className="text-base font-bold text-slate-900">No Interview Plan Generated Yet</h3>
            <p className="text-xs text-slate-600">
              Click &quot;Generate Interview Plan&quot; to invoke Gemini. HireFlow will analyze {candidateName}&apos;s evidence coverage matrix and create a tailored, evidence-grounded question list.
            </p>
          </div>
          <button
            type="button"
            onClick={handleGeneratePlan}
            className="px-5 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold rounded-lg transition-colors shadow-xs"
          >
            Generate Personalized Interview Plan
          </button>
        </div>
      )}

      {/* Active Plan Content */}
      {interview && (
        <div className="space-y-6">
          {/* Focus Summary Card */}
          {interview.focus_summary && (
            <div className="bg-gradient-to-r from-indigo-50 to-purple-50 border border-indigo-100 p-5 rounded-xl space-y-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-indigo-900">
                Strategy Focus & Priority Summary
              </h3>
              <p className="text-xs text-indigo-950 leading-relaxed font-medium">
                {interview.focus_summary}
              </p>
              <div className="flex flex-wrap gap-4 pt-2 text-[11px] text-slate-600 font-semibold border-t border-indigo-100">
                <span>Total Questions: {interview.questions.length}</span>
                <span className="text-rose-700">
                  HIGH Priority Gaps: {interview.questions.filter((q) => q.priority === "HIGH").length}
                </span>
                <span className="text-amber-700">
                  MEDIUM Deep Dives: {interview.questions.filter((q) => q.priority === "MEDIUM").length}
                </span>
                <span className="text-slate-600">
                  LOW Clarifications: {interview.questions.filter((q) => q.priority === "LOW").length}
                </span>
              </div>
            </div>
          )}

          {/* Add Custom Question Action Bar */}
          <div className="flex justify-between items-center">
            <h3 className="text-sm font-bold text-slate-900">
              Interview Questions ({interview.questions.length})
            </h3>
            <button
              type="button"
              onClick={() => setIsAddingCustom(true)}
              className="px-3 py-1.5 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-semibold rounded-lg transition-colors flex items-center space-x-1"
            >
              <span>+ Add Custom Question</span>
            </button>
          </div>

          {/* Custom Question Dialog Form */}
          {isAddingCustom && (
            <div className="bg-white p-5 rounded-xl border border-indigo-200 shadow-sm space-y-4">
              <h4 className="text-xs font-bold text-indigo-900 uppercase">Add Custom Recruiter Question</h4>
              <div className="space-y-3 text-xs">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Question Text</label>
                  <textarea
                    rows={2}
                    value={customForm.question_text}
                    onChange={(e) => setCustomForm({ ...customForm, question_text: e.target.value })}
                    placeholder="e.g. Can you describe a project where you optimized SQL query execution plan?"
                    className="w-full border border-slate-300 rounded-lg p-2 text-slate-900 font-medium focus:outline-indigo-500"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Recruiter Purpose / Signals to look for</label>
                  <input
                    type="text"
                    value={customForm.purpose}
                    onChange={(e) => setCustomForm({ ...customForm, purpose: e.target.value })}
                    placeholder="e.g. Look for EXPLAIN ANALYZE index usage and CTE performance understanding."
                    className="w-full border border-slate-300 rounded-lg p-2 text-slate-900 font-medium focus:outline-indigo-500"
                  />
                </div>
                <div className="flex items-center space-x-4">
                  <label className="font-semibold text-slate-700">Priority:</label>
                  <select
                    value={customForm.priority}
                    onChange={(e) => setCustomForm({ ...customForm, priority: e.target.value })}
                    className="border border-slate-300 rounded p-1 font-semibold text-slate-800"
                  >
                    <option value="HIGH">HIGH Priority</option>
                    <option value="MEDIUM">MEDIUM Priority</option>
                    <option value="LOW">LOW Priority</option>
                  </select>
                </div>
              </div>
              <div className="flex justify-end space-x-2">
                <button
                  type="button"
                  onClick={() => setIsAddingCustom(false)}
                  className="px-3 py-1.5 border border-slate-300 rounded text-xs font-semibold text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleAddCustom}
                  className="px-4 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded text-xs font-bold"
                >
                  Add Question
                </button>
              </div>
            </div>
          )}

          {/* Regenerate Single Question Prompt Modal */}
          {regenQuestionId && (
            <div className="bg-amber-50 p-5 rounded-xl border border-amber-200 space-y-3">
              <h4 className="text-xs font-bold text-amber-900 uppercase">Regenerate Question with Gemini</h4>
              <p className="text-xs text-amber-800">
                Optional: Enter specific recruiter instructions to guide the AI regeneration (e.g. &quot;Focus more on system scalability&quot;).
              </p>
              <input
                type="text"
                value={customPrompt}
                onChange={(e) => setCustomPrompt(e.target.value)}
                placeholder="Optional customization prompt..."
                className="w-full border border-amber-300 rounded-lg p-2 text-xs text-slate-900 bg-white"
              />
              <div className="flex justify-end space-x-2">
                <button
                  type="button"
                  onClick={() => setRegenQuestionId(null)}
                  className="px-3 py-1.5 border border-slate-300 bg-white rounded text-xs font-semibold text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleRegenerateSingle}
                  disabled={isRegeneratingSingle}
                  className="px-4 py-1.5 bg-amber-600 hover:bg-amber-700 text-white rounded text-xs font-bold flex items-center space-x-2"
                >
                  {isRegeneratingSingle ? (
                    <>
                      <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                      <span>Regenerating...</span>
                    </>
                  ) : (
                    <span>Regenerate Question</span>
                  )}
                </button>
              </div>
            </div>
          )}

          {/* Questions List */}
          <div className="space-y-4">
            {interview.questions.map((q, idx) => {
              const isEditing = editingQuestionId === q.id;
              const isExplainExpanded = expandedExplainId === q.id;

              return (
                <div
                  key={q.id}
                  className="bg-white p-5 rounded-xl border border-slate-200 shadow-xs hover:border-slate-300 transition-colors space-y-4"
                >
                  {/* Top Badges Bar */}
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold text-xs text-slate-800 bg-slate-100 px-2 py-0.5 rounded">
                        Q{idx + 1}
                      </span>
                      <span className={`text-[11px] px-2.5 py-0.5 rounded border uppercase tracking-wider ${getPriorityBadgeClass(q.priority)}`}>
                        {q.priority || "HIGH"} Priority
                      </span>
                      {q.coverage_state_at_generation && (
                        <span className={`text-[11px] px-2 py-0.5 rounded border font-semibold ${getCoverageBadgeClass(q.coverage_state_at_generation)}`}>
                          State: {q.coverage_state_at_generation}
                        </span>
                      )}
                      {q.question_type && (
                        <span className="text-[11px] px-2 py-0.5 rounded bg-slate-50 text-slate-600 border border-slate-200 font-medium">
                          {q.question_type.replace("_", " ")}
                        </span>
                      )}
                    </div>

                    <div className="flex items-center space-x-2 text-[11px]">
                      {q.recruiter_modified ? (
                        <span className="text-amber-700 bg-amber-50 px-2 py-0.5 rounded border border-amber-200 font-semibold">
                          ✏️ Recruiter Modified
                        </span>
                      ) : (
                        <span className="text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded border border-indigo-200 font-semibold">
                          ✨ AI Generated
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Question Content or Edit Mode */}
                  {isEditing ? (
                    <div className="space-y-3 bg-slate-50 p-4 rounded-lg border border-slate-200">
                      <div>
                        <label className="block text-xs font-bold text-slate-700 mb-1">Question Text</label>
                        <textarea
                          rows={2}
                          value={editForm.question_text}
                          onChange={(e) => setEditForm({ ...editForm, question_text: e.target.value })}
                          className="w-full border border-slate-300 rounded p-2 text-xs font-medium text-slate-900 bg-white"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-bold text-slate-700 mb-1">Recruiter Purpose / Signals</label>
                        <input
                          type="text"
                          value={editForm.purpose}
                          onChange={(e) => setEditForm({ ...editForm, purpose: e.target.value })}
                          className="w-full border border-slate-300 rounded p-2 text-xs font-medium text-slate-900 bg-white"
                        />
                      </div>
                      <div className="flex justify-end space-x-2 pt-1">
                        <button
                          type="button"
                          onClick={() => setEditingQuestionId(null)}
                          className="px-3 py-1 border border-slate-300 rounded text-xs font-semibold text-slate-600 bg-white"
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          onClick={() => handleSaveEdit(q.id)}
                          className="px-4 py-1 bg-emerald-600 hover:bg-emerald-700 text-white rounded text-xs font-bold"
                        >
                          Save Changes
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="space-y-3">
                      <div>
                        <h4 className="text-sm font-bold text-slate-900 leading-snug">
                          {q.question_text}
                        </h4>
                      </div>

                      {q.purpose && (
                        <div className="bg-slate-50 p-3 rounded-lg border border-slate-100">
                          <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 block mb-0.5">
                            Recruiter Purpose & Signals to Listen for:
                          </span>
                          <p className="text-xs text-slate-700 font-medium">{q.purpose}</p>
                        </div>
                      )}

                      {/* Explainability Accordion ("Why this question?") */}
                      <div className="border border-slate-200 rounded-lg overflow-hidden">
                        <button
                          type="button"
                          onClick={() => setExpandedExplainId(isExplainExpanded ? null : q.id)}
                          className="w-full bg-slate-50 hover:bg-slate-100 px-3 py-2 text-left text-xs font-bold text-indigo-900 flex items-center justify-between transition-colors"
                        >
                          <span className="flex items-center space-x-1.5">
                            <span>🔍 Why this question? (Evidence Grounding Rationale)</span>
                          </span>
                          <span className="text-slate-500 font-mono text-xs">{isExplainExpanded ? "▲ Hide" : "▼ Explain"}</span>
                        </button>

                        {isExplainExpanded && (
                          <div className="p-4 bg-white border-t border-slate-200 space-y-3 text-xs">
                            <div>
                              <span className="font-bold text-slate-800 block mb-1">Grounding Rationale:</span>
                              <p className="text-slate-700 bg-indigo-50/50 p-2.5 rounded border border-indigo-100 leading-relaxed font-medium">
                                {q.rationale || "Generated based on requirement evaluation and missing evidence aspects."}
                              </p>
                            </div>

                            {q.expected_evidence && (
                              <div>
                                <span className="font-bold text-slate-800 block mb-1">Expected Evidence & Evaluation Criteria:</span>
                                <p className="text-slate-700 bg-slate-50 p-2.5 rounded border border-slate-200 font-medium">
                                  {q.expected_evidence}
                                </p>
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    </div>
                  )}

                  {/* Actions Bar */}
                  {!isEditing && (
                    <div className="flex items-center justify-between pt-2 border-t border-slate-100 text-xs">
                      <div className="flex items-center space-x-3">
                        <button
                          type="button"
                          onClick={() => handleStartEdit(q)}
                          className="text-slate-600 hover:text-indigo-600 font-semibold transition-colors flex items-center space-x-1"
                        >
                          <span>✏️ Edit</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => setRegenQuestionId(q.id)}
                          className="text-amber-700 hover:text-amber-800 font-semibold transition-colors flex items-center space-x-1"
                        >
                          <span>🔄 Regenerate</span>
                        </button>
                      </div>

                      <button
                        type="button"
                        onClick={() => handleDelete(q.id)}
                        className="text-rose-600 hover:text-rose-700 font-semibold transition-colors"
                      >
                        Delete Question
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
        </>
      )}
    </div>
  );
}
