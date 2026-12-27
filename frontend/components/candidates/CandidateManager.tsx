"use client";

import { useEffect, useState } from "react";
import { deleteCandidate, fetchJobCandidates, uploadCandidateResumes } from "@/lib/api-client";
import { Candidate } from "@/types";
import CandidateDetailDrawer from "./CandidateDetailDrawer";

interface CandidateManagerProps {
  jobId: string;
  onCandidatesChanged?: () => void;
}

const SAMPLE_RAHUL_SHARMA_RESUME = `RAHUL SHARMA
Machine Learning / Backend Developer
Bengaluru, India | rahul.sharma@example.com | +91 9876543210

PROFESSIONAL SUMMARY:
Experienced developer specializing in PyTorch model evaluation and FastAPI microservice development.

SKILLS:
Programming: Python, C++, SQL
Frameworks: FastAPI, PyTorch, TensorFlow, Docker, Git, PostgreSQL

WORK EXPERIENCE:
Backend Developer Intern — ABC Technologies (2025 – 2026)
- Built scalable REST APIs using Python and FastAPI.
- Implemented PostgreSQL database migrations and Docker containerized deployments.

PROJECTS:
AgroSense — AI Plant Disease Detection Platform
- Developed plant disease classification models using PyTorch.
- Built high-performance inference APIs using FastAPI.

EDUCATION:
B.Tech Computer Science — ABC University (2023 – 2027)

CERTIFICATIONS & ACHIEVEMENTS:
- AWS Certified Developer
- 1st Place in College Hackathon`;

