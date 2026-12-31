import { useLayoutEffect, useRef } from "react";

const FADE_MS = 250;

/**
 * The grey placeholder shown while something loads. When the content takes its place, a copy of the
 * placeholder stays on top for a moment and fades away, so one melts into the other. The copy lies over
 * the page (in the nearest [data-handoff] box), so the content is in its final place from the start.
 */
export function Skeleton({ className = "" }: { className?: string }) {
  const box = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const el = box.current;
    return () => {
      // Runs just before React takes the element out of the page
      const layer = el?.closest<HTMLElement>("[data-handoff]");
      if (!el || !layer || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      const from = el.getBoundingClientRect();
      const base = layer.getBoundingClientRect();
      const ghost = el.cloneNode(false) as HTMLElement;
      ghost.setAttribute("aria-hidden", "true");
      Object.assign(ghost.style, {
        position: "absolute", margin: "0", pointerEvents: "none", zIndex: "1", animation: "none",
        left: `${from.left - base.left}px`, top: `${from.top - base.top}px`, width: `${from.width}px`, height: `${from.height}px`,
      });
      layer.append(ghost);
      const fade = ghost.animate([{ opacity: 1 }, { opacity: 0 }], { duration: FADE_MS, easing: "ease-out" });
      fade.onfinish = fade.oncancel = () => ghost.remove();
    };
  }, []);

  return (
    <div ref={box} className={`animate-pulse rounded-2xl bg-zinc-200/80 dark:bg-zinc-800 ${className}`}>
      <span role="status" className="sr-only">Loading</span>
    </div>
  );
}

export function Empty({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="glass rounded-3xl p-10 text-center text-zinc-500">
      <p className="font-semibold text-zinc-800 dark:text-zinc-200">{title}</p>
      {hint && <p className="mt-1 text-sm">{hint}</p>}
    </div>
  );
}
