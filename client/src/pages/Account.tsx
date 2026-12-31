import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bell, Cookie, Download, Trash2, UserRound } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { useToast } from "../hooks/useToast";
import { api, ApiError, downloadFile } from "../services/api";
import { CookieChoices } from "../components/CookieChoices";
import { GoogleSignInButton } from "../components/GoogleSignInButton";
import { PasswordField } from "../components/PasswordField";
import { HoldButton } from "../components/ui/HoldButton";
import { Modal } from "../components/ui/Modal";
import { SubmitButton } from "../components/ui/SubmitButton";
import { Switch } from "../components/ui/Switch";
import type { User } from "../types";

const CARD = "glass space-y-3 rounded-3xl p-6";
const HEADING = "flex items-center gap-2 text-lg font-bold";

/** Account and privacy: reminders, cookies, a copy of my data, and deleting the account. */
export function Account() {
  const { user, refresh } = useAuth();
  const { push } = useToast();
  const [saving, setSaving] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [deleting, setDeleting] = useState(false);

  async function setReminders(on: boolean) {
    setSaving(true);
    try {
      await api<User>("/api/auth/me/", { method: "PATCH", body: JSON.stringify({ service_reminders: on }) });
      await refresh();
      push({ title: on ? "Service reminders are on" : "Service reminders are off" });
    } catch (err) {
      push({ title: err instanceof ApiError ? err.message : "Could not save", tone: "err" });
    } finally {
      setSaving(false);
    }
  }

  async function download() {
    setDownloading(true);
    try {
      await downloadFile("/api/auth/my-data/", "doorstep-my-data.json");
    } catch (err) {
      push({ title: err instanceof Error ? err.message : "Could not download your data", tone: "err" });
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-extrabold"><UserRound className="text-brand-fg" /> Account and privacy</h1>
        <p className="text-sm text-zinc-500">{[user?.email, user?.phone].filter(Boolean).join(" · ")}</p>
      </div>

      <section className={CARD}>
        <h2 className={HEADING}><Bell size={18} className="text-brand-fg" /> Messages</h2>
        <Switch
          checked={user?.service_reminders !== false}
          disabled={saving}
          onChange={(on) => void setReminders(on)}
          label="Service reminders"
          hint="Tells you when a car is due for its next service. Messages about your bookings and invoices always arrive."
        />
      </section>

      <section className={CARD}>
        <h2 className={HEADING}><Cookie size={18} className="text-brand-fg" /> Optional services</h2>
        <CookieChoices />
      </section>

      <section className={CARD}>
        <h2 className={HEADING}><Download size={18} className="text-brand-fg" /> Your data</h2>
        <p className="text-sm text-zinc-500">
          Everything we hold about you: account, vehicles, bookings, invoices, payments, reviews and messages, as one JSON file.
        </p>
        <SubmitButton type="button" busy={downloading} busyLabel="Preparing..." onClick={() => void download()} className="rounded-2xl px-5 py-2.5 text-sm">
          Download my data
        </SubmitButton>
      </section>

      <section className={CARD}>
        <h2 className={HEADING}><Trash2 size={18} className="text-red-600 dark:text-red-400" /> Delete account</h2>
        <p className="text-sm text-zinc-500">
          Removes your name, contact details, addresses, vehicles, photos and messages right away. This cannot be undone.
          Invoices stay without your name, because tax law requires the amounts to be kept.
        </p>
        <button
          type="button"
          onClick={() => setDeleting(true)}
          className="rounded-2xl border border-red-300 px-5 py-2.5 text-sm font-bold text-red-700 hover:bg-red-50 dark:border-red-900 dark:text-red-400 dark:hover:bg-red-950/30"
        >
          Delete my account
        </button>
      </section>

      {deleting && <DeleteAccountDialog onClose={() => setDeleting(false)} />}
    </div>
  );
}

function DeleteAccountDialog({ onClose }: Readonly<{ onClose: () => void }>) {
  const { user, googleLogin, logout } = useAuth();
  const { push } = useToast();
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [viaGoogle, setViaGoogle] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const ready = viaGoogle || password !== "";

  async function deleteAccount() {
    setBusy(true);
    setError("");
    try {
      await api("/api/auth/delete-account/", { method: "POST", body: JSON.stringify({ password }) });
      push({ title: "Your account has been deleted" });
      logout();
      void navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not delete the account");
      setBusy(false);
    }
  }

  async function onGoogle(credential: string) {
    setError("");
    try {
      const signedIn = await googleLogin(credential, "customer");
      if (String(signedIn.id) !== String(user?.id)) {
        // The other account is signed in now: never delete that one by mistake
        push({ title: `You are now signed in as ${signedIn.email}`, tone: "err" });
        onClose();
      } else setViaGoogle(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Google sign-in failed");
    }
  }

  return (
    <Modal labelledBy="delete-account-title" onClose={onClose} className="w-full max-w-md rounded-3xl bg-white p-6 dark:bg-zinc-900">
      <form className="space-y-4" onSubmit={(e: FormEvent) => e.preventDefault()}>
        <h2 id="delete-account-title" className="text-lg font-extrabold">Delete your account?</h2>
        <p className="text-sm text-zinc-500">
          Your details are deleted at once and can't be brought back. If you want a copy, download your data first.
        </p>
        {user?.has_password !== false && !viaGoogle && (
          <PasswordField label="Your password" value={password} onChange={setPassword} autoComplete="current-password" />
        )}
        {user?.has_password === false && !viaGoogle && (
          <>
            <p className="text-sm text-zinc-500">Sign in with Google once more to show that it is you.</p>
            <GoogleSignInButton onCredential={(credential) => void onGoogle(credential)} />
          </>
        )}
        {error && <p role="alert" className="text-sm font-semibold text-red-600 dark:text-red-400">{error}</p>}
        <div className="grid gap-2 sm:grid-cols-2">
          <button type="button" onClick={onClose} className="rounded-2xl border border-zinc-300 py-3 text-sm font-bold dark:border-zinc-700">
            Keep my account
          </button>
          <HoldButton
            disabled={busy || !ready}
            onConfirm={() => void deleteAccount()}
            fillClassName="bg-red-900/60"
            className="rounded-2xl bg-red-600 px-3 py-3 text-sm font-bold text-white disabled:opacity-50"
          >
            {busy ? "Deleting..." : "Hold to delete"}
          </HoldButton>
        </div>
      </form>
    </Modal>
  );
}
