"use client";

import { useState } from "react";
import { analyzeJob, createJob, deleteJob } from "@/lib/api-client";
import { Job } from "@/types";

interface JobAnalyzerProps {
  initialJob?: Job | null;
  onJobUpdated?: (updatedJob: Job) => void;
  onJobDeleted?: (deletedJobId: string) => void;
}

const SAMPLE_ML_JD = `Title: Machine Learning Engineer

We are looking for a Machine Learning Engineer to design, evaluate, and deploy machine learning systems.

Required:
- Strong Python programming skills.
- Experience with PyTorch or TensorFlow.
- Experience developing and evaluating machine learning models.
- Strong understanding of data preprocessing and model evaluation.
- Bachelor's degree in Computer Science, AI, ML or a related field.

Preferred:
- Experience with FastAPI.
- Experience deploying applications using Docker.
- Experience with AWS or another cloud platform.
- Experience with LLMs or RAG systems.

Responsibilities:
- Develop and evaluate machine learning models.
- Build APIs for ML inference.
- Collaborate with software engineers.
- Deploy and monitor ML applications.`;

export default function JobAnalyzer({ initialJob, onJobUpdated, onJobDeleted }: JobAnalyzerProps) {
  const [currentJob, setCurrentJob] = useState<Job | null>(initialJob || null);
  const [rawDescription, setRawDescription] = useState<string>(initialJob?.raw_description || "");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [deleting, setDeleting] = useState<boolean>(false);

  // Analysis Loading States
  const [analyzing, setAnalyzing] = useState<boolean>(false);
  const [analysisStep, setAnalysisStep] = useState<number>(0);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Requirement Filters
  const [activeFilter, setActiveFilter] = useState<string>("all");

  const handleLoadSample = () => {
    setRawDescription(SAMPLE_ML_JD);
    setSelectedFile(null);
  };

  const handleAnalyze = async () => {
    if (!rawDescription.trim() && !selectedFile && !currentJob) {
      setErrorMessage("Please enter a job description or select a PDF/DOCX file.");
      return;
    }

    setAnalyzing(true);
    setErrorMessage(null);
    setAnalysisStep(1);

    try {
      let targetJob = currentJob;
      let createdDraft = false;

      if (!targetJob) {
        setAnalysisStep(1);
        targetJob = await createJob({
          title: "Untitled Job",
          raw_description: rawDescription || (selectedFile ? selectedFile.name : "Uploaded file"),
        });
        createdDraft = true;
      }

      setAnalysisStep(2);
      try {
        setAnalysisStep(3);
        const updatedJob = await analyzeJob(targetJob.id, {
          raw_description: rawDescription,
          file: selectedFile || undefined,
        });
        setAnalysisStep(4);
        setCurrentJob(updatedJob);
        if (onJobUpdated) onJobUpdated(updatedJob);
      } catch (analyzeErr) {
        // Avoid leaving orphan draft jobs in DB when initial analysis fails
        if (createdDraft) {
          await deleteJob(targetJob.id).catch(() => {});
        }
        throw analyzeErr;
      }
    } catch (err: unknown) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to analyze job description.");
    } finally {
      setAnalyzing(false);
      setAnalysisStep(0);
    }
  };

  const requirements = currentJob?.requirements || [];

  // Filter requirements based on selected tab
  const filteredRequirements = requirements.filter((req) => {
    if (activeFilter === "all") return true;
    if (activeFilter === "must_have") return req.importance === "must_have" || req.priority === "must_have";
    if (activeFilter === "preferred") return req.importance === "preferred" || req.priority === "preferred";
    if (activeFilter === "technical_skill") return req.category === "technical_skill";
    if (activeFilter === "experience") return req.category === "experience" || req.requirement_type === "experience";
    if (activeFilter === "education") return req.category === "education" || req.requirement_type === "education";
    if (activeFilter === "responsibility") return req.category === "responsibility" || req.requirement_type === "responsibility";
    return true;
  });

  const mustHaveCount = requirements.filter((r) => r.importance === "must_have" || r.priority === "must_have").length;
  const preferredCount = requirements.filter((r) => r.importance === "preferred" || r.priority === "preferred").length;

  return (
    <div className="space-y-8">
      {/* Input Section */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold text-slate-900">Job Description Input</h2>
            <p className="text-xs text-slate-500">
              Upload a PDF/DOCX job posting or paste the description text below.
            </p>
          </div>
          <button
            type="button"
            onClick={handleLoadSample}
            className="text-xs px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium transition-colors"
          >
            Load Sample ML Engineer JD
          </button>
        </div>

        {/* File Upload Dropzone */}
        <div className="flex flex-col sm:flex-row items-center gap-4">
          <div className="w-full sm:w-1/2">
            <label className="block text-xs font-semibold text-slate-700 mb-1">Upload Document (PDF / DOCX / TXT, max 10 MB)</label>
            <input
              type="file"
              accept=".pdf,.docx,.txt"
              onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
              className="w-full text-xs text-slate-600 file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-indigo-50 file:text-indigo-700 hover:file:bg-indigo-100"
            />
            {selectedFile && (
              <p className="text-xs text-emerald-600 mt-1 font-medium">Selected file: {selectedFile.name}</p>
            )}
          </div>

          <div className="w-full sm:w-1/2">
            <label className="block text-xs font-semibold text-slate-700 mb-1">Or Paste Job Description Text</label>
            <textarea
              value={rawDescription}
              onChange={(e) => setRawDescription(e.target.value)}
              rows={4}
              placeholder="Paste raw Job Description here..."
              className="w-full p-2.5 text-xs border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:outline-hidden"
            />
          </div>
        </div>

        {/* Action Button & Error Message */}
        <div className="flex items-center justify-between pt-2">
          {errorMessage && (
            <div className="p-3 bg-rose-50 border border-rose-200 text-rose-700 text-xs rounded-lg font-medium flex-1 mr-4">
              ⚠️ {errorMessage}
            </div>
          )}

          <button
            type="button"
            onClick={handleAnalyze}
            disabled={analyzing}
            className="ml-auto py-2.5 px-6 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold rounded-lg shadow-xs transition-colors disabled:opacity-50 flex items-center space-x-2"
          >
            {analyzing ? (
              <>
                <svg className="animate-spin h-4 w-4 text-white" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                </svg>
                <span>Analyzing Job...</span>
              </>
            ) : (
              <span>Analyze Job with AI Agent</span>
            )}
          </button>
        </div>
      </div>

      {/* Real-time Progress State Indicator */}
      {analyzing && (
        <div className="bg-indigo-50 border border-indigo-100 p-6 rounded-xl space-y-3 animate-fade-in">
          <h3 className="text-sm font-bold text-indigo-900 flex items-center space-x-2">
            <span className="w-2.5 h-2.5 rounded-full bg-indigo-600 animate-ping" />
            <span>Analyzing Job Description with Job Intelligence Agent...</span>
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
            <div className={`p-2.5 rounded-lg border ${analysisStep >= 1 ? "bg-white border-indigo-200 text-indigo-800 font-semibold" : "bg-slate-50 text-slate-400"}`}>
              {analysisStep > 1 ? "✓" : "●"} Reading document text
            </div>
            <div className={`p-2.5 rounded-lg border ${analysisStep >= 2 ? "bg-white border-indigo-200 text-indigo-800 font-semibold" : "bg-slate-50 text-slate-400"}`}>
              {analysisStep > 2 ? "✓" : analysisStep === 2 ? "●" : "○"} Extracting explicit claims
            </div>
            <div className={`p-2.5 rounded-lg border ${analysisStep >= 3 ? "bg-white border-indigo-200 text-indigo-800 font-semibold" : "bg-slate-50 text-slate-400"}`}>
              {analysisStep > 3 ? "✓" : analysisStep === 3 ? "●" : "○"} Gemini structured output
            </div>
            <div className={`p-2.5 rounded-lg border ${analysisStep >= 4 ? "bg-white border-indigo-200 text-indigo-800 font-semibold" : "bg-slate-50 text-slate-400"}`}>
              {analysisStep === 4 ? "●" : "○"} Persisting to database
            </div>
          </div>
        </div>
      )}

      {/* Results Display */}
      {currentJob && requirements.length > 0 && (
        <div className="space-y-6">
          {/* Executive Summary Header Card */}
          <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs space-y-3">
            <div className="flex items-center justify-between">
              <div>
                <span className="text-xs font-bold uppercase tracking-wider text-indigo-600">Extracted Job Metadata</span>
                <h2 className="text-xl font-bold text-slate-900">{currentJob.title}</h2>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-xs px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 font-semibold border border-emerald-200">
                  Analysis Complete ({requirements.length} Requirements)
                </span>
                <button
                  type="button"
                  disabled={deleting}
                  onClick={async () => {
                    if (!currentJob) return;
                    if (!window.confirm(`Delete "${currentJob.title}" and all associated candidate files and records?`)) return;
                    setDeleting(true);
                    try {
                      await deleteJob(currentJob.id);
                      const deletedId = currentJob.id;
                      setCurrentJob(null);
                      setRawDescription("");
                      if (onJobDeleted) onJobDeleted(deletedId);
                    } catch (err: unknown) {
                      setErrorMessage(err instanceof Error ? err.message : "Failed to delete job.");
                    } finally {
                      setDeleting(false);
                    }
                  }}
                  className="text-xs px-2.5 py-1 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 font-semibold disabled:opacity-50"
                >
                  {deleting ? "Deleting..." : "Delete Job"}
                </button>
              </div>
            </div>
            {currentJob.summary && (
              <div className="p-4 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-700 leading-relaxed">
                <span className="font-semibold text-slate-900 block mb-1">Role Summary:</span>
                {currentJob.summary}
              </div>
            )}
          </div>

          {/* Requirement Filter Tabs */}
          <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 pb-3">
            {[
              { id: "all", label: `All Requirements (${requirements.length})` },
              { id: "must_have", label: `Must Have (${mustHaveCount})` },
              { id: "preferred", label: `Preferred (${preferredCount})` },
              { id: "technical_skill", label: "Technical Skills" },
              { id: "experience", label: "Experience" },
              { id: "education", label: "Education" },
              { id: "responsibility", label: "Responsibilities" },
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

          {/* Requirements Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {filteredRequirements.map((req) => {
              const isMustHave = req.importance === "must_have" || req.priority === "must_have";
              return (
                <div
                  key={req.id}
                  className="bg-white p-5 rounded-xl border border-slate-200 hover:border-indigo-300 shadow-xs transition-all flex flex-col justify-between space-y-3"
                >
                  <div className="space-y-2">
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="font-bold text-sm text-slate-900 leading-snug">{req.name || req.requirement_text}</h3>
                      <span
                        className={`text-xs px-2.5 py-0.5 rounded-full font-bold uppercase tracking-wider shrink-0 ${
                          isMustHave
                            ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                            : "bg-amber-50 text-amber-700 border border-amber-200"
                        }`}
                      >
                        {isMustHave ? "Must Have" : "Preferred"}
                      </span>
                    </div>

                    {req.description && (
                      <p className="text-xs text-slate-600 leading-relaxed">{req.description}</p>
                    )}
                  </div>

                  <div className="flex items-center space-x-2 pt-2 border-t border-slate-100 text-[11px] text-slate-500 font-medium">
                    <span className="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 font-mono">
                      Category: {req.category}
                    </span>
                    <span className="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 font-mono">
                      Type: {req.requirement_type}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
