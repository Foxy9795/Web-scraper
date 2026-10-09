"use client";

import React, { createContext, useContext, useState, useEffect, useCallback } from "react";
import { API_BASE } from "@/lib/api";

export interface UserProfile {
  id?: number;
  email: string;
  full_name?: string | null;
  is_active?: boolean;
  is_admin?: boolean;
  preferred_currency?: string;
}

interface AuthContextType {
  token: string | null;
  user: UserProfile | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  isAuthModalOpen: boolean;
  authModalMode: "login" | "register";
  openAuthModal: (mode?: "login" | "register") => void;
  closeAuthModal: () => void;
  login: (email: string, password: string) => Promise<{ ok: boolean; error?: string }>;
  register: (
    email: string,
    password: string,
    fullName?: string,
    preferredCurrency?: string
  ) => Promise<{ ok: boolean; error?: string }>;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType>({
  token: null,
  user: null,
  isAuthenticated: false,
  isLoading: true,
  isAuthModalOpen: false,
  authModalMode: "login",
  openAuthModal: () => {},
  closeAuthModal: () => {},
  login: async () => ({ ok: false }),
  register: async () => ({ ok: false }),
  logout: () => {},
  refreshUser: async () => {},
});

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isAuthModalOpen, setIsAuthModalOpen] = useState(false);
  const [authModalMode, setAuthModalMode] = useState<"login" | "register">("login");

  const openAuthModal = useCallback((mode: "login" | "register" = "login") => {
    setAuthModalMode(mode);
    setIsAuthModalOpen(true);
  }, []);

  const closeAuthModal = useCallback(() => {
    setIsAuthModalOpen(false);
  }, []);

  // When the server runs without guest access (production) an anonymous visitor gets 401 from /auth/me.
  // In that case prompt for sign-in right away instead of showing a dashboard whose every call fails.
  const promptIfAnonymousAccessIsRefused = useCallback(async () => {
    try {
      const resp = await fetch(`${API_BASE}/auth/me`);
      if (resp.status === 401) {
        setAuthModalMode("login");
        setIsAuthModalOpen(true);
      }
    } catch (e) {
      // backend unreachable: nothing to prompt for
    }
  }, []);

  const fetchProfile = useCallback(async (authToken: string) => {
    try {
      const resp = await fetch(`${API_BASE}/auth/me`, {
        headers: {
          Authorization: `Bearer ${authToken}`,
        },
      });
      if (resp.ok) {
        const userData: UserProfile = await resp.json();
        setUser(userData);
        localStorage.setItem("pricehound_user_email", userData.email);
      } else if (resp.status === 401) {
        // Token invalid or expired
        localStorage.removeItem("pricehound_token");
        localStorage.removeItem("pricehound_user_email");
        setToken(null);
        setUser(null);
        void promptIfAnonymousAccessIsRefused();
      }
    } catch (e) {
      console.warn("Could not fetch user profile", e);
    }
  }, [promptIfAnonymousAccessIsRefused]);

  useEffect(() => {
    const stored = typeof window !== "undefined" ? localStorage.getItem("pricehound_token") : null;
    const storedEmail = typeof window !== "undefined" ? localStorage.getItem("pricehound_user_email") : null;

    if (stored) {
      setToken(stored);
      if (storedEmail) {
        setUser({ email: storedEmail });
      }
      fetchProfile(stored).finally(() => setIsLoading(false));
    } else {
      setIsLoading(false);
      void promptIfAnonymousAccessIsRefused();
    }
  }, [fetchProfile, promptIfAnonymousAccessIsRefused]);

  const login = async (email: string, password: string): Promise<{ ok: boolean; error?: string }> => {
    try {
      const resp = await fetch(`${API_BASE}/auth/login-json`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim(), password }),
      });

      if (!resp.ok) {
        const errData = await resp.json().catch(() => ({}));
        return {
          ok: false,
          error: errData.detail || "Invalid email or password",
        };
      }

      const data = await resp.json();
      const accessToken = data.access_token;
      const profile = data.user;

      localStorage.setItem("pricehound_token", accessToken);
      if (profile?.email) {
        localStorage.setItem("pricehound_user_email", profile.email);
      }

      setToken(accessToken);
      setUser(profile);
      closeAuthModal();
      return { ok: true };
    } catch (err: any) {
      return {
        ok: false,
        error: err?.message || "Network error while logging in",
      };
    }
  };

  const register = async (
    email: string,
    password: string,
    fullName?: string,
    preferredCurrency: string = "USD"
  ): Promise<{ ok: boolean; error?: string }> => {
    try {
      const resp = await fetch(`${API_BASE}/auth/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: email.trim(),
          password,
          full_name: fullName?.trim() || null,
          preferred_currency: preferredCurrency,
        }),
      });

      if (!resp.ok) {
        const errData = await resp.json().catch(() => ({}));
        return {
          ok: false,
          error: errData.detail || "Registration failed",
        };
      }

      const data = await resp.json();
      const accessToken = data.access_token;
      const profile = data.user;

      localStorage.setItem("pricehound_token", accessToken);
      if (profile?.email) {
        localStorage.setItem("pricehound_user_email", profile.email);
      }

      setToken(accessToken);
      setUser(profile);
      closeAuthModal();
      return { ok: true };
    } catch (err: any) {
      return {
        ok: false,
        error: err?.message || "Network error during registration",
      };
    }
  };

  const logout = () => {
    localStorage.removeItem("pricehound_token");
    localStorage.removeItem("pricehound_user_email");
    setToken(null);
    setUser(null);
  };

  const refreshUser = async () => {
    if (token) {
      await fetchProfile(token);
    }
  };

  return (
    <AuthContext.Provider
      value={{
        token,
        user,
        isAuthenticated: !!token,
        isLoading,
        isAuthModalOpen,
        authModalMode,
        openAuthModal,
        closeAuthModal,
        login,
        register,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
