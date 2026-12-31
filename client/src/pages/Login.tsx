import { FormEvent, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { Car, Shield, Truck, Wrench, Sparkles } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { useToast } from "../hooks/useToast";
import { ApiError } from "../services/api";
import { PasswordField } from "../components/PasswordField";
import { homePathForRole } from "../utils/roles";
import type { Role } from "../types";
import { Logo } from "../components/Logo";
import { SiteFooter } from "../components/SiteFooter";
import { SubmitButton } from "../components/ui/SubmitButton";
import { TapPill } from "../components/ui/TapPill";
import { GoogleSignInButton, OrDivider } from "../components/GoogleSignInButton";

// One sign-in page, one tab per role; each tab has its own URL (/login/driver ...) staff can bookmark.
const SIGN_IN_TABS = [
  { slug: "customer", role: "customer", label: "Customer", icon: Car, blurb: "Book, track and pay for your car service.", demo: "customer@smartdoorstep.com" },
  { slug: "driver", role: "driver", label: "Driver", icon: Truck, blurb: "Your pickup and delivery jobs.", demo: "driver@smartdoorstep.com" },
  { slug: "mechanic", role: "mechanic", label: "Mechanic", icon: Wrench, blurb: "Your assigned service jobs.", demo: "mechanic@smartdoorstep.com" },
  { slug: "admin", role: "admin", label: "Admin", icon: Shield, blurb: "Run the service centers: bookings, staff, invoices.", demo: "admin@smartdoorstep.com" },
] as const satisfies readonly { slug: string; role: Role; label: string; icon: typeof Car; blurb: string; demo: string }[];

const INPUT =
  "mt-1 w-full rounded-2xl border border-zinc-200 bg-white px-3 py-2.5 text-sm dark:border-zinc-700 dark:bg-zinc-900 focus:ring-2 focus:ring-brand";

export function Login() {
  const { slug = "customer" } = useParams();
  const tab = SIGN_IN_TABS.find((t) => t.slug === slug);
  if (!tab) return <Navigate to="/login/customer" replace />;
  // key: switching tabs starts with an empty form
  return <SignInForm key={tab.slug} tab={tab} />;
}

function SignInForm({ tab }: Readonly<{ tab: (typeof SIGN_IN_TABS)[number] }>) {
  const { passwordLogin, googleLogin, bypassLogin, demoMode } = useAuth();
  const { push } = useToast();
  const navigate = useNavigate();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  // Set when the account belongs to another tab, e.g. a driver signing in on the Customer tab
  const [noAccount, setNoAccount] = useState(false); // a Google account that has never signed up
  const [otherRole, setOtherRole] = useState<string | null>(null);
  const isCustomer = tab.role === "customer";

  async function run(action: () => Promise<void>) {
    setBusy(true);
    try {
      await action();
    } catch (err) {
      const accountRole = err instanceof ApiError ? (err.data?.account_role as string | undefined) : undefined;
      setOtherRole(accountRole ?? null);
      setNoAccount(err instanceof ApiError && err.data?.needs_registration === true);
      push({ title: err instanceof ApiError ? err.message : "Sign in failed", tone: "err" });
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void run(async () => {
      const user = await passwordLogin(identifier.trim(), password, tab.role);
      push({ title: `Welcome back, ${user.name}!` });
      void navigate(homePathForRole(user.role));
    });
  }

  function onGoogle(credential: string) {
    void run(async () => {
      const user = await googleLogin(credential, tab.role);
      push({ title: `Welcome, ${user.name}!` });
      void navigate(homePathForRole(user.role));
    });
  }

  function onDemo() {
    void run(async () => {
      const user = await bypassLogin(tab.demo, tab.role);
      push({ title: `Signed in to the demo ${tab.label.toLowerCase()} account` });
      void navigate(homePathForRole(user.role));
    });
  }

  const other = otherRole ? SIGN_IN_TABS.find((t) => t.role === otherRole.toLowerCase()) : undefined;

  return (
    <div className="min-h-dvh bg-canvas px-4 py-10 text-zinc-900 dark:bg-canvas-dark dark:text-white">
      <div className="mx-auto w-full max-w-md">
        <div className="flex items-center justify-between">
          <Link to="/" className="text-xl" aria-label="DoorStep home">
            <Logo size={34} />
          </Link>
          <Link to="/" className="text-sm text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-300">
            ← Home
          </Link>
        </div>

        <main id="main">
        {/* Role tabs */}
        <nav aria-label="Sign in as" className="mt-8 grid grid-cols-4 gap-1 rounded-2xl bg-zinc-200/70 p-1 dark:bg-zinc-800/70">
          {SIGN_IN_TABS.map((t) => {
            const active = t.slug === tab.slug;
            return (
              <Link
                key={t.slug}
                to={`/login/${t.slug}`}
                aria-current={active ? "page" : undefined}
                className={`relative isolate flex flex-col items-center gap-1 rounded-xl px-1 py-2 text-[11px] font-bold ${
                  active ? "text-brand-fg" : "text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200"
                }`}
              >
                {active && <TapPill group="sign-in" className="rounded-xl bg-white shadow-sm dark:bg-zinc-900" />}
                <t.icon size={18} />
                {t.label}
              </Link>
            );
          })}
        </nav>

        <div className="glass mt-4 rounded-3xl p-6">
          <h1 className="text-2xl font-extrabold">{tab.label} sign in</h1>
          <p className="mt-1 text-sm text-zinc-500">{tab.blurb}</p>

          <form className="mt-5 space-y-4" onSubmit={onSubmit}>
            <label className="block text-xs font-semibold text-zinc-500">
              <span>{isCustomer ? "Email or mobile number" : "Work email or mobile number"}</span>
              <input
                required
                autoComplete="username"
                className={INPUT}
                placeholder={isCustomer ? "you@example.com" : "name@smartdoorstep.com"}
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
              />
            </label>
            <PasswordField label="Password" value={password} onChange={setPassword} autoComplete="current-password" />

            {noAccount && (
              <p className="rounded-xl bg-amber-50 p-3 text-xs text-amber-800 dark:bg-amber-950/30 dark:text-amber-300">
                There is no DoorStep account for this Google account yet.{" "}
                <Link to="/register" className="font-bold underline">
                  Create one
                </Link>
              </p>
            )}

            {other && (
              <p className="rounded-xl bg-amber-50 p-3 text-xs text-amber-800 dark:bg-amber-950/30 dark:text-amber-300">
                This is a {other.label} account.{" "}
                <Link to={`/login/${other.slug}`} className="font-bold underline">
                  Go to {other.label} sign in
                </Link>
              </p>
            )}

            <SubmitButton busy={busy}>Sign in</SubmitButton>

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-semibold">
              <Link to="/forgot-password" state={{ identifier }} className="text-brand-fg hover:underline">
                Forgot password?
              </Link>
            </div>

            <OrDivider />
            <GoogleSignInButton onCredential={onGoogle} text="signin_with" />
          </form>

          {demoMode && (
            <button
              type="button"
              disabled={busy}
              onClick={onDemo}
              className="mt-5 flex w-full items-center justify-center gap-2 rounded-2xl border border-dashed border-brand/50 py-2.5 text-xs font-semibold text-brand-fg hover:bg-brand/5 disabled:opacity-50"
            >
              <Sparkles size={14} /> Try the demo {tab.label.toLowerCase()} account
            </button>
          )}
        </div>

        <p className="mt-5 text-center text-sm text-zinc-500">
          {isCustomer ? (
            <>
              New to DoorStep?{" "}
              <Link to="/register" className="font-semibold text-brand-fg hover:underline">
                Create an account
              </Link>
            </>
          ) : (
            "Staff accounts are created by your administrator."
          )}
        </p>
        </main>
        <SiteFooter className="mt-6 text-zinc-500" />
      </div>
    </div>
  );
}
