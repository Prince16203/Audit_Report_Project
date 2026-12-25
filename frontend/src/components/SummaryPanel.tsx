"use client";

import { useEffect, useState } from "react";
import {
  ApiError,
  api,
  errorMessage,
  type Improvement,
  type Positive,
  type Summary,
  type SummaryContent,
} from "@/lib/api";

type Busy = "generate" | "save" | "approve" | "reopen" | null;

const PRIORITY_STYLE: Record<Improvement["priority"], string> = {
  high: "bg-red-100 text-red-800",
  medium: "bg-amber-100 text-amber-800",
  low: "bg-slate-100 text-slate-700",
};

const INPUT = "w-full rounded border border-slate-300 px-3 py-2 text-sm";

export default function SummaryPanel({ auditId, canEdit }: { auditId: string; canEdit: boolean }) {
  const [summary, setSummary] = useState<Summary | null | undefined>(undefined);
  const [draft, setDraft] = useState<SummaryContent | null>(null);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState<Busy>(null);
  const [error, setError] = useState<string | null>(null);
  const [needsStaleConfirm, setNeedsStaleConfirm] = useState(false);
  const [confirmStale, setConfirmStale] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .getSummary(auditId)
      .then((s) => {
        if (cancelled) return;
        setSummary(s);
        setDraft(s ? s.content : null);
      })
      .catch((e) => {
        if (!cancelled) {
          setSummary(null);
          setError(errorMessage(e));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [auditId]);

  async function run(kind: Exclude<Busy, null>, action: () => Promise<Summary>) {
    setBusy(kind);
    setError(null);
    try {
      const s = await action();
      setSummary(s);
      setDraft(s.content);
      setDirty(false);
      setNeedsStaleConfirm(false);
      setConfirmStale(false);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && e.message.startsWith("Scores changed")) {
        setNeedsStaleConfirm(true);
      }
      setError(errorMessage(e));
    } finally {
      setBusy(null);
    }
  }

  function generate() {
    if (summary && !window.confirm("Regenerating replaces the current text, including your edits. Continue?")) {
      return;
    }
    void run("generate", () => api.generateSummary(auditId));
  }

  function save() {
    if (draft) void run("save", () => api.saveSummary(auditId, draft));
  }

  function approve() {
    void run("approve", async () => {
      if (dirty && draft) await api.saveSummary(auditId, draft);
      return api.approveSummary(auditId, confirmStale);
    });
  }

  function change(patch: Partial<SummaryContent>) {
    setDraft((d) => (d ? { ...d, ...patch } : d));
    setDirty(true);
  }

  if (summary === undefined) return <p className="text-sm text-slate-500">Loading summary…</p>;

  const errorBox = error && <p className="mb-3 rounded bg-red-50 p-3 text-sm text-red-700">{error}</p>;

  if (summary === null || draft === null) {
    return (
      <div>
        {errorBox}
        {canEdit ? (
          <div className="space-y-2">
            <p className="text-sm text-slate-600">
              No summary yet. Claude writes a draft from this audit&apos;s scores and findings. You review and
              edit it, then approve it for the report.
            </p>
            <button
              type="button"
              onClick={generate}
              disabled={busy !== null}
              className="rounded bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              {busy === "generate" ? "Generating… this can take up to a minute" : "Generate summary"}
            </button>
          </div>
        ) : (
          <p className="text-sm text-slate-500">There is no approved summary for this audit yet.</p>
        )}
      </div>
    );
  }

  const approved = summary.status === "approved";

  return (
    <div className="space-y-4">
      {errorBox}

      <div className="flex flex-wrap items-center gap-3 text-sm">
        <span
          className={`rounded-full px-3 py-1 text-xs font-medium ${
            approved ? "bg-green-100 text-green-800" : "bg-amber-100 text-amber-800"
          }`}
        >
          {approved ? "Approved" : "Draft"}
        </span>
        <span className="text-slate-500">
          {approved
            ? `Approved by ${summary.approved_by ?? "unknown"} on ${new Date(summary.approved_at ?? "").toLocaleDateString()}`
            : `Written by AI (${summary.model})${summary.edited ? ", edited by a person" : ""}. Check every figure before approving.`}
        </span>
      </div>

      {!approved && summary.stale && (
        <p className="rounded bg-amber-50 p-3 text-sm text-amber-900">
          Scores or findings changed after this draft was written. Regenerate it to update the text, or check
          it yourself before approving.
        </p>
      )}
      {summary.number_warnings.length > 0 && (
        <div className="rounded bg-amber-50 p-3 text-sm text-amber-900">
          <ul className="list-disc pl-5">
            {summary.number_warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      {approved || !canEdit ? (
        <SummaryView content={summary.content} />
      ) : (
        <SummaryEditor draft={draft} onChange={change} />
      )}

      {canEdit && approved && (
        <button
          type="button"
          onClick={() => void run("reopen", () => api.reopenSummary(auditId))}
          disabled={busy !== null}
          className="rounded border border-slate-300 px-4 py-2 text-sm font-medium disabled:opacity-50"
        >
          {busy === "reopen" ? "Reopening…" : "Reopen for editing"}
        </button>
      )}

      {canEdit && !approved && (
        <div className="space-y-3">
          {needsStaleConfirm && (
            <label className="flex items-start gap-2 text-sm text-amber-900">
              <input
                type="checkbox"
                checked={confirmStale}
                onChange={(e) => setConfirmStale(e.target.checked)}
                className="mt-1"
              />
              <span>I have checked the text against the current scores and want to approve it anyway.</span>
            </label>
          )}
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={save}
              disabled={!dirty || busy !== null}
              className="rounded border border-slate-300 px-4 py-2 text-sm font-medium disabled:opacity-50"
            >
              {busy === "save" ? "Saving…" : "Save edits"}
            </button>
            <button
              type="button"
              onClick={approve}
              disabled={busy !== null || (needsStaleConfirm && !confirmStale)}
              className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              {busy === "approve" ? "Approving…" : "Approve summary"}
            </button>
            <button
              type="button"
              onClick={generate}
              disabled={busy !== null}
              className="rounded border border-slate-300 px-4 py-2 text-sm font-medium disabled:opacity-50"
            >
              {busy === "generate" ? "Generating…" : "Regenerate"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function SummaryView({ content }: { content: SummaryContent }) {
  return (
    <div className="space-y-4 text-sm leading-relaxed text-slate-800">
      <section>
        <h3 className="font-semibold">Overview</h3>
        <p className="mt-1">{content.overview}</p>
      </section>
      {content.positives.length > 0 && (
        <section>
          <h3 className="font-semibold">Positive findings</h3>
          <ul className="mt-1 space-y-2">
            {content.positives.map((p, i) => (
              <li key={i}>
                <span className="font-medium">{p.title}.</span> {p.detail}
              </li>
            ))}
          </ul>
        </section>
      )}
      {content.improvements.length > 0 && (
        <section>
          <h3 className="font-semibold">Areas needing attention</h3>
          <ul className="mt-1 space-y-2">
            {content.improvements.map((p, i) => (
              <li key={i}>
                <span className={`mr-2 rounded-full px-2 py-0.5 text-xs font-medium ${PRIORITY_STYLE[p.priority]}`}>
                  {p.priority}
                </span>
                <span className="font-medium">{p.area}.</span> {p.detail}
              </li>
            ))}
          </ul>
        </section>
      )}
      <section>
        <h3 className="font-semibold">Conclusion</h3>
        <p className="mt-1">{content.conclusion}</p>
      </section>
    </div>
  );
}

function SummaryEditor({
  draft,
  onChange,
}: {
  draft: SummaryContent;
  onChange: (patch: Partial<SummaryContent>) => void;
}) {
  function setPositive(i: number, patch: Partial<Positive>) {
    onChange({ positives: draft.positives.map((p, idx) => (idx === i ? { ...p, ...patch } : p)) });
  }
  function setImprovement(i: number, patch: Partial<Improvement>) {
    onChange({ improvements: draft.improvements.map((p, idx) => (idx === i ? { ...p, ...patch } : p)) });
  }

  return (
    <div className="space-y-5">
      <label className="block text-sm font-semibold">
        Overview
        <textarea
          value={draft.overview}
          onChange={(e) => onChange({ overview: e.target.value })}
          rows={4}
          className={`${INPUT} mt-1 font-normal`}
        />
      </label>

      <div className="space-y-2">
        <h3 className="text-sm font-semibold">Positive findings</h3>
        {draft.positives.map((p, i) => (
          <div key={i} className="space-y-2 rounded border border-slate-200 p-3">
            <input
              aria-label="Title"
              value={p.title}
              onChange={(e) => setPositive(i, { title: e.target.value })}
              className={INPUT}
            />
            <textarea
              aria-label="Detail"
              value={p.detail}
              onChange={(e) => setPositive(i, { detail: e.target.value })}
              rows={2}
              className={INPUT}
            />
            <button
              type="button"
              onClick={() => onChange({ positives: draft.positives.filter((_, idx) => idx !== i) })}
              className="text-xs text-red-700 underline"
            >
              Remove
            </button>
          </div>
        ))}
        <button
          type="button"
          onClick={() => onChange({ positives: [...draft.positives, { title: "", detail: "" }] })}
          className="text-sm underline"
        >
          Add a positive finding
        </button>
      </div>

      <div className="space-y-2">
        <h3 className="text-sm font-semibold">Areas needing attention</h3>
        {draft.improvements.map((p, i) => (
          <div key={i} className="space-y-2 rounded border border-slate-200 p-3">
            <div className="flex gap-2">
              <input
                aria-label="Area"
                value={p.area}
                onChange={(e) => setImprovement(i, { area: e.target.value })}
                className={INPUT}
              />
              <select
                aria-label="Priority"
                value={p.priority}
                onChange={(e) => setImprovement(i, { priority: e.target.value as Improvement["priority"] })}
                className="rounded border border-slate-300 px-2 py-2 text-sm"
              >
                <option value="high">high</option>
                <option value="medium">medium</option>
                <option value="low">low</option>
              </select>
            </div>
            <textarea
              aria-label="Detail"
              value={p.detail}
              onChange={(e) => setImprovement(i, { detail: e.target.value })}
              rows={3}
              className={INPUT}
            />
            <button
              type="button"
              onClick={() => onChange({ improvements: draft.improvements.filter((_, idx) => idx !== i) })}
              className="text-xs text-red-700 underline"
            >
              Remove
            </button>
          </div>
        ))}
        <button
          type="button"
          onClick={() =>
            onChange({ improvements: [...draft.improvements, { area: "", detail: "", priority: "medium" }] })
          }
          className="text-sm underline"
        >
          Add an area for improvement
        </button>
      </div>

      <label className="block text-sm font-semibold">
        Conclusion
        <textarea
          value={draft.conclusion}
          onChange={(e) => onChange({ conclusion: e.target.value })}
          rows={4}
          className={`${INPUT} mt-1 font-normal`}
        />
      </label>
    </div>
  );
}