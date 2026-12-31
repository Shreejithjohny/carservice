import { useParams, Link } from "react-router-dom";
import { ShieldCheck, ShieldX } from "lucide-react";
import { useApi } from "../hooks/useApi";
import { Skeleton } from "../components/States";
import { Logo } from "../components/Logo";

interface Verification {
  valid: boolean;
  invoice_number: string;
  issued_at: string;
  service_center: string | null;
  vehicle: string;
  grand_total: string;
  payment_status: string;
  invoice_status: string;
}

/** Public page opened by scanning the QR code printed on an invoice PDF. */
export function VerifyInvoice() {
  const { token = "" } = useParams();
  const { data, error, loading } = useApi<Verification>(`/api/invoices/verify/${encodeURIComponent(token)}/`);
  const valid = !error && data?.valid === true;

  return (
    <div className="min-h-dvh bg-canvas px-4 py-12 text-zinc-900 dark:bg-canvas-dark dark:text-zinc-100">
      <main id="main" data-handoff className="glass relative mx-auto max-w-md space-y-5 rounded-3xl p-8">
        <div className="flex flex-col items-center gap-2 text-center text-xl font-extrabold">
          <Logo size={40} />
          <p>Invoice check</p>
        </div>
        {loading && <Skeleton className="h-40" />}
        {!loading && !valid && (
          <div className="space-y-2 text-center">
            <ShieldX size={56} className="mx-auto text-red-600 dark:text-red-400" />
            <h1 className="text-xl font-bold">Not a valid DoorStep invoice</h1>
            <p className="text-sm text-zinc-500">This code does not match any invoice we issued. The document may have been altered.</p>
          </div>
        )}
        {!loading && valid && data && (
          <div className="space-y-4">
            <div className="space-y-2 text-center">
              <ShieldCheck size={56} className="mx-auto text-emerald-500 dark:text-emerald-400" />
              <h1 className="text-xl font-bold">Genuine invoice</h1>
            </div>
            <dl className="divide-y divide-zinc-200 rounded-2xl border border-zinc-200 text-sm dark:divide-zinc-800 dark:border-zinc-800">
              {[
                ["Invoice", data.invoice_number],
                ["Issued", new Date(data.issued_at).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })],
                ["Service center", data.service_center || "—"],
                ["Vehicle", data.vehicle],
                ["Amount", `₹${Number(data.grand_total).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`],
                ["Payment", data.payment_status === "PAID" ? "Paid" : "Not paid yet"],
              ].map(([k, v]) => (
                <div key={k} className="flex justify-between gap-4 px-4 py-2.5">
                  <dt className="text-zinc-500">{k}</dt>
                  <dd className={`font-semibold text-right ${k === "Payment" && data.payment_status !== "PAID" ? "text-amber-600 dark:text-amber-400" : ""}`}>{v}</dd>
                </div>
              ))}
            </dl>
            {data.invoice_status === "CANCELLED" && (
              <p className="rounded-xl bg-red-50 p-3 text-center text-sm font-semibold text-red-600 dark:text-red-400 dark:bg-red-950/30">This invoice has been cancelled.</p>
            )}
          </div>
        )}
        <Link to="/" className="block text-center text-sm font-semibold text-brand-fg">
          Go to DoorStep
        </Link>
      </main>
    </div>
  );
}
