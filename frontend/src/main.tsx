import { useEffect, useRef, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  LogOut,
  UploadCloud,
  FlaskConical,
  Keyboard,
  ArrowRight,
  BookOpenText,
  ChartNoAxesColumnIncreasing,
  ClipboardList,
  FileJson,
  History,
  Languages,
  LibraryBig,
  LoaderCircle,
  WandSparkles,
} from "lucide-react";
import { connect, message, post, type Injection, type Result } from "./api";
import { Notice } from "./common";
import { Output } from "./Output";
import { Explorer } from "./Explorer";
import { Audit } from "./Audit";
import { Benchmark } from "./Benchmark";
import { AccountGate, Brand, type Account } from "./Account";
import { Upload } from "./Upload";
import { Study } from "./Study";
import { Engines } from "./Engines";
import { Library } from "./Library";
import { FhirAudit } from "./FhirAudit";
import { InjectionBar, Pipeline } from "./Pipeline";
import "./style.css";
import "./workspace.css";
import "./theme.css";
import { Profile } from "./Profile";
import { PaceContext } from "./KannadaPlayer";

const screens = [
  {
    id: "assistant",
    num: 1,
    label: "Prescription Assistant",
    icon: ClipboardList,
    title: "Prescription Assistant",
    description: "Turn English prescriptions into checked, spoken Kannada.",
  },
  {
    id: "notes",
    num: 2,
    label: "n2c2 Clinical Notes",
    icon: BookOpenText,
    title: "n2c2 Clinical Notes Explorer",
    description:
      "Browse the 505 n2c2 2018 Track 2 notes, compare .ann ground truth with our extractor, and test any line in one click.",
  },
  {
    id: "bench",
    num: 3,
    label: "H2 Safety Benchmark",
    icon: ChartNoAxesColumnIncreasing,
    title: "H2 Safety Benchmark Lab",
    description:
      "Run 1,000 adversarial Kannada corruptions and 500 controls through the hybrid safety gate.",
  },
  {
    id: "library",
    num: 4,
    label: "Dataset & Glossary",
    icon: LibraryBig,
    title: "Bilingual Dataset & Glossary",
    description:
      "Search the 500 English–Formal–Everyday Kannada pairs and the medical glossary.",
  },
  {
    id: "fhir",
    num: 5,
    label: "FHIR R4 & Audit Logs",
    icon: FileJson,
    title: "FHIR R4 & Audit Logs",
    description:
      "Inspect MedicationRequest and DetectedIssue resources and the SQLite audit trail.",
  },
  {
    id: "study",
    num: 6,
    label: "H1·H3·H4 Pilot Study",
    icon: FlaskConical,
    title: "H1 · H3 · H4 Pilot Study",
    description:
      "Randomized comprehension (H1), schedule set-up (H3) and AMR awareness (H4) instruments with live hypothesis tests.",
  },
  {
    id: "audit",
    num: 0,
    label: "My prescriptions",
    icon: History,
    title: "My prescriptions",
    description:
      "Revisit your uploads, instructions, Kannada translations and safety checks.",
  },
] as const;
type Page = (typeof screens)[number]["id"] | "profile";
const presets = [
  ["Amoxicillin · Access", "Amoxicillin 500mg 1-0-1 PC x 5d"],
  ["Azithromycin · Watch", "Azithromycin 500mg OD AC x 3d"],
  ["Linezolid · Reserve", "Linezolid 600mg BD PC x 10d"],
  ["Augmentin", "Augmentin 625mg 1 tab BID PC x 5 days"],
  ["Paracetamol SOS", "Paracetamol 650mg TDS SOS"],
  ["Metformin 1-0-0", "Metformin 500mg 1-0-0 AC"],
  ["Bedtime 0-0-1", "Atorvastatin 10mg 0-0-1 HS"],
  ["Ceftriaxone STAT", "Ceftriaxone 1g IV STAT"],
  ["Hold medicine", "Hold the medicine"],
];
function App({
  user,
  signOut,
  saved,
}: {
  user: Account;
  signOut: () => Promise<void>;
  saved: (account: Account) => void;
}) {
  const [page, setPage] = useState<Page>("assistant"),
    [text, setText] = useState(""),
    [source, setSource] = useState<"upload" | "type">("upload"),
    [readable, setReadable] = useState(false),
    [confirmed, setConfirmed] = useState(false),
    [injection, setInjection] = useState<Injection | null>(null);
  const [result, setResult] = useState<Result | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [sessionError, setSessionError] = useState("");
  const current = useRef(0),
    record = useRef<string | null>(null);
  useEffect(() => {
    connect().catch((e) => setSessionError(message(e)));
  }, []);
  function revoke(id: string) {
    void post("invalidate", { id }).catch((e) =>
      setSessionError(
        "Could not confirm revocation on the server. " + message(e),
      ),
    );
  }
  function clear() {
    current.current += 1;
    setBusy(false);
    setResult(null);
    setError("");
    if (record.current) {
      const id = record.current;
      record.current = null;
      revoke(id);
    }
  }
  function change(s: string) {
    clear();
    setText(s);
    setConfirmed(false);
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (
      !text.trim() ||
      busy ||
      (source === "upload" && (!confirmed || !readable))
    )
      return;
    await processInstruction(text, injection);
  }
  async function processInstruction(
    input: string,
    injection: Injection | null,
  ) {
    clear();
    const version = current.current;
    setBusy(true);
    try {
      await connect();
      if (current.current !== version) return;
      setSessionError("");
      const item = await post<Result>("process-prescription", {
        raw_text: input,
        inject_error: injection,
      });
      if (current.current !== version) {
        revoke(item.id);
        return;
      }
      record.current = item.id;
      setResult(item);
    } catch (e) {
      if (current.current === version) setError(message(e));
    } finally {
      if (current.current === version) setBusy(false);
    }
  }
  const meta =
    page === "profile"
      ? {
          title: "My profile",
          description: "Manage your account and Kannada listening preferences.",
        }
      : screens.find((s) => s.id === page)!;
  function onSelectLine(s: string) {
    setSource("type");
    change(s);
    setInjection(null);
    setPage("assistant");
    window.scrollTo({ top: 0 });
  }
  return (
    <>
      <a className="skip" href="#workspace">
        Skip to workspace
      </a>
      <div className="app-frame">
        <aside className="rail">
          <Brand />
          <nav aria-label="Workspace navigation">
            {(["Clinical workspace", "Research lab"] as const).map((group) => (
              <div className="nav-group" key={group}>
                <p>{group}</p>
                {screens
                  .filter((s) =>
                    group === "Clinical workspace"
                      ? ["assistant", "audit"].includes(s.id)
                      : ["notes", "bench", "library", "fhir", "study"].includes(s.id),
                  )
                  .map(({ id, label, icon: Icon, num }) => (
                    <button
                      key={id}
                      type="button"
                      onClick={() => {
                        setPage(id);
                        window.scrollTo({ top: 0 });
                      }}
                      aria-current={page === id ? "page" : undefined}
                    >
                      <Icon size={18} />
                      {label}
                      {num > 0 && <span className="nav-num">{num}</span>}
                    </button>
                  ))}
              </div>
            ))}
          </nav>
          <div className="rail-foot">
            <span className="avatar">{user.name.charAt(0).toUpperCase()}</span>
            <button
              className="profile-link"
              type="button"
              onClick={() => {
                setPage("profile");
                window.scrollTo({ top: 0 });
              }}
              aria-label="My profile"
              aria-current={page === "profile" ? "page" : undefined}
            >
              <strong>{user.name}</strong>
              <span>My profile</span>
            </button>
            <button
              type="button"
              title="Sign out"
              aria-label="Sign out"
              onClick={() =>
                void signOut().catch((e) => setSessionError(message(e)))
              }
            >
              <LogOut size={18} />
            </button>
          </div>
        </aside>
        <main id="workspace" className="content-pane">
          {page === "assistant" ? (
            <header className="rx-hero">
              <div className="hero-language">
                <Languages size={15} /> English <ArrowRight size={12} />{" "}
                <span lang="kn">ಕನ್ನಡ</span>
              </div>
              <h1>
                Your prescription,
                <br />
                <em>in Kannada.</em>
              </h1>
              <p>
                Upload your prescription or enter an instruction to read and
                listen in Kannada.
              </p>
            </header>
          ) : (
            <header className="page-heading">
              <div>
                <h1>{meta.title}</h1>
                <p>{meta.description}</p>
              </div>
            </header>
          )}
          {sessionError && <Notice text={sessionError} />}
          <div hidden={page !== "assistant"}>
            <div className="stack">
              <Pipeline item={result} busy={busy} />
              <div className="work-grid">
                <form className="panel input-panel" onSubmit={submit}>
                  <div className="section-top">
                    <span className="icon-box">
                      <ClipboardList />
                    </span>
                    <div>
                      <h2>Add a prescription</h2>
                    </div>
                  </div>
                  <div className="input-body">
                    <div
                      className="input-method"
                      aria-label="Prescription input method"
                    >
                      {(["upload", "type"] as const).map((s) => (
                        <button
                          type="button"
                          key={s}
                          aria-pressed={s === source}
                          onClick={() => {
                            if (s !== source) {
                              change("");
                              setSource(s);
                              setReadable(false);
                              setInjection(null);
                            }
                          }}
                        >
                          {s === "upload" ? (
                            <UploadCloud size={17} />
                          ) : (
                            <Keyboard size={17} />
                          )}{" "}
                          {s === "upload" ? "Upload file" : "Type or paste"}
                        </button>
                      ))}
                    </div>
                    {source === "upload" && (
                      <Upload
                        busy={busy}
                        selected={confirmed && !readable ? text : ""}
                        visible={page === "assistant"}
                        verify={(s) => {
                          change(s);
                          setConfirmed(true);
                          setInjection(null);
                          void processInstruction(s, null);
                        }}
                        reset={() => {
                          change("");
                          setReadable(false);
                          setInjection(null);
                        }}
                        draft={(s) => {
                          change(s);
                          setReadable(true);
                        }}
                      />
                    )}
                    {(source === "type" || readable) && (
                      <>
                        <label htmlFor="instruction">
                          {source === "upload"
                            ? "Review one complete instruction"
                            : "Medication instruction"}
                        </label>
                        <textarea
                          id="instruction"
                          value={text}
                          onChange={(e) => change(e.target.value)}
                          maxLength={1500}
                          rows={4}
                          placeholder="Type or paste one English medication instruction."
                        />
                        {source === "upload" && (
                          <label className="confirm-line">
                            <input
                              type="checkbox"
                              checked={confirmed}
                              onChange={(e) => {
                                clear();
                                setConfirmed(e.target.checked);
                              }}
                            />{" "}
                            I checked the full instruction against the original
                            prescription.
                          </label>
                        )}
                      </>
                    )}
                    {source === "type" && (
                      <div className="presets">
                        <span>Clinical presets</span>
                        {presets.map(([name, entry]) => (
                          <button
                            key={name}
                            type="button"
                            className="chip"
                            disabled={busy}
                            onClick={() => {
                              change(entry);
                              void processInstruction(entry, injection);
                            }}
                          >
                            {name}
                          </button>
                        ))}
                      </div>
                    )}
                    {source === "upload" && confirmed && !readable && text && (
                      <div className="upload-selected">
                        <span>Processing from your file</span>
                        <strong>{text}</strong>
                      </div>
                    )}
                    {(source === "type" || readable || (confirmed && !!text)) && (
                      <>
                        <InjectionBar
                          value={injection}
                          disabled={busy}
                          onPick={(mode) => {
                            setInjection(mode);
                            if (
                              text.trim() &&
                              (source === "type" || confirmed)
                            )
                              void processInstruction(text, mode);
                          }}
                        />
                        {error && <Notice text={error} />}
                      </>
                    )}
                    {(source === "type" || readable) && (
                      <>
                        <button
                          type="submit"
                          className="primary submit"
                          disabled={
                            busy ||
                            !text.trim() ||
                            (source === "upload" && (!readable || !confirmed))
                          }
                        >
                          {busy ? (
                            <LoaderCircle className="spin" size={18} />
                          ) : (
                            <WandSparkles size={18} />
                          )}{" "}
                          {busy
                            ? "Checking instruction…"
                            : "Process instruction"}
                          <ArrowRight size={17} />
                        </button>
                      </>
                    )}
                    {error && source === "upload" && !readable && (
                      <Notice text={error} />
                    )}
                  </div>
                </form>
                {page === "assistant" && (
                  <Output
                    key={result?.id ?? "empty"}
                    item={result}
                    busy={busy}
                    upload={source === "upload"}
                  />
                )}
              </div>
            </div>
          </div>
          {page === "assistant" ? null : page === "profile" ? (
            <div className="section-gap">
              <Profile user={user} saved={saved} />
              <Engines />
            </div>
          ) : page === "notes" ? (
            <Explorer
              onSelectLine={onSelectLine}
              onTestLine={(line) => {
                onSelectLine(line);
                void processInstruction(line, null);
              }}
            />
          ) : page === "library" ? (
            <Library
              onTry={(line) => {
                onSelectLine(line);
                void processInstruction(line, null);
              }}
            />
          ) : page === "study" ? (
            <Study />
          ) : page === "fhir" ? (
            <FhirAudit latest={result} />
          ) : page === "audit" ? (
            <Audit
              upload={() => {
                setSource("upload");
                setPage("assistant");
                window.scrollTo({ top: 0 });
              }}
              verify={(text) => {
                onSelectLine(text);
                void processInstruction(text, null);
              }}
            />
          ) : (
            <Benchmark />
          )}
        </main>
      </div>
    </>
  );
}
createRoot(document.getElementById("root")!).render(
  <AccountGate>
    {(user, signOut, saved) => (
      <PaceContext.Provider value={user.pace}>
        <App key={user.email} user={user} signOut={signOut} saved={saved} />
      </PaceContext.Provider>
    )}
  </AccountGate>,
);
