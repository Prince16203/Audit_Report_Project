"use client";

import { useEffect, useRef, useState } from "react";
import {
  STATUS_LABEL,
  api,
  errorMessage,
  type Checkpoint,
  type Clause,
  type ClauseScore,
  type Status,
} from "@/lib/api";

type RowState = { kind: "saving" } | { kind: "saved" } | { kind: "error"; message: string };
type Filter = "all" | "unanswered" | "action";

const STATUSES: Status[] = ["FULL", "PARTIAL", "NOT_COMPLIED", "NA"];

const STATUS_STYLE: Record<Status | "none", string> = {
  FULL: "border-green-400 bg-green-50",
  PARTIAL: "border-amber-400 bg-amber-50",
  NOT_COMPLIED: "border-red-400 bg-red-50",
  NA: "border-slate-300 bg-slate-100",
  none: "border-slate-300 bg-white",
};

interface Props {
  auditId: string;
  initial: Clause[];
  clauseScores: ClauseScore[];
  canEdit: boolean;
  onSaved: () => void;
}

export default function ChecklistGrid({ auditId, initial, clauseScores, canEdit, onSaved }: Props) {
  const [clauses, setClauses] = useState<Clause[]>(initial);
  const [rowState, setRowState] = useState<Record<string, RowState>>({});
  const [filter, setFilter] = useState<Filter>("all");
  const latest = useRef<Clause[]>(initial);
  const timers = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map());
  const container = useRef<HTMLDivElement>(null);

  function find(clauseNo: number, cpNo: number): Checkpoint | undefined {
    return latest.current.find((c) => c.no === clauseNo)?.checkpoints.find((p) => p.no === cpNo);
  }

  async function persist(clauseNo: number, cpNo: number) {
    const cp = find(clauseNo, cpNo);
    if (!cp || !cp.status) return;
    const key = `${clauseNo}-${cpNo}`;
    setRowState((s) => ({ ...s, [key]: { kind: "saving" } }));
    try {
      await api.saveResponse(auditId, {
        clause_no: clauseNo,
        checkpoint_no: cpNo,
        status: cp.status,
        finding: cp.finding?.trim() || null,
        documents: cp.documents?.trim() || null,
      });
      setRowState((s) => ({ ...s, [key]: { kind: "saved" } }));
      onSaved();
    } catch (e) {
      setRowState((s) => ({ ...s, [key]: { kind: "error", message: errorMessage(e) } }));
    }
  }

  function change(
    clauseNo: number,
    cpNo: number,
    patch: Partial<Pick<Checkpoint, "status" | "finding" | "documents">>,
    delayMs: number,
  ) {
    const next = latest.current.map((c) =>
      c.no !== clauseNo
        ? c
        : { ...c, checkpoints: c.checkpoints.map((p) => (p.no === cpNo ? { ...p, ...patch } : p)) },
    );
    latest.current = next;
    setClauses(next);

    const key = `${clauseNo}-${cpNo}`;
    const old = timers.current.get(key);
    if (old) clearTimeout(old);
    timers.current.set(
      key,
      setTimeout(() => {
        timers.current.delete(key);
        void persist(clauseNo, cpNo);
      }, delayMs),
    );
  }

  // Save anything still waiting for its debounce timer if the page is left.
  useEffect(() => {
    const pending = timers.current;
    return () => {
      for (const [key, timer] of pending) {
        clearTimeout(timer);
        const [c, p] = key.split("-").map(Number);
        void persist(c, p);
      }
      pending.clear();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function setAllOpen(open: boolean) {
    container.current?.querySelectorAll("details").forEach((d) => {
      d.open = open;
    });
  }

  function visible(cp: Checkpoint): boolean {
    if (filter === "unanswered") return cp.status === null;
    if (filter === "action") return cp.status === "PARTIAL" || cp.status === "NOT_COMPLIED";
    return true;
  }

  const scoreByClause = new Map(clauseScores.map((s) => [s.no, s]));

  return (
    <div ref={container}>
      <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
        <span className="text-slate-500">Show:</span>
        {(
          [
            ["all", "All"],
            ["unanswered", "Unanswered"],
            ["action", "Needs action"],
          ] as [Filter, string][]
        ).map(([value, label]) => (
          <button
            key={value}
            type="button"
            onClick={() => setFilter(value)}
            className={`rounded-full border px-3 py-1 ${
              filter === value ? "border-slate-900 bg-slate-900 text-white" : "border-slate-300 bg-white"
            }`}
          >
            {label}
          </button>
        ))}
        <span className="ml-auto flex gap-2">
          <button type="button" onClick={() => setAllOpen(true)} className="text-slate-600 underline">
            Expand all
          </button>
          <button type="button" onClick={() => setAllOpen(false)} className="text-slate-600 underline">
            Collapse all
          </button>
        </span>
      </div>

      <div className="space-y-3">
        {clauses.map((clause, idx) => {
          const rows = clause.checkpoints.filter(visible);
          if (rows.length === 0) return null;
          const s = scoreByClause.get(clause.no);
          return (
            <details key={clause.no} open={idx === 0} className="rounded-lg border border-slate-200 bg-white">
              <summary className="flex cursor-pointer items-center justify-between gap-4 p-4 font-medium">
                <span>
                  {clause.no}. {clause.name}
                  <span className="ml-2 text-xs font-normal text-slate-500">Ref {clause.ref}</span>
                </span>
                <span
                  className="rounded-full px-3 py-1 text-xs font-semibold text-slate-900"
                  style={{ backgroundColor: s?.band ? `${s.band.color}55` : "#e2e8f0" }}
                >
                  {s?.pct === null || s === undefined ? "–" : `${Math.round(s.pct)}%`}
                </span>
              </summary>

              <div className="divide-y divide-slate-100 border-t border-slate-100">
                {rows.map((cp) => {
                  const key = `${clause.no}-${cp.no}`;
                  const st = rowState[key];
                  return (
                    <div key={key} className="p-4">
                      <p className="text-sm font-medium text-slate-800">{cp.text}</p>
                      <div className="mt-3 grid gap-3 md:grid-cols-12">
                        <select
                          aria-label="Compliance status"
                          disabled={!canEdit}
                          value={cp.status ?? ""}
                          onChange={(e) =>
                            change(clause.no, cp.no, { status: (e.target.value || null) as Status | null }, 0)
                          }
                          className={`rounded border px-2 py-2 text-sm md:col-span-3 ${STATUS_STYLE[cp.status ?? "none"]}`}
                        >
                          <option value="" disabled>
                            Choose status
                          </option>
                          {STATUSES.map((v) => (
                            <option key={v} value={v}>
                              {STATUS_LABEL[v]}
                            </option>
                          ))}
                        </select>
                        <input
                          aria-label="Documents verified"
                          disabled={!canEdit}
                          value={cp.documents ?? ""}
                          onChange={(e) => change(clause.no, cp.no, { documents: e.target.value }, 700)}
                          placeholder="Documents verified"
                          className="rounded border border-slate-300 px-3 py-2 text-sm md:col-span-3"
                        />
                        <textarea
                          aria-label="Finding"
                          disabled={!canEdit}
                          value={cp.finding ?? ""}
                          onChange={(e) => change(clause.no, cp.no, { finding: e.target.value }, 700)}
                          placeholder="Finding / observation"
                          rows={2}
                          className="rounded border border-slate-300 px-3 py-2 text-sm md:col-span-6"
                        />
                      </div>
                      <div className="mt-1 h-4 text-xs">
                        {st?.kind === "saving" && <span className="text-slate-500">Saving…</span>}
                        {st?.kind === "saved" && <span className="text-green-700">Saved</span>}
                        {st?.kind === "error" && <span className="text-red-600">{st.message}</span>}
                        {!st && canEdit && cp.status === null && (cp.finding || cp.documents) && (
                          <span className="text-amber-700">Choose a status to save this row.</span>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </details>
          );
        })}
      </div>
    </div>
  );
}