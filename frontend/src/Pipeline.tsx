import { useEffect, useState } from "react";
import {
  AudioLines,
  Check,
  FileText,
  FlaskConical,
  Languages,
  ListChecks,
  ScanLine,
  ShieldCheck,
  X,
} from "lucide-react";
import type { Injection, Result } from "./api";

const STAGES = [
  { label: "1. FHIR Extraction", hint: "Parse shorthand into a MedicationRequest", icon: ScanLine },
  { label: "2. Plain English", hint: "Controlled, re-checked rewrite", icon: FileText },
  { label: "3. Kannada Translation", hint: "Formal + everyday registers", icon: Languages },
  { label: "4. Hybrid Safety Gate", hint: "Rules + back-translation", icon: ShieldCheck },
  { label: "5. Kannada Audio & AMR", hint: "Speech + WHO AWaRe advice", icon: AudioLines },
];

function haltStage(item: Result) {
  const stage = item.safety_result.mismatches[0]?.stage;
  return stage === "extraction" ? 0 : stage === "simplification" ? 1 : 3;
}

export function Pipeline({ item, busy }: { item: Result | null; busy: boolean }) {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!busy) return;
    setTick(0);
    const id = window.setInterval(() => setTick((t) => Math.min(t + 1, 4)), 380);
    return () => window.clearInterval(id);
  }, [busy]);
  const blocked = item && !item.safety_result.passed;
  const halt = item && blocked ? haltStage(item) : -1;
  function state(i: number) {
    if (busy) return i < tick ? "done" : i === tick ? "active" : "";
    if (!item) return "";
    if (blocked) return i < halt ? "done" : i === halt ? "halt" : "skipped";
    if (i === 4 && !item.audio_url) return "skipped";
    return "done";
  }
  return (
    <section className="panel stepper" aria-label="Verification pipeline">
      <div className="stepper-head">
        <ListChecks size={19} />
        <h2>Verification pipeline</h2>
        <span
          className={
            "badge " + (busy ? "info" : !item ? "neutral" : blocked ? "bad" : "ok")
          }
        >
          {busy ? "Processing…" : !item ? "Ready" : blocked ? "Blocked at safety gate" : "All stages passed"}
        </span>
      </div>
      <ol>
        {STAGES.map(({ label, hint, icon: Icon }, i) => {
          const s = state(i);
          return (
            <li key={label} className={s} aria-current={s === "active" ? "step" : undefined}>
              <span className="dot">
                {s === "done" ? <Check size={17} /> : s === "halt" ? <X size={17} /> : <Icon size={17} />}
              </span>
              {label}
              <small>
                {s === "halt"
                  ? "Stopped here — audio blocked"
                  : s === "skipped" && blocked
                    ? "Not run (blocked)"
                    : hint}
              </small>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

export const INJECTIONS: { id: Injection | null; label: string }[] = [
  { id: null, label: "None (normal)" },
  { id: "wrong_dose", label: "Inject wrong dose" },
  { id: "wrong_frequency", label: "Wrong frequency (2→3)" },
  { id: "wrong_meal_timing", label: "Flip before/after food" },
  { id: "wrong_duration", label: "Wrong duration" },
  { id: "wrong_action", label: "Flip hold ↔ take" },
];

export function InjectionBar({
  value,
  disabled,
  onPick,
}: {
  value: Injection | null;
  disabled: boolean;
  onPick: (mode: Injection | null) => void;
}) {
  return (
    <div className="inject-bar" role="group" aria-label="Demo adversarial error injection">
      <header>
        <FlaskConical size={16} /> Demo adversarial error injection
        <small>One click re-runs the instruction with a corrupted Kannada translation.</small>
      </header>
      <div className="chips">
        {INJECTIONS.map(({ id, label }) => (
          <button
            key={label}
            type="button"
            className={"chip" + (id ? " danger" : "")}
            aria-pressed={value === id}
            disabled={disabled}
            onClick={() => onPick(id)}
          >
            {label}
          </button>
        ))}
      </div>
    </div>
  );
}
