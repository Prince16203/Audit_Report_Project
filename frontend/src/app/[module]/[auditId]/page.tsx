"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import ChecklistGrid from "@/components/ChecklistGrid";
import ClauseChart from "@/components/ClauseChart";
import ScoreSummary from "@/components/ScoreSummary";
import SummaryPanel from "@/components/SummaryPanel";
import { MODULES, api, errorMessage, isModule, type Checklist, type Me, type Score } from "@/lib/api";

export default function AuditPage() {
  const { module, auditId } = useParams<{ module: string; auditId: string }>();
  const [checklist, setChecklist] = useState<Checklist | null>(null);
  const [score, setScore] = useState<Score | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.checklist(auditId), api.score(auditId), api.me()])
      .then(([c, s, m]) => {
        if (cancelled) return;
        setChecklist(c);
        setScore(s);
        setMe(m);
      })
      .catch((e) => {
        if (!cancelled) setError(errorMessage(e));
      });
    return () => {
      cancelled = true;
    };
  }, [auditId]);

  const refreshScore = useCallback(() => {
    api
      .score(auditId)
      .then(setScore)
      .catch((e) => setError(errorMessage(e)));
  }, [auditId]);

  if (!isModule(module)) return <p className="text-red-600">Unknown module.</p>;
  if (error) {
    return (
      <div>
        <Link href={`/${module}`} className="text-sm text-slate-600 underline">
          ← Back to audits
        </Link>
        <p className="mt-4 rounded bg-red-50 p-3 text-sm text-red-700">{error}</p>
      </div>
    );
  }
  if (!checklist || !score || !me) return <p className="text-slate-500">Loading…</p>;

  const { audit } = checklist;
  const role = me.roles[audit.module];
  const locked = audit.status === "final";
  const canEdit = (role === "admin" || role === "auditor") && !locked;

  return (
    <div className="space-y-4">
      <div>
        <Link href={`/${module}`} className="text-sm text-slate-600 underline">
          ← {MODULES[module]} audits
        </Link>
        <h1 className="mt-1 text-2xl font-semibold">{audit.title}</h1>
        <p className="text-sm text-slate-500">
          {audit.period_label ?? "No period"} · status {audit.status} · checklist v{audit.template_version} · your role: {role}
        </p>
        {!canEdit && (
          <p className="mt-2 rounded bg-slate-100 p-2 text-sm text-slate-700">
            {locked ? "This audit is final and read-only." : "You have read-only access to this audit."}
          </p>
        )}
      </div>

      <div className="sticky top-0 z-10 bg-slate-50 py-2">
        <ScoreSummary score={score} />
      </div>

      <details className="rounded-lg border border-slate-200 bg-white p-4" open>
        <summary className="cursor-pointer font-medium">Clause-wise compliance</summary>
        <div className="mt-3">
          <ClauseChart clauses={score.clauses} />
        </div>
      </details>

      <details className="rounded-lg border border-slate-200 bg-white p-4" open>
        <summary className="cursor-pointer font-medium">Executive summary</summary>
        <div className="mt-3">
          <SummaryPanel auditId={auditId} canEdit={role === "admin" || role === "auditor"} />
        </div>
      </details>

      <ChecklistGrid
        auditId={auditId}
        initial={checklist.clauses}
        clauseScores={score.clauses}
        canEdit={canEdit}
        onSaved={refreshScore}
      />
    </div>
  );
}