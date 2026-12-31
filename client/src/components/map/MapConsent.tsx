import { MapPinned } from "lucide-react";
import { allow } from "../../consent";

/** Stands where a map would be until the visitor allows the map provider to be contacted. */
export function MapConsent({ className = "" }: Readonly<{ className?: string }>) {
  return (
    <div className={`flex flex-col items-center justify-center gap-3 bg-zinc-100 p-6 text-center dark:bg-zinc-800/60 ${className}`}>
      <MapPinned aria-hidden className="text-brand-fg" />
      <p className="max-w-xs text-xs text-zinc-600 dark:text-zinc-300">
        The map comes from another company. It sees your IP address and the area you look at, not your name.
      </p>
      <button type="button" onClick={() => allow("maps")} className="rounded-2xl bg-brand px-5 py-2.5 text-sm font-bold text-white hover:bg-brand-hover">
        Show the map
      </button>
    </div>
  );
}
