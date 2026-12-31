import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { Check, ChevronDown, Search } from "lucide-react";
import { PopPanel } from "./ui/PopPanel";

interface Option {
  id: number | string;
  name: string;
  sublabel?: string;
}

interface SearchableSelectProps {
  label: string;
  placeholder?: string;
  options: Option[];
  value?: number | string;
  onChange: (id: number | string, option: Option | null) => void;
  disabled?: boolean;
  loading?: boolean;
  emptyText?: string;
}

/** A select with a search field. Works with the arrow keys, Enter and Escape as well. */
export function SearchableSelect({
  label,
  placeholder = "Select...",
  options,
  value,
  onChange,
  disabled = false,
  loading = false,
  emptyText = "No options found",
}: SearchableSelectProps) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [active, setActive] = useState(0);
  const container = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);

  const selected = options.find((o) => String(o.id) === String(value));
  const wanted = search.toLowerCase();
  const found = options.filter((o) => o.name.toLowerCase().includes(wanted) || o.sublabel?.toLowerCase().includes(wanted));
  const shown = open && !disabled;

  useEffect(() => {
    if (!shown) return;
    const onPointerDown = (e: PointerEvent) => !container.current?.contains(e.target as Node) && setOpen(false);
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [shown]);

  useEffect(() => {
    if (shown) list.current?.querySelector('[data-active="true"]')?.scrollIntoView({ block: "nearest" });
  }, [shown, active]);

  function toggle() {
    setSearch("");
    setActive(Math.max(0, options.findIndex((o) => String(o.id) === String(value))));
    setOpen(!open);
  }

  function close() {
    setOpen(false);
    trigger.current?.focus();
  }

  function choose(option: Option) {
    onChange(option.id, option);
    close();
  }

  function onKeyDown(e: KeyboardEvent) {
    if (!shown) return;
    if (e.key === "Escape") {
      e.preventDefault(); // closes only this list, not the dialog around it
      close();
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (found.length) setActive((i) => (i + (e.key === "ArrowDown" ? 1 : -1) + found.length) % found.length);
    } else if (e.key === "Enter") {
      e.preventDefault(); // don't submit the form
      if (found[active]) choose(found[active]);
    } else if (e.key === "Tab") {
      setOpen(false);
    }
  }

  return (
    <div className="relative space-y-1" ref={container} onKeyDown={onKeyDown}>
      <span id={`${id}-label`} className="block text-xs font-semibold uppercase tracking-wider text-zinc-500">{label}</span>

      <button
        ref={trigger}
        id={`${id}-trigger`}
        type="button"
        disabled={disabled || loading}
        onClick={toggle}
        aria-haspopup="listbox"
        aria-expanded={shown}
        aria-labelledby={`${id}-label ${id}-trigger`}
        className={`flex w-full items-center justify-between rounded-2xl border border-zinc-200 bg-white px-4 py-3 text-left text-sm dark:border-zinc-700 dark:bg-zinc-900 ${
          disabled ? "cursor-not-allowed bg-zinc-100 opacity-50 dark:bg-zinc-800" : "hover:border-zinc-300 dark:hover:border-zinc-600"
        } ${shown ? "ring-2 ring-brand" : ""}`}
      >
        <span className={selected ? "font-semibold text-zinc-900 dark:text-zinc-100" : "text-zinc-500"}>
          {loading ? "Loading..." : (selected?.name ?? placeholder)}
        </span>
        <ChevronDown aria-hidden size={18} className={`text-zinc-400 transition-transform ${shown ? "rotate-180" : ""}`} />
      </button>

      <PopPanel
        open={shown}
        trigger={trigger}
        className="absolute left-0 right-0 top-full z-50 mt-1 max-h-60 overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-xl dark:border-zinc-700 dark:bg-zinc-900"
      >
        <div className="border-b border-zinc-200 p-2 dark:border-zinc-800">
          <div className="flex items-center gap-2 rounded-xl bg-zinc-100 px-3 py-1.5 dark:bg-zinc-800">
            <Search aria-hidden size={14} className="shrink-0 text-zinc-400" />
            <input
              autoFocus
              role="combobox"
              aria-label={`Search: ${label}`}
              aria-expanded
              aria-autocomplete="list"
              aria-controls={`${id}-list`}
              aria-activedescendant={found[active] ? `${id}-${found[active].id}` : undefined}
              className="w-full bg-transparent text-xs text-zinc-900 outline-none dark:text-zinc-100"
              placeholder="Search..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setActive(0);
              }}
            />
          </div>
        </div>

        {found.length === 0 && <p role="status" className="p-3 text-center text-xs text-zinc-500">{emptyText}</p>}
        <div ref={list} id={`${id}-list`} role="listbox" aria-label={label} className="max-h-44 overflow-y-auto p-1">
          {found.map((option, i) => {
            const isSelected = option === selected;
            return (
              <button
                key={option.id}
                type="button"
                tabIndex={-1} // the arrow keys and Enter work from the search field
                id={`${id}-${option.id}`}
                role="option"
                aria-selected={isSelected}
                data-active={i === active}
                onPointerMove={() => i !== active && setActive(i)}
                onClick={() => choose(option)}
                className={`flex w-full items-center justify-between rounded-xl px-3 py-2 text-left text-xs font-medium ${
                  isSelected ? "bg-brand font-bold text-white" : "text-zinc-800 dark:text-zinc-200"
                } ${i === active ? (isSelected ? "ring-2 ring-inset ring-white/70" : "bg-zinc-100 dark:bg-zinc-800") : ""}`}
              >
                <span>
                  {option.name}
                  {option.sublabel && <span className={`ml-2 text-[11px] ${isSelected ? "text-white" : "text-zinc-500"}`}>· {option.sublabel}</span>}
                </span>
                {isSelected && <Check aria-hidden size={14} />}
              </button>
            );
          })}
        </div>
      </PopPanel>
    </div>
  );
}
