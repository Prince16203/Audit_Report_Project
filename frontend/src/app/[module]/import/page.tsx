"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  MODULES,
  api,
  errorMessage,
  isModule,
  type ImportPreview,
  type Me,
  type Status,
} from "@/lib/api";

const COUNT_LABEL: Record<Status, string> = {
  FULL: "Full",
  PARTIAL: "Partial",
  NOT_COMPLIED: "Not complied",
  NA: "NA",
};

export default function ImportPage() {
  const { module } = useParams<{ module: string }>();
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [period, setPeriod] = useState("");
  const [sheet, setSheet] = useState("");
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [newVersion, setNewVersion] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .me()
      .then((m) => {
        if (!cancelled) setMe(m);
      })
      .catch((e) => {
        if (!cancelled) setError(errorMessage(e));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!isModule(module)) return <p className="text-red-600">Unknown module.</p>;

  const role = me?.roles[module];
  const canImport = role === "admin" || role === "auditor";
  const isAdmin = role === "admin";

  function baseForm(f: File): FormData {
    const form = new FormData();
    form.append("module", module);
    form.append("file", f);
    if (sheet.trim()) form.append("sheet", sheet.trim());
    return form;
  }

  async function check() {
    if (!file) return;
    setBusy(true);
    setError(null);
    setPreview(null);
    setNewVersion(false);
    try {
      setPreview(await api.previewImport(baseForm(file)));
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  async function create() {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const form = baseForm(file);
      form.append("title", title.trim());
      if (period.trim()) form.append("period_label", period.trim());
      if (newVersion) form.append("create_new_template", "true");
      const audit = await api.importExcel(form);
      router.push(`/${module}/${audit.id}`);
    } catch (e) {
      setError(errorMessage(e));
      setBusy(false);
    }
  }

  const needsVersion = preview?.requires_new_version ?? false;
  const readyToCreate =
    !!preview?.can_import && title.trim().length >= 3 && (!needsVersion || (newVersion && isAdmin));

  return (
    <div className="space-y-5">
      <div>
        <Link href={`/${module}`} className="text-sm text-slate-600 underline">
          ← {MODULES[module]} audits
        </Link>
        <h1 className="mt-1 text-2xl font-semibold">Import {MODULES[module]} audit from Excel</h1>
        <p className="mt-1 text-sm text-slate-600">
          Upload a completed audit workbook (.xlsx). The checklist, statuses, findings and documents
          are read from the sheet. Nothing is saved until you click Create audit.
        </p>
      </div>

      {me && !canImport && (
        <p className="rounded bg-slate-100 p-3 text-sm text-slate-700">
          You have read-only access to this module, so you cannot import audits.
        </p>
      )}
      {error && <p className="rounded bg-red-50 p-3 text-sm text-red-700">{error}</p>}

      <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-4">
        <label className="flex flex-col gap-1 text-sm">
          Workbook
          <input
            type="file"
            accept=".xlsx"
            disabled={!canImport}
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null);
              setPreview(null);
              setError(null);
            }}
            className="rounded border border-slate-300 px-3 py-2"
          />
        </label>
        <div className="flex flex-wrap gap-4">
          <label className="flex flex-col gap-1 text-sm">
            Audit title
            <input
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
          <label className="flex flex-col gap-1 text-sm">
            Sheet name (only if the file has several)
            <input
              value={sheet}
              onChange={(e) => setSheet(e.target.value)}
              className="w-56 rounded border border-slate-300 px-3 py-2"
            />
          </label>
        </div>
        <button
          type="button"
          onClick={check}
          disabled={!file || busy || !canImport}
          className="rounded bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {busy && !preview ? "Checking..." : "Check file"}
        </button>
      </div>

      {preview && (
        <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="text-lg font-semibold">Check result</h2>

          {preview.errors.length > 0 && (
            <div className="rounded bg-red-50 p-3 text-sm text-red-700">
              <p className="font-medium">Fix these before importing:</p>
              <ul className="mt-1 list-disc pl-5">
                {preview.errors.map((e) => (
                  <li key={e}>{e}</li>
                ))}
              </ul>
            </div>
          )}
          {preview.warnings.length > 0 && (
            <div className="rounded bg-amber-50 p-3 text-sm text-amber-800">
              <ul className="list-disc pl-5">
                {preview.warnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            </div>
          )}

          {preview.clauses > 0 && (
            <>
              <div className="grid gap-3 text-sm sm:grid-cols-4">
                <Stat label="Sheet" value={preview.sheet ?? "–"} />
                <Stat label="Clauses" value={String(preview.clauses)} />
                <Stat label="Checkpoints" value={String(preview.checkpoints)} />
                <Stat label="Answered" value={`${preview.answered} of ${preview.checkpoints}`} />
              </div>

              <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2">
                <div>
                  <span className="text-3xl font-semibold" style={{ color: preview.band?.color }}>
                    {preview.pct === null ? "–" : `${preview.pct.toFixed(1)}%`}
                  </span>
                  <span className="ml-2 text-sm text-slate-500">
                    {preview.total_score} / {preview.total_max}
                    {preview.band ? ` · ${preview.band.label}` : ""}
                  </span>
                </div>
                <div className="flex flex-wrap gap-2 text-xs">
                  {(Object.keys(COUNT_LABEL) as Status[]).map((k) => (
                    <span key={k} className="rounded-full bg-slate-100 px-3 py-1">
                      {COUNT_LABEL[k]}: {preview.counts[k]}
                    </span>
                  ))}
                </div>
              </div>

              {!needsVersion ? (
                <p className="text-sm text-green-700">
                  The checklist matches template version {preview.matches_version}. The audit will use it.
                </p>
              ) : (
                <div className="space-y-2 rounded bg-amber-50 p-3 text-sm text-amber-900">
                  <p className="font-medium">
                    This checklist differs from template version {preview.latest_version}.
                  </p>
                  {preview.diff && (
                    <ul className="list-disc pl-5">
                      {preview.diff.added_clauses.length > 0 && (
                        <li>New clauses: {preview.diff.added_clauses.join(", ")}</li>
                      )}
                      {preview.diff.removed_clauses.length > 0 && (
                        <li>Missing clauses: {preview.diff.removed_clauses.join(", ")}</li>
                      )}
                      {preview.diff.renamed_clauses.map((r) => (
                        <li key={r}>Renamed: {r}</li>
                      ))}
                      {preview.diff.checkpoint_count_changes.map((c) => (
                        <li key={c}>{c}</li>
                      ))}
                      {preview.diff.changed_checkpoint_texts > 0 && (
                        <li>{preview.diff.changed_checkpoint_texts} checkpoint question(s) reworded</li>
                      )}
                    </ul>
                  )}
                  <label className="flex items-start gap-2">
                    <input
                      type="checkbox"
                      checked={newVersion}
                      disabled={!isAdmin}
                      onChange={(e) => setNewVersion(e.target.checked)}
                      className="mt-1"
                    />
                    <span>
                      Save this checklist as a new template version (version {preview.latest_version + 1}).
                      Existing audits keep their own version.
                      {!isAdmin && " Only an admin can do this."}
                    </span>
                  </label>
                </div>
              )}
            </>
          )}

          <button
            type="button"
            onClick={create}
            disabled={!readyToCreate || busy}
            className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {busy ? "Creating..." : "Create audit"}
          </button>
          {preview.can_import && title.trim().length < 3 && (
            <p className="text-xs text-slate-500">Enter an audit title (at least 3 characters).</p>
          )}
        </div>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded border border-slate-200 p-3">
      <div className="text-xs uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1 font-medium">{value}</div>
    </div>
  );
}