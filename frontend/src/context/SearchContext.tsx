"use client";

import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import {
  SavedSearchHead,
  SearchItem,
  deleteSavedSearch,
  fetchRunningSearches,
  fetchSavedSearch,
  fetchSearchHistory,
  readLiveSearch,
  startStoreSearch,
  stopLiveSearch,
} from "@/lib/search";

export interface ShownSearch {
  query: string;
  searchId: string | null;
  fromSaved: boolean;
  startedAt?: string;
  status: "running" | "complete" | "stopped" | "failed";
  storesAsked?: number;
  /** How every store answered: status -> number of stores (products, no_matching_products, blocked, needs_javascript, no_search_page, timeout, error). */
  storeCounts?: Record<string, number>;
}

interface SearchContextType {
  shown: ShownSearch | null;
  items: SearchItem[];
  progress: { done: number; total: number } | null;
  running: boolean;
  /** Id of the search running on the server now (it may not be the one on screen). */
  liveId: string | null;
  /** Go back to the running search after looking at a saved one. */
  watchLive: () => void;
  error: string | null;
  /** A plain message about what happened (for example: the same words were searched a short while ago, so the saved result is shown). */
  notice: string | null;
  history: SavedSearchHead[];
  start: (query: string) => Promise<void>;
  stop: () => Promise<void>;
  openSaved: (id: string) => Promise<void>;
  removeSaved: (id: string) => Promise<void>;
  clearError: () => void;
}

const SearchContext = createContext<SearchContextType | null>(null);

export const useSearch = (): SearchContextType => {
  const ctx = useContext(SearchContext);
  if (!ctx) throw new Error("useSearch needs SearchProvider");
  return ctx;
};

const POLL_MS = 1000;

/**
 * Holds the running store search above every page, so going to the catalog (or anywhere else in the app) does not end it. The search itself runs on the
 * server; this reads what has arrived once a second, and picks a running search up again after a reload.
 */
