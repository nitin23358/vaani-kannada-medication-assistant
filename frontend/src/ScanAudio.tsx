import { useEffect, useState } from "react";
import { LoaderCircle } from "lucide-react";
import { ApiError, scanAudio } from "./api";
import { KannadaPlayer } from "./KannadaPlayer";

export interface ScanSpeech {
  token: string;
  transcript: string;
}

export function ScanAudio({
  speech,
  reread,
}: {
  speech: ScanSpeech;
  reread: () => void;
}) {
  const [url, setUrl] = useState("");
  const [error, setError] = useState<"expired" | "retry" | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const request = new AbortController();
    let clipUrl: string | undefined;
    void scanAudio(speech, request.signal)
      .then((clip) => {
        if (request.signal.aborted) return;
        clipUrl = URL.createObjectURL(clip);
        setUrl(clipUrl);
      })
      .catch((cause: unknown) => {
        if (!request.signal.aborted) {
          setError(
            cause instanceof ApiError && cause.status === 403
              ? "expired"
              : "retry",
          );
        }
      });
    return () => {
      request.abort();
      if (clipUrl) URL.revokeObjectURL(clipUrl);
    };
  }, [speech, attempt]);

  if (error)
    return (
      <div className="scan-voice-status">
        <p role="alert">
          {error === "expired"
            ? "This audio request expired. Read the prescription again to refresh it."
            : "Kannada audio could not be prepared. Try again."}
        </p>
        <button
          type="button"
          className="secondary"
          onClick={
            error === "expired"
              ? reread
              : () => {
                  setError(null);
                  setAttempt((value) => value + 1);
                }
          }
        >
          {error === "expired" ? "Read prescription again" : "Retry audio"}
        </button>
      </div>
    );
  if (!url)
    return (
      <p role="status" className="scan-voice-status loading">
        <LoaderCircle size={16} className="spin" aria-hidden="true" />
        <span>
          <span lang="kn">ಕನ್ನಡ ಧ್ವನಿ ಸಿದ್ಧವಾಗುತ್ತಿದೆ</span> · Preparing audio.
          The first recording may take a minute.
        </span>
      </p>
    );
  return (
    <KannadaPlayer
      url={url}
      label="ಔಷಧ ಚೀಟಿಯಿಂದ ಓದಿದ ವಿವರಗಳು · Kannada audio ready"
    />
  );
}
