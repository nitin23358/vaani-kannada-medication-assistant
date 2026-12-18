import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  FlaskConical,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { api, message, percent, post } from "./api";
import { Busy, Notice } from "./common";
import { KannadaPlayer } from "./KannadaPlayer";

type Arm = "english_text" | "kannada_audio";
interface Scenario {
  id: string;
  stimulus:
    | { kind: "text"; english: string }
    | { kind: "audio"; audio_url: string };
  options: Record<"dose" | "frequency" | "food" | "days", string[]>;
}
interface AmrItem {
  id: string;
  english: string;
  kannada: string;
}
interface Session {
  id: string;
  arm: Arm;
  practice: boolean;
  scenarios: Scenario[];
  amr: {
    items: AmrItem[];
    audio_url: string;
    english: string | null;
    kannada: string | null;
    review_status: string | null;
  };
}
interface Test {
  p1: number | null;
  p2: number | null;
  diff: number | null;
  z: number | null;
  p_value: number | null;
  label: string;
}
interface ArmStats {
  participants: number;
  scenarios: number;
  comprehension_rate: number | null;
  field_accuracy: number | null;
  schedule_rate: number | null;
}
interface Results {
  min_per_arm: number;
  enough_data: boolean;
  excluded_practice: number;
  arms: Record<Arm, ArmStats>;
  h1: Test;
  h3: Test;
  h4: {
    participants: number;
    pre_rate: number | null;
    post_rate: number | null;
    improved: number;
    worsened: number;
    p_value: number | null;
    enough_data: boolean;
    label: string;
  };
  caveat: string;
}

const ARM_LABEL: Record<Arm, string> = {
  english_text: "Written English (control)",
  kannada_audio: "Kannada audio (treatment)",
};
const QUESTIONS: {
  key: keyof Scenario["options"];
  en: string;
  kn: string;
  labels?: Record<string, [string, string]>;
}[] = [
  { key: "dose", en: "How many tablets each time?", kn: "ಪ್ರತಿ ಬಾರಿ ಎಷ್ಟು ಮಾತ್ರೆ?" },
  { key: "frequency", en: "How many times a day?", kn: "ದಿನಕ್ಕೆ ಎಷ್ಟು ಬಾರಿ?" },
  {
    key: "food",
    en: "Before or after food?",
    kn: "ಊಟಕ್ಕೆ ಮೊದಲು ಅಥವಾ ನಂತರ?",
    labels: {
      before: ["Before food", "ಊಟಕ್ಕೆ ಮೊದಲು"],
      after: ["After food", "ಊಟದ ನಂತರ"],
      none: ["Not mentioned", "ಹೇಳಿಲ್ಲ"],
    },
  },
  { key: "days", en: "For how many days?", kn: "ಎಷ್ಟು ದಿನ?" },
];
const SLOTS: [string, string, string][] = [
  ["morning", "Morning", "ಬೆಳಿಗ್ಗೆ"],
  ["afternoon", "Afternoon", "ಮಧ್ಯಾಹ್ನ"],
  ["evening", "Evening", "ಸಂಜೆ"],
  ["night", "Night", "ರಾತ್ರಿ"],
];

type Step =
  | { kind: "scenario"; index: number }
  | { kind: "amr_pre" }
  | { kind: "amr_message" }
  | { kind: "amr_post" }
  | { kind: "done" };

