import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  Bell,
  Car,
  Gauge,
  HeartPulse,
  IndianRupee,
  Layers,
  LayoutGrid,
  LogOut,
  Moon,
  Sun,
  Video,
  Wrench,
  ClipboardCheck,
  Receipt,
  BarChart3,
  Languages,
  KeyRound,
  Users,
  UserRound,
  Menu,
} from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { useTheme } from "../hooks/useTheme";
import type { Role } from "../types";
import { useLanguage } from "../hooks/useLanguage";
import { ChangePasswordDialog } from "../components/ChangePasswordDialog";
import { PushToggle } from "../components/PushToggle";
import { ProfilePhotoDialog } from "../components/ProfilePhotoDialog";
import { Avatar } from "../components/Avatar";
import { LANGUAGES, type Language, type StringKey } from "../i18n/strings";
import { Logo, LogoMark } from "../components/Logo";
import { SiteFooter } from "../components/SiteFooter";
import { PopPanel } from "../components/ui/PopPanel";
import { TapPill } from "../components/ui/TapPill";

interface NavItem {
  to: string;
  label: string;
  labelKey?: StringKey;
  icon: typeof Car;
  end?: boolean;
}

// Customer screens are translated (labelKey); staff screens stay in English.
const customer: NavItem[] = [
  { to: "/app", label: "Home", labelKey: "nav.home", icon: LayoutGrid, end: true },
  { to: "/app/vehicles", label: "Vehicles", labelKey: "nav.vehicles", icon: Car },
  { to: "/app/book", label: "Book", labelKey: "nav.book", icon: Wrench },
  { to: "/app/track", label: "Track", labelKey: "nav.track", icon: Gauge },
  { to: "/app/estimate", label: "Cost Estimate", labelKey: "nav.estimate", icon: IndianRupee },
  { to: "/app/health", label: "Car Health", labelKey: "nav.health", icon: HeartPulse },
  { to: "/app/approvals", label: "Approvals", labelKey: "nav.approvals", icon: Video },
  { to: "/app/invoices", label: "Invoices", labelKey: "nav.invoices", icon: Receipt },
  { to: "/app/notifications", label: "Alerts", labelKey: "nav.alerts", icon: Bell },
  { to: "/app/account", label: "Account", labelKey: "nav.account", icon: UserRound },
];

const admin = [
  { to: "/admin", label: "Overview", icon: LayoutGrid, end: true },
  { to: "/admin/catalog", label: "Car Catalog", icon: Layers },
  { to: "/admin/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/admin/staff", label: "Staff", icon: Users },
  { to: "/admin/bookings", label: "Bookings", icon: Gauge },
  { to: "/admin/invoices", label: "Invoices", icon: Receipt },
];

const mechanic = [
  { to: "/mechanic", label: "Service Jobs", icon: ClipboardCheck, end: true },
];

const driver = [
  { to: "/driver", label: "Pickup Jobs", icon: Car, end: true },
];

const linksByRole: Record<Role, NavItem[]> = { customer, admin, mechanic, driver };

