"use client";

import React, { useState } from "react";
import { Search, Sparkles } from "lucide-react";

interface SearchBarProps {
  onSearch: (query: string, live: boolean) => void;
  initialValue?: string;
  placeholder?: string;
}

export const SearchBar: React.FC<SearchBarProps> = ({
  onSearch,
  initialValue = "",
  placeholder = "Search across Amazon, Walmart, Best Buy, Flipkart, Target, Costco...",
}) => {
  const [query, setQuery] = useState(initialValue);
  const [liveSearch, setLiveSearch] = useState(false);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (query.trim()) {
      onSearch(query.trim(), liveSearch);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="w-full">
      <div className="relative flex flex-col sm:flex-row items-stretch sm:items-center gap-2 bg-surface p-2 rounded-2xl border border-surfaceBorder shadow-2xl focus-within:border-primary-500/50 transition-colors">
        <div className="flex items-center flex-1 px-3">
          <Search className="w-5 h-5 text-zinc-400 mr-3 shrink-0" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={placeholder}
            className="w-full bg-transparent text-white placeholder-zinc-500 text-sm md:text-base focus:outline-none"
          />
        </div>

        <div className="flex items-center justify-between sm:justify-end gap-2 pt-2 sm:pt-0 border-t sm:border-t-0 border-surfaceBorder/60 px-2 sm:px-0">
          <label className="flex items-center gap-1.5 text-xs text-zinc-400 cursor-pointer select-none hover:text-zinc-300">
            <input
              type="checkbox"
              checked={liveSearch}
              onChange={(e) => setLiveSearch(e.target.checked)}
              className="rounded bg-zinc-900 border-zinc-700 text-primary-500 focus:ring-0 focus:ring-offset-0"
            />
            <Sparkles className="w-3.5 h-3.5 text-emerald-400" />
            <span>Live Cascade Query</span>
          </label>

          <button
            type="submit"
            className="px-5 py-2.5 rounded-xl bg-primary-500 hover:bg-primary-600 text-background font-bold text-sm transition-transform active:scale-95 shadow-lg shadow-primary-500/10 shrink-0"
          >
            Search
          </button>
        </div>
      </div>
    </form>
  );
};
