import { useEffect, useState, type PointerEvent, type ReactNode } from "react";
import { motion, useMotionValue, useReducedMotion, useSpring } from "framer-motion";

const PULL = 0.22;
const MAX_PX = 10;

/** Pulls its button a few pixels towards the mouse. Does nothing on touch screens or with reduced motion. */
export function Magnetic({ children, className = "inline-block" }: Readonly<{ children: ReactNode; className?: string }>) {
  const reduced = useReducedMotion();
  const [mouse, setMouse] = useState(false);
  const x = useSpring(useMotionValue(0), { stiffness: 260, damping: 18, mass: 0.4 });
  const y = useSpring(useMotionValue(0), { stiffness: 260, damping: 18, mass: 0.4 });

  useEffect(() => setMouse(window.matchMedia("(hover: hover) and (pointer: fine)").matches), []);

  if (!mouse || reduced) return <div className={className}>{children}</div>;

  const pull = (distance: number) => Math.max(-MAX_PX, Math.min(MAX_PX, distance * PULL));
  function onPointerMove(e: PointerEvent<HTMLDivElement>) {
    const box = e.currentTarget.getBoundingClientRect(); // this outer box doesn't move, only the inner one
    x.set(pull(e.clientX - box.left - box.width / 2));
    y.set(pull(e.clientY - box.top - box.height / 2));
  }
  function letGo() {
    x.set(0);
    y.set(0);
  }
  return (
    <div className={className} onPointerMove={onPointerMove} onPointerLeave={letGo}>
      <motion.div style={{ x, y }}>{children}</motion.div>
    </div>
  );
}
