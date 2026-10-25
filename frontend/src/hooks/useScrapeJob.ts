"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { JobEvent, JobKind, ScrapeJob, cancelJob, fetchJob, fetchProductJobs, startProductJob } from "@/lib/api";

const POLL_MS = 1000;
const RECENT_MS = 15 * 60 * 1000; // a job that finished while the page was closed is still reported for this long

export interface UseScrapeJob {
  job: ScrapeJob | null;
  events: JobEvent[];
  running: boolean;
  /** true when the job finished while this page was not watching it (the person left and came back) */
  finishedWhileAway: boolean;
  error: string | null;
  start: () => Promise<void>;
  cancel: () => Promise<void>;
  dismiss: () => void;
}

/**
 * One background job of one product. On mount it asks the server for the product's running job and re-attaches to it, so leaving the page and coming
 * back shows the same progress; while it runs it polls for the events after the last one it has seen.
 */
export function useScrapeJob(productId: number, kind: JobKind, onChange?: (event: JobEvent, job: ScrapeJob) => void): UseScrapeJob {
  const [job, setJob] = useState<ScrapeJob | null>(null);
  const [events, setEvents] = useState<JobEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [finishedWhileAway, setFinishedWhileAway] = useState(false);
  const jobId = useRef<string | null>(null);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const cursor = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const onChangeRef = useRef(onChange);
  useEffect(() => {
    onChangeRef.current = onChange;
  });

  const stopPolling = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  };

  // The polling step lives in a ref so it can schedule itself again without referring to its own declaration.
  const pollRef = useRef<() => void>(() => {});
  useEffect(() => {
    pollRef.current = async () => {
      const id = jobId.current;
      if (!id || !mounted.current) return;
      try {
        const next = await fetchJob(id, cursor.current);
        if (!mounted.current) return;
        cursor.current = next.last_seq;
        if (next.events.length) {
          setEvents((prev) => [...prev, ...next.events]);
          next.events.forEach((e) => onChangeRef.current?.(e, next));
        }
        setJob(next);
        if (next.status === "running") timer.current = setTimeout(() => pollRef.current(), POLL_MS);
      } catch (e) {
        if (!mounted.current) return;
        // the backend restarted (job gone) or is unreachable: stop quietly, the page shows the stores as they are stored
        const message = e instanceof Error ? e.message : "Lost contact with the job";
        setError(message);
        jobId.current = null;
        setJob((prev) => (prev && prev.status === "running" ? ({ ...prev, status: "failed", error: `Lost contact with the job (${message}). If the backend restarted, press the button again.`, finished_at: new Date().toISOString() } as ScrapeJob) : prev));
      }
    };
  });

  const attach = useCallback(
    (found: ScrapeJob, fromStart: boolean) => {
      stopPolling();
      jobId.current = found.id;
      cursor.current = fromStart ? 0 : found.last_seq;
      setEvents(fromStart ? [] : found.events);
      setJob(found);
      timer.current = setTimeout(() => pollRef.current(), fromStart ? 0 : POLL_MS);
    },
    [],
  );

  // Coming back to the page: pick up a running job, or show how the last one ended if it finished recently.
  useEffect(() => {
    let cancelled = false;
    fetchProductJobs(productId)
      .then(({ running, latest }) => {
        if (cancelled) return;
        const mine = running.find((j) => j.kind === kind);
        if (mine) {
          attach(mine, true);
          return;
        }
        const last = latest[kind];
        if (last?.finished_at && Date.now() - Date.parse(last.finished_at) < RECENT_MS) {
          jobId.current = null;
          setJob(last);
          setEvents(last.events);
          setFinishedWhileAway(true);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
      stopPolling();
    };
  }, [productId, kind, attach]);

  const start = useCallback(async () => {
    setError(null);
    setFinishedWhileAway(false);
    // Show the progress panel at once: the server's answer can take a moment, and a button that seems to do nothing gets pressed twice.
    setEvents([]);
    setJob({ id: "pending", product_id: productId, kind, status: "running", started_at: new Date().toISOString(), finished_at: null, events: [], last_seq: 0, result: null, error: null } as ScrapeJob);
    try {
      attach(await startProductJob(productId, kind), true);
    } catch (e) {
      setJob(null);
      setError(e instanceof Error ? e.message : "Could not start");
    }
  }, [productId, kind, attach]);

  const cancel = useCallback(async () => {
    if (jobId.current) {
      try {
        await cancelJob(jobId.current);
      } catch {
        /* the job is gone (backend restarted): the page below shows it as stopped */
      }
    } else {
      setJob((prev) => (prev && prev.status === "running" ? ({ ...prev, status: "cancelled", finished_at: new Date().toISOString() } as ScrapeJob) : prev));
    }
    stopPolling();
    timer.current = setTimeout(() => pollRef.current(), 300);
  }, []);

  const dismiss = useCallback(() => {
    stopPolling();
    jobId.current = null;
    setJob(null);
    setEvents([]);
    setFinishedWhileAway(false);
  }, []);

  return { job, events, running: job?.status === "running", finishedWhileAway, error, start, cancel, dismiss };
}
