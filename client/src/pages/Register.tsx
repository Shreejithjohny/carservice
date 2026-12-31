import { FormEvent, useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import { useToast } from "../hooks/useToast";
import { ApiError } from "../services/api";
import { PasswordField, PASSWORD_HINT } from "../components/PasswordField";
import { GoogleSignInButton, OrDivider } from "../components/GoogleSignInButton";
import { SiteFooter } from "../components/SiteFooter";
import { SubmitButton } from "../components/ui/SubmitButton";

const INPUT =
  "mt-1 w-full rounded-2xl border border-zinc-200 bg-white px-3 py-2.5 text-sm dark:border-zinc-700 dark:bg-zinc-900 focus:ring-2 focus:ring-brand";

export function Register() {
  const { register, googleLogin, googleClientId } = useAuth();
  const { push } = useToast();
  const navigate = useNavigate();

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [adult, setAdult] = useState(false);
  const [busy, setBusy] = useState(false);
  const consent = { accept_terms: acceptTerms, confirm_adult: adult };

  async function onRegister(e: FormEvent) {
    e.preventDefault();
    if (name.trim().length < 2) return push({ title: "Enter your full name", tone: "err" });
    if (password !== confirm) return push({ title: "The two passwords don't match", tone: "err" });

    setBusy(true);
    try {
      const user = await register({ name: name.trim(), email: email.trim(), phone: phone.trim(), password, ...consent });
      push({ title: `Welcome to DoorStep, ${user.name}!` });
      void navigate("/app");
    } catch (err) {
      push({ title: err instanceof ApiError ? err.message : "Registration failed", tone: "err" });
    } finally {
      setBusy(false);
    }
  }

  // Alternative: create the account (or sign in, if it exists) with Google instead of a password
  async function onGoogle(credential: string) {
    setBusy(true);
    try {
      const user = await googleLogin(credential, "customer", consent);
      push({ title: `Welcome to DoorStep, ${user.name}!` });
      void navigate("/app");
    } catch (err) {
      push({ title: err instanceof ApiError ? err.message : "Google sign-in failed", tone: "err" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-dvh bg-canvas px-4 py-10 dark:bg-canvas-dark dark:text-white flex items-center justify-center">
      <main id="main" className="w-full max-w-md">
        <Link to="/" className="text-sm text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-300">
          ← Back to DoorStep
        </Link>
        <h1 className="mt-4 text-3xl font-extrabold">Create account</h1>
        <p className="mt-1 text-sm text-zinc-500">Register to book doorstep vehicle services.</p>

        <form className="glass mt-6 space-y-4 rounded-3xl p-5" onSubmit={onRegister}>
          <label className="block text-xs font-semibold text-zinc-500">
            <span>Full Name</span>
            <input required autoComplete="name" className={INPUT} placeholder="Meera Iyer" value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="block text-xs font-semibold text-zinc-500">
            Email address
            <input
              required
              type="email"
              autoComplete="email"
              className={INPUT}
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
          <label className="block text-xs font-semibold text-zinc-500">
            Mobile number (optional)
            <input
              type="tel"
              autoComplete="tel"
              className={INPUT}
              placeholder="+91 98450 12345"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
            />
          </label>
          <PasswordField label="Password" value={password} onChange={setPassword} autoComplete="new-password" hint={PASSWORD_HINT} />
          <PasswordField label="Confirm password" value={confirm} onChange={setConfirm} autoComplete="new-password" />

          <div className="space-y-2">
            <Tick checked={acceptTerms} onChange={setAcceptTerms}>
              I agree to the <Link to="/terms" target="_blank" className="font-semibold text-brand-fg underline">Terms</Link> and have read the{" "}
              <Link to="/privacy" target="_blank" className="font-semibold text-brand-fg underline">Privacy Policy</Link>.
            </Tick>
            <Tick checked={adult} onChange={setAdult}>I am 18 or older.</Tick>
          </div>

          <SubmitButton busy={busy}>Create account</SubmitButton>
          <OrDivider />
          {acceptTerms && adult ? (
            <GoogleSignInButton onCredential={(credential) => void onGoogle(credential)} text="signup_with" />
          ) : (
            googleClientId && <p className="text-center text-xs text-zinc-500">Tick both boxes above to sign up with Google.</p>
          )}
        </form>

        <p className="mt-4 text-center text-sm text-zinc-500">
          Already registered?{" "}
          <Link to="/login" className="font-semibold text-brand-fg hover:underline">
            Sign in
          </Link>
        </p>
        <SiteFooter className="mt-4 text-zinc-500" />
      </main>
    </div>
  );
}

/** Never ticked beforehand: a box that the person has to tick is what makes it their choice. */
function Tick({ checked, onChange, children }: Readonly<{ checked: boolean; onChange: (on: boolean) => void; children: ReactNode }>) {
  return (
    <label className="flex cursor-pointer items-start gap-2.5 text-xs text-zinc-600 dark:text-zinc-300">
      <input required type="checkbox" className="mt-0.5 h-4 w-4 shrink-0 accent-brand" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span>{children}</span>
    </label>
  );
}
