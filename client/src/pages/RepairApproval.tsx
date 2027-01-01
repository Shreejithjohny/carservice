import { useState } from "react";
import { useApi } from "../hooks/useApi";
import { amount } from "../utils/format";
import { api, ApiError } from "../services/api";
import { useToast } from "../hooks/useToast";
import { SubmitButton } from "../components/ui/SubmitButton";
import { Skeleton, Empty } from "../components/States";
import { ShieldAlert, Camera, Sparkles } from "lucide-react";
import { AICostEstimatorModal } from "../components/AICostEstimatorModal";
import type { Booking } from "../types";

// The stages in which the server accepts an answer (WORKSHOP_STATUSES in the backend)
const AT_WORKSHOP = new Set<string>(["Vehicle Picked Up", "In Service", "Inspection", "Repair Approval Required"]);

export function RepairApproval() {
  const { data: bookings, loading, reload } = useApi<Booking[]>("/api/bookings/");
  const { push } = useToast();

  // Every stage at the workshop: a request must stay visible when the mechanic moves the job to another one
  const activeBookings = (bookings || []).filter((b) => AT_WORKSHOP.has(b.status));

  if (loading) return <Skeleton className="h-96" />;

  return (
    <div className="space-y-6 max-w-3xl mx-auto">
      <div>
        <h1 className="text-2xl font-extrabold flex items-center gap-2">
          <ShieldAlert className="text-brand-fg" /> Additional Repair Approvals
        </h1>
        <p className="text-sm text-zinc-500">Inspect mechanic photo/video evidence and approve or decline additional repairs.</p>
      </div>

      {!activeBookings.length ? (
        <Empty title="No pending repair approvals" hint="If the mechanic finds extra work, it appears here with its full price. Nothing is done before you approve it." />
      ) : (
        <div className="space-y-6">
          {activeBookings.map((b) => (
            <BookingApprovalCard key={b.id || b._id || b.booking_reference} booking={b} onReload={reload} push={push} />
          ))}
        </div>
      )}
    </div>
  );
}

