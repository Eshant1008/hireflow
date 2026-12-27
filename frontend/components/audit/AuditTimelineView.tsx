"use client";

import { useEffect, useState } from "react";
import { AuditItem } from "@/types";
import { fetchAuditEvents } from "@/lib/api-client";

interface AuditTimelineViewProps {
  jobId?: string;
  candidateId?: string;
}

export default function AuditTimelineView({
  jobId,
  candidateId,
}: AuditTimelineViewProps) {
  const [events, setEvents] = useState<AuditItem[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [actorFilter, setActorFilter] = useState<string>("ALL");
  const [expandedId, setExpandedId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchAuditEvents({
      jobId,
      candidateId,
      actorType: actorFilter !== "ALL" ? actorFilter.toLowerCase() : undefined,
      limit: 100,
    })
      .then((data) => {
        if (active) {
          setEvents(data);
          setError(null);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load audit events.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [jobId, candidateId, actorFilter]);

  const getActionBadgeClass = (action: string, actorType: string) => {
    if (actorType === "recruiter") {
      return "bg-purple-100 text-purple-800 border-purple-200 font-bold";
    }
    if (action.includes("REPORT")) {
      return "bg-indigo-50 text-indigo-700 border-indigo-200 font-bold";
    }
    if (action.includes("VALIDATED") || action.includes("COMPLETED")) {
      return "bg-emerald-50 text-emerald-700 border-emerald-200 font-semibold";
    }
    if (action.includes("SEARCH")) {
      return "bg-amber-50 text-amber-800 border-amber-200 font-semibold";
    }
    return "bg-slate-100 text-slate-700 border-slate-200 font-medium";
  };

  if (loading) {
    return (
      <div className="bg-white p-12 rounded-xl border border-slate-200 text-center space-y-4">
        <div className="inline-block w-8 h-8 border-4 border-indigo-600 border-t-transparent rounded-full animate-spin" />
        <p className="text-sm font-medium text-slate-600">Loading audit trail history...</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header Controls */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900">
            System & Recruiter Audit Trail
          </h2>
          <p className="text-xs text-slate-500 mt-1">
            Complete timestamped audit trail of AI agent actions, recruiter edits, coverage updates, and reports.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          {["ALL", "SYSTEM", "RECRUITER"].map((actor) => (
            <button
              key={actor}
              type="button"
              onClick={() => setActorFilter(actor)}
              className={`px-3 py-1.5 rounded-lg font-bold transition-colors ${
                actorFilter === actor
                  ? "bg-indigo-600 text-white shadow-xs"
                  : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
              }`}
            >
              {actor} Actions
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="p-4 bg-rose-50 border border-rose-200 rounded-lg text-xs font-medium text-rose-800">
          {error}
        </div>
      )}

      {/* Audit Events Timeline List */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs space-y-4">
        <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
          Audit Event History ({events.length} events recorded)
        </h3>

        {events.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-500 italic border border-dashed border-slate-200 rounded-lg">
            No audit events found matching filters.
          </div>
        ) : (
          <div className="relative pl-6 border-l-2 border-slate-200 space-y-4 my-2 text-xs">
            {events.map((ev) => {
              const isExpanded = expandedId === ev.id;
              const dt = new Date(ev.timestamp);

              return (
                <div key={ev.id} className="relative">
                  <div className={`absolute -left-[31px] top-1 w-4 h-4 rounded-full border-2 border-white ring-2 ${ev.actor_type === "recruiter" ? "bg-purple-600 ring-purple-100" : "bg-indigo-600 ring-indigo-100"}`} />

                  <div className="bg-slate-50 p-4 rounded-lg border border-slate-200 space-y-2 hover:border-slate-300 transition-colors">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className={`px-2.5 py-0.5 rounded border text-[11px] uppercase tracking-wider ${getActionBadgeClass(ev.action, ev.actor_type)}`}>
                          {ev.action.replace(/_/g, " ")}
                        </span>
                        <span className="font-semibold text-slate-600 text-[11px] uppercase">
                          Actor: {ev.actor_type} ({ev.actor_id || "system"})
                        </span>
                      </div>
                      <span className="text-[11px] text-slate-500 font-mono font-medium">
                        {dt.toLocaleDateString()} {dt.toLocaleTimeString()}
                      </span>
                    </div>

                    {/* Expandable JSON Details */}
                    {ev.details && (
                      <div>
                        <button
                          type="button"
                          onClick={() => setExpandedId(isExpanded ? null : ev.id)}
                          className="text-[11px] text-indigo-600 hover:text-indigo-800 font-bold transition-colors"
                        >
                          {isExpanded ? "▲ Hide Event Metadata" : "▼ Inspect Event Metadata"}
                        </button>

                        {isExpanded && (
                          <pre className="mt-2 p-3 bg-slate-900 text-slate-200 text-[11px] font-mono rounded-lg overflow-x-auto">
                            {JSON.stringify(ev.details, null, 2)}
                          </pre>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
