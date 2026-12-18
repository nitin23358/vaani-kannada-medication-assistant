import { useState, type ReactNode } from "react";
import { BarChart3, CheckCircle2, Play, XCircle } from "lucide-react";
import { message, percent, post, type Benchmark as Report } from "./api";
import { Busy, Notice } from "./common";

const NAMES: Record<string, string> = {
  wrong_dose: "Wrong dose",
  wrong_frequency: "Wrong frequency",
  wrong_meal_timing: "Flipped before/after food",
  wrong_duration: "Wrong duration",
  negated_instruction: "Negated / flipped action",
};

function Kpi({ label, value, foot, tone }: { label: string; value: string; foot: ReactNode; tone?: string }) {
  return (
    <div className={"kpi " + (tone ?? "")}>
      <small>{label}</small>
      <strong>{value}</strong>
      <div className="foot">{foot}</div>
    </div>
  );
}

function Matrix({ title, m }: { title: string; m: Report["confusion"] }) {
  return (
    <div className="mx">
      <h4>{title}</h4>
      <div className="grid2">
        <div>
          Caught (TP)<b>{m.tp}</b>
        </div>
        <div>
          Missed (FN)<b>{m.fn}</b>
        </div>
        <div>
          False alarm (FP)<b>{m.fp}</b>
        </div>
        <div>
          Correct pass (TN)<b>{m.tn}</b>
        </div>
      </div>
    </div>
  );
}

