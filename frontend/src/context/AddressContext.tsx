"use client";

import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { SavedAddress, fetchAddresses } from "@/lib/api";

interface AddressContextType {
  addresses: SavedAddress[];
  /** The address the person is shopping for right now (the default one until they pick another). */
  active: SavedAddress | null;
  setActiveId: (id: number | null) => void;
  reload: () => Promise<void>;
  loaded: boolean;
}

const AddressContext = createContext<AddressContextType>({ addresses: [], active: null, setActiveId: () => {}, reload: async () => {}, loaded: false });

const KEY = "pricehound_active_address";

export const AddressProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [addresses, setAddresses] = useState<SavedAddress[]>([]);
  const [activeId, setActiveIdState] = useState<number | null>(null);
  const [loaded, setLoaded] = useState(false);

  const reload = useCallback(async () => {
    try {
      setAddresses(await fetchAddresses());
    } catch {
      setAddresses([]); // not signed in / backend down: the pages simply show no saved addresses
    } finally {
      setLoaded(true);
    }
  }, []);

  useEffect(() => {
    try {
      const saved = localStorage.getItem(KEY);
      if (saved) setActiveIdState(Number(saved) || null); // eslint-disable-line react-hooks/set-state-in-effect -- reading the saved choice on mount
    } catch {
      /* storage blocked */
    }
    void reload();
  }, [reload]);

  const setActiveId = useCallback((id: number | null) => {
    setActiveIdState(id);
    try {
      if (id) localStorage.setItem(KEY, String(id));
      else localStorage.removeItem(KEY);
    } catch {
      /* storage blocked */
    }
  }, []);

  const value = useMemo<AddressContextType>(() => {
    const active = addresses.find((a) => a.id === activeId) ?? addresses.find((a) => a.is_default) ?? addresses[0] ?? null;
    return { addresses, active, setActiveId, reload, loaded };
  }, [addresses, activeId, setActiveId, reload, loaded]);

  return <AddressContext.Provider value={value}>{children}</AddressContext.Provider>;
};

export const useAddresses = () => useContext(AddressContext);
