import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Logo } from "../components/Logo";
import { SiteFooter } from "../components/SiteFooter";
import { SubmitButton } from "../components/ui/SubmitButton";
import { api, ApiError } from "../services/api";

/** Where the link in every service reminder leads: one press, no sign-in. */
export function Unsubscribe() {
  const { token = "" } = useParams();
  const [state, setState] = useState<"ask" | "busy" | "done">("ask");
  const [error, setError] = useState("");

  async function turnOff() {
    setState("busy");
    setError("");
    try {
      await api("/api/reminders/unsubscribe/", { method: "POST", body: JSON.stringify({ token }) });
      setState("done");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
      setState("ask");
    }
  }

  return (
    <div className="min-h-dvh bg-canvas px-4 py-10 dark:bg-canvas-dark dark:text-white">
      <div className="mx-auto max-w-md">
        <Link to="/" aria-label="DoorStep home"><Logo /></Link>
        <main id="main" className="glass mt-6 space-y-4 rounded-3xl p-6">
          <h1 className="text-2xl font-extrabold">Service reminders</h1>
          <p className="text-sm text-zinc-500">
            {state === "done"
              ? "Service reminders are off. You can turn them on again on your account page."
              : "Stop the messages that tell you when your car is due for a service? Messages about your own bookings and invoices still arrive."}
          </p>
          {error && <p role="alert" className="text-sm font-semibold text-red-600 dark:text-red-400">{error}</p>}
          <SubmitButton type="button" onClick={() => void turnOff()} busy={state === "busy"} done={state === "done"} doneLabel="Turned off">
            Turn off reminders
          </SubmitButton>
        </main>
        <SiteFooter className="mt-6 text-zinc-500" />
      </div>
    </div>
  );
}
