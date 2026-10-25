"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Clock } from "lucide-react";
import { API_BASE, getAuthHeaders } from "@/lib/api";

const OPTIONS: { id: string; label: string; hours: number | null }[] = [
  { id: "manual", label: "Manual only", hours: null },
  { id: "2", label: "Every 2 hours", hours: 2 },
  { id: "6", label: "Every 6 hours", hours: 6 },
  { id: "12", label: "Every 12 hours", hours: 12 },
  { id: "24", label: "Every 24 hours", hours: 24 },
];

/** How often PriceHound re-checks tracked listings by itself. Never more often than every 2 hours; "Manual only" leaves it to the Refresh buttons. */
export function SchedulerSetting() {
  const [mode, setMode] = useState<"auto" | "manual">("auto");
  const [hours, setHours] = useState<number>(6);
  const [loaded, setLoaded] = useState(false);
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/integrations/scheduler/status`, { headers: getAuthHeaders(), cache: "no-store" });
      if (!res.ok) return;
      const d = await res.json();
      setMode(d.mode === "manual" ? "manual" : "auto");
      if (d.global_interval_hours) setHours(d.global_interval_hours);
      setLoaded(true);
    } catch {
      /* offline: the controls stay disabled */
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const choose = async (id: string) => {
    const opt = OPTIONS.find((o) => o.id === id);
    if (!opt) return;
    setMessage("");
    try {
      const res = await fetch(`${API_BASE}/integrations/scheduler/interval`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...getAuthHeaders() },
        body: JSON.stringify(opt.hours === null ? { mode: "manual" } : { interval_hours: opt.hours }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(typeof body.detail === "string" ? body.detail : "Could not save.");
      }
      await load();
      setMessage("Saved.");
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Could not save.");
    }
  };

  const current = mode === "manual" ? "manual" : String(hours);
  return (
    <div className="bg-black/30 p-5 rounded-2xl border border-white/5 space-y-3">
      <div className="text-xs font-bold text-white flex items-center gap-2">
        <Clock className="w-4 h-4 text-accent" />
        <span>Automatic price checks</span>
      </div>
      <p className="text-[11px] text-zinc-400 leading-relaxed">
        How often tracked listings are re-read without you asking. A listing is never checked more often than every 2 hours, and stores that keep failing or blocking are checked less often than this.
        Manual only means nothing is read until you press a Refresh button.
      </p>
      <div role="radiogroup" aria-label="Automatic check interval" className="flex flex-wrap gap-2">
        {OPTIONS.map((o) => (
          <button
            key={o.id}
            type="button"
            role="radio"
            aria-checked={current === o.id}
            disabled={!loaded}
            onClick={() => void choose(o.id)}
            className={`px-3.5 py-1.5 rounded-full text-xs font-semibold border transition ${current === o.id ? "bg-white text-black border-white" : "border-white/10 text-zinc-300 hover:bg-white/5"} disabled:opacity-50`}
          >
            {o.label}
          </button>
        ))}
      </div>
      {message && <p className="text-[11px] font-mono text-zinc-400">{message}</p>}
    </div>
  );
}
