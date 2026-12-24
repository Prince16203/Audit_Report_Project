"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { MODULES, api, errorMessage, isModule, type Audit, type Me } from "@/lib/api";

export default function ModulePage() {
  const { module } = useParams<{ module: string }>();
  const router = useRouter();
  const [audits, setAudits] = useState<Audit[] | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [period, setPeriod] = useState("");
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.listAudits(), api.me()])
      .then(([a, m]) => {
        if (cancelled) return;
        setAudits(a.filter((x) => x.module === module));
        setMe(m);
      })
      .catch((e) => {
        if (!cancelled) setError(errorMessage(e));
      });
    return () => {
      cancelled = true;
    };
  }, [module]);

  if (!isModule(module)) return <p className="text-red-600">Unknown module.</p>;

  const role = me?.roles[module];
  const canCreate = role === "admin" || role === "auditor";

  async function create(e: React.FormEvent) {
    e.preventDefault();
    if (!isModule(module)) return;
    setCreating(true);
    setError(null);
    try {
      const audit = await api.createAudit({
        module,
        title: title.trim(),
        period_label: period.trim() || null,
      });
      router.push(`/${module}/${audit.id}`);
    } catch (err) {
      setError(errorMessage(err));
      setCreating(false);
    }
  }

  return (
    <div>
      <h1 className="text-2xl font-semibold">{MODULES[module]} audits</h1>
      {role && <p className="mt-1 text-sm text-slate-500">Your role: {role}</p>}
      {error && <p className="mt-4 rounded bg-red-50 p-3 text-sm text-red-700">{error}</p>}

      {canCreate && (
        <form onSubmit={create} className="mt-6 flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 bg-white p-4">
          <label className="flex flex-col gap-1 text-sm">
            Title
            <input
              required
              minLength={3}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder={`${MODULES[module]} audit`}
              className="w-72 rounded border border-slate-300 px-3 py-2"
            />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            Period
            <input
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
              placeholder="July to Sep 2026"
              className="w-48 rounded border border-slate-300 px-3 py-2"
            />
          </label>
          <button
            type="submit"
            disabled={creating}
            className="rounded bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {creating ? "Creating..." : "New audit"}
          </button>

          <Link
            href={`/${module}/import`}
            className="ml-auto rounded border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:border-slate-500"
          >
            Import from Excel
          </Link>

        </form>
      )}

      <div className="mt-6 space-y-2">
        {audits === null && !error && <p className="text-slate-500">Loading...</p>}
        {audits?.length === 0 && <p className="text-slate-500">No audits yet.</p>}
        {audits?.map((a) => (
          <Link
            key={a.id}
            href={`/${module}/${a.id}`}
            className="flex items-center justify-between rounded-lg border border-slate-200 bg-white p-4 hover:border-slate-400"
          >
            <div>
              <div className="font-medium">{a.title}</div>
              <div className="text-sm text-slate-500">
                {a.period_label ?? "No period"} · created {new Date(a.created_at).toLocaleDateString()}
              </div>
            </div>
            <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
              {a.status}
            </span>
          </Link>
        ))}
      </div>
    </div>
  );
}