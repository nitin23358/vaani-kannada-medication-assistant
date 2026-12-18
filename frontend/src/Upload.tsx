import { useEffect, useRef, useState } from "react";
import { FileCheck2, FileUp, LoaderCircle, X } from "lucide-react";
import { api, message } from "./api";
import { Notice } from "./common";
import { MedicineList, type MedicinePage } from "./MedicineList";

interface ExtractedPage extends MedicinePage {
  text: string;
  method: string;
  pages: number;
  preview: string | null;
}
const formats: Record<string, string> = {
  pdf: "application/pdf",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  png: "image/png",
  txt: "text/plain",
};

export function Upload({
  reset,
  draft,
  verify,
  busy,
  visible,
  selected = "",
}: {
  selected?: string;
  reset: () => void;
  draft: (s: string) => void;
  verify: (s: string) => void;
  busy: boolean;
  visible: boolean;
}) {
  const picker = useRef<HTMLInputElement>(null),
    dialog = useRef<HTMLDialogElement>(null);
  const pending = useRef<AbortController | null>(null);
  const [file, setFile] = useState<File | null>(null),
    [pages, setPages] = useState<MedicinePage[]>([]);
  const [original, setOriginal] = useState<ExtractedPage | null>(null),
    [selection, setSelection] = useState("");
  const [error, setError] = useState(""),
    [progress, setProgress] = useState(""),
    [viewing, setViewing] = useState(false),
    [over, setOver] = useState(false);
  const first = useRef<ExtractedPage | null>(null);
  useEffect(() => () => pending.current?.abort(), []);
  function clear() {
    pending.current?.abort();
    pending.current = null;
    first.current = null;
    setFile(null);
    setPages([]);
    setOriginal(null);
    setSelection("");
    setError("");
    setProgress("");
    setViewing(false);
    reset();
    if (picker.current) picker.current.value = "";
  }
  function fetchPage(
    source: File,
    page: number,
    analyze: boolean,
    preview: boolean,
    signal: AbortSignal,
  ) {
    const mime = formats[source.name.split(".").pop()?.toLowerCase() ?? ""];
    return api<ExtractedPage>(
      `prescription-upload?page=${page}&analyze=${analyze}&with_preview=${preview}`,
      {
        method: "POST",
        body: source,
        headers: { "Content-Type": mime },
        signal,
      },
    );
  }
  async function read(source: File) {
    clear();
    if (
      !formats[source.name.split(".").pop()?.toLowerCase() ?? ""] ||
      !source.size ||
      source.size > 8 * 1024 * 1024
    ) {
      setError("Choose a non-empty PDF, JPG, PNG or TXT file up to 8 MB.");
      return;
    }
    const controller = new AbortController();
    pending.current = controller;
    setFile(source);
    setProgress("Finding medicines on page 1…");
    let total = 1;
    try {
      for (let page = 1; page <= total; page++) {
        setProgress(
          `Finding medicines on page ${page}${total > 1 ? " of " + total : ""}…`,
        );
        try {
          const data = await fetchPage(
            source,
            page,
            true,
            page === 1,
            controller.signal,
          );
          if (controller.signal.aborted) return;
          total = data.pages;
          if (page === 1) first.current = data;
          setPages((prev) => [
            ...prev,
            { page, entries: data.entries, failure: data.failure },
          ]);
        } catch (e) {
          if (controller.signal.aborted) return;
          if (page === 1) throw e;
          setPages((prev) => [
            ...prev,
            { page, entries: [], failure: message(e) },
          ]);
        }
      }
    } catch (e) {
      if (!controller.signal.aborted) setError(message(e));
    } finally {
      if (!controller.signal.aborted) setProgress("");
    }
  }
  async function showPage(page: number) {
    const controller = pending.current;
    if (!file || !controller || viewing) return;
    setViewing(true);
    setSelection("");
    setError("");
    try {
      const item =
        page === 1 && first.current
          ? first.current
          : await fetchPage(file, page, false, true, controller.signal);
      if (controller.signal.aborted) return;
      setOriginal(item);
      dialog.current?.showModal();
    } catch (e) {
      if (!controller.signal.aborted) setError(message(e));
    } finally {
      if (!controller.signal.aborted) setViewing(false);
    }
  }
  return (
    <div className="upload-area">
      <input
        ref={picker}
        type="file"
        hidden
        aria-label="Choose prescription file"
        accept=".pdf,.png,.jpg,.jpeg,.txt"
        onChange={(e) => {
          const item = e.target.files?.[0];
          if (item) void read(item);
        }}
      />
      {!file ? (
        <button
          type="button"
          className={"dropzone" + (over ? " over" : "")}
          onClick={() => picker.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setOver(false);
            const f = e.dataTransfer.files[0];
            if (f) void read(f);
          }}
        >
          <span className="upload-icon">
            <FileUp size={26} />
          </span>
          <strong>Choose a prescription</strong>
          <span>or drop your file here</span>
          <small>PDF, JPG, PNG or TXT · Up to 8 MB</small>
        </button>
      ) : (
        <div className="file-card">
          <div className="file-meta">
            {progress ? (
              <LoaderCircle className="spin" size={22} />
            ) : (
              <FileCheck2 size={22} />
            )}
            <div>
              <strong>{file.name}</strong>
              <small role="status">
                {progress ||
                  (pages.length ? "Reading complete" : "File needs attention")}
              </small>
            </div>
            <button
              type="button"
              className="icon-button"
              aria-label="Remove file"
              onClick={clear}
            >
              <X size={17} />
            </button>
          </div>
          {viewing && <p role="status">Opening original page…</p>}
          <MedicineList
            pages={pages}
            verify={verify}
            selected={selected}
            busy={busy}
            visible={visible}
            reread={() => void read(file)}
            reading={!!progress || viewing}
            showPage={(page) => void showPage(page)}
          />
          {error && (
            <button
              type="button"
              className="secondary"
              onClick={() => void read(file)}
            >
              Read file again
            </button>
          )}
          <dialog
            ref={dialog}
            className="page-dialog"
            aria-label="Original prescription page"
          >
            <div>
              <strong>Original page {original?.page}</strong>
              <button
                type="button"
                className="secondary"
                onClick={() => dialog.current?.close()}
              >
                Close
              </button>
            </div>
            <section>
              {original?.preview && (
                <img alt="Enlarged original page" src={original.preview} />
              )}
              {original && (
                <details open={!original.preview}>
                  <summary>Extracted page text</summary>
                  <label htmlFor="ocr-draft">
                    Select text to correct an entry
                  </label>
                  <textarea
                    id="ocr-draft"
                    readOnly
                    rows={8}
                    value={original.text}
                    onSelect={(e) => {
                      const t = e.currentTarget;
                      setSelection(
                        t.value.slice(t.selectionStart, t.selectionEnd).trim(),
                      );
                    }}
                  />
                  <button
                    type="button"
                    className="secondary"
                    disabled={!selection || selection.length > 1500}
                    onClick={() => {
                      draft(selection);
                      dialog.current?.close();
                    }}
                  >
                    Edit selected text
                  </button>
                </details>
              )}
            </section>
          </dialog>
        </div>
      )}
      {error && <Notice text={error} />}
    </div>
  );
}
