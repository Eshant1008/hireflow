"use client";

import { useEffect, useState } from "react";
import { Candidate, CandidateEvidence } from "@/types";
import { fetchCandidateEvidence } from "@/lib/api-client";

interface CandidateDetailDrawerProps {
  candidate: Candidate;
  onClose: () => void;
}

export default function CandidateDetailDrawer({ candidate, onClose }: CandidateDetailDrawerProps) {
  const [evidenceItems, setEvidenceItems] = useState<CandidateEvidence[]>([]);
  const [loadingEvidence, setLoadingEvidence] = useState<boolean>(true);
  const [activeTab, setActiveTab] = useState<"profile" | "evidence">("profile");

  useEffect(() => {
    async function loadEvidence() {
      try {
        const items = await fetchCandidateEvidence(candidate.id);
        setEvidenceItems(items);
      } catch {
        // Fallback to embedded evidence items if available
        if (candidate.evidence_items) {
          setEvidenceItems(candidate.evidence_items);
        }
      } finally {
        setLoadingEvidence(false);
      }
    }
    loadEvidence();
  }, [candidate]);

  const fullName = `${candidate.first_name} ${candidate.last_name}`.trim();

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex justify-end animate-fade-in">
      <div className="w-full max-w-4xl bg-white h-full shadow-2xl flex flex-col border-l border-slate-200">
        {/* Header */}
        <div className="p-6 border-b border-slate-200 flex items-start justify-between bg-slate-50">
          <div className="space-y-1">
            <div className="flex items-center space-x-3">
              <h2 className="text-xl font-bold text-slate-900">{fullName}</h2>
              <span className="text-xs px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 font-semibold border border-emerald-200">
                Candidate Intelligence Extracted
              </span>
            </div>
            {candidate.headline && <p className="text-sm font-medium text-slate-700">{candidate.headline}</p>}
            <div className="flex flex-wrap items-center gap-4 text-xs text-slate-500 pt-1">
              {candidate.email && <span>📧 {candidate.email}</span>}
              {candidate.phone && <span>📞 {candidate.phone}</span>}
              {candidate.location && <span>📍 {candidate.location}</span>}
              <span className="font-semibold text-indigo-600">
                🔍 {evidenceItems.length || candidate.evidence_count || 0} Evidence Items
              </span>
              {candidate.documents?.[0]?.extraction_method && (
                <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200 text-slate-700 font-medium">
                  {candidate.documents[0].extraction_method === "pymupdf_native"
                    ? "Native PDF"
                    : candidate.documents[0].extraction_method === "tesseract_ocr"
                    ? "OCR Extracted"
                    : candidate.documents[0].extraction_method === "mixed_pdf_ocr"
                    ? "Mixed PDF + OCR"
                    : candidate.documents[0].extraction_method === "docx_xml"
                    ? "DOCX"
                    : candidate.documents[0].extraction_method === "txt_utf8"
                    ? "TXT"
                    : candidate.documents[0].extraction_method}
                  {candidate.documents[0].ocr_confidence != null &&
                    ` (${Math.round(candidate.documents[0].ocr_confidence * 100)}% OCR conf)`}
                </span>
              )}
              {candidate.documents?.some((d) => d.needs_manual_review) && (
                <span className="px-2 py-0.5 rounded bg-amber-50 border border-amber-300 text-amber-800 font-semibold">
                  Manual Review Required
                </span>
              )}
            </div>
          </div>

          <button
            onClick={onClose}
            className="p-2 rounded-lg hover:bg-slate-200 text-slate-500 font-bold transition-colors"
          >
            ✕
          </button>
        </div>

        {/* Tab Navigation */}
        <div className="flex border-b border-slate-200 bg-white px-6">
          <button
            onClick={() => setActiveTab("profile")}
            className={`py-3 px-4 text-xs font-bold border-b-2 transition-colors ${
              activeTab === "profile"
                ? "border-indigo-600 text-indigo-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            Structured Profile
          </button>
          <button
            onClick={() => setActiveTab("evidence")}
            className={`py-3 px-4 text-xs font-bold border-b-2 transition-colors ${
              activeTab === "evidence"
                ? "border-indigo-600 text-indigo-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            Evidence Provenance Inspector ({evidenceItems.length})
          </button>
        </div>

        {/* Drawer Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {activeTab === "profile" ? (
            <div className="space-y-6">
              {/* Executive Summary */}
              {candidate.professional_summary && (
                <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-700 leading-relaxed">
                  <h3 className="font-bold text-slate-900 mb-1">Professional Summary</h3>
                  {candidate.professional_summary}
                </div>
              )}

              {/* Skills Category Grid */}
              {candidate.skills_json && candidate.skills_json.length > 0 && (
                <div className="space-y-2">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">Extracted & Normalized Skills</h3>
                  <div className="flex flex-wrap gap-2">
                    {candidate.skills_json.map((skill, i) => (
                      <span
                        key={i}
                        className="text-xs px-2.5 py-1 rounded-lg bg-indigo-50 text-indigo-700 font-semibold border border-indigo-100 flex items-center space-x-1"
                      >
                        <span>{skill.name}</span>
                        <span className="text-[10px] opacity-75 font-mono">({skill.category})</span>
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {/* Work Experience */}
              {candidate.experience_json && candidate.experience_json.length > 0 && (
                <div className="space-y-3">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">Work Experience</h3>
                  <div className="space-y-3">
                    {candidate.experience_json.map((exp, i) => (
                      <div key={i} className="p-4 rounded-xl border border-slate-200 space-y-2 bg-white">
                        <div className="flex items-start justify-between">
                          <div>
                            <h4 className="font-bold text-sm text-slate-900">{exp.job_title || "Position"}</h4>
                            <p className="text-xs text-slate-600 font-medium">{exp.company}</p>
                          </div>
                          <span className="text-xs text-slate-400 font-mono">
                            {exp.start_date || "N/A"} - {exp.end_date || "Present"}
                          </span>
                        </div>
                        {exp.description && <p className="text-xs text-slate-600 leading-relaxed">{exp.description}</p>}
                        {exp.technologies && exp.technologies.length > 0 && (
                          <div className="flex flex-wrap gap-1.5 pt-1">
                            {exp.technologies.map((t, tid) => (
                              <span key={tid} className="text-[11px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 font-medium">
                                {t}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Projects */}
              {candidate.projects_json && candidate.projects_json.length > 0 && (
                <div className="space-y-3">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">Projects</h3>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {candidate.projects_json.map((proj, i) => (
                      <div key={i} className="p-4 rounded-xl border border-slate-200 space-y-2 bg-white flex flex-col justify-between">
                        <div>
                          <div className="flex items-center justify-between">
                            <h4 className="font-bold text-sm text-slate-900">{proj.name || "Project"}</h4>
                            {proj.role && <span className="text-[11px] font-semibold text-indigo-600">{proj.role}</span>}
                          </div>
                          {proj.description && <p className="text-xs text-slate-600 mt-1">{proj.description}</p>}
                        </div>
                        {proj.technologies && proj.technologies.length > 0 && (
                          <div className="flex flex-wrap gap-1 pt-2 border-t border-slate-100">
                            {proj.technologies.map((t, tid) => (
                              <span key={tid} className="text-[10px] px-2 py-0.5 rounded-sm bg-slate-100 text-slate-600 font-mono">
                                {t}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Education */}
              {candidate.education_json && candidate.education_json.length > 0 && (
                <div className="space-y-2">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">Education</h3>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {candidate.education_json.map((edu, i) => (
                      <div key={i} className="p-3 rounded-lg border border-slate-200 bg-white">
                        <h4 className="font-bold text-xs text-slate-900">{edu.degree} {edu.field ? `in ${edu.field}` : ""}</h4>
                        <p className="text-xs text-slate-600">{edu.institution}</p>
                        {(edu.start_year || edu.end_year) && (
                          <p className="text-[11px] text-slate-400 font-mono mt-1">
                            {edu.start_year || ""} - {edu.end_year || ""}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            /* Evidence Inspector Tab */
            <div className="space-y-4">
              <div className="p-3 bg-indigo-50 border border-indigo-100 text-indigo-900 text-xs rounded-xl font-medium">
                💡 Every claim extracted by Candidate Intelligence Agent is grounded in source verbatim text quotes from the submitted resume.
              </div>

              {loadingEvidence ? (
                <p className="text-xs text-slate-500 py-4">Loading candidate evidence claims...</p>
              ) : evidenceItems.length === 0 ? (
                <p className="text-xs text-slate-500 py-4">No evidence claims found.</p>
              ) : (
                <div className="space-y-3">
                  {evidenceItems.map((item, idx) => {
                    const confidencePct = Math.round(item.confidence * 100);
                    return (
                      <div key={item.id || idx} className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs space-y-3">
                        <div className="flex items-start justify-between gap-2">
                          <div className="space-y-1">
                            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                              Evidence #{idx + 1} • {item.evidence_type}
                            </span>
                            <h4 className="font-bold text-sm text-slate-900 leading-snug">{item.claim}</h4>
                          </div>
                          <span
                            className={`text-xs px-2.5 py-1 rounded-full font-bold shrink-0 ${
                              confidencePct >= 90
                                ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                                : "bg-amber-50 text-amber-700 border border-amber-200"
                            }`}
                          >
                            {confidencePct}% Extraction Confidence
                          </span>
                        </div>

                        {/* Source Verbatim Quote */}
                        <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 font-mono text-xs text-slate-700 space-y-1">
                          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 block">
                            Source Verbatim Quote ({item.source_location || "Resume text"}):
                          </span>
                          <p className="italic font-sans text-slate-800">&ldquo;{item.source_text}&rdquo;</p>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