export function AppShell() {
  const { user, logout } = useAuth();
  const { dark, toggle } = useTheme();
  const { lang, setLang, t } = useLanguage();
  const navigate = useNavigate();
  const [changingPassword, setChangingPassword] = useState(false);
  const [editingPhoto, setEditingPhoto] = useState(false);
  const isCustomer = user?.role.toLowerCase() === "customer";
  const label = (l: NavItem) => (isCustomer && l.labelKey ? t(l.labelKey) : l.label);

  const links = user ? linksByRole[user.role.toLowerCase() as Role] ?? customer : customer;

  const themeKey = dark ? "shell.light" : "shell.dark";
  const themeEnglish = dark ? "Light mode" : "Dark mode";
  const signOutLabel = isCustomer ? t("shell.signOut") : "Sign out";
  function signOut() {
    logout();
    void navigate("/");
  }
  const themeLabel = isCustomer ? t(themeKey) : themeEnglish;

  return (
    <div className="min-h-dvh bg-canvas text-zinc-900 dark:bg-canvas-dark dark:text-zinc-100">
      <div className="mx-auto flex max-w-7xl">
        <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 flex-col gap-1 border-r border-zinc-200/70 p-4 dark:border-zinc-800 md:flex">
          <div className="mb-4 px-2 text-xl">
            <Logo size={34} />
          </div>
          <nav aria-label="Main" className="flex flex-col gap-1">
          {links.map((l) => (
            <NavLink
              key={l.to}
              to={l.to}
              end={l.end}
              className={({ isActive }) =>
                `relative isolate flex items-center gap-2 rounded-2xl px-3 py-2 text-sm font-medium ${
                  isActive ? "text-white" : "hover:bg-zinc-200/60 dark:hover:bg-zinc-800"
                }`
              }
            >
              {({ isActive }) => (
                <>
                  {isActive && <TapPill group="sidebar" />}
                  <l.icon size={16} /> {label(l)}
                </>
              )}
            </NavLink>
          ))}
          </nav>
          <div className="mt-auto space-y-2">
            <button type="button" className="flex w-full items-center gap-2 rounded-2xl px-3 py-2 text-sm hover:bg-zinc-200/60 dark:hover:bg-zinc-800" onClick={toggle}>
              {dark ? <Sun size={16} /> : <Moon size={16} />} {themeLabel}
            </button>
            <button
              type="button"
              className="flex w-full items-center gap-2 rounded-2xl px-3 py-2 text-sm text-red-600 dark:text-red-400"
              onClick={signOut}
            >
              <LogOut size={16} /> {signOutLabel}
            </button>
          </div>
        </aside>
        <main id="main" tabIndex={-1} className="min-w-0 flex-1 p-4 pb-24 outline-none md:p-8">
          <div className="mb-6 flex items-center justify-between">
            <div className="flex items-center gap-3">
              {/* The sidebar with the full logo is hidden on phones */}
              <LogoMark size={36} className="shrink-0 md:hidden" />
              <div>
                <p className="text-xs uppercase tracking-[0.2em] text-zinc-500">{user?.role.replace(/_/g, " ")}</p>
                <p className="text-2xl font-bold">{user?.name}</p>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <PushToggle />
              <button
                type="button"
                onClick={() => setChangingPassword(true)}
                title={isCustomer ? t("shell.password") : "Change password"}
                aria-label={isCustomer ? t("shell.password") : "Change password"}
                className="rounded-full p-2 text-zinc-500 hover:bg-zinc-200/60 dark:hover:bg-zinc-800"
              >
                <KeyRound size={18} />
              </button>
              {isCustomer && (
                <label className="flex items-center gap-1 text-xs text-zinc-500">
                  <Languages size={16} aria-hidden />
                  <span className="sr-only">{t("shell.language")}</span>
                  <select
                    className="rounded-xl border border-zinc-200 bg-transparent px-2 py-1 text-xs font-semibold dark:border-zinc-700 dark:bg-zinc-900"
                    value={lang}
                    onChange={(e) => setLang(e.target.value as Language)}
                  >
                    {(Object.keys(LANGUAGES) as Language[]).map((code) => (
                      <option key={code} value={code}>
                        {LANGUAGES[code]["lang.name"]}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <button
                type="button"
                onClick={() => setEditingPhoto(true)}
                aria-label="Profile photo"
                title="Profile photo"
                className="rounded-full ring-brand/40 transition hover:ring-4"
              >
                <Avatar name={user?.name ?? "?"} url={user?.avatar_url} size={44} />
              </button>
            </div>
          </div>
          <Outlet />
          <SiteFooter className="mt-10 text-zinc-500" />
        </main>
      </div>
      {changingPassword && <ChangePasswordDialog onClose={() => setChangingPassword(false)} />}
      {editingPhoto && <ProfilePhotoDialog onClose={() => setEditingPhoto(false)} />}
      <MobileNav
        links={links.map((l) => ({ ...l, label: label(l) }))}
        moreLabel={isCustomer ? t("nav.more") : "More"}
        actions={[
          { label: themeLabel, icon: dark ? Sun : Moon, run: toggle },
          { label: signOutLabel, icon: LogOut, run: signOut },
        ]}
      />
    </div>
  );
}

type MobileNavProps = Readonly<{
  links: NavItem[];
  moreLabel: string;
  actions: { label: string; icon: typeof Car; run: () => void }[];
}>;

/** The bar at the bottom on phones: four links, and a menu with everything else the sidebar has. */
function MobileNav({ links, moreLabel, actions }: MobileNavProps) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const bar = useRef<HTMLElement>(null);
  const { pathname } = useLocation();
  const rest = links.slice(4);
  const inRest = rest.some((l) => pathname === l.to);

  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: PointerEvent) => !bar.current?.contains(e.target as Node) && setOpen(false);
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      trigger.current?.focus();
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const item = "flex w-full items-center gap-3 rounded-2xl px-3 py-2.5 text-left text-sm font-semibold hover:bg-zinc-100 dark:hover:bg-zinc-800";
  const tab = (active: boolean) => `flex min-w-14 flex-col items-center gap-0.5 px-1 text-[11px] ${active ? "font-bold text-brand-fg" : "text-zinc-500"}`;
  return (
    <nav
      ref={bar}
      aria-label="Main"
      className="fixed bottom-0 left-0 right-0 z-30 flex justify-around border-t border-zinc-200 bg-white/95 py-2 dark:border-zinc-800 dark:bg-zinc-950/95 md:hidden"
    >
      {links.slice(0, 4).map((l) => (
        <NavLink key={l.to} to={l.to} end={l.end} className={({ isActive }) => tab(isActive)}>
          <l.icon size={18} />
          {l.label}
        </NavLink>
      ))}
      <button ref={trigger} type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)} className={tab(inRest || open)}>
        <Menu size={18} />
        {moreLabel}
      </button>
      <PopPanel
        open={open}
        trigger={trigger}
        className="absolute bottom-full right-3 mb-2 w-60 rounded-3xl border border-zinc-200 bg-white p-2 shadow-2xl dark:border-zinc-700 dark:bg-zinc-900"
      >
        {rest.map((l) => (
          <NavLink key={l.to} to={l.to} end={l.end} className={({ isActive }) => `${item} ${isActive ? "text-brand-fg" : ""}`}>
            <l.icon size={18} /> {l.label}
          </NavLink>
        ))}
        {actions.map((a) => (
          <button
            key={a.label}
            type="button"
            className={item}
            onClick={() => {
              setOpen(false);
              a.run();
            }}
          >
            <a.icon size={18} /> {a.label}
          </button>
        ))}
      </PopPanel>
    </nav>
  );
}
