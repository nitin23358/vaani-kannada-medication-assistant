import { useState } from "react";
import {
  AlertCircle,
  Check,
  ChevronDown,
  Copy,
  FileJson,
  LoaderCircle,
} from "lucide-react";
import type { Json } from "./api";
export function Notice({ text }: { text: string }) {
  return (
    <div role="alert" className="notice">
      <AlertCircle size={17} />
      <span>{text}</span>
    </div>
  );
}
export function Busy({ text = "Loading…" }: { text?: string }) {
  return (
    <p className="loading" role="status">
      <LoaderCircle size={17} className="spin" />
      {text}
    </p>
  );
}
export function JsonView({
  label,
  value,
  open = false,
}: {
  label: string;
  value: Json;
  open?: boolean;
}) {
  return (
    <details className="json" open={open || undefined}>
      <summary>
        <FileJson size={17} />
        {label}
        <ChevronDown className="ml-auto" size={16} />
      </summary>
      <JsonCode value={value} />
    </details>
  );
}

function highlight(json: string) {
  const escaped = json
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
  return escaped.replace(
    /("(?:\\u[a-fA-F0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(?:true|false|null)\b|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)/g,
    (m) => {
      const cls = m.startsWith('"')
        ? m.trimEnd().endsWith(":")
          ? "k"
          : "s"
        : /true|false|null/.test(m)
          ? "b"
          : "n";
      return `<span class="${cls}">${m}</span>`;
    },
  );
}

export function JsonCode({ value }: { value: unknown }) {
  const text = JSON.stringify(value, null, 2);
  const [copied, setCopied] = useState(false);
  return (
    <div className="json-wrap">
      <button
        type="button"
        className="copy-btn"
        onClick={() => {
          void navigator.clipboard?.writeText(text).then(() => {
            setCopied(true);
            window.setTimeout(() => setCopied(false), 1500);
          });
        }}
      >
        {copied ? <Check size={13} /> : <Copy size={13} />}
        {copied ? "Copied" : "Copy JSON"}
      </button>
      <pre
        className="json-box"
        tabIndex={0}
        // Input is JSON.stringify output with HTML-escaped content.
        dangerouslySetInnerHTML={{ __html: highlight(text) }}
      />
    </div>
  );
}
