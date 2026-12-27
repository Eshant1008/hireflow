"use client";

interface PipelineStatusBannerProps {
  hasJob: boolean;
  hasRequirements: boolean;
  hasCandidate: boolean;
  hasMapping: boolean;
  hasInterviewPlan: boolean;
  hasAnswers: boolean;
  hasReport: boolean;
  hasDecision?: boolean;
}

export default function PipelineStatusBanner({
  hasJob,
  hasRequirements,
  hasCandidate,
  hasMapping,
  hasInterviewPlan,
  hasAnswers,
  hasReport,
  hasDecision = false,
}: PipelineStatusBannerProps) {
  const stages = [
    { id: "job", name: "1. Job", completed: hasJob },
    { id: "reqs", name: "2. Requirements", completed: hasRequirements },
    { id: "cand", name: "3. Candidates", completed: hasCandidate },
    { id: "map", name: "4. Mapping", completed: hasMapping },
    { id: "plan", name: "5. Interview Plan", completed: hasInterviewPlan },
    { id: "ans", name: "6. Answers", completed: hasAnswers },
    { id: "rep", name: "7. Report", completed: hasReport },
    { id: "human", name: "8. Decision", completed: hasDecision },
  ];

  return (
    <div className="bg-slate-900 text-white p-4 rounded-xl shadow-xs space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-xs font-bold uppercase tracking-wider text-indigo-400">
          HireFlow Pipeline Status (Live Database State)
        </h3>
        <span className="text-[10px] text-slate-400 font-mono">
          Zero-Score • Evidence Traceability • Human Decision
        </span>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2">
        {stages.map((st) => (
          <div
            key={st.id}
            className={`p-2 rounded-lg border text-center transition-all ${
              st.completed
                ? "bg-indigo-950/80 border-indigo-500/50 text-indigo-100"
                : "bg-slate-800/50 border-slate-700/50 text-slate-400"
            }`}
          >
            <div className="flex items-center justify-center space-x-1.5">
              <span className={`w-2 h-2 rounded-full ${st.completed ? "bg-emerald-400" : "bg-slate-600"}`} />
              <span className="font-bold text-[11px] truncate">{st.name}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
