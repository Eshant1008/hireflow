"use client";

import { useEffect, useState } from "react";
import {
  CandidateSearchResponse,
  CandidateSearchResult,
} from "@/types";
import { searchCandidates, fetchSearchSuggestions } from "@/lib/api-client";

interface CandidateSearchDashboardProps {
  activeJobId?: string;
  onSelectCandidate?: (candidateId: string, candidateName: string) => void;
}

export default function CandidateSearchDashboard({
  activeJobId,
  onSelectCandidate,
}: CandidateSearchDashboardProps) {
  const [query, setQuery] = useState<string>("");
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [searchResponse, setSearchResponse] = useState<CandidateSearchResponse | null>(null);

  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Filters state
  const [sourceFilter, setSourceFilter] = useState<string>("any");
  const [coverageFilter, setCoverageFilter] = useState<string>("all");

  // Evidence Drawer State
  const [selectedResult, setSelectedResult] = useState<CandidateSearchResult | null>(null);

  useEffect(() => {
    fetchSearchSuggestions()
      .then((res) => setSuggestions(res.suggestions))
      .catch(() => {});
  }, []);

  const handleExecuteSearch = async (
    searchQuery?: string,
    overrideSource?: string,
    overrideCoverage?: string
  ) => {
    const q = searchQuery ?? query;
    if (!q.trim()) return;

    setLoading(true);
    setError(null);
    try {
      const resp = await searchCandidates(
        q.trim(),
        1,
        20,
        overrideSource ?? sourceFilter,
        overrideCoverage ?? coverageFilter,
        activeJobId
      );
      setSearchResponse(resp);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Search failed to execute.");
    } finally {
      setLoading(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      handleExecuteSearch();
    }
  };

  const handleSuggestionClick = (sug: string) => {
    setQuery(sug);
    handleExecuteSearch(sug);
  };

  return (
    <div className="space-y-6">
      {/* Header Search Box Card */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs space-y-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900">
            Natural-Language Candidate Pool Search
          </h2>
          <p className="text-xs text-slate-500 mt-1">
            Search candidates using evidence-grounded queries • Zero candidate scoring • Traceable source claims.
          </p>
        </div>

        {/* Input Box */}
        <div className="flex gap-2">
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="e.g. Find candidates with Python and FastAPI who have validated AWS experience..."
            className="flex-1 border border-slate-300 rounded-lg p-3 text-xs text-slate-900 bg-white font-medium focus:outline-indigo-600"
          />
          <button
            type="button"
            onClick={() => handleExecuteSearch()}
            disabled={loading || !query.trim()}
            className="px-5 py-3 bg-indigo-600 hover:bg-indigo-700 disabled:bg-indigo-300 text-white rounded-lg text-xs font-bold transition-colors flex items-center space-x-2 shrink-0 shadow-xs"
          >
            {loading ? (
              <>
                <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                <span>Searching...</span>
              </>
            ) : (
              <span>🔍 Search Candidate Pool</span>
            )}
          </button>
        </div>

        {/* Preset Suggestion Query Pills */}
        {suggestions.length > 0 && (
          <div className="space-y-1.5 pt-1">
            <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider block">
              Suggested Recruiter Queries:
            </span>
            <div className="flex flex-wrap gap-2">
              {suggestions.map((sug, i) => (
                <button
                  key={i}
                  type="button"
                  onClick={() => handleSuggestionClick(sug)}
                  className="px-2.5 py-1 bg-slate-50 hover:bg-indigo-50 hover:text-indigo-700 text-slate-600 border border-slate-200 rounded-md text-[11px] font-semibold transition-colors"
                >
                  &quot;{sug}&quot;
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {error && (
        <div className="p-4 bg-rose-50 border border-rose-200 rounded-lg text-xs font-medium text-rose-800">
          {error}
        </div>
      )}

      {/* Active Search Results View */}
      {searchResponse && (
        <div className="space-y-6">
          {/* Search Plan Interpretation Preview */}
          <div className="bg-slate-900 text-white p-5 rounded-xl space-y-2 shadow-xs">
            <div className="flex items-center justify-between border-b border-slate-800 pb-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-indigo-400">
                AI Search Plan Interpretation (Transparent Parsing)
              </h3>
              <span className="text-[10px] text-slate-400 font-mono">
                Match Mode: {searchResponse.search_plan.match_mode}
              </span>
            </div>
            <p className="text-xs text-slate-200 font-medium">
              {searchResponse.search_plan.interpretation_summary || "Parsed structured criteria from recruiter query."}
            </p>
            <div className="flex flex-wrap gap-3 pt-1 text-[11px] text-slate-400 font-semibold">
              <span>Skills: {searchResponse.search_plan.skills.join(", ") || "Any"}</span>
              <span>Excluded (NOT): {searchResponse.search_plan.excluded_terms?.join(", ") || "None"}</span>
              <span>Source: {searchResponse.search_plan.evidence_source.toUpperCase()}</span>
              <span>Coverage Filters: {searchResponse.search_plan.coverage_filters.length}</span>
              <span>Mode: {searchResponse.search_plan.retrieval_mode}</span>
            </div>
          </div>

          {/* Results Control Bar */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between border-b border-slate-200 pb-3 gap-3">
            <h3 className="text-sm font-bold text-slate-900">
              Candidate Results ({searchResponse.total} matched)
            </h3>

            <div className="flex flex-wrap items-center gap-3 text-xs">
              <div className="flex items-center space-x-1.5">
                <span className="font-semibold text-slate-600">Source:</span>
                <select
                  value={sourceFilter}
                  onChange={(e) => {
                    const next = e.target.value;
                    setSourceFilter(next);
                    if (query.trim()) handleExecuteSearch(query, next, coverageFilter);
                  }}
                  className="border border-slate-300 rounded p-1 font-medium bg-white text-slate-800"
                >
                  <option value="any">All Sources (Resume & Interview)</option>
                  <option value="resume">Resume Only</option>
                  <option value="interview">Interview Only</option>
                </select>
              </div>

              <div className="flex items-center space-x-1.5">
                <span className="font-semibold text-slate-600">Coverage:</span>
                <select
                  value={coverageFilter}
                  onChange={(e) => {
                    const next = e.target.value;
                    setCoverageFilter(next);
                    if (query.trim()) handleExecuteSearch(query, sourceFilter, next);
                  }}
                  className="border border-slate-300 rounded p-1 font-medium bg-white text-slate-800"
                >
                  <option value="all">All Coverage States</option>
                  <option value="VALIDATED">Validated</option>
                  <option value="PARTIALLY_VALIDATED">Partially Validated</option>
                  <option value="NEEDS_VALIDATION">Needs Validation</option>
                  <option value="NOT_EVALUATED">Not Evaluated</option>
                </select>
              </div>
            </div>
          </div>

          {/* Empty State when no candidates match */}
          {searchResponse.results.length === 0 ? (
            <div className="bg-slate-50 p-12 rounded-xl border border-dashed border-slate-300 text-center space-y-3">
              <div className="w-10 h-10 bg-slate-200 text-slate-600 rounded-full flex items-center justify-center mx-auto text-lg font-bold">
                🔍
              </div>
              <h4 className="text-sm font-bold text-slate-800">No candidates matched the current evidence criteria</h4>
              <p className="text-xs text-slate-600 max-w-md mx-auto">
                Try using broader skill terms, switching source filters to &quot;All Sources&quot;, or removing specific requirement coverage filters.
              </p>
            </div>
          ) : (
            /* Results Grid */
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {searchResponse.results.map((cand) => (
                <div
                  key={cand.candidate_id}
                  className="bg-white p-5 rounded-xl border border-slate-200 shadow-xs hover:border-slate-300 transition-colors space-y-4 flex flex-col justify-between"
                >
                  <div className="space-y-3">
                    {/* Header Name & Source Pills */}
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h4 className="text-base font-bold text-slate-900">{cand.candidate_name}</h4>
                        {cand.candidate_email && (
                          <p className="text-xs text-slate-500">{cand.candidate_email}</p>
                        )}
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {cand.source_types.map((st) => (
                          <span
                            key={st}
                            className="px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider bg-slate-100 text-slate-700 border border-slate-200"
                          >
                            {st}
                          </span>
                        ))}
                      </div>
                    </div>

                    {/* Matched Criteria Pills */}
                    {cand.matched_criteria.length > 0 && (
                      <div className="space-y-1">
                        <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block">
                          Matched Criteria:
                        </span>
                        <div className="flex flex-wrap gap-1.5">
                          {cand.matched_criteria.map((mc, idx) => (
                            <span
                              key={idx}
                              className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-indigo-50 text-indigo-700 border border-indigo-200"
                            >
                              {mc}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Match Factual Explanation */}
                    <div className="bg-slate-50 p-3 rounded-lg border border-slate-100 text-xs text-slate-700 font-medium">
                      {cand.match_explanation}
                    </div>
                  </div>

                  {/* Actions Bar */}
                  <div className="flex items-center justify-between pt-3 border-t border-slate-100 text-xs">
                    <button
                      type="button"
                      onClick={() => setSelectedResult(cand)}
                      className="px-3 py-1.5 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-bold rounded-lg transition-colors border border-indigo-200"
                    >
                      View Evidence ({cand.evidence.length})
                    </button>

                    {onSelectCandidate && (
                      <button
                        type="button"
                        onClick={() => onSelectCandidate(cand.candidate_id, cand.candidate_name)}
                        className="px-3 py-1.5 bg-slate-800 hover:bg-slate-900 text-white font-bold rounded-lg transition-colors"
                      >
                        Open Candidate →
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Result Evidence Drawer Modal */}
      {selectedResult && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs flex justify-end z-50">
          <div className="w-full max-w-lg bg-white h-full shadow-2xl p-6 overflow-y-auto space-y-6">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <div>
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500">Search Match Evidence</span>
                <h3 className="text-base font-bold text-slate-900">{selectedResult.candidate_name}</h3>
              </div>
              <button
                type="button"
                onClick={() => setSelectedResult(null)}
                className="text-slate-400 hover:text-slate-600 text-lg font-bold"
              >
                ✕
              </button>
            </div>

            <div className="space-y-4 text-xs">
              <h4 className="font-bold text-slate-800 text-xs uppercase tracking-wider">
                Matching Evidence Claims ({selectedResult.evidence.length})
              </h4>

              <div className="space-y-3">
                {selectedResult.evidence.map((ev, i) => (
                  <div key={i} className="bg-slate-50 p-3.5 rounded-lg border border-slate-200 space-y-1.5">
                    <div className="flex justify-between items-center text-[10px] font-semibold text-slate-500">
                      <span className="uppercase text-indigo-700 font-bold">{ev.source_type} Evidence</span>
                      <span>{ev.source_location || "Source"}</span>
                    </div>
                    <p className="text-slate-900 font-semibold text-xs">&quot;{ev.claim}&quot;</p>
                  </div>
                ))}
              </div>

              {selectedResult.coverage_matches.length > 0 && (
                <div className="pt-3 border-t border-slate-200 space-y-2">
                  <h4 className="font-bold text-slate-800 text-xs uppercase tracking-wider">
                    Requirement Coverage States
                  </h4>
                  <div className="space-y-2">
                    {selectedResult.coverage_matches.map((cm, i) => (
                      <div key={i} className="bg-indigo-50/50 p-3 rounded-lg border border-indigo-100 flex justify-between items-center">
                        <span className="font-bold text-slate-900">{cm.requirement_name}</span>
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-white text-indigo-700 border border-indigo-200">
                          {cm.status}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="pt-4 border-t border-slate-200 flex justify-end">
              <button
                type="button"
                onClick={() => setSelectedResult(null)}
                className="px-4 py-2 bg-slate-800 hover:bg-slate-900 text-white rounded-lg text-xs font-bold"
              >
                Close Drawer
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
