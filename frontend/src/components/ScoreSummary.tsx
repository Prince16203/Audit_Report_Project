import type { Score, Status } from "@/lib/api";

const CHIPS: { key: Status; label: string; cls: string }[] = [
  { key: "FULL", label: "Full", cls: "bg-green-100 text-green-800" },
  { key: "PARTIAL", label: "Partial", cls: "bg-amber-100 text-amber-800" },
  { key: "NOT_COMPLIED", label: "Not complied", cls: "bg-red-100 text-red-800" },
  { key: "NA", label: "NA", cls: "bg-slate-100 text-slate-700" },
];

export default function ScoreSummary({ score }: { score: Score }) {
  const total = score.answered + score.unanswered;
  const progress = total ? Math.round((100 * score.answered) / total) : 0;
  const color = score.band?.color ?? "#94a3b8";

  return (
    <div className="flex flex-wrap items-center gap-x-8 gap-y-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div>
        <div className="text-xs uppercase tracking-wide text-slate-500">Overall compliance</div>
        <div className="flex items-baseline gap-2">
          <span className="text-4xl font-semibold" style={{ color }}>
            {score.pct === null ? "–" : `${score.pct.toFixed(1)}%`}
          </span>
          <span className="text-sm text-slate-500">
            {score.total_score} / {score.total_max}
            {score.band ? ` · ${score.band.label}` : ""}
          </span>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        {CHIPS.map((c) => (
          <span key={c.key} className={`rounded-full px-3 py-1 text-xs font-medium ${c.cls}`}>
            {c.label}: {score.counts[c.key]}
          </span>
        ))}
      </div>

      <div className="min-w-48 flex-1">
        <div className="flex justify-between text-xs text-slate-500">
          <span>
            Answered {score.answered} of {total}
          </span>
          <span>{progress}%</span>
        </div>
        <div className="mt-1 h-2 rounded bg-slate-200">
          <div className="h-2 rounded bg-slate-700" style={{ width: `${progress}%` }} />
        </div>
        {score.unanswered > 0 && (
          <p className="mt-1 text-xs text-slate-500">
            Score covers answered checkpoints only.
          </p>
        )}
      </div>
    </div>
  );
}