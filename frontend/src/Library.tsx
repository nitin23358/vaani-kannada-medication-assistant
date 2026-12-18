import { useEffect, useState } from "react";
import { ArrowRight, BookA, ChevronLeft, ChevronRight, Database } from "lucide-react";
import { api, message } from "./api";
import { Busy, Notice } from "./common";

interface Pair {
  id: string;
  english: string;
  simplified_english: string;
  kannada_formal: string;
  kannada_everyday: string;
  aware_category: string | null;
}
interface Corpus {
  total: number;
  count: number;
  provenance: string;
  items: Pair[];
}
interface Term {
  english: string;
  kannada: string;
  category: string;
}
interface Glossary {
  total: number;
  count: number;
  categories: Record<string, number>;
  items: Term[];
}
const PAGE = 20;

function useDebounced(value: string, ms = 250) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const id = window.setTimeout(() => setV(value), ms);
    return () => window.clearTimeout(id);
  }, [value, ms]);
  return v;
}

function Pairs({ onTry }: { onTry: (line: string) => void }) {
  const [q, setQ] = useState("");
  const [aware, setAware] = useState("");
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<Corpus | null>(null);
  const [error, setError] = useState("");
  const query = useDebounced(q);
  useEffect(() => setOffset(0), [query, aware]);
  useEffect(() => {
    const c = new AbortController();
    setError("");
    api<Corpus>(
      `bilingual-corpus?q=${encodeURIComponent(query)}&category=${aware}&offset=${offset}&limit=${PAGE}`,
      { signal: c.signal },
    )
      .then(setData)
      .catch((e) => !c.signal.aborted && setError(message(e)));
    return () => c.abort();
  }, [query, aware, offset]);
  return (
    <>
      <div className="toolbar">
        <input
          type="search"
          placeholder="Search English or Kannada (e.g. amoxicillin, ಊಟದ ನಂತರ, 1-0-1)…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          aria-label="Search bilingual pairs"
        />
        <div className="chips" role="group" aria-label="Filter by WHO AWaRe group">
          {["", "Access", "Watch", "Reserve", "none"].map((c) => (
            <button key={c} type="button" className="chip" aria-pressed={aware === c} onClick={() => setAware(c)}>
              {c === "" ? "All" : c === "none" ? "Non-antibiotic" : c}
            </button>
          ))}
        </div>
      </div>
      {error && <Notice text={error} />}
      {!data ? (
        <Busy />
      ) : (
        <>
          <p className="muted-note">
            {data.count} of {data.total} pairs · {data.provenance}
          </p>
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>English prescription</th>
                  <th>Formal Kannada</th>
                  <th>Everyday Kannada</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.items.map((p) => (
                  <tr key={p.id}>
                    <td className="mono">{p.id}</td>
                    <td>
                      <b>{p.english}</b>
                      <div className="muted-note">{p.simplified_english}</div>
                      {p.aware_category && (
                        <span className={"badge " + p.aware_category.toLowerCase()} style={{ marginTop: 4 }}>
                          WHO {p.aware_category}
                        </span>
                      )}
                    </td>
                    <td className="kn" lang="kn">
                      {p.kannada_formal}
                    </td>
                    <td className="kn" lang="kn">
                      {p.kannada_everyday}
                    </td>
                    <td>
                      <button className="small-btn secondary" type="button" onClick={() => onTry(p.english)}>
                        Try <ArrowRight size={13} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="pager" style={{ marginTop: 12 }}>
            <button aria-label="Previous page" disabled={offset === 0} onClick={() => setOffset(offset - PAGE)}>
              <ChevronLeft size={18} />
            </button>
            <span>
              {data.count ? offset + 1 : 0}–{Math.min(offset + PAGE, data.count)} of {data.count}
            </span>
            <button
              aria-label="Next page"
              disabled={offset + PAGE >= data.count}
              onClick={() => setOffset(offset + PAGE)}
            >
              <ChevronRight size={18} />
            </button>
          </div>
        </>
      )}
    </>
  );
}

function Terms() {
  const [q, setQ] = useState("");
  const [category, setCategory] = useState("");
  const [data, setData] = useState<Glossary | null>(null);
  const [error, setError] = useState("");
  const query = useDebounced(q);
  useEffect(() => {
    const c = new AbortController();
    api<Glossary>(`glossary?q=${encodeURIComponent(query)}&category=${category}`, { signal: c.signal })
      .then(setData)
      .catch((e) => !c.signal.aborted && setError(message(e)));
    return () => c.abort();
  }, [query, category]);
  return (
    <>
      <div className="toolbar">
        <input
          type="search"
          placeholder="Search medical terms in English or ಕನ್ನಡ…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          aria-label="Search glossary"
        />
        <div className="chips" role="group" aria-label="Filter by category">
          <button type="button" className="chip" aria-pressed={category === ""} onClick={() => setCategory("")}>
            All {data ? `· ${data.total}` : ""}
          </button>
          {data &&
            Object.entries(data.categories).map(([c, n]) => (
              <button key={c} type="button" className="chip" aria-pressed={category === c} onClick={() => setCategory(c)}>
                {c} · {n}
              </button>
            ))}
        </div>
      </div>
      {error && <Notice text={error} />}
      {!data ? (
        <Busy />
      ) : (
        <>
          <p className="muted-note">{data.count} terms shown · used live by the translator and the Kannada safety reader</p>
          <div className="gloss-grid">
            {data.items.map((t) => (
              <div className="gloss" key={t.english}>
                <small>{t.category}</small>
                <b>{t.english}</b>
                <span className="kn" lang="kn">
                  {t.kannada}
                </span>
              </div>
            ))}
          </div>
        </>
      )}
    </>
  );
}

export function Library({ onTry }: { onTry: (line: string) => void }) {
  const [tab, setTab] = useState<"pairs" | "glossary">("pairs");
  return (
    <section className="panel padded">
      <div className="subtabs" role="group" aria-label="Library view">
        <button type="button" aria-pressed={tab === "pairs"} onClick={() => setTab("pairs")}>
          <Database size={15} /> 500 bilingual pairs
        </button>
        <button type="button" aria-pressed={tab === "glossary"} onClick={() => setTab("glossary")}>
          <BookA size={15} /> Medical glossary
        </button>
      </div>
      {tab === "pairs" ? <Pairs onTry={onTry} /> : <Terms />}
    </section>
  );
}
