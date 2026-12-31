import { useEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { motion } from "framer-motion";

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), video[controls], [tabindex]:not([tabindex="-1"])';

// Open dialogs, the newest last: only that one answers Escape and keeps the Tab key inside
const open: HTMLElement[] = [];

type Props = Readonly<{
  /** The id of the dialog's heading, or a label when it has none. */
  labelledBy?: string;
  label?: string;
  onClose: () => void;
  className?: string;
  children: ReactNode;
}>;

/**
 * Every dialog of the site. Keyboard and screen reader users stay inside it until it closes; Escape
 * closes it and the focus goes back to where it was. Drawn at the end of the page, because a dialog
 * inside a .glass card would be positioned inside that card.
 */
export function Modal({ labelledBy, label, onClose, className = "", children }: Props) {
  const panel = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  close.current = onClose;

  useEffect(() => {
    const el = panel.current;
    if (!el) return;
    const before = document.activeElement as HTMLElement | null;
    open.push(el);
    document.body.style.overflow = "hidden";
    if (!el.contains(document.activeElement)) (el.querySelector<HTMLElement>("[data-autofocus]") ?? el).focus();

    function onKeyDown(e: KeyboardEvent) {
      if (!el || open.at(-1) !== el) return;
      if (e.key === "Escape" && !e.defaultPrevented) {
        e.preventDefault();
        close.current();
      } else if (e.key === "Tab") {
        const items = [...el.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((i) => i.getClientRects().length > 0);
        if (!items.length) return e.preventDefault();
        const at = items.indexOf(document.activeElement as HTMLElement);
        const leaving = e.shiftKey ? at <= 0 : at === -1 || at === items.length - 1;
        if (leaving) {
          e.preventDefault();
          items[e.shiftKey ? items.length - 1 : 0].focus();
        }
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      open.splice(open.indexOf(el), 1);
      if (!open.length) document.body.style.overflow = "";
      before?.focus?.();
    };
  }, []);

  return createPortal(
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.15 }}
      className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/60 p-4 text-zinc-900 dark:text-zinc-100"
      // React passes events on to the parent component even from here: a form in a dialog must not submit the page's form
      onSubmit={(e) => e.stopPropagation()}
    >
      <motion.div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        aria-label={label}
        tabIndex={-1}
        initial={{ scale: 0.96, y: 8 }}
        animate={{ scale: 1, y: 0 }}
        transition={{ type: "spring", stiffness: 420, damping: 32 }}
        className={`m-auto outline-none ${className}`}
      >
        {children}
      </motion.div>
    </motion.div>,
    document.body,
  );
}