export default function CandidateManager({ jobId, onCandidatesChanged }: CandidateManagerProps) {
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [uploading, setUploading] = useState<boolean>(false);
  const [selectedFiles, setSelectedFiles] = useState<FileList | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [warnings, setWarnings] = useState<Array<{ file: string; error: string }>>([]);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  // Active Inspect Candidate Drawer
  const [activeCandidate, setActiveCandidate] = useState<Candidate | null>(null);

  useEffect(() => {
    let active = true;
    fetchJobCandidates(jobId)
      .then((data) => {
        if (active) setCandidates(data);
      })
      .catch((err: unknown) => {
        if (active) {
          setErrorMessage(err instanceof Error ? err.message : "Failed to load candidates.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [jobId]);

  const handleUploadFiles = async (filesToUpload: File[]) => {
    if (!filesToUpload || filesToUpload.length === 0) return;

    setUploading(true);
    setErrorMessage(null);
    setWarnings([]);

    try {
      const { candidates: newCandidates, warnings: uploadWarnings } = await uploadCandidateResumes(jobId, filesToUpload);
      setCandidates((prev) => {
        const map = new Map<string, Candidate>();
        [...newCandidates, ...prev].forEach((c) => map.set(c.id, c));
        return Array.from(map.values());
      });
      if (uploadWarnings.length > 0) setWarnings(uploadWarnings);
      setSelectedFiles(null);
      if (onCandidatesChanged) onCandidatesChanged();
    } catch (err: unknown) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to upload candidate resumes.");
    } finally {
      setUploading(false);
    }
  };

  const handleLoadSampleCandidate = () => {
    // Convert sample text into synthetic PDF or TXT File for candidate upload pipeline
    const blob = new Blob([SAMPLE_RAHUL_SHARMA_RESUME], { type: "text/plain" });
    const file = new File([blob], "Rahul_Sharma_Resume.txt", { type: "text/plain" });
    handleUploadFiles([file]);
  };

  return (
    <div className="space-y-6">
      {/* Header & Upload Bar */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Candidate Intelligence Workspace</h2>
          <p className="text-xs text-slate-500">
            Upload candidate resumes (PDF / DOCX / TXT, max 10 MB) → Candidate Intelligence extracts verifiable evidence &amp; profiles.
          </p>
        </div>

        <div className="flex items-center space-x-3">
          <button
            type="button"
            onClick={handleLoadSampleCandidate}
            disabled={uploading}
            className="text-xs py-2 px-3 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-semibold rounded-lg transition-colors border border-indigo-200"
          >
            Load Sample Candidate (Rahul Sharma)
          </button>
        </div>
      </div>

      {/* Upload Dropzone Bar */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs space-y-4">
        <label className="block text-xs font-bold uppercase tracking-wider text-slate-500">
          Upload Candidate Resumes (Multiple PDF / DOCX / TXT Files Supported)
        </label>
        <div className="flex flex-col sm:flex-row items-center gap-4">
          <input
            type="file"
            multiple
            accept=".pdf,.docx,.txt"
            onChange={(e) => setSelectedFiles(e.target.files)}
            className="w-full sm:flex-1 text-xs text-slate-600 file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-indigo-600 file:text-white hover:file:bg-indigo-700"
          />
          <button
            type="button"
            onClick={() => selectedFiles && handleUploadFiles(Array.from(selectedFiles))}
            disabled={uploading || !selectedFiles || selectedFiles.length === 0}
            className="w-full sm:w-auto py-2 px-5 bg-indigo-600 hover:bg-indigo-700 text-white font-semibold text-xs rounded-lg transition-colors disabled:opacity-50 flex items-center justify-center space-x-2"
          >
            {uploading ? (
              <>
                <svg className="animate-spin h-3.5 w-3.5 text-white" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                </svg>
                <span>Processing Resumes...</span>
              </>
            ) : (
              <span>Process Uploaded Resumes</span>
            )}
          </button>
        </div>

        {errorMessage && (
          <div className="p-3 bg-rose-50 border border-rose-200 text-rose-700 text-xs rounded-lg font-medium">
            {errorMessage}
          </div>
        )}

        {warnings.length > 0 && (
          <div className="p-3 bg-amber-50 border border-amber-200 text-amber-900 text-xs rounded-lg space-y-1">
            <span className="font-bold block">Some files could not be processed (other resumes succeeded):</span>
            {warnings.map((w, i) => (
              <p key={i}>{w.file}: {w.error}</p>
            ))}
          </div>
        )}
      </div>

      {/* Candidate Roster List */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-base font-bold text-slate-900">
            Candidate Roster ({candidates.length})
          </h3>
          <span className="text-xs text-slate-500 font-medium">
            Evidence Stored Independently per Candidate
          </span>
        </div>

        {loading ? (
          <p className="text-xs text-slate-500 py-6">Loading candidate intelligence records...</p>
        ) : candidates.length === 0 ? (
          <div className="text-center py-10 border-2 border-dashed border-slate-200 rounded-xl space-y-2">
            <p className="text-sm font-semibold text-slate-700">No Candidates Uploaded Yet</p>
            <p className="text-xs text-slate-500">
              Upload candidate resumes above or click &ldquo;Load Sample Candidate&rdquo; to test evidence extraction.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {candidates.map((cand) => {
              const fullName = `${cand.first_name} ${cand.last_name}`.trim();
              const evCount = cand.evidence_items?.length || cand.evidence_count || 0;
              return (
                <div
                  key={cand.id}
                  className="p-4 rounded-xl border border-slate-200 hover:border-indigo-300 transition-all bg-white flex flex-col sm:flex-row sm:items-center justify-between gap-4 shadow-xs"
                >
                  <div className="space-y-1">
                    <div className="flex items-center space-x-2">
                      <h4 className="font-bold text-sm text-slate-900">{fullName}</h4>
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 font-semibold border border-emerald-200">
                        Processed
                      </span>
                    </div>
                    {cand.headline && <p className="text-xs text-slate-600 font-medium">{cand.headline}</p>}
                    <div className="flex items-center space-x-3 text-xs text-slate-400">
                      {cand.email && <span>{cand.email}</span>}
                      <span>•</span>
                      <span>Uploaded {new Date(cand.created_at).toLocaleDateString()}</span>
                    </div>
                  </div>

                  <div className="flex items-center space-x-4">
                    <div className="text-right">
                      <span className="text-sm font-bold text-indigo-600 block">{evCount}</span>
                      <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider block">Evidence Items</span>
                    </div>
                    <button
                      type="button"
                      onClick={() => setActiveCandidate(cand)}
                      className="py-2 px-4 bg-slate-100 hover:bg-indigo-600 hover:text-white text-slate-700 font-semibold text-xs rounded-lg transition-colors shadow-xs"
                    >
                      Inspect Candidate Intelligence
                    </button>
                    <button
                      type="button"
                      disabled={deletingId === cand.id}
                      onClick={async () => {
                        if (!window.confirm(`Permanently delete ${fullName} and all uploaded resume files?`)) return;
                        setDeletingId(cand.id);
                        try {
                          await deleteCandidate(cand.id);
                          setCandidates((prev) => prev.filter((c) => c.id !== cand.id));
                          if (onCandidatesChanged) onCandidatesChanged();
                        } catch (err: unknown) {
                          setErrorMessage(err instanceof Error ? err.message : "Failed to delete candidate.");
                        } finally {
                          setDeletingId(null);
                        }
                      }}
                      className="py-2 px-3 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 font-semibold text-xs rounded-lg transition-colors disabled:opacity-50"
                    >
                      {deletingId === cand.id ? "..." : "Delete"}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Candidate Intelligence Detail Drawer Modal */}
      {activeCandidate && (
        <CandidateDetailDrawer
          candidate={activeCandidate}
          onClose={() => setActiveCandidate(null)}
        />
      )}
    </div>
  );
}
