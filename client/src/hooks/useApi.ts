import { useCallback, useEffect, useRef, useState } from "react";
import { apiPage } from "../services/api";

/**
 * Loads data from the API. Long lists arrive in pages: `more` is set when the server has further
 * records, and is what <LoadMore> needs. A reload fetches the pages that were already open again.
 */
export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [total, setTotal] = useState<number | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [request, setRequest] = useState({ pages: 1 });
  const shownPath = useRef(path);

  useEffect(() => {
    if (!path) {
      setLoading(false);
      setData(null);
      return;
    }
    const pages = shownPath.current === path ? request.pages : 1;
    shownPath.current = path;
    let live = true;
    setLoading(true);
    loadPages<T>(path, pages)
      .then((result) => {
        if (!live) return;
        setData(result.data);
        setTotal(result.total);
        setHasMore(result.hasMore);
        setError(null);
      })
      .catch((e: Error) => live && setError(e.message))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
  }, [path, request]);

  const reload = useCallback(() => setRequest((r) => ({ ...r })), []);
  const loadMore = useCallback(() => setRequest((r) => ({ pages: r.pages + 1 })), []);
  return { data, error, loading, reload, more: hasMore ? { total, loading, loadMore } : null };
}

async function loadPages<T>(path: string, pages: number) {
  const first = await apiPage<T>(path);
  if (!Array.isArray(first.data)) return { data: first.data, total: null, hasMore: false };
  // A record can move to the next page while the pages load, so keep each one once
  const rows = new Map<unknown, unknown>();
  const add = (list: unknown[]) => list.forEach((row) => rows.set((row as { id?: unknown } | null)?.id ?? row, row));
  add(first.data);
  let next = first.nextPage;
  for (let n = 1; n < pages && next; n++) {
    const page = await apiPage<unknown[]>(`${path}${path.includes("?") ? "&" : "?"}page=${next}`);
    add(page.data);
    next = page.nextPage;
  }
  return { data: [...rows.values()] as T, total: first.total, hasMore: next !== null };
}