export const SearchProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [shown, setShown] = useState<ShownSearch | null>(null);
  const [items, setItems] = useState<SearchItem[]>([]);
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [history, setHistory] = useState<SavedSearchHead[]>([]);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const liveRef = useRef<string | null>(null); // the search running on the server (it keeps running while a saved one is on screen)
  const viewRef = useRef<string | null>(null); // the running search whose results are on screen and being read
  const gen = useRef(0); // bumped whenever the reading changes hands, so a late answer of an older reading is ignored
  const pollFailed = useRef(false);
  const shownRef = useRef<ShownSearch | null>(null);
  const [liveId, setLiveId] = useState<string | null>(null);
  const liveQuery = useRef("");
  const cursor = useRef(0);
  const openSavedRef = useRef<(id: string) => Promise<void>>(async () => {});
  const pollRef = useRef<(id: string, query: string, g: number) => Promise<void>>(async () => {});

  useEffect(() => {
    shownRef.current = shown;
  }, [shown]);

  const loadHistory = useCallback(async () => {
    try {
      setHistory(await fetchSearchHistory());
    } catch {
      setHistory([]);
    }
  }, []);

  const finishFromSaved = useCallback(async (id: string, query: string) => {
    try {
      const s = await fetchSavedSearch(id);
      setItems(s.items);
      setShown({ query: s.query, searchId: s.search_id, fromSaved: false, startedAt: s.started_at, status: s.status, storesAsked: s.stores_asked, storeCounts: s.store_status_counts });
    } catch {
      setShown((p) => (p ? { ...p, status: "failed" } : { query, searchId: id, fromSaved: false, status: "failed" }));
    }
  }, []);

  const poll = useCallback(
    async (id: string, query: string, g: number) => {
      if (gen.current !== g) return;
      try {
        const r = await readLiveSearch(id, cursor.current);
        if (gen.current !== g) return;
        if (pollFailed.current) {
          pollFailed.current = false;
          setError(null);
        }
        if (r === null) {
          viewRef.current = null;
          liveRef.current = null;
          setLiveId(null);
          await finishFromSaved(id, query);
          void loadHistory();
          return;
        }
        if (r.items.length) setItems((prev) => [...prev, ...r.items]);
        cursor.current = r.next;
        setProgress((p) => (p && p.done === r.done && p.total === r.total ? p : { done: r.done, total: r.total }));      // an unchanged tick must not re-render the nav and the page
        setShown((p) => (p && p.searchId === id && JSON.stringify(p.storeCounts) !== JSON.stringify(r.store_status_counts) ? { ...p, storeCounts: r.store_status_counts } : p));
        if (r.status === "running") {
          timer.current = setTimeout(() => void pollRef.current(id, query, g), POLL_MS);
          return;
        }
        viewRef.current = null;
        liveRef.current = null;
        setLiveId(null);
        setShown((p) => (p ? { ...p, status: r.status, storesAsked: r.total } : p));
        void loadHistory();
      } catch (err) {
        if (gen.current !== g) return;
        // a failed read (backend busy or restarting) is retried; the search itself keeps running on the server
        pollFailed.current = true;
        setError(err instanceof Error ? err.message : "Could not read the search.");
        timer.current = setTimeout(() => void pollRef.current(id, query, g), POLL_MS * 3);
      }
    },
    [finishFromSaved, loadHistory],
  );

  useEffect(() => {
    pollRef.current = poll;
  }, [poll]);

  const attach = useCallback(
    (id: string, query: string, reset: boolean) => {
      if (timer.current) clearTimeout(timer.current);
      gen.current += 1;
      viewRef.current = id;
      liveRef.current = id;
      setLiveId(id);
      liveQuery.current = query;
      cursor.current = 0;
      if (reset) setItems([]);
      setShown({ query, searchId: id, fromSaved: false, status: "running" });
      void poll(id, query, gen.current);
    },
    [poll],
  );

  useEffect(() => {
    void loadHistory(); // eslint-disable-line react-hooks/set-state-in-effect -- loading the saved searches on mount
    void (async () => {
      const running = await fetchRunningSearches();
      if (running.length && !liveRef.current) attach(running[0].search_id, running[0].query, true);
    })();
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [loadHistory, attach]);

  const start = useCallback(
    async (query: string) => {
      const q = query.trim();
      if (q.length < 2 || liveRef.current) return;
      setError(null);
      setNotice(null);
      setProgress(null);
      try {
        const r = await startStoreSearch(q);
        if (r.reused) {
          // The same words were searched a short while ago: no store is asked again (it keeps the address from being blocked); the saved result is shown.
          await openSavedRef.current(r.search_id);
          setNotice(`You searched "${r.query}" a short while ago, so that result is shown and no store was asked again. The same words can be searched again after 6 hours.`);
          return;
        }
        attach(r.search_id, r.query, true);
      } catch (err) {
        setError(err instanceof Error ? err.message : "The search failed.");
      }
    },
    [attach],
  );

  const stop = useCallback(async () => {
    const id = liveRef.current;
    if (!id) return;
    await stopLiveSearch(id);
    // the next read of the search shows that it has ended; if nobody is reading it (a saved search is on screen) read it once now
    if (viewRef.current !== id) {
      const r = await readLiveSearch(id, 0).catch(() => undefined);
      if (r === null || (r && r.status !== "running")) {
        liveRef.current = null;
        setLiveId(null);
        void loadHistory();
      }
    }
  }, [loadHistory]);

  const openSaved = useCallback(async (id: string) => {
    setError(null);
    try {
      const s = await fetchSavedSearch(id);
      if (timer.current) clearTimeout(timer.current);
      gen.current += 1; // stops reading the running search for the screen; it keeps running on the server (liveRef stays) and "Back to the running search" reads it again
      viewRef.current = null;
      setItems(s.items);
      setShown({ query: s.query, searchId: s.search_id, fromSaved: true, startedAt: s.started_at, status: s.status, storesAsked: s.stores_asked, storeCounts: s.store_status_counts });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not open that search.");
    }
  }, []);

  useEffect(() => {
    openSavedRef.current = openSaved;
  }, [openSaved]);

  // While a saved search is on screen nobody reads the running one, so its progress (the count on the nav and the banner on the Search page) is read here
  // every 3 seconds. Nothing but the counts is fetched.
  useEffect(() => {
    const t = setInterval(async () => {
      const id = liveRef.current;
      if (!id || viewRef.current) return;
      try {
        const r = await readLiveSearch(id, 1_000_000);
        if (r === null || r.status !== "running") {
          liveRef.current = null;
          setLiveId(null);
          setProgress(null);
          void loadHistory();
          return;
        }
        setProgress((p) => (p && p.done === r.done && p.total === r.total ? p : { done: r.done, total: r.total }));
      } catch {
        /* the next tick tries again */
      }
    }, 3000);
    return () => clearInterval(t);
  }, [loadHistory]);

  const removeSaved = useCallback(
    async (id: string) => {
      try {
        await deleteSavedSearch(id);
        if (shownRef.current?.searchId === id && viewRef.current !== id) {
          setItems([]);
          setShown(null);
        }
        await loadHistory();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not delete that search.");
      }
    },
    [loadHistory],
  );

  const value = useMemo<SearchContextType>(
    () => ({
      shown,
      items,
      progress,
      running: liveId !== null,
      liveId,
      watchLive: () => {
        if (liveId) attach(liveId, liveQuery.current, true);
      },
      error,
      notice,
      history,
      start,
      stop,
      openSaved,
      removeSaved,
      clearError: () => {
        setError(null);
        setNotice(null);
      },
    }),
    [shown, items, progress, liveId, attach, error, notice, history, start, stop, openSaved, removeSaved],
  );

  return <SearchContext.Provider value={value}>{children}</SearchContext.Provider>;
};