export function Study() {
  const [session, setSession] = useState<Session | null>(null);
  const [step, setStep] = useState<Step>({ kind: "scenario", index: 0 });
  const [consent, setConsent] = useState(false);
  const [practice, setPractice] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);

  async function start() {
    setBusy(true);
    setError("");
    try {
      const s = await post<Session>("study/sessions", { consent, practice });
      setSession(s);
      setStep({ kind: "scenario", index: 0 });
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  function finish() {
    setSession(null);
    setConsent(false);
    setRefresh((x) => x + 1);
  }

  return (
    <div className="section-gap">
      <section className="panel padded">
        <div className="section-top">
          <span className="icon-box">
            <FlaskConical />
          </span>
          <div>
            <p className="kicker">H1 · H3 · H4 PILOT INSTRUMENT</p>
            <h2>Participant session</h2>
          </div>
        </div>
        <div className="study-ethics" role="note">
          <ShieldAlert size={18} />
          <p>
            Research instrument. Run sessions with real participants only after
            ethics approval and informed consent. No names or contact details
            are collected. Facilitator dry runs are marked “practice” and
            excluded from every statistic.
          </p>
        </div>
        {error && <Notice text={error} />}
        {!session ? (
          <div className="study-setup">
            <ul className="study-design">
              <li>
                <b>H1 Comprehension</b> — each participant is randomly assigned
                to written English or Kannada audio, then answers dose,
                frequency, food timing and duration for {4} prescriptions.
              </li>
              <li>
                <b>H3 Schedule</b> — after each prescription the participant
                marks the times of day on a schedule grid.
              </li>
              <li>
                <b>H4 AMR awareness</b> — three antibiotic-use questions before
                and after hearing the AMR message.
              </li>
            </ul>
            <label className="confirm-line">
              <input
                type="checkbox"
                checked={practice}
                onChange={(e) => setPractice(e.target.checked)}
              />{" "}
              Facilitator dry run (practice — excluded from results)
            </label>
            <label className="confirm-line">
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
              />{" "}
              {practice
                ? "I am the facilitator testing the instrument."
                : "The participant has read the information sheet and given informed consent (ethics-approved protocol)."}
            </label>
            <button
              type="button"
              className="primary"
              disabled={!consent || busy}
              onClick={() => void start()}
            >
              Start session <ArrowRight size={16} />
            </button>
          </div>
        ) : (
          <Runner
            session={session}
            step={step}
            setStep={setStep}
            setError={setError}
            finish={finish}
          />
        )}
      </section>
      <ResultsPanel refresh={refresh} />
    </div>
  );
}

function Runner({
  session,
  step,
  setStep,
  setError,
  finish,
}: {
  session: Session;
  step: Step;
  setStep: (s: Step) => void;
  setError: (s: string) => void;
  finish: () => void;
}) {
  const total = session.scenarios.length + 3;
  const position =
    step.kind === "scenario"
      ? step.index + 1
      : step.kind === "amr_pre"
        ? total - 2
        : step.kind === "amr_message"
          ? total - 1
          : total;
  return (
    <div className="study-run">
      <div className="study-meta">
        <span className="badge info">
          Step {Math.min(position, total)} of {total}
        </span>
        <span className="badge neutral">
          Arm: {ARM_LABEL[session.arm]}
        </span>
        {session.practice && <span className="badge warn">Practice run</span>}
      </div>
      {step.kind === "scenario" ? (
        <ScenarioStep
          key={session.scenarios[step.index].id}
          session={session}
          scenario={session.scenarios[step.index]}
          setError={setError}
          next={() =>
            setStep(
              step.index + 1 < session.scenarios.length
                ? { kind: "scenario", index: step.index + 1 }
                : { kind: "amr_pre" },
            )
          }
        />
      ) : step.kind === "amr_pre" || step.kind === "amr_post" ? (
        <AmrQuiz
          key={step.kind}
          session={session}
          phase={step.kind === "amr_pre" ? "pre" : "post"}
          setError={setError}
          next={() =>
            setStep(
              step.kind === "amr_pre" ? { kind: "amr_message" } : { kind: "done" },
            )
          }
        />
      ) : step.kind === "amr_message" ? (
        <div className="study-card">
          <h3>Antibiotic advice · ಆಂಟಿಬಯಾಟಿಕ್ ಸಲಹೆ</h3>
          {session.amr.kannada && (
            <p className="kn-text" lang="kn">
              {session.amr.kannada}
            </p>
          )}
          {session.amr.english && <p className="en">{session.amr.english}</p>}
          <KannadaPlayer
            url={session.amr.audio_url}
            label="Antibiotic advice"
            variant="amr"
            transcript={session.amr.kannada}
            subtitle={
              session.amr.review_status === "approved"
                ? "Clinician-approved message"
                : "Research draft · review pending"
            }
          />
          <button
            type="button"
            className="primary"
            onClick={() => setStep({ kind: "amr_post" })}
          >
            Continue <ArrowRight size={16} />
          </button>
        </div>
      ) : (
        <div className="study-card study-done">
          <CheckCircle2 size={36} />
          <h3>Session complete · ಧನ್ಯವಾದಗಳು</h3>
          <p>Responses are saved. Hand the device back to the facilitator.</p>
          <button type="button" className="primary" onClick={finish}>
            Back to start
          </button>
        </div>
      )}
    </div>
  );
}

function ScenarioStep({
  session,
  scenario,
  setError,
  next,
}: {
  session: Session;
  scenario: Scenario;
  setError: (s: string) => void;
  next: () => void;
}) {
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [schedule, setSchedule] = useState<string[]>([]);
  const [startedAt] = useState(() => Date.now());
  const [saving, setSaving] = useState(false);
  const complete = QUESTIONS.every((q) => answers[q.key]) && schedule.length > 0;
  async function submit() {
    setSaving(true);
    setError("");
    try {
      await post(`study/sessions/${session.id}/responses`, {
        scenario: scenario.id,
        answers,
        schedule,
        seconds: (Date.now() - startedAt) / 1000,
      });
      next();
    } catch (e) {
      setError(message(e));
    } finally {
      setSaving(false);
    }
  }
  return (
    <div className="study-card">
      <h3>
        {scenario.stimulus.kind === "text"
          ? "Read this prescription"
          : "Listen to this prescription · ಕೇಳಿ"}
      </h3>
      {scenario.stimulus.kind === "text" ? (
        <blockquote className="study-stimulus">{scenario.stimulus.english}</blockquote>
      ) : (
        <KannadaPlayer url={scenario.stimulus.audio_url} label="Prescription" />
      )}
      <div className="study-questions">
        {QUESTIONS.map((q) => (
          <fieldset key={q.key}>
            <legend>
              {q.en} <span lang="kn">{q.kn}</span>
            </legend>
            <div className="chips">
              {scenario.options[q.key].map((option) => (
                <button
                  key={option}
                  type="button"
                  className="chip"
                  aria-pressed={answers[q.key] === option}
                  onClick={() => setAnswers((a) => ({ ...a, [q.key]: option }))}
                >
                  {q.labels ? (
                    <>
                      {q.labels[option][0]} <span lang="kn">· {q.labels[option][1]}</span>
                    </>
                  ) : (
                    option
                  )}
                </button>
              ))}
            </div>
          </fieldset>
        ))}
        <fieldset>
          <legend>
            Mark when you would take it each day{" "}
            <span lang="kn">ದಿನದಲ್ಲಿ ಯಾವಾಗ ತೆಗೆದುಕೊಳ್ಳುತ್ತೀರಿ?</span>
          </legend>
          <div className="slots">
            {SLOTS.map(([id, en, kn]) => {
              const on = schedule.includes(id);
              return (
                <button
                  key={id}
                  type="button"
                  className={"slot " + (on ? "on" : "off")}
                  aria-pressed={on}
                  onClick={() =>
                    setSchedule((s) => (on ? s.filter((x) => x !== id) : [...s, id]))
                  }
                >
                  {en}
                  <span className="kn" lang="kn">
                    {kn}
                  </span>
                  <b>{on ? "✓" : "–"}</b>
                </button>
              );
            })}
          </div>
        </fieldset>
      </div>
      <button
        type="button"
        className="primary"
        disabled={!complete || saving}
        onClick={() => void submit()}
      >
        Save and continue <ArrowRight size={16} />
      </button>
    </div>
  );
}

function AmrQuiz({
  session,
  phase,
  setError,
  next,
}: {
  session: Session;
  phase: "pre" | "post";
  setError: (s: string) => void;
  next: () => void;
}) {
  const [answers, setAnswers] = useState<Record<string, boolean>>({});
  const [saving, setSaving] = useState(false);
  async function submit() {
    setSaving(true);
    setError("");
    try {
      await post(`study/sessions/${session.id}/amr`, { phase, answers });
      next();
    } catch (e) {
      setError(message(e));
    } finally {
      setSaving(false);
    }
  }
  return (
    <div className="study-card">
      <h3>
        {phase === "pre" ? "Before the advice" : "After the advice"} · True or
        false? <span lang="kn">· ಸರಿ ಅಥವಾ ತಪ್ಪು?</span>
      </h3>
      <div className="study-questions">
        {session.amr.items.map((q) => (
          <fieldset key={q.id}>
            <legend>
              <span lang="kn">{q.kannada}</span>
              <small>{q.english}</small>
            </legend>
            <div className="chips">
              {([true, false] as const).map((v) => (
                <button
                  key={String(v)}
                  type="button"
                  className="chip"
                  aria-pressed={answers[q.id] === v}
                  onClick={() => setAnswers((a) => ({ ...a, [q.id]: v }))}
                >
                  {v ? "True · ಸರಿ" : "False · ತಪ್ಪು"}
                </button>
              ))}
            </div>
          </fieldset>
        ))}
      </div>
      <button
        type="button"
        className="primary"
        disabled={saving || session.amr.items.some((q) => answers[q.id] === undefined)}
        onClick={() => void submit()}
      >
        Save and continue <ArrowRight size={16} />
      </button>
    </div>
  );
}

const pct = (v: number | null) => (v === null ? "—" : percent(v));
const pval = (v: number | null) =>
  v === null ? "—" : v < 0.001 ? "< 0.001" : v.toFixed(3);

function ResultsPanel({ refresh }: { refresh: number }) {
  const [results, setResults] = useState<Results | null>(null);
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  const load = useCallback((signal: AbortSignal) => {
    setError("");
    api<Results>("study/results", { signal })
      .then(setResults)
      .catch((e) => !signal.aborted && setError(message(e)));
  }, []);
  useEffect(() => {
    const c = new AbortController();
    load(c.signal);
    return () => c.abort();
  }, [load, refresh, tick]);
  const r = results;
  return (
    <section className="panel padded">
      <div className="filter-row">
        <div className="section-top">
          <span className="icon-box">
            <ClipboardCheck />
          </span>
          <div>
            <p className="kicker">SQLITE · study_responses</p>
            <h2>Pilot results</h2>
          </div>
        </div>
        <button type="button" className="secondary" onClick={() => setTick((x) => x + 1)}>
          <RefreshCw size={16} /> Refresh
        </button>
      </div>
      {error && <Notice text={error} />}
      {!r ? (
        <Busy />
      ) : (
        <>
          {!r.enough_data && (
            <p className="muted-note">
              Not enough data for inference yet: at least {r.min_per_arm} non-practice
              participants per arm are needed. Practice runs excluded: {r.excluded_practice}.
            </p>
          )}
          <div className="table-scroll">
            <table className="data-table">
              <caption className="muted-note">
                Between-subjects comparison (H1, H3). Two-sided two-proportion z-test.
              </caption>
              <thead>
                <tr>
                  <th>Arm</th>
                  <th>Participants</th>
                  <th>Prescriptions answered</th>
                  <th>H1 fully correct</th>
                  <th>H1 field accuracy</th>
                  <th>H3 schedule correct</th>
                </tr>
              </thead>
              <tbody>
                {(Object.keys(ARM_LABEL) as Arm[]).map((arm) => (
                  <tr key={arm}>
                    <td>{ARM_LABEL[arm]}</td>
                    <td>{r.arms[arm].participants}</td>
                    <td>{r.arms[arm].scenarios}</td>
                    <td>{pct(r.arms[arm].comprehension_rate)}</td>
                    <td>{pct(r.arms[arm].field_accuracy)}</td>
                    <td>{pct(r.arms[arm].schedule_rate)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Hypothesis</th>
                  <th>Effect</th>
                  <th>p-value</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {(
                  [
                    ["H1", r.h1],
                    ["H3", r.h3],
                  ] as [string, Test][]
                ).map(([name, t]) => (
                  <tr key={name}>
                    <td>
                      <b>{name}</b> {t.label}
                    </td>
                    <td>
                      {t.diff === null
                        ? "—"
                        : `${t.diff >= 0 ? "+" : ""}${(t.diff * 100).toFixed(1)} pts (audio − text)`}
                    </td>
                    <td>{pval(t.p_value)}</td>
                    <td>
                      <Verdict enough={r.enough_data} p={t.p_value} diff={t.diff} />
                    </td>
                  </tr>
                ))}
                <tr>
                  <td>
                    <b>H4</b> {r.h4.label} · n = {r.h4.participants}
                  </td>
                  <td>
                    {pct(r.h4.pre_rate)} → {pct(r.h4.post_rate)} ({r.h4.improved} improved,{" "}
                    {r.h4.worsened} worsened)
                  </td>
                  <td>{pval(r.h4.p_value)}</td>
                  <td>
                    <Verdict
                      enough={r.h4.enough_data}
                      p={r.h4.p_value}
                      diff={r.h4.improved - r.h4.worsened}
                    />
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className="muted-note">{r.caveat}</p>
        </>
      )}
    </section>
  );
}

function Verdict({ enough, p, diff }: { enough: boolean; p: number | null; diff: number | null }) {
  if (!enough || p === null) return <span className="badge neutral">Collecting data</span>;
  if (p < 0.05 && (diff ?? 0) > 0) return <span className="badge ok">Null rejected (p &lt; 0.05)</span>;
  return <span className="badge warn">Null not rejected</span>;
}
