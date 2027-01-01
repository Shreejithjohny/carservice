import { useState, type ReactNode } from "react";
import { useApi } from "../hooks/useApi";
import { Modal } from "../components/ui/Modal";
import { SubmitButton } from "../components/ui/SubmitButton";
import { LoadMore } from "../components/LoadMore";
import { api, ApiError } from "../services/api";
import { useToast } from "../hooks/useToast";
import { useAuth } from "../hooks/useAuth";
import { useGpsSharing, type GpsStatus } from "../hooks/useGpsSharing";
import { SimulateDrive } from "../components/SimulateDrive";
import { Skeleton, Empty } from "../components/States";
import { CarFront, Navigation, KeyRound, CheckCircle2, ShieldCheck, ExternalLink, Truck } from "lucide-react";
import { ConditionCapture } from "../components/ConditionCapture";
import { PlateScanner } from "../components/PlateScanner";
import type { Booking } from "../types";

// Matches the backend: drivers act only during the pickup stage of their assigned jobs.
const PICKUP_STAGE = ["Confirmed", "Pickup Scheduled", "Driver Assigned", "En Route for Pickup", "Arrived at Pickup"];
// Stages where the driver's phone shares GPS with the customer.
const GPS_STAGE = [...PICKUP_STAGE, "Vehicle Picked Up", "Out for Delivery"];

type OtpKind = "handover" | "delivery";

