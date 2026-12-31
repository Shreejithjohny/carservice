import { motion } from "framer-motion";

/**
 * The background of the chosen tab. Render it inside the active tab only, with the same `group` for all
 * tabs of one control: it then glides from the old tab to the new one. The tab needs "relative isolate".
 */
export function TapPill({ group, className = "rounded-2xl bg-brand" }: Readonly<{ group: string; className?: string }>) {
  return <motion.span aria-hidden layoutId={`pill-${group}`} transition={{ type: "spring", stiffness: 480, damping: 38 }} className={`absolute inset-0 -z-10 ${className}`} />;
}
