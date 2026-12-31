import { useLayoutEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { AnimatePresence, motion } from "framer-motion";

type Props = Readonly<{ open: boolean; trigger: RefObject<HTMLElement | null>; className?: string; children: ReactNode }>;

/** A menu that grows out of the exact spot of the button that opened it (and shrinks back into it). */
export function PopPanel(props: Props) {
  return <AnimatePresence>{props.open && <Panel key="panel" {...props} />}</AnimatePresence>;
}

function Panel({ trigger, className = "", children }: Props) {
  const panel = useRef<HTMLDivElement>(null);
  const [origin, setOrigin] = useState("50% 50%");

  useLayoutEffect(() => {
    const el = panel.current;
    const from = trigger.current?.getBoundingClientRect();
    if (!el || !from) return;
    // The panel is already drawn scaled down around its middle, so work from the middle and the full size
    const box = el.getBoundingClientRect();
    const left = box.left + box.width / 2 - el.offsetWidth / 2;
    const top = box.top + box.height / 2 - el.offsetHeight / 2;
    setOrigin(`${from.left + from.width / 2 - left}px ${from.top + from.height / 2 - top}px`);
  }, [trigger]);

  return (
    <motion.div
      ref={panel}
      initial={{ opacity: 0, scale: 0.9 }}
      animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, scale: 0.94, transition: { duration: 0.12 } }}
      transition={{ type: "spring", stiffness: 520, damping: 36 }}
      style={{ transformOrigin: origin }}
      className={className}
    >
      {children}
    </motion.div>
  );
}