export function DriverDashboard() {
  const { data: pickups, loading, reload, more } = useApi<Booking[]>("/api/driver/pickups/");
  const { push } = useToast();

  const [otpModalBooking, setOtpModalBooking] = useState<Booking | null>(null);
  const [otpKind, setOtpKind] = useState<OtpKind>("handover");
  const [otpInput, setOtpInput] = useState("");
  // Test code returned by the backend only when OTP_BYPASS (demo mode) is on
  const [demoCode, setDemoCode] = useState<string | null>(null);
  const [verifyingOtp, setVerifyingOtp] = useState(false);
  const { demoMode } = useAuth();
  // Jobs whose GPS is shared: at a stage where the customer tracks the car
  const gpsJobIds = (pickups ?? []).filter((b) => GPS_STAGE.includes(b.status)).map((b) => String(b.id || b._id || b.booking_reference));
  const gps = useGpsSharing(gpsJobIds);
  const [simulating, setSimulating] = useState<Record<string, boolean>>({});

  async function handleStatusUpdate(booking: Booking, newStatus: string) {
    const bId = booking.id || booking._id || booking.booking_reference;
    try {
      await api(`/api/driver/pickups/${bId}/status/`, {
        method: "POST",
        body: JSON.stringify({ status: newStatus }),
      });
      push({ title: `Status updated to ${newStatus}` });
      reload();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to update status";
      push({ title: msg, tone: "err" });
    }
  }

  async function handleRequestOtp(booking: Booking, kind: OtpKind) {
    const bId = booking.id || booking._id || booking.booking_reference;
    try {
      const res = await api<{ message?: string; bypass_code?: string }>(
        `/api/driver/pickups/${bId}/${kind}-otp/request/`,
        { method: "POST" }
      );
      push({ title: `${kind === "handover" ? "Handover" : "Delivery"} OTP sent to the customer's app. Ask them for the 6-digit code.` });
      setOtpKind(kind);
      setOtpModalBooking(booking);
      setOtpInput("");
      setDemoCode(res.bypass_code ?? null);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to request OTP";
      push({ title: msg, tone: "err" });
    }
  }

  async function handleVerifyOtp(code: string = otpInput) {
    if (!otpModalBooking || !code.trim()) return;
    const bId = otpModalBooking.id || otpModalBooking._id || otpModalBooking.booking_reference;

    setVerifyingOtp(true);
    try {
      await api(`/api/driver/pickups/${bId}/${otpKind}-otp/verify/`, {
        method: "POST",
        body: JSON.stringify({ otp_code: code.trim() }),
      });
      push({
        title: otpKind === "handover" ? "Vehicle handover OTP verified! Status: Vehicle Picked Up" : "Delivery verified! Car handed back and booking completed.",
      });
      setOtpModalBooking(null);
      setOtpInput("");
      reload();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Invalid handover OTP code";
      push({ title: msg, tone: "err" });
    } finally {
      setVerifyingOtp(false);
    }
  }

  function toggleGps(bookingId: string) {
    if (gps.isSharing(bookingId)) {
      gps.stop(bookingId);
      push({ title: "Live location sharing stopped" });
    } else {
      gps.start(bookingId);
      push({ title: "Sharing your live location with the customer" });
    }
  }

  if (loading) return <Skeleton className="h-96" />;
  if (!pickups?.length) return <Empty title="No assigned pickups" hint="You currently have no pending vehicle pickup jobs." />;

  return (
    <div className="space-y-6 max-w-2xl mx-auto">
      <div>
        <h1 className="text-2xl font-extrabold flex items-center gap-2">
          <CarFront className="text-brand-fg" /> Driver / Valet Pickup Portal
        </h1>
        <p className="text-sm text-zinc-500">Manage vehicle pickups, customer handovers, and GPS route updates.</p>
      </div>

      {/* Handover OTP Modal */}
      {otpModalBooking && (
        <Modal labelledBy="otp-title" onClose={() => setOtpModalBooking(null)} className="w-full max-w-md rounded-3xl bg-white p-6 dark:bg-zinc-900">
          <div className="space-y-4 text-center">
            <ShieldCheck size={48} className="mx-auto text-emerald-500 dark:text-emerald-400" />
            <h2 id="otp-title" className="text-xl font-extrabold">{otpKind === "handover" ? "Vehicle Handover Verification" : "Return Delivery Verification"}</h2>
            <p className="text-xs text-zinc-500">
              Ask customer <strong>{otpModalBooking.customer_name || "Customer"}</strong> for their 6-digit {otpKind} OTP code.
            </p>

            <input
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              aria-label="6-digit code"
              maxLength={6}
              className="w-full rounded-2xl border border-zinc-200 px-4 py-3 text-center font-mono text-3xl font-extrabold tracking-[0.4em] dark:border-zinc-700 dark:bg-zinc-900"
              placeholder="000000"
              value={otpInput}
              onChange={(e) => setOtpInput(e.target.value)}
              autoFocus
            />

            <div className="grid grid-cols-2 gap-3 pt-2">
              <button
                onClick={() => setOtpModalBooking(null)}
                className="w-full rounded-2xl border border-zinc-200 py-3 text-xs font-bold dark:border-zinc-700"
              >
                Cancel
              </button>
              <SubmitButton type="button" busy={verifyingOtp} busyLabel={verifyLabel(true, otpKind)} onClick={() => void handleVerifyOtp()} className="w-full rounded-2xl py-3 text-xs">
                {verifyLabel(false, otpKind)}
              </SubmitButton>
            </div>

            {demoCode && (
              <button
                type="button"
                onClick={() => handleVerifyOtp(demoCode)}
                className="w-full rounded-xl bg-zinc-100 dark:bg-zinc-800 py-2 text-[11px] font-bold text-zinc-600 dark:text-zinc-300 hover:bg-emerald-500 hover:text-white transition"
              >
                Demo mode: use test code {demoCode}
              </button>
            )}
          </div>
        </Modal>
      )}

      {/* Pickups List */}
      <div className="space-y-4">
        {pickups.map((b) => {
          const bId = b.id || b._id || b.booking_reference;
          const jobId = String(bId);
          const gpsToggle = (
            <GpsPanel
              booking={b}
              sharing={gps.isSharing(jobId)}
              status={gps.status}
              lastSentAt={gps.lastSentAt}
              screenKeptOn={gps.screenKeptOn}
              simulating={!!simulating[jobId]}
              demoMode={demoMode}
              onToggle={() => toggleGps(jobId)}
              onSimulatingChange={(running) => {
                setSimulating((prev) => ({ ...prev, [jobId]: running }));
                // Pretend positions and the phone's real GPS would fight over the map
                if (running && gps.isSharing(jobId)) gps.stop(jobId);
              }}
            />
          );

          return (
            <article key={bId} aria-label={`Job ${b.booking_reference || b.booking_id}`} className="glass rounded-3xl p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-100 dark:border-zinc-800 pb-3">
                <div>
                  <span className="text-xs font-mono font-bold text-brand-fg bg-brand/10 px-2.5 py-0.5 rounded-full">
                    {b.booking_reference || b.booking_id}
                  </span>
                  <h3 className="text-xl font-extrabold mt-1">
                    {b.vehicle_details ? `${b.vehicle_details.brand} ${b.vehicle_details.model}` : "Vehicle"}
                  </h3>
                  <p className="text-xs text-zinc-500 font-medium">
                    Reg: <strong>{b.vehicle_details?.registration_number || b.vehicle_details?.registration || "N/A"}</strong>
                  </p>
                </div>

                <div className="text-right">
                  <span className="rounded-full bg-brand/15 px-3 py-1 text-xs font-bold text-brand-fg">
                    {b.status}
                  </span>
                  {b.handover_otp_verified && (
                    <span className="block mt-1 text-[11px] font-bold text-emerald-600 dark:text-emerald-400 flex items-center justify-end gap-1">
                      <CheckCircle2 size={12} /> Handover Verified
                    </span>
                  )}
                </div>
              </div>

              {/* Customer & Location Box */}
              <div className="rounded-2xl bg-zinc-100/70 p-4 dark:bg-zinc-800/70 space-y-2 text-xs">
                <div className="flex justify-between items-center">
                  <span className="text-zinc-500 font-bold">Customer</span>
                  <span className="font-semibold">{b.customer_name || b.customer_email || "Customer"}</span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-zinc-500 font-bold">Phone</span>
                  <a href={`tel:${b.customer_phone}`} className="font-bold text-blue-600 dark:text-blue-400 underline">
                    {b.customer_phone || "Call Customer"}
                  </a>
                </div>
                <div className="pt-1">
                  <span className="text-zinc-500 font-bold block mb-0.5">Pickup Address</span>
                  <p className="font-medium text-zinc-700 dark:text-zinc-300">{b.pickup_address || b.address || "Address shared"}</p>
                </div>
                {b.pickup_latitude && b.pickup_longitude && (
                  <div className="pt-1 flex items-center justify-between">
                    <span className="text-zinc-500 font-bold">Map Coordinates</span>
                    <a
                      href={`https://www.google.com/maps/search/?api=1&query=${b.pickup_latitude},${b.pickup_longitude}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="flex items-center gap-1 font-bold text-brand-fg underline"
                    >
                      <ExternalLink size={13} /> Open Google Maps
                    </a>
                  </div>
                )}
              </div>

              <JobActions
                booking={b}
                bookingId={bId}
                gpsPanel={gpsToggle}
                onVerified={reload}
                onStatus={(status) => void handleStatusUpdate(b, status)}
                onOtp={(kind) => void handleRequestOtp(b, kind)}
              />
            </article>
          );
        })}
      </div>

      <LoadMore more={more} shown={pickups.length} />
    </div>
  );
}

function verifyLabel(verifying: boolean, kind: OtpKind) {
  if (verifying) return "Verifying...";
  return kind === "handover" ? "Verify & Pick Up" : "Verify & Hand Back";
}

function idleMessage(booking: Booking) {
  if (booking.status === "Completed") return "Car delivered back to the customer — job complete.";
  if (booking.handover_otp_verified) return "Vehicle handed over — pickup complete. You will be notified when it is ready to deliver back.";
  return `No driver actions while the booking is "${booking.status}".`;
}

/** What the driver can do on a job at its current stage. */
function JobActions({
  booking,
  bookingId,
  gpsPanel,
  onVerified,
  onStatus,
  onOtp,
}: Readonly<{
  booking: Booking;
  bookingId: string | number;
  gpsPanel: ReactNode;
  onVerified: () => void;
  onStatus: (status: string) => void;
  onOtp: (kind: OtpKind) => void;
}>) {
  if (PICKUP_STAGE.includes(booking.status)) {
    return (
      <>
        {gpsPanel}

        <PlateScanner bookingId={bookingId} verified={booking.plate_verified} onVerified={onVerified} />

        <ConditionCapture bookingId={bookingId} stage="PICKUP" />

        {/* Workflow Step Actions */}
        <div className="space-y-2 pt-2 border-t border-zinc-100 dark:border-zinc-800">
          <span className="text-[11px] font-bold text-zinc-400 uppercase tracking-wider block mb-1">
            Pickup Workflow Stage Controls
          </span>

          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs">
            <button
              onClick={() => onStatus("En Route for Pickup")}
              className="rounded-xl border border-blue-200 bg-blue-50 py-2 font-bold text-blue-700 hover:bg-blue-100 dark:border-blue-900/40 dark:bg-blue-950/30 dark:text-blue-400"
            >
              En Route
            </button>

            <button
              onClick={() => onStatus("Arrived at Pickup")}
              className="rounded-xl border border-amber-200 bg-amber-50 py-2 font-bold text-amber-700 hover:bg-amber-100 dark:border-amber-900/40 dark:bg-amber-950/30 dark:text-amber-400"
            >
              Arrived at Location
            </button>

            <button
              onClick={() => onOtp("handover")}
              className="col-span-2 sm:col-span-1 flex items-center justify-center gap-1 rounded-xl bg-brand py-2 font-bold text-white hover:bg-brand-hover"
            >
              <KeyRound size={14} /> Handover OTP
            </button>
          </div>
        </div>
      </>
    );
  }
  if (booking.status === "Ready for Delivery") {
    return (
      <button
        onClick={() => onStatus("Out for Delivery")}
        className="w-full flex items-center justify-center gap-2 rounded-2xl bg-blue-600 py-3 text-sm font-bold text-white hover:bg-blue-700"
      >
        <Truck size={16} /> Start Return Delivery
      </button>
    );
  }
  if (booking.status === "Out for Delivery") {
    return (
      <>
        {gpsPanel}
        <ConditionCapture bookingId={bookingId} stage="DELIVERY" />
        <button
          onClick={() => onOtp("delivery")}
          className="w-full flex items-center justify-center gap-2 rounded-2xl bg-brand py-3 text-sm font-bold text-white hover:bg-brand-hover"
        >
          <KeyRound size={16} /> Hand Back Car (Delivery OTP)
        </button>
      </>
    );
  }
  return (
    <>
      {booking.status === "Vehicle Picked Up" && gpsPanel}
      <p className="rounded-2xl bg-zinc-100 p-3 text-xs text-zinc-500 dark:bg-zinc-800/60">{idleMessage(booking)}</p>
    </>
  );
}

/** Live GPS sharing for one job, plus the demo drive simulator in demo mode. */
function GpsPanel({
  booking,
  sharing,
  status,
  lastSentAt,
  screenKeptOn,
  simulating,
  demoMode,
  onToggle,
  onSimulatingChange,
}: Readonly<{
  booking: Booking;
  sharing: boolean;
  status: GpsStatus;
  lastSentAt: number | null;
  screenKeptOn: boolean;
  simulating: boolean;
  demoMode: boolean;
  onToggle: () => void;
  onSimulatingChange: (running: boolean) => void;
}>) {
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-3 rounded-2xl border border-zinc-200 p-3 text-xs dark:border-zinc-700">
        <div className="flex items-center gap-2">
          <Navigation size={16} className={sharing && status === "live" ? "text-emerald-500 dark:text-emerald-400 animate-pulse" : "text-zinc-400"} />
          <div>
            <span className="font-bold block">Live GPS Location Sharing</span>
            <GpsStatusLine status={sharing ? status : "off"} lastSentAt={lastSentAt} screenKeptOn={screenKeptOn} />
          </div>
        </div>
        <button
          type="button"
          disabled={simulating}
          onClick={onToggle}
          className={`shrink-0 rounded-xl px-3 py-1.5 font-bold transition disabled:opacity-50 ${
            sharing ? "bg-emerald-600 text-white" : "bg-zinc-200 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300"
          }`}
        >
          {sharing ? "Stop sharing" : "Enable GPS"}
        </button>
      </div>
      {demoMode && <SimulateDrive booking={booking} onRunningChange={onSimulatingChange} />}
    </div>
  );
}

const GPS_MESSAGES: Record<GpsStatus, { text: string; tone: "muted" | "ok" | "warn" }> = {
  off: { text: "Not sharing. Turn on when you start driving.", tone: "muted" },
  starting: { text: "Getting a GPS fix…", tone: "muted" },
  live: { text: "Customer can see you live", tone: "ok" },
  denied: { text: "Location permission is blocked. Allow location for this site in the browser's settings, then press Stop sharing and Enable GPS again.", tone: "warn" },
  "no-fix": { text: "No GPS signal right now. Move to open sky; it keeps trying.", tone: "warn" },
  offline: { text: "Can't reach the server. Retrying every 10 seconds.", tone: "warn" },
  insecure: { text: "Browsers only allow GPS on https:// or localhost. Open the app through an https:// address.", tone: "warn" },
  unsupported: { text: "This browser can't share its location.", tone: "warn" },
};

function GpsStatusLine({ status, lastSentAt, screenKeptOn }: Readonly<{ status: GpsStatus; lastSentAt: number | null; screenKeptOn: boolean }>) {
  const { text, tone } = GPS_MESSAGES[status];
  const color = { muted: "text-zinc-500", ok: "text-emerald-600 dark:text-emerald-400", warn: "text-amber-700 dark:text-amber-400" }[tone];
  return (
    <output className={`block text-[11px] ${color}`}>
      {text}
      {status === "live" && lastSentAt && ` · last sent ${new Date(lastSentAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}`}
      {status === "live" && (screenKeptOn ? " · screen kept on" : " · keep this page open and the screen on")}
    </output>
  );
}
