import { useEffect, useState } from "react";
import { Volume2, X } from "lucide-react";
import { ScanAudio, type ScanSpeech } from "./ScanAudio";

interface Field {
  label: string;
  source: string;
  english: string;
  kannada: string | null;
}
const fieldLabels: Record<string, string> = {
  "Total quantity supplied": "ಒಟ್ಟು ನೀಡಿದ ಪ್ರಮಾಣ",
  "Dose per administration": "ಪ್ರತಿ ಬಾರಿಯ ಪ್ರಮಾಣ",
};
export interface Medicine {
  medicine: string;
  source: string;
  fields: Field[];
  notes: string[];
  kannada_notes: string[];
  kannada_summary: string | null;
  english: string | null;
  kannada: string | null;
  check_text: string | null;
  scan_audio?: ScanSpeech;
}
export interface MedicinePage {
  page: number;
  entries: Medicine[];
  failure?: string;
}
export function MedicineList({
  pages,
  verify,
  showPage,
  busy,
  reading = false,
  visible,
  reread,
  selected = "",
}: {
  selected?: string;
  pages: MedicinePage[];
  verify: (source: string) => void;
  showPage?: (page: number) => void;
  busy: boolean;
  reading?: boolean;
  visible: boolean;
  reread: () => void;
}) {
  const [listening, setListening] = useState<Medicine | null>(null);
  useEffect(() => {
    if (!visible) setListening(null);
  }, [visible]);

  if (!pages.length) return null;
  const count = pages.reduce((n, p) => n + p.entries.length, 0);
  return (
    <section
      className="document-results"
      aria-label="Medicines in your prescription"
    >
      <h2>
        <span lang="kn">ಔಷಧದ ಸೂಚನೆಗಳು</span>
      </h2>
      <p>
        {count} medicine {count === 1 ? "entry" : "entries"} found
      </p>
      <p lang="kn">ಔಷಧದ ಹೆಸರು ಮತ್ತು ಸಂಖ್ಯೆಗಳನ್ನು ಮೂಲ ಚೀಟಿಯೊಂದಿಗೆ ಹೋಲಿಸಿ.</p>
      {pages.map((p) => (
        <section key={p.page} className="document-page">
          <div className="page-title">
            <h3>Page {p.page}</h3>
            {showPage && (
              <button
                type="button"
                className="secondary"
                disabled={reading}
                onClick={() => showPage(p.page)}
              >
                View original page {p.page}
              </button>
            )}
          </div>
          {p.failure ? (
            <p role="alert">{p.failure}</p>
          ) : !p.entries.length ? (
            <p>
              No medicine entry could be identified on this page. Check the
              original for missed instructions.
            </p>
          ) : (
            <div className="medicine-grid">
              {p.entries.map((medicine, i) => (
                <MedicineCard
                  key={i}
                  medicine={medicine}
                  selected={!!selected && medicine.check_text === selected}
                  verify={(source) => {
                    setListening(null);
                    verify(source);
                  }}
                  listening={visible && listening === medicine}
                  toggleListening={() =>
                    setListening((active) =>
                      active === medicine ? null : medicine,
                    )
                  }
                  busy={busy}
                  reread={reread}
                />
              ))}
            </div>
          )}
        </section>
      ))}
    </section>
  );
}

function MedicineCard({
  medicine,
  verify,
  busy,
  listening,
  toggleListening,
  reread,
  selected,
}: {
  selected: boolean;
  medicine: Medicine;
  verify: (source: string) => void;
  busy: boolean;
  listening: boolean;
  toggleListening: () => void;
  reread: () => void;
}) {
  const summary = medicine.kannada || medicine.kannada_summary;
  const amounts = medicine.fields.filter(
    (f) =>
      f.kannada &&
      (f.label === "Total quantity supplied" ||
        (f.label === "Dose per administration" && !medicine.kannada)),
  );
  const checkText = medicine.check_text;
  return (
    <article className={"medicine-entry" + (selected ? " selected" : "")}>
      <h3>{medicine.medicine}</h3>
      {summary && (
        <p lang="kn" className="kannada medicine-summary">
          {summary}
        </p>
      )}
      {amounts.length > 0 && (
        <dl className="medicine-amounts" lang="kn">
          {amounts.map((f) => (
            <div key={f.label}>
              <dt>{fieldLabels[f.label]}</dt>
              <dd>{f.kannada}</dd>
            </div>
          ))}
        </dl>
      )}
      {medicine.kannada_notes.length > 0 && (
        <ul className="medicine-review" lang="kn">
          {medicine.kannada_notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
      {medicine.scan_audio && (
        <div>
          <button
            type="button"
            className={listening ? "secondary" : "primary"}
            onClick={toggleListening}
          >
            {listening ? <X size={16} /> : <Volume2 size={16} />}
            {listening ? "Close audio" : "Listen in Kannada"}
            <span lang="kn">
              {listening ? "· ಧ್ವನಿ ಮುಚ್ಚಿ" : "· ಕನ್ನಡದಲ್ಲಿ ಕೇಳಿ"}
            </span>
          </button>
          {listening && (
            <ScanAudio speech={medicine.scan_audio} reread={reread} />
          )}
        </div>
      )}
      <details>
        <summary>
          <span lang="kn">ಮೂಲ ಪಠ್ಯ ಮತ್ತು ಇಂಗ್ಲಿಷ್</span> · Original and English
        </summary>
        {medicine.english && <p>{medicine.english}</p>}
        {medicine.fields.length > 0 && (
          <dl>
            {medicine.fields.map((f) => (
              <div key={f.label}>
                <dt>{f.label}</dt>
                <dd>{f.english}</dd>
              </div>
            ))}
          </dl>
        )}
        <p>{medicine.source}</p>
        {medicine.notes.map((note) => (
          <p className="field-note" key={note}>
            {note}
          </p>
        ))}
      </details>
      {checkText && (
        <button
          type="button"
          className={selected ? "secondary" : "primary"}
          disabled={busy}
          onClick={() => verify(checkText)}
        >
          <span>{selected ? "Run again" : "Checked · Process this medicine"}</span>
          <small lang="kn">ಕನ್ನಡದಲ್ಲಿ ಕೇಳಿ</small>
        </button>
      )}
    </article>
  );
}
