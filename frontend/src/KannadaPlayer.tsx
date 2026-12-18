import { createContext, useContext, useMemo, useRef, useState } from "react";
import { AudioLines, Pause, Play, RotateCcw } from "lucide-react";
import type { Pace } from "./Account";

export const PaceContext = createContext<Pace>("standard");
const speeds = { standard: 1, slow: 0.85, slower: 0.7 };
const BARS = 56;

function bars(seed: string) {
  // Decorative, deterministic waveform silhouette; progress is the real playback position.
  let h = 2166136261;
  for (const c of seed) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return Array.from({ length: BARS }, (_, i) => {
    h = Math.imul(h ^ (h >>> 13), 1274126177);
    const envelope = Math.sin((Math.PI * (i + 1)) / (BARS + 1));
    return 0.25 + 0.75 * envelope * (0.45 + ((h >>> 0) % 1000) / 1800);
  });
}

function clock(s: number) {
  if (!Number.isFinite(s)) return "0:00";
  return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
}

export function KannadaPlayer({
  url,
  label,
  transcript,
  variant = "instruction",
  subtitle,
}: {
  url: string;
  label: string;
  transcript?: string | null;
  variant?: "instruction" | "amr";
  subtitle?: string;
}) {
  const profilePace = useContext(PaceContext);
  const audio = useRef<HTMLAudioElement>(null);
  const [rate, setRate] = useState<number>(speeds[profilePace]);
  const [failed, setFailed] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const shape = useMemo(() => bars(url), [url]);
  const chunks = useMemo(() => {
    if (!transcript) return [];
    const parts = transcript.split(/(?<=[,.।])\s*/).filter(Boolean);
    const total = parts.reduce((n, p) => n + p.length, 0) || 1;
    let acc = 0;
    return parts.map((text) => {
      const start = acc / total;
      acc += text.length;
      return { text, start, end: acc / total };
    });
  }, [transcript]);
  const progress = duration ? time / duration : 0;

  function changeRate(next: number) {
    setRate(next);
    if (audio.current) {
      audio.current.defaultPlaybackRate = next;
      audio.current.playbackRate = next;
    }
  }

  async function listen(restart: boolean) {
    const element = audio.current;
    if (!element) return;
    if (!restart && !element.paused) {
      element.pause();
      return;
    }
    setFailed(false);
    // Reload through the guarded audio endpoint so revoked clips cannot be replayed here.
    if (restart) element.load();
    try {
      element.playbackRate = rate;
      await element.play();
    } catch (error) {
      if (
        audio.current === element &&
        !(error instanceof DOMException && error.name === "AbortError")
      ) {
        setFailed(true);
      }
    }
  }

  function seek(fraction: number) {
    const element = audio.current;
    if (!element || !duration) return;
    element.currentTime = Math.max(0, Math.min(duration, fraction * duration));
    setTime(element.currentTime);
  }

  const options = [...new Set([0.85, 1, rate, speeds[profilePace]])].sort(
    (a, b) => a - b,
  );
  return (
    <div
      className={"listen-card" + (variant === "amr" ? " amr-player" : "")}
      role="group"
      aria-label={label}
    >
      <h3>
        <AudioLines size={19} aria-hidden="true" />
        <span className="kn" lang="kn">
          ಕನ್ನಡದಲ್ಲಿ ಕೇಳಿ
        </span>
        <span>· {label}</span>
      </h3>
      {subtitle && <p className="sub">{subtitle}</p>}
      <audio
        ref={audio}
        src={url}
        preload="none"
        onLoadedMetadata={(e) => {
          e.currentTarget.preservesPitch = true;
          e.currentTarget.defaultPlaybackRate = rate;
          e.currentTarget.playbackRate = rate;
          setDuration(e.currentTarget.duration);
        }}
        onDurationChange={(e) => setDuration(e.currentTarget.duration)}
        onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
        onError={() => setFailed(true)}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => {
          setPlaying(false);
          setTime(duration);
        }}
      />
      <div className="listen-row">
        <button
          type="button"
          className="play-btn"
          onClick={() => void listen(false)}
          aria-label={playing ? "Pause audio" : "Play audio"}
        >
          {playing ? <Pause size={22} /> : <Play size={22} />}
        </button>
        <div
          className="wave"
          role="slider"
          tabIndex={0}
          aria-label="Playback position"
          aria-valuemin={0}
          aria-valuemax={Math.round(duration) || 0}
          aria-valuenow={Math.round(time)}
          aria-valuetext={`${clock(time)} of ${clock(duration)}`}
          onClick={(e) => {
            const box = e.currentTarget.getBoundingClientRect();
            seek((e.clientX - box.left) / box.width);
          }}
          onKeyDown={(e) => {
            if (e.key === "ArrowRight") seek(progress + 0.05);
            if (e.key === "ArrowLeft") seek(progress - 0.05);
          }}
        >
          {shape.map((height, i) => (
            <span
              key={i}
              className={i / BARS < progress ? "played" : ""}
              style={{ height: `${Math.round(height * 100)}%` }}
            />
          ))}
        </div>
        <span className="time">
          {clock(time)} / {clock(duration)}
        </span>
      </div>
      <div className="listen-tools">
        <div className="speed" role="group" aria-label="Playback speed">
          {options.map((speed) => (
            <button
              key={speed}
              type="button"
              aria-pressed={rate === speed}
              onClick={() => changeRate(speed)}
              title={speed < 1 ? "Slower, for elderly listeners" : "Normal"}
            >
              {speed === 1 ? "1.0×" : `${speed}×`}
              {speed === 0.85 && " slow"}
            </button>
          ))}
        </div>
        <button
          type="button"
          className="ghost-btn"
          onClick={() => void listen(true)}
        >
          <RotateCcw size={13} /> Replay <span lang="kn">· ಮತ್ತೆ ಕೇಳಿ</span>
        </button>
      </div>
      {chunks.length > 0 && (
        <p className="transcript" lang="kn" aria-label="Kannada transcript">
          {chunks.map((c, i) => (
            <span
              key={i}
              className={
                progress >= c.end && progress > 0
                  ? "past"
                  : progress >= c.start && (playing || progress > 0)
                    ? "now"
                    : ""
              }
            >
              {c.text}{" "}
            </span>
          ))}
        </p>
      )}
      {failed && (
        <p className="err" role="alert">
          Playback is unavailable. Process the current instruction again to
          request a recording.
        </p>
      )}
    </div>
  );
}
