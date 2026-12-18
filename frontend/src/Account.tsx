import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import {
  ArrowRight,
  AudioLines,
  Eye,
  EyeOff,
  LoaderCircle,
  Mail,
} from "lucide-react";
import { api, post, message } from "./api";
import { Notice } from "./common";

export type Pace = "standard" | "slow" | "slower";
export interface Account {
  pace: Pace;
  name: string;
  email: string;
}

function broadcastChange() {
  try {
    localStorage.setItem("vaani-account-change", String(Date.now()));
  } catch {
    /* Focus also refreshes account state. */
  }
}

export function Brand() {
  return (
    <div className="vaani-brand">
      <span className="vaani-mark">
        <AudioLines size={24} />
      </span>{" "}
      Vaani
    </div>
  );
}

export function AccountGate({
  children,
}: {
  children: (
    user: Account,
    signOut: () => Promise<void>,
    saved: (account: Account) => void,
  ) => ReactNode;
}) {
  const [user, setUser] = useState<Account | null>(null);
  const [ready, setReady] = useState(false);
  const [registering, setRegistering] = useState(location.hash === "#signup");
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const revision = useRef(0);
  useEffect(() => {
    let mounted = true;
    async function refresh() {
      const version = ++revision.current;
      try {
        const account = await api<Account | null>("auth/me");
        if (mounted && version === revision.current) {
          setUser(account);
          setReady(true);
        }
      } catch (e) {
        if (mounted && version === revision.current) {
          setError(message(e));
          setReady(true);
        }
      }
    }
    function route() {
      setRegistering(location.hash === "#signup");
      setError("");
      setVisible(false);
    }
    function expire() {
      ++revision.current;
      setUser(null);
      setReady(true);
      setError("Your session ended. Sign in again.");
    }
    function accountChanged(e: StorageEvent) {
      if (e.key === "vaani-account-change") void refresh();
    }
    window.addEventListener("storage", accountChanged);
    void refresh();
    window.addEventListener("focus", refresh);
    window.addEventListener("hashchange", route);
    window.addEventListener("vaani-expired", expire);
    return () => {
      mounted = false;
      window.removeEventListener("storage", accountChanged);
      window.removeEventListener("focus", refresh);
      window.removeEventListener("hashchange", route);
      window.removeEventListener("vaani-expired", expire);
    };
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      const payload = {
        email: String(data.get("email")).trim(),
        password: data.get("password"),
      };
      const account = await post<Account>(
        registering ? "auth/register" : "auth/login",
        registering
          ? { ...payload, name: String(data.get("name")).trim() }
          : payload,
      );
      ++revision.current;
      setUser(account);
      broadcastChange();
      history.replaceState(null, "", location.pathname + location.search);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  async function signOut() {
    await post("auth/logout");
    ++revision.current;
    setUser(null);
    setRegistering(false);
    setVisible(false);
    setError("");
    broadcastChange();
    location.hash = "signin";
  }
  if (!ready)
    return (
      <main className="gate-loading">
        <LoaderCircle className="spin" /> Opening Vaani…
      </main>
    );
  if (user)
    return children(user, signOut, (account) => {
      ++revision.current;
      setUser(account);
      broadcastChange();
    });
  return (
    <main className="auth-layout">
      <section className="auth-art">
        <Brand />
        <div className="auth-story">
          <p lang="kn">ನಿಮ್ಮ ಔಷಧ, ನಿಮ್ಮ ಭಾಷೆಯಲ್ಲಿ</p>
          <h1>
            Your prescription,
            <br />
            <em>in Kannada.</em>
          </h1>
          <p>
            Bring a prescription, review the instructions and listen in the
            language you know.
          </p>
        </div>
      </section>
      <section className="auth-side">
        <div className="auth-content">
          <div className="auth-nav" aria-label="Account access">
            <a href="#signin" aria-current={!registering ? "page" : undefined}>
              Sign in
            </a>
            <a href="#signup" aria-current={registering ? "page" : undefined}>
              Create account
            </a>
          </div>
          <h2>{registering ? "Create your account" : "Welcome back"}</h2>
          <p>
            {registering
              ? "Keep your checked instructions together in your own workspace."
              : "Sign in to upload a prescription or revisit your instructions."}
          </p>
          <form key={registering ? "new" : "return"} onSubmit={submit}>
            {registering && (
              <label>
                Your name
                <input
                  name="name"
                  autoComplete="name"
                  required
                  maxLength={70}
                  placeholder="Enter your name"
                  pattern=".*\S.*"
                />
              </label>
            )}
            <label>
              Email address
              <span className="auth-field">
                <input
                  type="email"
                  name="email"
                  autoComplete="email"
                  required
                  maxLength={254}
                  placeholder="you@example.com"
                />
                <Mail size={17} />
              </span>
            </label>
            <label>
              Password
              <span className="auth-field">
                <input
                  name="password"
                  type={visible ? "text" : "password"}
                  autoComplete={
                    registering ? "new-password" : "current-password"
                  }
                  minLength={registering ? 10 : 1}
                  maxLength={256}
                  required
                  placeholder={
                    registering
                      ? "At least 10 characters"
                      : "Enter your password"
                  }
                />
                <button
                  type="button"
                  aria-label={visible ? "Hide password" : "Show password"}
                  onClick={() => setVisible(!visible)}
                >
                  {visible ? <EyeOff size={17} /> : <Eye size={17} />}
                </button>
              </span>
            </label>
            {error && <Notice text={error} />}
            <button className="primary auth-action" disabled={busy}>
              {busy ? <LoaderCircle className="spin" size={18} /> : null}
              {registering ? "Create account" : "Sign in"}
              <ArrowRight size={18} />
            </button>
          </form>
        </div>
        <small>Group 23 · IIIT Delhi · Research application</small>
      </section>
    </main>
  );
}
