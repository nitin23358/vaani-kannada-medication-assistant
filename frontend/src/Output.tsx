import {
  AlertOctagon,
  AudioLines,
  CalendarDays,
  CircleSlash,
  Clock,
  FileText,
  Languages,
  Moon,
  Pill,
  ShieldAlert,
  ShieldCheck,
  Stethoscope,
  Sun,
  Sunrise,
  Sunset,
  Utensils,
  Zap,
} from "lucide-react";
import { JsonCode } from "./common";
import { KannadaPlayer } from "./KannadaPlayer";
import { percent, type Result } from "./api";

const SLOTS = [
  { key: "morning", en: "Morning", kn: "ಬೆಳಿಗ್ಗೆ", icon: Sunrise },
  { key: "afternoon", en: "Afternoon", kn: "ಮಧ್ಯಾಹ್ನ", icon: Sun },
  { key: "evening", en: "Evening", kn: "ಸಂಜೆ", icon: Sunset },
  { key: "night", en: "Night", kn: "ರಾತ್ರಿ", icon: Moon },
] as const;
const MEALS: Record<string, [string, string]> = {
  AC: ["Before food", "ಊಟಕ್ಕೆ ಮೊದಲು"],
  PC: ["After food", "ಊಟದ ನಂತರ"],
  C: ["With food", "ಊಟದೊಂದಿಗೆ"],
  HS: ["At bedtime", "ಮಲಗುವ ಸಮಯದಲ್ಲಿ"],
};
const FIELD_NAMES: Record<string, string> = {
  dose_quantity: "Dose",
  frequency_per_day: "Frequency",
  timing_when: "Meal timing",
  duration_days: "Duration",
  action: "Action (take / hold / stop)",
  dayparts: "Time of day",
  drug_name: "Medicine",
  strength: "Strength",
  route: "Route",
  as_needed: "As needed",
  stat: "Immediate (STAT)",
  coverage: "Untranslatable text",
  source: "Source instruction",
  meaning: "Meaning check",
};

function show(value: unknown, field: string) {
  if (value === null || value === undefined || value === false) return "—";
  if (value === true) return "yes";
  if (Array.isArray(value))
    return value.length
      ? value.map((v) => MEALS[String(v)]?.[0] ?? String(v)).join(", ")
      : "—";
  if (field === "frequency_per_day") return `${value}/day`;
  if (field === "duration_days") return `${value} days`;
  return String(value);
}

export function Schedule({ rx }: { rx: Result["extracted"] }) {
  const parts = new Set(rx.dayparts);
  const unit = rx.dose_unit ?? (rx.form || "dose");
  const amount =
    rx.dose_quantity != null
      ? `${rx.dose_quantity} ${unit}${rx.dose_quantity !== 1 && !unit.endsWith("g") ? "s" : ""}`
      : null;
  const stopped = rx.action === "stop" || rx.action === "hold";
  return (
    <div className="card schedule" aria-label="Medication schedule">
      <div className="card-label">
        <CalendarDays size={14} /> Visual schedule · <span lang="kn">ವೇಳಾಪಟ್ಟಿ</span>
      </div>
      {stopped ? (
        <div className="safety-banner block" style={{ boxShadow: "none" }}>
          <CircleSlash />
          <div>
            <h3>
              {rx.action === "hold" ? "Hold (pause) this medicine" : "Stop this medicine"}
            </h3>
            <p lang="kn">
              {rx.action === "hold" ? "ತಾತ್ಕಾಲಿಕವಾಗಿ ನಿಲ್ಲಿಸಿ" : "ನಿಲ್ಲಿಸಿ"} · Do not take
              until your doctor says so.
            </p>
          </div>
        </div>
      ) : (
        <>
          {parts.size > 0 && (
            <div className="slots">
              {SLOTS.map(({ key, en, kn, icon: Icon }) => {
                const on = parts.has(key);
                return (
                  <div key={key} className={"slot " + (on ? "on" : "off")}>
                    <Icon size={20} />
                    <span>{en}</span>
                    <span className="kn" lang="kn">
                      {kn}
                    </span>
                    <b>{on ? (rx.dose_quantity ?? "✓") : "0"}</b>
                  </div>
                );
              })}
            </div>
          )}
          <div className="pills">
            {rx.drug_name && (
              <span className="badge info">
                <Pill size={13} /> {rx.drug_name}
                {rx.strength ? ` · ${rx.strength}` : ""}
              </span>
            )}
            {amount && <span className="badge neutral">{amount} each time</span>}
            {rx.frequency_per_day && (
              <span className="badge neutral">
                <Clock size={13} /> {rx.frequency_per_day}× a day
              </span>
            )}
            {rx.timing_when.map((code) => (
              <span key={code} className="badge warn">
                <Utensils size={13} /> {MEALS[code]?.[0] ?? code}{" "}
                <span lang="kn">· {MEALS[code]?.[1]}</span>
              </span>
            ))}
            {rx.duration_days && (
              <span className="badge ok">
                <CalendarDays size={13} /> {rx.duration_days} days{" "}
                <span lang="kn">· {rx.duration_days} ದಿನ</span>
              </span>
            )}
            {rx.as_needed && (
              <span className="badge neutral">
                SOS · only when needed <span lang="kn">· ಅಗತ್ಯವಿದ್ದಾಗ</span>
              </span>
            )}
            {rx.stat && (
              <span className="badge bad">
                <Zap size={13} /> STAT · immediately <span lang="kn">· ತಕ್ಷಣ</span>
              </span>
            )}
            {rx.route && <span className="badge neutral">Route · {rx.route}</span>}
          </div>
        </>
      )}
    </div>
  );
}

