import { useEffect, useState } from "react";
import { Archive, RefreshCw } from "lucide-react";
import { api, message, type Result } from "./api";
import { Busy, JsonView, Notice } from "./common";
import { KannadaPlayer } from "./KannadaPlayer";
import { MedicineList, type MedicinePage } from "./MedicineList";

interface SavedPrescription {
  id: string;
  created_at: string;
  pages: MedicinePage[];
}

interface History {
  documents: SavedPrescription[];
  items: Result[];
}

export function Audit({
  upload,
  verify,
}: {
  upload: () => void;
  verify: (source: string) => void;
}) {
  const [history, setHistory] = useState<History>({ documents: [], items: [] });
  const [selected, select] = useState<string | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    const request = new AbortController();
    setBusy(true);
    setError("");
    api<History>("history", { signal: request.signal })
      .then((result) => {
        if (request.signal.aborted) return;
        setHistory(result);
        const records = [...result.documents, ...result.items];
        select((previous) =>
          records.some((record) => record.id === previous)
            ? previous
            : (records[0]?.id ?? null),
        );
      })
      .catch((error) => {
        if (!request.signal.aborted) setError(message(error));
      })
      .finally(() => {
        if (!request.signal.aborted) setBusy(false);
      });
    return () => request.abort();
  }, [refresh]);

  const refreshHistory = () => setRefresh((value) => value + 1);
  const document = history.documents.find((entry) => entry.id === selected);
  const item = history.items.find((entry) => entry.id === selected);
  return (
    <div className="panel padded">
      <div className="filter-row">
        <div className="section-top">
          <span className="icon-box">
            <Archive />
          </span>
          <h2>Saved prescriptions</h2>
        </div>
        <button className="secondary" disabled={busy} onClick={refreshHistory}>
          <RefreshCw size={16} /> Refresh
        </button>
      </div>
      {busy ? (
        <Busy />
      ) : error ? (
        <Notice text={error} />
      ) : (
        <>
          {!history.documents.length && (
            <div className="history-empty">
              <p>Upload a prescription to start saving medicine cards here.</p>
              <button className="secondary" type="button" onClick={upload}>
                Upload a prescription
              </button>
            </div>
          )}
          {(history.documents.length > 0 || history.items.length > 0) && (
            <div className="audit-grid">
              <div className="audit-list" aria-label="Prescription history">
                {history.documents.length > 0 && (
                  <>
                    <h3>Uploads</h3>
                    {history.documents.map((entry) => {
                      const count = entry.pages.reduce(
                        (total, page) => total + page.entries.length,
                        0,
                      );
                      return (
                        <button
                          type="button"
                          onClick={() => select(entry.id)}
                          aria-pressed={selected === entry.id}
                          key={entry.id}
                        >
                          <span className="decision-dot" />
                          <strong>
                            Prescription · {count}{" "}
                            {count === 1 ? "medicine" : "medicines"}
                          </strong>
                          <small>
                            {new Date(entry.created_at).toLocaleString()}
                          </small>
                        </button>
                      );
                    })}
                  </>
                )}
                {history.items.length > 0 && (
                  <>
                    <h3>Individual instructions</h3>
                    {history.items.map((entry) => (
                      <button
                        type="button"
                        onClick={() => select(entry.id)}
                        aria-pressed={selected === entry.id}
                        key={entry.id}
                      >
                        <span
                          className={
                            "decision-dot " +
                            (entry.safety_result.passed ? "" : "deny")
                          }
                        />
                        <strong className="history-title">
                          {entry.extracted.drug_name || entry.original_text}
                        </strong>
                        <small>
                          {entry.safety_result.passed
                            ? "Text checked"
                            : "Needs review"}
                          {entry.created_at &&
                            " · " + new Date(entry.created_at).toLocaleString()}
                        </small>
                      </button>
                    ))}
                  </>
                )}
              </div>
              {document && (
                <MedicineList
                  key={document.id}
                  pages={document.pages}
                  verify={verify}
                  busy={false}
                  visible
                  reread={refreshHistory}
                />
              )}
              {item && <InstructionDetail item={item} key={item.id} />}
            </div>
          )}
        </>
      )}
    </div>
  );
}

function InstructionDetail({ item }: { item: Result }) {
  return (
    <div className="record">
      <h3>{item.extracted.drug_name || "Medication instruction"}</h3>
      {item.safety_result.passed && item.kannada_colloquial ? (
        <p className="kannada" lang="kn">
          {item.kannada_colloquial}
        </p>
      ) : (
        <p className="warning">This instruction needs pharmacist review.</p>
      )}
      {item.audio_url && (
        <KannadaPlayer label="Saved Kannada instruction" url={item.audio_url} />
      )}
      {item.safety_result.passed && !item.audio_url && (
        <p className="provider">{item.audio_status}</p>
      )}
      <details className="plain-details">
        <summary>Original instruction</summary>
        <p>{item.original_text}</p>
      </details>
      <details className="plain-details">
        <summary>Technical details</summary>
        <p className="muted">{item.fhir_context}</p>
        <p className="muted">
          Record ID · <code>{item.id}</code>
        </p>
        {item.safety_result.detected_issue_fhir && (
          <JsonView
            label="FHIR DetectedIssue"
            value={item.safety_result.detected_issue_fhir}
          />
        )}
        <JsonView
          label={
            item.fhir_medication_request
              ? "FHIR MedicationRequest"
              : "FHIR Dosage preview"
          }
          value={item.fhir_medication_request ?? item.dosage_preview}
        />
        <JsonView label="Safety decision" value={{ ...item.safety_result }} />
      </details>
    </div>
  );
}