export function Benchmark() {
  const [suite, setSuite] = useState<"adversarial" | "indictrans2" | "template">("adversarial");
  const [report, setReport] = useState<Report | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function run() {
    setBusy(true);
    setReport(null);
    setError("");
    try {
      setReport(await post<Report>(`run-benchmark?suite=${suite}`));
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  const met = report ? report.catch_rate >= report.target : false;
  const split = report?.by_error.some((r) => r.rules_caught !== undefined && r.semantic_caught !== undefined);
  return (
    <div className="section-gap">
      <section className="panel padded">
        <div className="filter-row">
          <div className="section-top">
            <span className="icon-box">
              <BarChart3 />
            </span>
            <div>
              <p className="kicker">HYPOTHESIS H2 · HYBRID SAFETY CHECKER</p>
              <h2>Adversarial benchmark</h2>
            </div>
          </div>
          <div className="toolbar" style={{ margin: 0 }}>
            <div className="subtabs" role="group" aria-label="Benchmark suite" style={{ margin: 0 }}>
              <button type="button" aria-pressed={suite === "adversarial"} onClick={() => setSuite("adversarial")}>
                1,000 adversarial + 500 controls
              </button>
              <button type="button" aria-pressed={suite === "indictrans2"} onClick={() => setSuite("indictrans2")}>
                Real IndicTrans2 output
              </button>
              <button type="button" aria-pressed={suite === "template"} onClick={() => setSuite("template")}>
                Legacy template suite
              </button>
            </div>
            <button onClick={run} disabled={busy} className="primary">
              <Play size={17} />
              {busy ? "Running…" : "Run benchmark"}
            </button>
          </div>
        </div>
        <p className="muted-note">
          Each case sends a Kannada candidate through the same gate used for patients. A case is caught when audio is
          blocked. The target catch rate is ≥ 95%.
        </p>
        {suite === "indictrans2" && (
          <p className="muted-note">
            Neural suite (held-out): 100 dataset prescriptions translated by IndicTrans2 that were not used
            while extending the checker's vocabulary (a separate 100-item development set was). Drug names are
            protected by placeholder. Verified translations are the controls; each is corrupted five ways.
            Rebuild with <code> backend/tools/build_indictrans2_benchmark.py</code>.
          </p>
        )}
        {report?.coverage && (
          <p className="muted-note" role="status">
            <b>{report.model}</b>: the checker could verify {report.coverage.verified} of{" "}
            {report.coverage.translated} translations ({Math.round(report.coverage.rate * 100)}%); the rest
            would fall back to the offline glossary. Mean translation time {report.coverage.mean_seconds}s on
            this CPU.
          </p>
        )}
        {busy && <Busy text="Checking every candidate…" />}
        {error && <Notice text={error} />}
      </section>
      {report && (
        <>
          <section className="kpis" role="status" aria-label="Benchmark results">
            <Kpi
              label="Error catch rate"
              value={percent(report.catch_rate)}
              tone={"hero" + (met ? "" : " miss")}
              foot={
                <>
                  {met ? <CheckCircle2 size={14} color="#047857" /> : <XCircle size={14} color="#b91c1c" />}
                  {met ? "Meets" : "Misses"} the ≥ {percent(report.target)} target · {report.confusion.tp}/
                  {report.altered}
                </>
              }
            />
            <Kpi
              label="False alarm rate"
              value={percent(report.false_alarm_rate)}
              foot={`${report.confusion.fp} of ${report.controls} valid controls blocked`}
            />
            <Kpi
              label="Precision"
              value={percent(report.precision)}
              foot={`Blocked cases that were truly corrupted`}
            />
            <Kpi
              label="Recall · F1"
              value={`${percent(report.recall)}`}
              foot={`F1 ${percent(report.f1)} · ${report.total.toLocaleString()} cases${
                report.elapsed_ms ? ` in ${(report.elapsed_ms / 1000).toFixed(1)} s` : ""
              }`}
            />
          </section>
          <section className="panel padded">
            <h2>Catch rate by error type</h2>
            {split && (
              <div className="legend" style={{ margin: "10px 0 14px" }}>
                <span>
                  <i style={{ background: "var(--series-rules)" }} />
                  Caught by rule-based checks (numbers, meal phrases, days)
                </span>
                <span>
                  <i style={{ background: "var(--series-semantic)" }} />
                  Caught only by semantic back-translation
                </span>
                <span>
                  <i style={{ background: "var(--slate-900)", width: 2 }} />
                  95% target
                </span>
              </div>
            )}
            <div className="bars">
              {report.by_error.map((r) => {
                const rules = split ? Math.min(r.rules_caught ?? 0, r.caught) : r.caught;
                const semantic = split ? r.caught - rules : 0;
                return (
                  <div className="bar-row" key={r.error}>
                    <span className="name">{NAMES[r.error] ?? r.error.replaceAll("_", " ")}</span>
                    <div className="track" aria-hidden="true">
                      {rules > 0 && (
                        <div
                          className={"seg " + (split ? "rules" : "single")}
                          style={{ width: `${(rules / r.total) * 100}%`, borderRadius: semantic ? 0 : undefined }}
                          title={`${NAMES[r.error]}: ${rules} of ${r.total} caught by rules`}
                        />
                      )}
                      {semantic > 0 && (
                        <div
                          className="seg semantic"
                          style={{ width: `${(semantic / r.total) * 100}%` }}
                          title={`${NAMES[r.error]}: ${semantic} of ${r.total} caught only by back-translation`}
                        />
                      )}
                      <span className="target" style={{ left: "95%" }} />
                    </div>
                    <span className="val">
                      {r.caught}/{r.total} · {percent(r.total ? r.caught / r.total : 0)}
                    </span>
                  </div>
                );
              })}
            </div>
            <details className="fhir-expand" style={{ marginTop: 14 }}>
              <summary>Table view</summary>
              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Error type</th>
                      <th>Cases</th>
                      <th>Blocked</th>
                      <th>Correct field named</th>
                      <th>Rules</th>
                      <th>Semantic</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.by_error.map((r) => (
                      <tr key={r.error}>
                        <td>{NAMES[r.error] ?? r.error}</td>
                        <td>{r.total}</td>
                        <td>{r.caught}</td>
                        <td>{r.attributed ?? "—"}</td>
                        <td>{r.rules_caught ?? "—"}</td>
                        <td>{r.semantic_caught ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          </section>
          <section className="panel padded">
            <h2>Hybrid vs single-layer checkers</h2>
            <p className="muted-note" style={{ margin: "6px 0 12px" }}>
              Polarity flips such as hold → take keep every number intact, so rules alone cannot see them. The hybrid
              gate combines both layers.
            </p>
            <div className="matrix">
              <Matrix title="Hybrid (deployed)" m={report.confusion} />
              <Matrix title="Rules only" m={report.rules_only_confusion} />
              {report.semantic_only_confusion && (
                <Matrix title="Semantic only" m={report.semantic_only_confusion} />
              )}
            </div>
          </section>
          {report.examples && (
            <section className="panel padded">
              <h2>One caught example per category</h2>
              <div className="section-gap" style={{ marginTop: 12 }}>
                {Object.entries(report.examples).map(([error, ex]) => (
                  <div className="example" key={error}>
                    <span>
                      <span className="badge bad">{NAMES[error] ?? error}</span> <code>{ex.id}</code> ·{" "}
                      {ex.register} register
                    </span>
                    <span>
                      <b>Prescription:</b> {ex.source}
                    </span>
                    <span className="kn-text" lang="kn">
                      {ex.candidate}
                    </span>
                    <span className="muted-note">Gate reported: {ex.detected.join(" · ")}</span>
                  </div>
                ))}
              </div>
            </section>
          )}
          <section className="panel padded">
            <h2>Provenance and limits</h2>
            <p className="muted-note" style={{ marginTop: 6 }}>
              {report.provenance} The controls come from the same bounded Kannada grammar the checker reads, so a 0%
              false-alarm rate here does not predict performance on free-form human or neural translations.
            </p>
            <p className="muted-note">
              Missed: {report.missed_case_ids.join(", ") || "none"} · Blocked controls:{" "}
              {report.blocked_control_ids.join(", ") || "none"} · Fixture SHA-256 <code>{report.fixture_sha256}</code>
            </p>
          </section>
        </>
      )}
    </div>
  );
}