export function AmrCard({ amr }: { amr: NonNullable<Result["amr_guidance"]> }) {
  const tone = (amr.category ?? "unknown").toLowerCase();
  return (
    <section className={"amr-card " + tone} aria-label="Antibiotic stewardship">
      <header>
        <h3>
          <Stethoscope size={18} /> {amr.drug}
        </h3>
        <span className={"badge " + tone}>
          Antibiotic • WHO {amr.category ?? "group unresolved"}
        </span>
        {amr.review_status === "approved" && (
          <span className="badge ok">Clinician approved</span>
        )}
        {amr.review_status === "research_draft" && (
          <span className="badge neutral">Research draft · review pending</span>
        )}
      </header>
      {amr.english ? (
        <>
          <p className="en">{amr.english}</p>
          <p className="kn-text" lang="kn">
            {amr.kannada}
          </p>
          {amr.audio_url && (
            <KannadaPlayer
              url={amr.audio_url}
              label="Antibiotic advice"
              variant="amr"
              transcript={amr.kannada}
              subtitle="NCDC / ICMR stewardship guidance"
            />
          )}
          <small>
            {amr.review_note ? amr.review_note + " " : ""}Sources: {amr.guidance_source}
          </small>
        </>
      ) : (
        <p className="en">
          {amr.review_status === "route_unresolved"
            ? "WHO lists this antibiotic under different groups by route. Add the route (e.g. orally, IV) to show advice."
            : "No stewardship message is available for this instruction."}
        </p>
      )}
      <small>
        Classification:{" "}
        <a href={amr.source} target="_blank" rel="noreferrer">
          WHO AWaRe 2025
        </a>
      </small>
    </section>
  );
}

