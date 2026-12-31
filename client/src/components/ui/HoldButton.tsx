import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

type Props = Readonly<{
  onConfirm: () => void;
  children: ReactNode;
  /** Needed when the button shows only an icon. */
  label?: string;
  holdMs?: number;
  disabled?: boolean;
  className?: string;
  /** Colour of the progress that fills the button. */
  fillClassName?: string;
  /** Icon buttons have no room for "Press again to confirm": it is then shown above them. */
  compact?: boolean;
}>;

const SECOND_PRESS_AFTER_MS = 600; // a quick double-click must not count as "press again"
const ARMED_FOR_MS = 4000;

/**
 * For actions that can't be undone: hold it (mouse, touch, Space or Enter) until it has filled up.
 * Holding is hard or impossible for some people and with screen readers, so pressing it twice, with a
 * short pause, works as well.
 */
export function HoldButton({ onConfirm, children, label, holdMs = 1200, disabled, className = "", fillClassName = "bg-red-600/25", compact }: Props) {
  const [holding, setHolding] = useState(false);
  const [armed, setArmed] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const disarm = useRef<ReturnType<typeof setTimeout>>(undefined);
  const armedAt = useRef(0);
  const confirmed = useRef(false); // the hold is complete: the click that follows on release is not a new press

  useEffect(
    () => () => {
      clearTimeout(timer.current);
      clearTimeout(disarm.current);
    },
    [],
  );

  function confirm() {
    release();
    setArmed(false);
    armedAt.current = 0;
    onConfirm();
  }

  function press() {
    if (disabled) return;
    confirmed.current = false;
    setHolding(true);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      confirmed.current = true;
      confirm();
    }, holdMs);
  }

  function release() {
    clearTimeout(timer.current);
    setHolding(false);
  }

  function shortPress() {
    if (confirmed.current) {
      confirmed.current = false;
      return;
    }
    const waited = Date.now() - armedAt.current;
    if (armedAt.current && waited > SECOND_PRESS_AFTER_MS && waited < ARMED_FOR_MS) return confirm();
    armedAt.current = Date.now();
    setArmed(true);
    clearTimeout(disarm.current);
    disarm.current = setTimeout(() => {
      setArmed(false);
      armedAt.current = 0;
    }, ARMED_FOR_MS);
  }

  const isKey = (key: string) => key === " " || key === "Enter";
  const again = "Hold, or press again to confirm";
  return (
    <button
      type="button"
      disabled={disabled}
      aria-label={label && !armed ? label : undefined}
      title={label}
      className={`relative touch-manipulation select-none ${compact ? "" : "overflow-hidden"} ${className}`}
      onPointerDown={(e) => e.button === 0 && press()}
      onPointerUp={release}
      onPointerLeave={release}
      onPointerCancel={release}
      onContextMenu={(e) => holding && e.preventDefault()} // a long touch would open the browser's menu
      onClick={shortPress}
      onBlur={release}
      onKeyDown={(e) => {
        if (!isKey(e.key)) return;
        e.preventDefault();
        if (!e.repeat) press();
      }}
      onKeyUp={(e) => {
        if (!isKey(e.key)) return;
        e.preventDefault();
        if (!holding && !confirmed.current) return;
        release();
        shortPress();
      }}
    >
      <span aria-hidden className={`hold-fill absolute inset-0 rounded-[inherit] ${fillClassName}`} data-holding={holding} style={{ "--hold": `${holdMs}ms` } as CSSProperties} />
      {armed && compact ? (
        <>
          <span aria-hidden className="relative">{children}</span>
          <span className="absolute bottom-full right-0 z-10 mb-1 w-max rounded-lg bg-zinc-900 px-2 py-1 text-[11px] font-semibold text-white">{again}</span>
        </>
      ) : (
        <span className="relative flex items-center justify-center gap-2">{armed ? again : children}</span>
      )}
      <span role="status" className="sr-only">{armed ? again : ""}</span>
    </button>
  );
}
