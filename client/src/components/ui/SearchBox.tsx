import { Search } from "lucide-react";

type Props = Readonly<{ label: string; placeholder: string; value: string; onChange: (value: string) => void }>;

/**
 * A search field that looks compact and widens on focus. Nothing around it moves: it always takes its
 * full width, and only its right half (a separate layer) slides out.
 */
export function SearchBox({ label, placeholder, value, onChange }: Props) {
  const half = "absolute inset-y-0 left-0 w-3/5 rounded-2xl bg-zinc-200/80 dark:bg-zinc-800";
  return (
    <div className="group relative w-full max-w-xl" data-filled={value !== ""}>
      <span aria-hidden className={half} />
      <span
        aria-hidden
        className={`${half} transition-transform duration-300 ease-out group-focus-within:translate-x-2/3 group-data-[filled=true]:translate-x-2/3`}
      />
      <span aria-hidden className="absolute inset-0 rounded-2xl opacity-0 ring-2 ring-brand transition-opacity duration-300 group-focus-within:opacity-100" />
      <Search aria-hidden size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-zinc-600 dark:text-zinc-400" />
      <input
        type="search"
        aria-label={label}
        className="relative w-full bg-transparent py-2.5 pl-10 pr-4 text-sm text-zinc-900 outline-none placeholder:text-zinc-600 dark:text-zinc-100 dark:placeholder:text-zinc-400"
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}
