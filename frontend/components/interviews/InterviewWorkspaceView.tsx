"use client";

import { useEffect, useState } from "react";
import {
  InterviewPlan,
  AnswerAnalysisOutput,
  InterviewWorkspaceProgress,
} from "@/types";
import {
  fetchCandidateInterviewPlan,
  generateInterviewPlan,
  submitQuestionAnswer,
  overrideQuestionStatus,
  skipQuestion,
  fetchInterviewWorkspace,
} from "@/lib/api-client";

interface InterviewWorkspaceViewProps {
  jobId: string;
  candidateId: string;
  candidateName: string;
}

export default function InterviewWorkspaceView({
  jobId,
  candidateId,
  candidateName,
}: InterviewWorkspaceViewProps) {
  const [interview, setInterview] = useState<InterviewPlan | null>(null);
  const [progress, setProgress] = useState<InterviewWorkspaceProgress | null>(null);
  const [selectedQuestionId, setSelectedQuestionId] = useState<string | null>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [analyzing, setAnalyzing] = useState<boolean>(false);
  const [generatingPlan, setGeneratingPlan] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Form states
  const [answerText, setAnswerText] = useState<string>("");
  const [recruiterNotes] = useState<string>("");

  // Analysis result state per question
  const [latestAnalysis, setLatestAnalysis] = useState<AnswerAnalysisOutput | null>(null);

  // Override modal
  const [showOverrideModal, setShowOverrideModal] = useState<boolean>(false);
  const [overrideStatus, setOverrideStatus] = useState<string>("VALIDATED");
  const [overrideNotes, setOverrideNotes] = useState<string>("");

  const selectQuestion = (question: InterviewPlan["questions"][number] | null) => {
    setSelectedQuestionId(question ? question.id : null);
    if (question && question.answers && question.answers.length > 0) {
      const lastAns = question.answers[question.answers.length - 1];
      setAnswerText(lastAns.raw_transcript);
      if (lastAns.assessment_json) {
        try {
          setLatestAnalysis(JSON.parse(lastAns.assessment_json));
        } catch {
          setLatestAnalysis(null);
        }
      } else {
        setLatestAnalysis(null);
      }
    } else {
      setAnswerText("");
      setLatestAnalysis(null);
    }
  };

  useEffect(() => {
    let active = true;
    fetchCandidateInterviewPlan(candidateId)
      .then(async (plan) => {
        if (!active) return;
        if (plan) {
          const ws = await fetchInterviewWorkspace(plan.id);
          if (!active) return;
          setInterview(ws.interview);
          setProgress(ws.progress);
          if (ws.interview.questions.length > 0) {
            const firstUnasked =
              ws.interview.questions.find((q) => q.status === "UNASKED") || ws.interview.questions[0];
            selectQuestion(firstUnasked);
          }
        } else {
          setInterview(null);
        }
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load interview workspace");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [candidateId]);

  const activeQuestion = interview?.questions.find((q) => q.id === selectedQuestionId) || null;

  const handleGeneratePlan = async () => {
    setGeneratingPlan(true);
    setError(null);
    try {
      const plan = await generateInterviewPlan(jobId, candidateId, 45);
      const ws = await fetchInterviewWorkspace(plan.id);
      setInterview(ws.interview);
      setProgress(ws.progress);
      if (ws.interview.questions.length > 0) {
        setSelectedQuestionId(ws.interview.questions[0].id);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to generate plan");
    } finally {
      setGeneratingPlan(false);
    }
  };

  const handleSubmitAnswer = async () => {
    if (!interview || !activeQuestion || !answerText.trim()) return;
    setAnalyzing(true);
    setError(null);
    try {
      const res = await submitQuestionAnswer(interview.id, activeQuestion.id, {
        answer_text: answerText.trim(),
        notes: recruiterNotes.trim() || undefined,
      });

      setLatestAnalysis(res.analysis);
      setProgress(res.progress);

      // Refresh interview state to get updated questions list (including follow-up if generated)
      const ws = await fetchInterviewWorkspace(interview.id);
      setInterview(ws.interview);

      // If a follow-up was generated, set selected question to follow-up
      if (res.follow_up) {
        setSelectedQuestionId(res.follow_up.id);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to analyze answer");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleSkip = async () => {
    if (!interview || !activeQuestion) return;
    try {
      const updated = await skipQuestion(interview.id, activeQuestion.id);
      const ws = await fetchInterviewWorkspace(interview.id);
      setInterview(ws.interview);
      setProgress(ws.progress);

      // Move to next unasked question
      const unasked = ws.interview.questions.find((q) => q.status === "UNASKED" && q.id !== updated.id);
      if (unasked) {
        setSelectedQuestionId(unasked.id);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to skip question");
    }
  };

  const handleApplyOverride = async () => {
    if (!interview || !activeQuestion) return;
    try {
      await overrideQuestionStatus(interview.id, activeQuestion.id, {
        status: overrideStatus,
        recruiter_notes: overrideNotes.trim() || undefined,
      });
      setShowOverrideModal(false);

      const ws = await fetchInterviewWorkspace(interview.id);
      setInterview(ws.interview);
      setProgress(ws.progress);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to apply recruiter override");
    }
  };

  const getQuestionStatusBadge = (status?: string) => {
    switch (status) {
      case "VALIDATED":
        return "bg-emerald-50 text-emerald-700 border-emerald-200";
      case "ANSWERED":
        return "bg-indigo-50 text-indigo-700 border-indigo-200";
      case "NEEDS_FOLLOWUP":
        return "bg-amber-50 text-amber-700 border-amber-200";
      case "SKIPPED":
        return "bg-slate-100 text-slate-500 border-slate-200";
      default:
        return "bg-slate-50 text-slate-600 border-slate-200";
    }
  };

  if (loading) {
    return (
      <div className="bg-white p-12 rounded-xl border border-slate-200 text-center space-y-4">
        <div className="inline-block w-8 h-8 border-4 border-indigo-600 border-t-transparent rounded-full animate-spin" />
        <p className="text-sm font-medium text-slate-600">Loading interview workspace for {candidateName}...</p>
      </div>
    );
  }

  if (!interview) {
    return (
      <div className="bg-slate-50 p-12 rounded-xl border border-dashed border-slate-300 text-center space-y-4">
        <div className="w-12 h-12 bg-indigo-50 border border-indigo-200 text-indigo-600 rounded-full flex items-center justify-center mx-auto text-xl">
          🎙️
        </div>
        <div className="max-w-md mx-auto space-y-1">
          <h3 className="text-base font-bold text-slate-900">Live Interview Workspace</h3>
          <p className="text-xs text-slate-600">
            Generate an interview plan first to launch the real-time Adaptive Follow-up Workspace.
          </p>
        </div>
        <button
          type="button"
          onClick={handleGeneratePlan}
          disabled={generatingPlan}
          className="px-5 py-2.5 bg-indigo-600 hover:bg-indigo-700 disabled:bg-indigo-300 text-white text-xs font-bold rounded-lg transition-colors shadow-xs"
        >
          {generatingPlan ? "Generating..." : "Generate Interview Plan"}
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Top Workspace Header & Progress Stats */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold text-slate-900 flex items-center space-x-2">
              <span>Interview Copilot & Workspace: {candidateName}</span>
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Real-time candidate answer evidence evaluation & adaptive follow-up question generator.
            </p>
          </div>

          <div className="flex items-center space-x-2">
            <span className="text-xs font-semibold px-3 py-1 bg-slate-100 rounded-full text-slate-700 border border-slate-200">
              State: {interview.status.toUpperCase()}
            </span>
          </div>
        </div>

        {/* Workflow Statistics Bar (NOT a candidate score!) */}
        {progress && (
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 pt-3 border-t border-slate-100 text-center">
            <div className="bg-slate-50 p-2.5 rounded-lg border border-slate-200">
              <span className="text-xs font-bold text-slate-500 block uppercase">Completed Qs</span>
              <span className="text-base font-extrabold text-slate-900">
                {progress.questions_completed} / {progress.questions_total}
              </span>
            </div>
            <div className="bg-emerald-50 p-2.5 rounded-lg border border-emerald-200">
              <span className="text-xs font-bold text-emerald-700 block uppercase">Validated Reqs</span>
              <span className="text-base font-extrabold text-emerald-800">{progress.requirements_validated}</span>
            </div>
            <div className="bg-indigo-50 p-2.5 rounded-lg border border-indigo-200">
              <span className="text-xs font-bold text-indigo-700 block uppercase">Needs Validation</span>
              <span className="text-base font-extrabold text-indigo-800">{progress.needs_validation_count}</span>
            </div>
            <div className="bg-amber-50 p-2.5 rounded-lg border border-amber-200">
              <span className="text-xs font-bold text-amber-700 block uppercase">Unresolved Gaps</span>
              <span className="text-base font-extrabold text-amber-800">{progress.unresolved_count}</span>
            </div>
            <div className="bg-slate-100 p-2.5 rounded-lg border border-slate-200 col-span-2 sm:col-span-1">
              <span className="text-xs font-bold text-slate-600 block uppercase">Skipped Qs</span>
              <span className="text-base font-extrabold text-slate-700">{progress.skipped_count}</span>
            </div>
          </div>
        )}
      </div>

      {error && (
        <div className="p-4 bg-rose-50 border border-rose-200 rounded-lg text-xs font-medium text-rose-800">
          {error}
        </div>
      )}

      {/* Main Split Layout: Questions Stream Sidebar (Left) vs Answer Analysis Workspace (Right) */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column: Questions List */}
        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs space-y-3 h-fit">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 border-b border-slate-100 pb-2">
            Interview Question Plan ({interview.questions.length})
          </h3>

          <div className="space-y-2 max-h-[600px] overflow-y-auto pr-1">
            {interview.questions.map((q, idx) => {
              const isSelected = q.id === selectedQuestionId;
              const isFollowUp = (q.follow_up_depth || 0) > 0;

              return (
                <button
                  key={q.id}
                  type="button"
                  onClick={() => selectQuestion(q)}
                  className={`w-full text-left p-3 rounded-lg border transition-all ${
                    isSelected
                      ? "bg-indigo-50 border-indigo-400 shadow-xs"
                      : "bg-white border-slate-200 hover:bg-slate-50"
                  } ${isFollowUp ? "ml-3 border-l-4 border-l-amber-400" : ""}`}
                >
                  <div className="flex items-center justify-between gap-1 mb-1">
                    <span className="text-[11px] font-bold text-slate-800">
                      {isFollowUp ? `↪ Q${idx + 1} (Follow-up #${q.follow_up_depth})` : `Q${idx + 1}`}
                    </span>
                    <span
                      className={`text-[10px] px-2 py-0.5 rounded font-bold uppercase border ${getQuestionStatusBadge(
                        q.status
                      )}`}
                    >
                      {q.status || "UNASKED"}
                    </span>
                  </div>

                  <p className="text-xs font-medium text-slate-900 line-clamp-2">{q.question_text}</p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Right Column: Active Question Answer Analysis Workspace */}
        <div className="lg:col-span-2 space-y-6">
          {activeQuestion ? (
            <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs space-y-6">
              {/* Question Banner */}
              <div className="space-y-2 border-b border-slate-100 pb-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-bold text-indigo-700 bg-indigo-50 border border-indigo-200 px-2.5 py-0.5 rounded">
                    Current Question Focus
                  </span>
                  {activeQuestion.priority && (
                    <span className="text-xs font-semibold text-slate-600 bg-slate-100 px-2 py-0.5 rounded border border-slate-200">
                      Priority: {activeQuestion.priority}
                    </span>
                  )}
                </div>

                <h3 className="text-base font-bold text-slate-900 leading-snug">
                  {activeQuestion.question_text}
                </h3>

                {activeQuestion.purpose && (
                  <p className="text-xs text-slate-600 bg-slate-50 p-2.5 rounded border border-slate-100 font-medium">
                    <span className="font-bold text-slate-700">Evaluation Signals to Look For:</span> {activeQuestion.purpose}
                  </p>
                )}
              </div>

              {/* Answer Input Textarea */}
              <div className="space-y-3">
                <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider">
                  Candidate Answer Notes / Response Transcript:
                </label>
                <textarea
                  rows={4}
                  value={answerText}
                  onChange={(e) => setAnswerText(e.target.value)}
                  placeholder="Enter verbatim response or recruiter notes (e.g. 'Deployed FastAPI backend on EC2 with S3 for image uploads...')"
                  className="w-full border border-slate-300 rounded-lg p-3 text-xs font-medium text-slate-900 bg-white focus:outline-indigo-500"
                />

                <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                  <div className="flex items-center space-x-2">
                    <button
                      type="button"
                      onClick={handleSubmitAnswer}
                      disabled={analyzing || !answerText.trim()}
                      className="px-5 py-2 bg-indigo-600 hover:bg-indigo-700 disabled:bg-indigo-300 text-white text-xs font-bold rounded-lg transition-colors shadow-xs flex items-center space-x-2"
                    >
                      {analyzing ? (
                        <>
                          <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                          <span>Analyzing Answer...</span>
                        </>
                      ) : (
                        <span>Analyze Answer with AI</span>
                      )}
                    </button>
                  </div>

                  <div className="flex items-center space-x-2">
                    <button
                      type="button"
                      onClick={handleSkip}
                      className="px-3 py-1.5 text-xs font-semibold text-slate-600 border border-slate-300 rounded-lg hover:bg-slate-50"
                    >
                      Skip Question
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowOverrideModal(true)}
                      className="px-3 py-1.5 text-xs font-semibold text-indigo-700 bg-indigo-50 border border-indigo-200 rounded-lg hover:bg-indigo-100"
                    >
                      Recruiter Override
                    </button>
                  </div>
                </div>
              </div>

              {/* AI Answer Analysis Results Card */}
              {latestAnalysis && (
                <div className="bg-slate-50 p-5 rounded-xl border border-slate-200 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                      AI Answer Evidence Analysis
                    </h4>

                    <div className="flex items-center space-x-2">
                      <span className="text-xs font-bold text-slate-700">Sufficiency:</span>
                      <span
                        className={`text-[11px] px-2.5 py-0.5 rounded font-bold uppercase border ${
                          latestAnalysis.evidence_sufficiency === "sufficient"
                            ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                            : "bg-amber-50 text-amber-700 border-amber-200"
                        }`}
                      >
                        {latestAnalysis.evidence_sufficiency}
                      </span>
                    </div>
                  </div>

                  {/* Conflict/Contradiction Alert */}
                  {latestAnalysis.conflict_detected && (
                    <div className="p-3 bg-rose-50 border border-rose-200 rounded-lg text-xs space-y-1">
                      <span className="font-bold text-rose-900 block">
                        ⚠️ Resume vs Interview Contradiction Detected:
                      </span>
                      <p className="text-rose-800">{latestAnalysis.conflict_details}</p>
                    </div>
                  )}

                  {/* Evidence Summary */}
                  <div>
                    <span className="text-xs font-bold text-slate-700 block mb-1">Extracted Evidence Summary:</span>
                    <p className="text-xs text-slate-800 font-medium bg-white p-3 rounded-lg border border-slate-200">
                      {latestAnalysis.evidence_summary}
                    </p>
                  </div>

                  {/* Supported & Missing Aspects */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                    <div className="bg-white p-3 rounded-lg border border-emerald-100 space-y-1.5">
                      <span className="font-bold text-emerald-900 block">✓ Supported Aspects:</span>
                      {latestAnalysis.supported_aspects.length > 0 ? (
                        <div className="flex flex-wrap gap-1">
                          {latestAnalysis.supported_aspects.map((asp, i) => (
                            <span key={i} className="bg-emerald-50 text-emerald-800 border border-emerald-200 text-[11px] px-2 py-0.5 rounded font-medium">
                              ✓ {asp}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <p className="text-slate-500 italic text-[11px]">No clear supported aspects detected.</p>
                      )}
                    </div>

                    <div className="bg-white p-3 rounded-lg border border-amber-100 space-y-1.5">
                      <span className="font-bold text-amber-900 block">• Missing Aspects Needed:</span>
                      {latestAnalysis.missing_aspects.length > 0 ? (
                        <div className="flex flex-wrap gap-1">
                          {latestAnalysis.missing_aspects.map((asp, i) => (
                            <span key={i} className="bg-amber-50 text-amber-800 border border-amber-200 text-[11px] px-2 py-0.5 rounded font-medium">
                              • {asp}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <p className="text-slate-500 italic text-[11px]">All required aspects sufficiently covered.</p>
                      )}
                    </div>
                  </div>

                  {/* Follow-up Question Suggestion Box */}
                  {latestAnalysis.follow_up_needed && latestAnalysis.suggested_follow_up && (
                    <div className="bg-gradient-to-r from-amber-50 to-orange-50 p-4 rounded-xl border border-amber-200 space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold text-amber-900 uppercase">
                          Suggested Adaptive Follow-up Question:
                        </span>
                        <span className="text-[10px] font-semibold text-amber-700 bg-amber-100 px-2 py-0.5 rounded">
                          Targeted Probe
                        </span>
                      </div>
                      <p className="text-xs font-bold text-slate-900 leading-snug">
                        &quot;{latestAnalysis.suggested_follow_up}&quot;
                      </p>
                    </div>
                  )}
                </div>
              )}
            </div>
          ) : (
            <div className="bg-white p-12 rounded-xl border border-slate-200 text-center text-slate-500 text-sm">
              Select a question from the left sidebar to begin.
            </div>
          )}
        </div>
      </div>

      {/* Recruiter Manual Override Modal */}
      {showOverrideModal && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-xl p-6 max-w-md w-full shadow-xl space-y-4">
            <h3 className="text-sm font-bold text-slate-900 uppercase">Recruiter Status Override</h3>

            <div className="space-y-3 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Set Status:</label>
                <select
                  value={overrideStatus}
                  onChange={(e) => setOverrideStatus(e.target.value)}
                  className="w-full border border-slate-300 rounded p-2 text-slate-900 font-semibold"
                >
                  <option value="VALIDATED">VALIDATED (Requirement Satisfied)</option>
                  <option value="ANSWERED">ANSWERED (Answer Logged)</option>
                  <option value="NEEDS_FOLLOWUP">NEEDS FOLLOW-UP</option>
                  <option value="SKIPPED">SKIPPED</option>
                </select>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Recruiter Justification Note:</label>
                <textarea
                  rows={3}
                  value={overrideNotes}
                  onChange={(e) => setOverrideNotes(e.target.value)}
                  placeholder="e.g. Verified verbally during technical discussion."
                  className="w-full border border-slate-300 rounded p-2 text-slate-900 font-medium"
                />
              </div>
            </div>

            <div className="flex justify-end space-x-2 pt-2">
              <button
                type="button"
                onClick={() => setShowOverrideModal(false)}
                className="px-3 py-1.5 border border-slate-300 rounded text-xs font-semibold text-slate-600 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleApplyOverride}
                className="px-4 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded text-xs font-bold"
              >
                Apply Override
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
