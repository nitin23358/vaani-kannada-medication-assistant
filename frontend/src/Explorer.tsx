import { useEffect, useState } from "react";
import {
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Database,
  Play,
  ScanLine,
} from "lucide-react";
import {
  api,
  message,
  percent,
  type CorpusMetrics,
  type LineComparison,
  type Note,
  type Samples,
  type Span,
} from "./api";
import { Busy, Notice } from "./common";

function SpanTable({ note }: { note: Note }) {
  const [mode, setMode] = useState("gold");
  const [label, setLabel] = useState("");
  const source = mode === "gold" ? note.entities : note.predicted_entities;
  const entities = source.filter((e) => !label || e.label === label);
  const other = mode === "gold" ? note.predicted_entities : note.entities;
  const key = (e: Span) => [e.label, e.start, e.end].join("/");
  const matches = new Set(other.map(key));
  const byId = new Map(note.entities.map((e) => [e.id, e]));
  return (
    <>
      <div className="filter-row">
        <div className="segments" aria-label="Annotation source">
          {["gold", "predicted"].map((m) => (
            <button
              key={m}
              aria-pressed={mode === m}
              onClick={() => setMode(m)}
            >
              {m === "gold" ? "Gold annotations" : "Predicted spans"}
            </button>
          ))}
        </div>
        <select
          aria-label="Filter entity type"
          value={label}
          onChange={(e) => setLabel(e.target.value)}
        >
          <option value="">All entity types</option>
          {Array.from(
            new Set(
              [...note.entities, ...note.predicted_entities].map(
                (e) => e.label,
              ),
            ),
          )
            .sort()
            .map((t) => (
              <option key={t}>{t}</option>
            ))}
        </select>
      </div>
      <p className="muted">
        {entities.length} spans · offsets in LF-normalized note text
      </p>
      <div
        className="table-scroll bounded"
        tabIndex={0}
        aria-label="Medication entity comparison"
      >
        <table>
          <thead>
            <tr>
              <th>Entity</th>
              <th>Surface</th>
              <th>Offsets</th>
              <th>Comparison</th>
            </tr>
          </thead>
          <tbody>
            {entities.map((e) => (
              <tr key={key(e) + (e.id ?? "")}>
                <td>{e.label}</td>
                <td>{e.text}</td>
                <td>
                  {e.start}–{e.end}
                </td>
                <td>
                  {matches.has(key(e))
                    ? "Matched"
                    : mode === "gold"
                      ? "Missed"
                      : "Extra"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <details className="plain-details">
        <summary>Drug–attribute links ({note.relations.length})</summary>
        <div className="table-scroll bounded" tabIndex={0}>
          <table>
            <thead>
              <tr>
                <th>Attribute</th>
                <th>Relation</th>
                <th>Drug mention</th>
              </tr>
            </thead>
            <tbody>
              {note.relations.map((r) => (
                <tr key={r.id}>
                  <td>
                    {byId.get(r.arg1)?.text} ({r.arg1})
                  </td>
                  <td>{r.label}</td>
                  <td>
                    {byId.get(r.arg2)?.text} ({r.arg2})
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}
const STATUS: Record<string, string> = {
  match: "Match",
  mismatch: "Differs",
  missed: "Missed",
  extra: "Extra",
  absent: "—",
};

function Comparison({
  row,
  onSelectLine,
  onTestLine,
}: {
  row: LineComparison;
  onSelectLine: (s: string) => void;
  onTestLine: (s: string) => void;
}) {
  const scored = row.fields.filter((f) => f.status !== "absent");
  const matched = scored.filter((f) => f.status === "match").length;
  return (
    <div className="cmp">
      <div className="cmp-line">{row.line}</div>
      <div className="cmp-grid">
        {row.fields.map((f) => (
          <div key={f.label} className={"cmp-cell " + f.status} title={STATUS[f.status]}>
            <b>{f.label}</b>
            <span className="g">.ann: {f.gold.length ? f.gold.join(" · ") : "—"}</span>
            <span className="x">ours: {f.extracted ?? "—"}</span>
            <span>{STATUS[f.status]}</span>
          </div>
        ))}
      </div>
      <div className="cmp-foot">
        <span className="badge neutral">
          {matched}/{scored.length} fields agree
        </span>
        {row.assistant_ready ? (
          <span className="badge ok">Fully parsed</span>
        ) : (
          <span className="badge warn" title={row.unresolved.join("; ")}>
            Needs pharmacist review: {row.unresolved[0]}
          </span>
        )}
        <span style={{ marginLeft: "auto", display: "flex", gap: 6 }}>
          <button className="small-btn secondary" type="button" onClick={() => onSelectLine(row.line)}>
            Edit in assistant <ArrowRight size={13} />
          </button>
          <button className="small-btn primary" type="button" onClick={() => onTestLine(row.line)}>
            <Play size={13} /> Test in 1 click
          </button>
        </span>
      </div>
    </div>
  );
}

export function Explorer({
  onSelectLine,
  onTestLine,
}: {
  onSelectLine: (s: string) => void;
  onTestLine: (s: string) => void;
}) {
  const [split, setSplit] = useState("test"),
    [offset, setOffset] = useState(0),
    [data, setData] = useState<Samples | null>(null),
    [error, setError] = useState(""),
    [attempt, setAttempt] = useState(0);
  const [metrics, setMetrics] = useState<CorpusMetrics | null>(null),
    [running, setRunning] = useState(false),
    [metricError, setMetricError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setError("");
    api<Samples>(`n2c2-samples?split=${split}&offset=${offset}&limit=1`, {
      signal: controller.signal,
    })
      .then(setData)
      .catch((e) => {
        if (!controller.signal.aborted) setError(message(e));
      });
    return () => controller.abort();
  }, [split, offset, attempt]);
  async function measure() {
    setRunning(true);
    setMetricError("");
    try {
      setMetrics(await api<CorpusMetrics>("n2c2-metrics"));
    } catch (e) {
      setMetricError(message(e));
    } finally {
      setRunning(false);
    }
  }
  const note = data?.items[0];
  return (
    <div className="stack">
      <section className="panel padded">
        <div className="section-top">
          <span className="icon-box">
            <Database />
          </span>
          <div>
            <p className="kicker">ENGLISH CORPUS</p>
            <h2>Clinical notes explorer</h2>
          </div>
        </div>
        <p>
          Synthetic n2c2-style discharge notes from the uploaded archive, with
          BRAT span and relation annotations.
        </p>
        <div className="filter-row">
          <label>
            Dataset split{" "}
            <select
              value={split}
              onChange={(e) => {
                setSplit(e.target.value);
                setOffset(0);
              }}
            >
              <option value="test">Test · 202 notes</option>
              <option value="train">Train · 303 notes</option>
            </select>
          </label>
          <div className="pager">
            <button
              aria-label="Previous note"
              disabled={offset === 0 || !data}
              onClick={() => setOffset((x) => x - 1)}
            >
              <ChevronLeft size={18} />
            </button>
            <span>
              {offset + 1} / {data?.total ?? "…"}
            </span>
            <button
              aria-label="Next note"
              disabled={!data || offset + 1 >= data.total}
              onClick={() => setOffset((x) => x + 1)}
            >
              <ChevronRight size={18} />
            </button>
          </div>
        </div>
        {error ? (
          <>
            <Notice text={error} />
            <button
              className="secondary"
              onClick={() => setAttempt((x) => x + 1)}
            >
              Retry loading note
            </button>
          </>
        ) : !note ? (
          <Busy text="Loading note and span predictions…" />
        ) : (
          <div key={note.id}>
            <h3>Note #{note.id}</h3>
            <details className="plain-details">
              <summary>Read complete English note</summary>
              <pre className="note-text">{note.text}</pre>
            </details>
            <h4>Discharge medication lines · extractor vs .ann ground truth</h4>
            <p className="muted-note" style={{ marginBottom: 8 }}>
              Each line is parsed by the same extractor the assistant uses. Green = agrees with the BRAT label, amber =
              differs, red = missed.
            </p>
            <div className="section-gap" style={{ gap: 10 }}>
              {note.line_comparisons.map((row, i) => (
                <Comparison key={i} row={row} onSelectLine={onSelectLine} onTestLine={onTestLine} />
              ))}
            </div>
            {!note.medication_lines.length && (
              <p>No discharge medication lines were found.</p>
            )}
            <h3>Extraction comparison</h3>
            <p className="muted">
              {note.extraction_counts.tp} matched · {note.extraction_counts.fp}{" "}
              extra · {note.extraction_counts.fn} missed
            </p>
            <SpanTable note={note} />
          </div>
        )}
      </section>
      <section className="panel padded">
        <div className="filter-row">
          <h2>Held-out extraction scores</h2>
          <button className="secondary" disabled={running} onClick={measure}>
            <ScanLine size={16} />
            {running ? "Measuring…" : "Evaluate test split"}
          </button>
        </div>
        {metricError && <Notice text={metricError} />}{" "}
        {metrics && (
          <>
            <p>
              {metrics.method} · {metrics.notes} test notes
            </p>
            <div className="metrics">
              {(["precision", "recall", "f1"] as const).map((k) => (
                <div key={k}>
                  <small>{k}</small>
                  <strong>{percent(metrics.overall[k])}</strong>
                </div>
              ))}
            </div>
          </>
        )}
      </section>
    </div>
  );
}