function BookingApprovalCard({ booking, onReload, push }: { booking: Booking; onReload: () => void; push: (t: any) => void }) {
  const bId = booking.id || booking._id || booking.booking_reference;
  const { data: trackingData, loading } = useApi<any>(`/api/bookings/${bId}/tracking/`);
  const [processing, setProcessing] = useState(false);
  const [selectedReqForAi, setSelectedReqForAi] = useState<any>(null);

  if (loading) return <Skeleton className="h-48" />;

  const repairRequests = trackingData?.repair_requests || [];
  const evidenceItems = trackingData?.evidence || [];

  async function handleApprove(reqId: number | string) {
    setProcessing(true);
    try {
      await api(`/api/repair-requests/${reqId}/approve/`, { method: "POST" });
      push({ title: "Additional repair approved successfully!" });
      onReload();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to approve repair";
      push({ title: msg, tone: "err" });
    } finally {
      setProcessing(false);
    }
  }

  async function handleReject(reqId: number | string) {
    setProcessing(true);
    try {
      await api(`/api/repair-requests/${reqId}/reject/`, { method: "POST" });
      push({ title: "Additional repair rejected" });
      onReload();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to reject repair";
      push({ title: msg, tone: "err" });
    } finally {
      setProcessing(false);
    }
  }

  return (
    <div className="glass rounded-3xl p-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-100 dark:border-zinc-800 pb-3">
        <div>
          <span className="text-xs font-mono font-bold text-brand-fg bg-brand/10 px-2.5 py-0.5 rounded-full">
            {booking.booking_reference || booking.booking_id}
          </span>
          <h3 className="text-lg font-extrabold mt-1">
            {booking.vehicle_details ? `${booking.vehicle_details.brand} ${booking.vehicle_details.model}` : "Vehicle"}
          </h3>
          <p className="text-xs text-zinc-500">Service: {booking.service_type_details?.name || booking.serviceType}</p>
        </div>
        <span className="rounded-full bg-brand/15 px-3 py-1 text-xs font-bold text-brand-fg">
          {booking.status}
        </span>
      </div>

      {/* Media Evidence Gallery */}
      {evidenceItems.length > 0 && (
        <div className="space-y-3">
          <h4 className="text-xs font-bold text-zinc-500 uppercase tracking-wider flex items-center gap-1.5">
            <Camera size={15} className="text-brand-fg" /> Photo & Video Inspection Evidence
          </h4>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {evidenceItems.map((item: any) => (
              <div key={item.id} className="rounded-2xl overflow-hidden border border-zinc-200/80 bg-black dark:border-zinc-800">
                {item.media_type === "VIDEO" ? (
                  <video aria-label={item.issue_title} src={item.file_url || item.file} controls className="w-full aspect-video object-cover" />
                ) : (
                  <img src={item.file_url || item.file} alt={item.issue_title} className="w-full aspect-video object-cover" />
                )}
                <div className="p-3 bg-white dark:bg-zinc-900 text-xs space-y-1">
                  <p className="font-bold">{item.issue_title}</p>
                  {item.description && <p className="text-zinc-500">{item.description}</p>}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Pending Repair Requests */}
      {!repairRequests.length ? (
        <p className="text-xs text-zinc-500 italic">No additional repair proposals for this booking.</p>
      ) : (
        <div className="space-y-3">
          <h4 className="text-xs font-bold text-zinc-500 uppercase tracking-wider">
            Additional Repair Proposals
          </h4>
          {repairRequests.map((req: any) => (
            <div key={req.id} className="rounded-2xl border border-zinc-200/80 p-4 dark:border-zinc-800 space-y-3 bg-zinc-50/60 dark:bg-zinc-900/60">
              <div className="flex justify-between items-start">
                <div>
                  <h5 className="font-extrabold text-base">{req.issue_title}</h5>
                  <p className="text-xs text-zinc-600 dark:text-zinc-400 mt-1">{req.description}</p>
                </div>
              </div>

              {/* Everything that approving adds to the bill, not only the part */}
              <dl className="space-y-1 rounded-xl bg-white p-3 text-xs dark:bg-zinc-950">
                <BillLine label="Parts and repair" value={req.additional_cost || req.estimated_cost || 0} />
                {Number(req.bill?.labor_cost) > 0 && <BillLine label={`Labour (${Number(req.estimated_extra_hours)} h)`} value={req.bill.labor_cost} />}
                <BillLine label="GST" value={req.bill?.tax ?? 0} />
                <div className="flex justify-between border-t border-zinc-200 pt-1 text-base font-black dark:border-zinc-800">
                  <dt>Added to your bill</dt>
                  <dd className="text-brand-fg">₹{amount(req.bill?.total_cost ?? 0)}</dd>
                </div>
              </dl>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-zinc-200/60 dark:border-zinc-800 text-xs">
                <div className="flex items-center gap-3">
                  <span className="text-zinc-500">
                    Mechanic: <strong>{req.mechanic_name || "Assigned Mechanic"}</strong>
                  </span>
                  <button
                    type="button"
                    onClick={() => setSelectedReqForAi(req)}
                    className="flex items-center gap-1 text-[11px] font-bold text-brand-fg hover:underline"
                  >
                    <Sparkles className="h-3 w-3" /> Check Estimate
                  </button>
                </div>

                {req.status === "PENDING" ? (
                  <div className="flex gap-2">
                    <button
                      disabled={processing}
                      onClick={() => handleReject(req.id)}
                      className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-1.5 font-bold text-red-600 hover:bg-red-100 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-400 disabled:opacity-50"
                    >
                      Reject
                    </button>
                    <SubmitButton type="button" busy={processing} onClick={() => void handleApprove(req.id)} className="rounded-xl px-3.5 py-1.5 text-xs">
                      Approve Repair
                    </SubmitButton>
                  </div>
                ) : (
                  <span className={`font-bold px-3 py-1 rounded-full ${req.status === "APPROVED" ? "bg-emerald-100 text-emerald-700" : "bg-red-100 text-red-700"}`}>
                    {req.status}
                  </span>
                )}
              </div>
            </div>
          ))}

          {selectedReqForAi && (
            <AICostEstimatorModal
              vehicleId={booking.vehicle || booking.vehicle_details?.id}
              initialIssue={selectedReqForAi.description || selectedReqForAi.issue_title}
              onClose={() => setSelectedReqForAi(null)}
            />
          )}
        </div>
      )}
    </div>
  );
}

function BillLine({ label, value }: Readonly<{ label: string; value: number | string }>) {
  return (
    <div className="flex justify-between text-zinc-600 dark:text-zinc-400">
      <dt>{label}</dt>
      <dd>₹{amount(value)}</dd>
    </div>
  );
}
