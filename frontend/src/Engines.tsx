import { useEffect, useState } from "react";
import { Cpu } from "lucide-react";
import { api, message } from "./api";
import { Notice } from "./common";

interface Engine {
  name: string;
  installed: boolean;
  active: boolean;
  ready?: boolean;
  note?: string | null;
}
interface Providers {
  voice: string;
  speaker: string;
  translation: Engine[];
  speech: Engine[];
}

function status(e: Engine) {
  if (e.active) return <span className="badge ok">In use</span>;
  if (e.installed && e.ready === false)
    return <span className="badge warn">{e.note ?? "Starting"}</span>;
  if (e.installed) return <span className="badge info">Installed · switched off</span>;
  return <span className="badge neutral">Not set up</span>;
}

/** Shows which translation and speech engines are installed and switched on. */
export function Engines() {
  const [data, setData] = useState<Providers | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const c = new AbortController();
    api<Providers>("providers", { signal: c.signal })
      .then(setData)
      .catch((e) => !c.signal.aborted && setError(message(e)));
    return () => c.abort();
  }, []);
  return (
    <section className="panel padded engines">
      <div className="section-top">
        <span className="icon-box">
          <Cpu />
        </span>
        <div>
          <p className="kicker">LOCAL.ENV · MODELS AND SERVICES</p>
          <h2>Translation and voice engines</h2>
        </div>
      </div>
      {error && <Notice text={error} />}
      {data && (
        <div className="engines-grid">
          {(
            [
              ["Translation (English → Kannada)", data.translation],
              ["Speech (Kannada voice)", data.speech],
            ] as [string, Engine[]][]
          ).map(([title, list]) => (
            <div key={title}>
              <h3>{title}</h3>
              <ul>
                {list.map((e) => (
                  <li key={e.name}>
                    <span>{e.name}</span> {status(e)}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
      <p className="muted-note">
        Every engine's output still goes through the safety gate; if a neural
        translation fails it, the checked offline glossary version is used. Change
        engines in <code>local.env</code> (CM_TTS_VOICE = mms, parler or bhashini;
        PARLER_SPEAKER = Anu, Chetan, Suresh or Vidya) and restart.
      </p>
    </section>
  );
}
