import { motion } from "framer-motion";

type Props = Readonly<{ checked: boolean; onChange: (on: boolean) => void; label: string; hint?: string; disabled?: boolean }>;

/** An on/off setting. The thumb squashes while it slides; the colour is a second layer that fades in. */
export function Switch({ checked, onChange, label, hint, disabled }: Props) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className="flex w-full items-center justify-between gap-4 rounded-2xl py-2 text-left disabled:opacity-60"
    >
      <span>
        <span className="block text-sm font-bold">{label}</span>
        {hint && <span className="block text-xs text-zinc-500">{hint}</span>}
      </span>
      <span aria-hidden className="relative h-7 w-12 shrink-0 overflow-hidden rounded-full bg-zinc-600">
        <motion.span className="absolute inset-0 rounded-full bg-brand" initial={false} animate={{ opacity: checked ? 1 : 0 }} transition={{ duration: 0.18 }} />
        <motion.span
          className="absolute left-1 top-1 h-5 w-5 rounded-full bg-white"
          initial={false}
          animate={{ x: checked ? 20 : 0, scaleX: [1, 1.35, 1], scaleY: [1, 0.82, 1] }}
          transition={{ x: { type: "spring", stiffness: 520, damping: 34 }, default: { duration: 0.26, ease: "easeOut" } }}
        />
      </span>
    </button>
  );
}
