/** Under a long list: says that only part of it is shown, and loads the next part. */
export function LoadMore({ more, shown }: Readonly<{ more: { total: number | null; loading: boolean; loadMore: () => void } | null; shown: number }>) {
  if (!more) return null;
  return (
    <div className="flex flex-wrap items-center justify-center gap-3 text-xs text-zinc-500">
      <span>
        {shown} of {more.total ?? "many"} records loaded, newest first.
      </span>
      <button
        type="button"
        disabled={more.loading}
        onClick={more.loadMore}
        className="rounded-xl border border-zinc-200 bg-white px-3 py-1.5 font-semibold text-zinc-700 disabled:opacity-50 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300"
      >
        {more.loading ? "Loading..." : "Load more"}
      </button>
    </div>
  );
}
