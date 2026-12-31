import type { ReactNode } from "react";
import { Check } from "lucide-react";

type Props = Readonly<{
  children: ReactNode;
  busy?: boolean;
  /** Shows a tick; the button stays switched off. */
  done?: boolean;
  busyLabel?: string;
  doneLabel?: string;
  disabled?: boolean;
  className?: string;
  type?: "submit" | "button";
  onClick?: () => void;
}>;

/**
 * Turns into a progress bar while its request runs and into a tick when it worked. It can't be pressed
 * again in the meantime. All three labels share one cell, so the button never changes its size.
 */
export function SubmitButton({ children, busy = false, done = false, busyLabel = "Please wait...", doneLabel = "Done", disabled, className = "", type = "submit", onClick }: Props) {
  const showing = done ? "done" : busy ? "busy" : "label";
  const layer = (name: typeof showing) => ({
    "aria-hidden": showing !== name,
    className: `col-start-1 row-start-1 flex items-center justify-center gap-2 transition-[opacity,transform] duration-200 ${
      showing === name ? "opacity-100" : name === "label" ? "-translate-y-2 opacity-0" : "translate-y-2 opacity-0"
    }`,
  });
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled || busy || done}
      aria-busy={busy}
      className={`relative overflow-hidden bg-brand font-semibold text-white hover:bg-brand-hover ${disabled && !busy && !done ? "opacity-50" : ""} ${className || "w-full rounded-2xl py-3 text-sm"}`}
    >
      <span aria-hidden className={`absolute inset-x-0 bottom-0 h-1 overflow-hidden transition-opacity duration-200 ${busy && !done ? "opacity-100" : "opacity-0"}`}>
        <span className={`block h-full w-1/3 rounded-full bg-white/80 ${busy && !done ? "progress-slide" : ""}`} />
      </span>
      <span className="grid">
        <span {...layer("label")}>{children}</span>
        <span {...layer("busy")}>{busyLabel}</span>
        <span {...layer("done")}><Check size={18} /> {doneLabel}</span>
      </span>
    </button>
  );
}
