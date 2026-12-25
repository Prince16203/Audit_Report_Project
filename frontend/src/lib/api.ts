export type Status = "FULL" | "PARTIAL" | "NOT_COMPLIED" | "NA";
export type ModuleKey = "env" | "hs";

export const MODULES: Record<ModuleKey, string> = {
  env: "Environment",
  hs: "Health & Safety",
};

export function isModule(value: string): value is ModuleKey {
  return value === "env" || value === "hs";
}

export const STATUS_LABEL: Record<Status, string> = {
  FULL: "Fully complied (10)",
  PARTIAL: "Partially complied (5)",
  NOT_COMPLIED: "Not complied (0)",
  NA: "Not applicable",
};

export interface Me {
  email: string;
  roles: Record<string, string>;
}

export interface Audit {
  id: string;
  module: string;
  title: string;
  period_label: string | null;
  audit_date: string | null;
  status: string;
  template_version: number;
  created_at: string;
}

export interface Checkpoint {
  no: number;
  text: string;
  status: Status | null;
  finding: string | null;
  documents: string | null;
}

export interface Clause {
  no: number;
  name: string;
  ref: string;
  checkpoints: Checkpoint[];
}

export interface Checklist {
  audit: Audit;
  clauses: Clause[];
}

export interface Band {
  label: string;
  color: string;
}

export interface ClauseScore {
  no: number;
  name: string;
  ref: string;
  score: number;
  max_score: number;
  pct: number | null;
  band: Band | null;
}

export interface Score {
  audit_id: string;
  module: string;
  total_score: number;
  total_max: number;
  pct: number | null;
  band: Band | null;
  counts: Record<Status, number>;
  answered: number;
  unanswered: number;
  clauses: ClauseScore[];
}

export interface TemplateDiff {
  added_clauses: string[];
  removed_clauses: string[];
  renamed_clauses: string[];
  checkpoint_count_changes: string[];
  changed_checkpoint_texts: number;
}

export interface ImportPreview {
  sheet: string | null;
  clauses: number;
  checkpoints: number;
  answered: number;
  unanswered: number;
  counts: Record<Status, number>;
  total_score: number;
  total_max: number;
  pct: number | null;
  band: Band | null;
  matches_version: number | null;
  latest_version: number;
  requires_new_version: boolean;
  diff: TemplateDiff | null;
  errors: string[];
  warnings: string[];
  can_import: boolean;
}

export interface Positive {
  title: string;
  detail: string;
}

export interface Improvement {
  area: string;
  detail: string;
  priority: "high" | "medium" | "low";
}

export interface SummaryContent {
  overview: string;
  positives: Positive[];
  improvements: Improvement[];
  conclusion: string;
}

export interface Summary {
  status: "draft" | "approved";
  content: SummaryContent;
  edited: boolean;
  model: string;
  generated_at: string;
  updated_at: string;
  approved_at: string | null;
  approved_by: string | null;
  stale: boolean;
  number_warnings: string[];
}

export interface SaveBody {
  clause_no: number;
  checkpoint_no: number;
  status: Status;
  finding: string | null;
  documents: string | null;
}

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// Temporary dev login: the API picks the user from the X-Dev-User header.
export const DEV_USERS = ["auditor@demo.local", "viewer@demo.local", "admin@demo.local"];

export function getDevUser(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("devUser");
}

export function setDevUser(email: string): void {
  window.localStorage.setItem("devUser", email);
}

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export function errorMessage(e: unknown): string {
  return e instanceof Error ? e.message : "Something went wrong";
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (init.body && !(init.body instanceof FormData)) headers["Content-Type"] = "application/json";
  const dev = getDevUser(); 
  if (dev) headers["X-Dev-User"] = dev;

  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, { ...init, headers, cache: "no-store" });
  } catch {
    throw new ApiError(0, `Cannot reach the API at ${BASE}. Is uvicorn running?`);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      // keep statusText
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export const api = {
  me: () => request<Me>("/me"),
  listAudits: () => request<Audit[]>("/audits"),
  createAudit: (body: { module: ModuleKey; title: string; period_label: string | null }) =>
    request<Audit>("/audits", { method: "POST", body: JSON.stringify(body) }),
  checklist: (id: string) => request<Checklist>(`/audits/${id}`),
  score: (id: string) => request<Score>(`/audits/${id}/score`),
  previewImport: (body: FormData) =>
  request<ImportPreview>("/imports/excel/preview", { method: "POST", body }),
  importExcel: (body: FormData) => request<Audit>("/imports/excel", { method: "POST", body }),
    getSummary: (id: string) => request<Summary | null>(`/audits/${id}/summary`),
  generateSummary: (id: string) => request<Summary>(`/audits/${id}/summary/generate`, { method: "POST" }),
  saveSummary: (id: string, body: SummaryContent) =>
    request<Summary>(`/audits/${id}/summary`, { method: "PUT", body: JSON.stringify(body) }),
  approveSummary: (id: string, confirmStale: boolean) =>
    request<Summary>(`/audits/${id}/summary/approve`, {
      method: "POST",
      body: JSON.stringify({ confirm_stale: confirmStale }),
    }),
  reopenSummary: (id: string) => request<Summary>(`/audits/${id}/summary/reopen`, { method: "POST" }),
  saveResponse: (id: string, body: SaveBody) =>
    request<unknown>(`/audits/${id}/responses`, { method: "PUT", body: JSON.stringify(body) }),
};