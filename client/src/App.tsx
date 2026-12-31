import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { Landing } from "./pages/Landing";
import { Guard } from "./layouts/Guard";
import { AppShell } from "./layouts/AppShell";
import { Skeleton } from "./components/States";
import { CookieBanner } from "./components/CookieBanner";
import { PageTitle } from "./components/PageTitle";

// Each page is downloaded when it is first opened, so the first visit stays small
const Login = lazy(() => import("./pages/Login").then((m) => ({ default: m.Login })));
const Register = lazy(() => import("./pages/Register").then((m) => ({ default: m.Register })));
const Dashboard = lazy(() => import("./pages/Dashboard").then((m) => ({ default: m.Dashboard })));
const Vehicles = lazy(() => import("./pages/Vehicles").then((m) => ({ default: m.Vehicles })));
const Book = lazy(() => import("./pages/Book").then((m) => ({ default: m.Book })));
const History = lazy(() => import("./pages/Track").then((m) => ({ default: m.History })));
const Track = lazy(() => import("./pages/Track").then((m) => ({ default: m.Track })));
const Estimate = lazy(() => import("./pages/Estimate").then((m) => ({ default: m.Estimate })));
const Health = lazy(() => import("./pages/Health").then((m) => ({ default: m.Health })));
const RepairApproval = lazy(() => import("./pages/RepairApproval").then((m) => ({ default: m.RepairApproval })));
const Notifications = lazy(() => import("./pages/Notifications").then((m) => ({ default: m.Notifications })));
const AdminHome = lazy(() => import("./pages/Admin").then((m) => ({ default: m.AdminHome })));
const AdminCatalog = lazy(() => import("./pages/AdminCatalog").then((m) => ({ default: m.AdminCatalog })));
const ServiceCenterDashboard = lazy(() => import("./pages/ServiceCenterDashboard").then((m) => ({ default: m.ServiceCenterDashboard })));
const DriverDashboard = lazy(() => import("./pages/DriverDashboard").then((m) => ({ default: m.DriverDashboard })));
const MechanicDashboard = lazy(() => import("./pages/MechanicDashboard").then((m) => ({ default: m.MechanicDashboard })));
const Invoices = lazy(() => import("./pages/Invoices").then((m) => ({ default: m.Invoices })));
const VerifyInvoice = lazy(() => import("./pages/VerifyInvoice").then((m) => ({ default: m.VerifyInvoice })));
const Analytics = lazy(() => import("./pages/Analytics").then((m) => ({ default: m.Analytics })));
const Staff = lazy(() => import("./pages/Staff").then((m) => ({ default: m.Staff })));
const ForgotPassword = lazy(() => import("./pages/ForgotPassword").then((m) => ({ default: m.ForgotPassword })));
const Account = lazy(() => import("./pages/Account").then((m) => ({ default: m.Account })));
const Unsubscribe = lazy(() => import("./pages/Unsubscribe").then((m) => ({ default: m.Unsubscribe })));
const Legal = lazy(() => import("./pages/Legal").then((m) => ({ default: m.Legal })));

function Fade({ children }: Readonly<{ children: ReactNode }>) {
  const loc = useLocation();
  return (
    <AnimatePresence mode="wait">
      <motion.div key={loc.pathname} data-handoff className="relative" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }}>
        <Suspense fallback={<Skeleton className="h-64" />}>{children}</Suspense>
      </motion.div>
    </AnimatePresence>
  );
}

// Old manager pages and the admin page each now lives at. Only these fixed targets are ever used,
// so nothing from the address bar is passed on into the redirect.
const OLD_MANAGER_PAGES: Record<string, string> = {
  bookings: "/admin/bookings",
  analytics: "/admin/analytics",
  staff: "/admin/staff",
  invoices: "/admin/invoices",
};

function OldManagerLink() {
  const { pathname } = useLocation();
  const page = pathname.split("/")[2] ?? "";
  return <Navigate to={OLD_MANAGER_PAGES[page] ?? "/admin/bookings"} replace />;
}

export function App() {
  return (
    <Suspense fallback={<Skeleton className="m-6 h-64" />}>
      <a href="#main" className="sr-only z-[90] rounded-2xl bg-brand px-4 py-2 font-bold text-white focus:not-sr-only focus:fixed focus:left-3 focus:top-3">
        Skip to content
      </a>
      <PageTitle />
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/login/:slug" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/verify/:token" element={<VerifyInvoice />} />
        <Route path="/privacy" element={<Legal page="privacy" />} />
        <Route path="/terms" element={<Legal page="terms" />} />
        <Route path="/refunds" element={<Legal page="refunds" />} />
        <Route path="/contact" element={<Legal page="contact" />} />
        <Route path="/cookies" element={<Legal page="cookies" />} />
        <Route path="/unsubscribe/:token" element={<Unsubscribe />} />

        {/* Protected Customer Routes */}
        <Route element={<Guard roles={["customer"]} />}>
          <Route path="/app" element={<AppShell />}>
            <Route index element={<Fade><Dashboard /></Fade>} />
            <Route path="vehicles" element={<Fade><Vehicles /></Fade>} />
            <Route path="book" element={<Fade><Book /></Fade>} />
            <Route path="track" element={<Fade><Track /></Fade>} />
            <Route path="history" element={<Fade><History /></Fade>} />
            <Route path="estimate" element={<Fade><Estimate /></Fade>} />
            <Route path="health" element={<Fade><Health /></Fade>} />
            <Route path="approvals" element={<Fade><RepairApproval /></Fade>} />
            <Route path="notifications" element={<Fade><Notifications /></Fade>} />
            <Route path="account" element={<Fade><Account /></Fade>} />
            <Route path="invoices" element={<Fade><Invoices /></Fade>} />
          </Route>
        </Route>

        {/* Protected Admin Routes */}
        <Route element={<Guard roles={["admin"]} />}>
          <Route path="/admin" element={<AppShell />}>
            <Route index element={<Fade><AdminHome /></Fade>} />
            <Route path="catalog" element={<Fade><AdminCatalog /></Fade>} />
            <Route path="analytics" element={<Fade><Analytics /></Fade>} />
            <Route path="staff" element={<Fade><Staff /></Fade>} />
            <Route path="bookings" element={<Fade><ServiceCenterDashboard /></Fade>} />
            <Route path="invoices" element={<Fade><Invoices /></Fade>} />
          </Route>
        </Route>

        {/* Protected Valet/Driver Routes */}
        <Route element={<Guard roles={["driver"]} />}>
          <Route path="/driver" element={<AppShell />}>
            <Route index element={<Fade><DriverDashboard /></Fade>} />
          </Route>
        </Route>

        {/* Protected Mechanic Routes */}
        <Route element={<Guard roles={["mechanic"]} />}>
          <Route path="/mechanic" element={<AppShell />}>
            <Route index element={<Fade><MechanicDashboard /></Fade>} />
          </Route>
        </Route>

        {/* The manager area was merged into the admin area; old bookmarks land on the matching admin page */}
        <Route path="/service-center/*" element={<OldManagerLink />} />
        <Route path="/login/manager" element={<Navigate to="/login/admin" replace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <CookieBanner />
    </Suspense>
  );
}
