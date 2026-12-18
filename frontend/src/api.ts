export type Injection =
  | "wrong_dose"
  | "wrong_frequency"
  | "wrong_meal_timing"
  | "wrong_duration"
  | "wrong_action";
export type Json = Record<string, unknown>;
export interface Result {
  id: string;
  original_text: string;
  simplified_english: string;
  kannada_formal: string | null;
  kannada_colloquial: string | null;
  fhir_context: string;
  fhir_medication_request: Json | null;
  dosage_preview: Json;
  translation_method: string;
  audio_url: string | null;
  audio_status: string;
  created_at?: string;
  safety_result: {
    passed: boolean;
    mismatches: {
      field: string;
      stage: string;
      message: string;
      expected?: unknown;
      actual?: unknown;
      register?: string;
    }[];
    detected_issue_fhir: Json | null;
    rule_score: number;
    semantic_score: number;
    semantic_method: string;
  };
  extracted: {
    drug_name: string | null;
    strength: string | null;
    form: string | null;
    dose_quantity: number | null;
    dose_unit: string | null;
    frequency_per_day: number | null;
    timing_when: string[];
    dayparts: string[];
    duration_days: number | null;
    route: string | null;
    action: "take" | "hold" | "stop" | "continue";
    as_needed: boolean;
    stat?: boolean;
    medicine_reference?: boolean;
    unresolved: string[];
  };
  amr_guidance: {
    drug: string;
    category: string | null;
    review_status: string;
    english: string | null;
    kannada: string | null;
    source: string;
    guidance_source?: string;
    audio_url?: string;
    review_note?: string;
    message_version?: string;
  } | null;
}
export interface Span {
  id?: string;
  label: string;
  text: string;
  start: number;
  end: number;
}
export interface Note {
  id: string;
  text: string;
  entities: Span[];
  predicted_entities: Span[];
  relations: { id: string; arg1: string; arg2: string; label: string }[];
  medication_lines: string[];
  extraction_counts: { tp: number; fp: number; fn: number };
  line_comparisons: LineComparison[];
}
export interface LineComparison {
  line: string;
  start: number;
  end: number;
  unresolved: string[];
  assistant_ready: boolean;
  fields: {
    label: string;
    gold: string[];
    extracted: string | null;
    status: "match" | "mismatch" | "missed" | "extra" | "absent";
  }[];
}
export interface Samples {
  items: Note[];
  total: number;
  provenance: string;
}
export interface CorpusMetrics {
  notes: number;
  method: string;
  overall: { precision: number; recall: number; f1: number };
}
type Matrix = { tp: number; tn: number; fp: number; fn: number };
export interface Benchmark {
  suite: string;
  model?: string;
  coverage?: { translated: number; verified: number; rate: number; mean_seconds: number };
  catch_rate: number;
  f1: number;
  target_met: boolean;
  elapsed_ms?: number;
  semantic_only_confusion?: Matrix;
  rules_only?: { recall: number; false_alarm_rate: number };
  semantic_only?: { recall: number; false_alarm_rate: number };
  examples?: Record<
    string,
    { id: string; source: string; candidate: string; register: string; detected: string[] }
  >;
  total: number;
  controls: number;
  altered: number;
  source_families: number;
  target: number;
  recall: number;
  precision: number;
  false_alarm_rate: number;
  confusion: Matrix;
  rules_only_confusion: Matrix;
  unsafe_passes: number;
  correct_controls_blocked: number;
  missed_case_ids: string[];
  blocked_control_ids: string[];
  by_error: {
    error: string;
    total: number;
    caught: number;
    attributed?: number;
    rules_caught?: number;
    semantic_caught?: number;
  }[];
  fixture_sha256: string;
  provenance: string;
}
export const percent = (n: number) =>
  new Intl.NumberFormat("en", {
    style: "percent",
    maximumFractionDigits: 1,
  }).format(n);
export function message(e: unknown) {
  return e instanceof Error ? e.message : "Unable to reach the server.";
}
export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}
async function apiResponse(
  path: string,
  init?: RequestInit,
): Promise<Response> {
  const res = await fetch("/api/" + path, {
    credentials: "same-origin",
    cache: "no-store",
    ...init,
  });
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("auth/"))
      window.dispatchEvent(new Event("vaani-expired"));
    let detail = "";
    try {
      const b = await res.json();
      if (typeof b.detail === "string") detail = b.detail;
      else if (Array.isArray(b.detail))
        detail = b.detail.map((x: { msg: string }) => x.msg).join(". ");
    } catch {
      /* A proxy can return a plain-text error. */
    }
    throw new ApiError(
      detail ||
        `Request failed (HTTP ${res.status}). Check that the FastAPI server is running.`,
      res.status,
    );
  }
  return res;
}
export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await apiResponse(path, init);
  if (res.status === 204) return undefined as T;
  return res.json();
}
export async function scanAudio(
  speech: { transcript: string; token: string },
  signal: AbortSignal,
): Promise<Blob> {
  const res = await apiResponse("prescription-scan-audio", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(speech),
    signal,
  });
  return res.blob();
}
export function post<T>(path: string, body?: unknown) {
  return api<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}
let session: Promise<{ mode: string }> | null = null;
export function connect() {
  session ??= api<{ mode: string }>("session").catch((e) => {
    session = null;
    throw e;
  });
  return session;
}