function Blocked({ item }: { item: Result }) {
  const rows = item.safety_result.mismatches;
  return (
    <div className="result-stack">
      <div className="safety-banner block" role="alert">
        <AlertOctagon size={28} />
        <div>
          <h3>Audio Blocked for Patient Safety — Ask Your Pharmacist</h3>
          <p lang="kn">
            ಸುರಕ್ಷತೆಗಾಗಿ ಧ್ವನಿಯನ್ನು ತಡೆಹಿಡಿಯಲಾಗಿದೆ — ದಯವಿಟ್ಟು ನಿಮ್ಮ ಔಷಧಿಕಾರರನ್ನು ಕೇಳಿ.
          </p>
        </div>
      </div>
      <div className="card">
        <div className="card-label">
          <FileText size={14} /> Original prescription (unchanged)
        </div>
        <p className="original-box">{item.original_text}</p>
      </div>
      <div className="card">
        <div className="card-label">
          <ShieldAlert size={14} /> Expected (FHIR) vs detected in translation
        </div>
        <div className="table-scroll">
          <table className="diff">
            <thead>
              <tr>
                <th>Field</th>
                <th>Expected (FHIR)</th>
                <th>Detected in translation</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((m, i) => (
                <tr key={i}>
                  <td>
                    <b>{FIELD_NAMES[m.field] ?? m.field}</b>
                    <small>
                      {m.stage}
                      {m.register ? ` · ${m.register} Kannada` : ""}
                    </small>
                  </td>
                  {"expected" in m ? (
                    <>
                      <td className="exp">{show(m.expected, m.field)}</td>
                      <td className="got">{show(m.actual, m.field)}</td>
                    </>
                  ) : (
                    <td colSpan={2}>{m.message}</td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {item.safety_result.detected_issue_fhir && (
        <details className="fhir-expand">
          <summary>
            <span className="badge bad">FHIR DetectedIssue</span>
            {String(item.safety_result.detected_issue_fhir.detail ?? "")}
          </summary>
          <JsonCode value={item.safety_result.detected_issue_fhir} />
        </details>
      )}
    </div>
  );
}

export function Output({
  item,
  busy,
  upload = false,
}: {
  item: Result | null;
  busy: boolean;
  upload?: boolean;
}) {
  const pass = item?.safety_result.passed;
  return (
    <section
      className={"panel output " + (item && !pass ? "blocked-panel" : "")}
      aria-label="Kannada instruction output"
      aria-live="polite"
    >
      {!item ? (
        <div className="empty-output">
          <div className="listen-symbol" aria-hidden="true">
            <AudioLines size={51} strokeWidth={1.5} />
          </div>
          <strong lang="kn">ಕನ್ನಡದಲ್ಲಿ ಕೇಳಿ</strong>
          <h3>
            {busy ? "Checking the instruction…" : "Your translation appears here"}
          </h3>
          <p>
            {busy
              ? "Extracting FHIR fields, translating and running the hybrid safety gate."
              : upload
                ? "Upload a prescription, then choose \u201cChecked \u00b7 Process this medicine\u201d on a medicine. Audio is generated only after the safety gate passes."
                : "Pick a preset or type an instruction. Audio is generated only after the safety gate passes."}
          </p>
        </div>
      ) : !pass ? (
        <Blocked item={item} />
      ) : (
        <div className="result-stack">
          <div className="safety-banner pass">
            <ShieldCheck size={24} />
            <div>
              <h3>Safety gate passed</h3>
              <p>
                Dose, frequency, meal timing, duration and action match the
                prescription in both Kannada registers.
              </p>
            </div>
          </div>
          <Schedule rx={item.extracted} />
          {item.audio_url ? (
            <KannadaPlayer
              key={item.audio_url}
              url={item.audio_url}
              label="Instruction"
              transcript={item.kannada_colloquial}
              subtitle={item.audio_status}
            />
          ) : (
            <p className="muted-note">{item.audio_status}</p>
          )}
          <div className="card kn-everyday">
            <div className="card-label">
              <Languages size={14} /> Everyday Kannada · <span lang="kn">ಆಡುಮಾತು</span>
            </div>
            <p className="kn-text" lang="kn">
              {item.kannada_colloquial}
            </p>
          </div>
          <div className="two-col">
            <div className="card">
              <div className="card-label">
                <FileText size={14} /> Plain English
              </div>
              <p>{item.simplified_english}</p>
              <p className="muted-note" style={{ marginTop: 6 }}>
                Original: {item.original_text}
              </p>
            </div>
            <div className="card">
              <div className="card-label">
                <Languages size={14} /> Formal Kannada · <span lang="kn">ಶಿಷ್ಟ</span>
              </div>
              <p className="kn-text formal" lang="kn">
                {item.kannada_formal}
              </p>
            </div>
          </div>
          {item.amr_guidance && <AmrCard amr={item.amr_guidance} />}
          <details className="fhir-expand">
            <summary>
              <span className="badge info">Safety details</span> Rule score{" "}
              {percent(item.safety_result.rule_score)} · Meaning score{" "}
              {percent(item.safety_result.semantic_score)}
            </summary>
            <p className="muted-note">{item.safety_result.semantic_method}</p>
            <p className="muted-note">Translation · {item.translation_method}</p>
          </details>
        </div>
      )}
    </section>
  );
}
