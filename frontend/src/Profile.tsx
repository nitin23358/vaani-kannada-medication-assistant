import { useState, type FormEvent } from "react";
import { Check, Headphones, UserRound } from "lucide-react";
import type { Account, Pace } from "./Account";
import { message, post } from "./api";
import { Notice } from "./common";

export function Profile({
  user,
  saved,
}: {
  user: Account;
  saved: (account: Account) => void;
}) {
  const [name, setName] = useState(user.name);
  const [pace, setPace] = useState<Pace>(user.pace);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setDone(false);
    try {
      const account = await post<Account>("auth/profile", {
        name: name.trim(),
        pace,
      });
      setName(account.name);
      saved(account);
      setDone(true);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="profile-form panel padded" onSubmit={submit}>
      <div className="section-top">
        <span className="icon-box">
          <UserRound />
        </span>
        <h2>Account details</h2>
      </div>
      <label>
        Display name
        <input
          value={name}
          required
          maxLength={70}
          autoComplete="name"
          onChange={(e) => {
            setDone(false);
            setName(e.target.value);
          }}
        />
      </label>
      <div>
        <h4>Sign-in email</h4>
        <p>{user.email}</p>
      </div>
      <fieldset>
        <legend>
          <Headphones size={17} /> Kannada playback speed
        </legend>
        <p>
          Choose how quickly instructions play in the assistant and your
          history.
        </p>
        <div className="pace-options">
          {(["standard", "slow", "slower"] as const).map((value, i) => (
            <label key={value}>
              <input
                type="radio"
                name="pace"
                checked={pace === value}
                onChange={() => {
                  setPace(value);
                  setDone(false);
                }}
              />{" "}
              {["Normal · 1×", "Slow · 0.85×", "Slower · 0.7×"][i]}
            </label>
          ))}
        </div>
      </fieldset>
      {error && <Notice text={error} />}
      <div className="profile-actions">
        <button className="primary" disabled={busy || !name.trim()}>
          {busy ? "Saving…" : "Save profile"}
        </button>
        {done && (
          <span role="status">
            <Check size={17} /> Changes saved
          </span>
        )}
      </div>
    </form>
  );
}
