import { useEffect, useState } from "react";
import { Database, FileJson, RefreshCw, ShieldAlert } from "lucide-react";
import { api, message, type Json, type Result } from "./api";
import { Busy, JsonCode, Notice } from "./common";

interface Issue {
  id: string;
  record: string;
  created: string;
  severity: string;
  fields: string;
  detail: string;
  resource: Json;
}

type View = "request" | "issue" | "safety" | "dosage" | "bundle";

export function FhirAudit({ latest }: { latest: Result | null }) {
  const [items, setItems] = useState<Result[]>([]);
  const [issues, setIssues] = useState<Issue[]>([]);
  const [selected, setSelected] = useState<string | null>(latest?.id ?? null);
  const [view, setView] = useState<View>("request");
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    const c = new AbortController();
    setBusy(true);
    setError("");
    Promise.all([
      api<{ items: Result[] }>("history", { signal: c.signal }),
      api<{ items: Issue[] }>("detected-issues", { signal: c.signal }),
    ])
      .then(([h, d]) => {
        setItems(h.items);
        setIssues(d.items);
        setSelected((s) => s ?? h.items[0]?.id ?? null);
      })
      .catch((e) => !c.signal.aborted && setError(message(e)))
      .finally(() => !c.signal.aborted && setBusy(false));
    return () => c.abort();
  }, [refresh]);
  const [bundle, setBundle] = useState<{ id: string; value: unknown } | null>(null);
  const [bundleError, setBundleError] = useState("");
  useEffect(() => {
    if (view !== "bundle" || !selected || bundle?.id === selected) return;
    const c = new AbortController();
    setBundleError("");
    api<unknown>(`fhir-bundle/${selected}`, { signal: c.signal })
      .then((value) => setBundle({ id: selected, value }))
      .catch((e) => !c.signal.aborted && setBundleError(message(e)));
    return () => c.abort();
  }, [view, selected, bundle?.id]);
  const records = latest && !items.some((i) => i.id === latest.id) ? [latest, ...items] : items;
  const item = records.find((r) => r.id === selected) ?? null;
  const resource: unknown =
    !item
      ? null
      : view === "request"
        ? (item.fhir_medication_request ?? item.dosage_preview)
        : view === "bundle"
          ? (bundle?.id === item.id ? bundle.value : null)
          : view === "dosage"
          ? item.dosage_preview
          : view === "issue"
            ? item.safety_result.detected_issue_fhir
            : item.safety_result;
  return (
    <div className="section-gap">
      <section className="panel padded">
        <div className="filter-row">
          <div className="section-top">
            <span className="icon-box">
              <FileJson />
            </span>
            <div>
              <p className="kicker">HL7 FHIR R4 · ABDM (NRCeS) PRESCRIPTION RECORD</p>
              <h2>Resource inspector</h2>
            </div>
          </div>
          <button className="secondary" type="button" disabled={busy} onClick={() => setRefresh((x) => x + 1)}>
            <RefreshCw size={16} /> Refresh
          </button>
        </div>
        {error && <Notice text={error} />}
        {busy && !records.length ? (
          <Busy />
        ) : !records.length ? (
          <p className="muted-note">Process a prescription in Tab 1 to generate FHIR resources.</p>
        ) : (
          <div className="grid-2">
            <div className="list-scroll" aria-label="Processed prescriptions">
              {records.map((r) => (
                <button
                  key={r.id}
                  type="button"
                  className="list-btn"
                  aria-pressed={r.id === selected}
                  onClick={() => setSelected(r.id)}
                >
                  <span>
                    <span className={"badge " + (r.safety_result.passed ? "ok" : "bad")}>
                      {r.safety_result.passed ? "Passed" : "Blocked"}
                    </span>{" "}
                    <b>{r.extracted.drug_name ?? "Instruction"}</b>
                  </span>
                  <small>{r.original_text}</small>
                  <small>{r.created_at ? new Date(r.created_at).toLocaleString() : "This session"}</small>
                </button>
              ))}
            </div>
            {item && (
              <div>
                <div className="subtabs" role="group" aria-label="Resource">
                  {(
                    [
                      ["request", item.fhir_medication_request ? "MedicationRequest" : "Dosage preview"],
                      ["dosage", "dosageInstruction"],
                      ["issue", "DetectedIssue"],
                      ["safety", "Safety decision"],
                      ["bundle", "ABDM Prescription record"],
                    ] as [View, string][]
                  ).map(([id, label]) => (
                    <button
                      key={id}
                      type="button"
                      aria-pressed={view === id}
                      disabled={id === "issue" && !item.safety_result.detected_issue_fhir}
                      onClick={() => setView(id)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <p className="muted-note" style={{ marginBottom: 8 }}>
                  {item.fhir_context} · Record <code>{item.id}</code>
                </p>
                {view === "bundle" && (
                  <p className="muted-note" style={{ marginBottom: 8 }}>
                    Document Bundle following the NRCeS ABDM FHIR profiles: Composition (SNOMED 440545006
                    Prescription record) → Patient, Practitioner, MedicationRequest
                    {item.safety_result.detected_issue_fhir ? ", DetectedIssue" : ""}. Patient and prescriber are
                    synthetic placeholders; not yet run through the official ABDM validator; no live ABDM link.
                  </p>
                )}
                {view === "bundle" && bundleError && <Notice text={bundleError} />}
                {view === "bundle" && !resource && !bundleError ? (
                  <Busy />
                ) : resource ? (
                  <JsonCode value={resource} />
                ) : (
                  <p className="muted-note">No DetectedIssue: this instruction passed the safety gate.</p>
                )}
              </div>
            )}
          </div>
        )}
      </section>
      <section className="panel padded">
        <div className="section-top">
          <span className="icon-box">
            <ShieldAlert />
          </span>
          <div>
            <p className="kicker">SQLITE · detected_issues TABLE</p>
            <h2>DetectedIssue audit log</h2>
          </div>
        </div>
        {!issues.length ? (
          <p className="muted-note">No safety blocks recorded yet. Try an injection in Tab 1.</p>
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Severity</th>
                  <th>Fields</th>
                  <th>Detail</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {issues.map((i) => (
                  <tr key={i.id}>
                    <td>{new Date(i.created).toLocaleString()}</td>
                    <td>
                      <span className={"badge " + (i.severity === "high" ? "bad" : "warn")}>{i.severity}</span>
                    </td>
                    <td className="mono">{i.fields}</td>
                    <td>{i.detail}</td>
                    <td>
                      <button
                        type="button"
                        className="small-btn secondary"
                        onClick={() => {
                          setSelected(i.record);
                          setView("issue");
                          window.scrollTo({ top: 0, behavior: "smooth" });
                        }}
                      >
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section className="panel padded">
        <div className="section-top">
          <span className="icon-box">
            <Database />
          </span>
          <div>
            <p className="kicker">SQLITE · records TABLE</p>
            <h2>Prescription history</h2>
          </div>
        </div>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Original prescription</th>
                <th>Verdict</th>
                <th>Audio</th>
                <th>Translation</th>
              </tr>
            </thead>
            <tbody>
              {items.map((r) => (
                <tr key={r.id}>
                  <td>{r.created_at ? new Date(r.created_at).toLocaleString() : ""}</td>
                  <td>{r.original_text}</td>
                  <td>
                    <span className={"badge " + (r.safety_result.passed ? "ok" : "bad")}>
                      {r.safety_result.passed ? "Passed" : "Blocked"}
                    </span>
                  </td>
                  <td className="muted-note">{r.audio_status}</td>
                  <td className="muted-note">{r.translation_method}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
