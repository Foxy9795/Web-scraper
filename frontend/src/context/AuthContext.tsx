"use client";

import React, { createContext, useContext, useState, useEffect } from "react";

interface UserProfile {
  id?: number;
  email: string;
}

interface AuthContextType {
  token: string | null;
  user: UserProfile | null;
  isAuthenticated: boolean;
  login: (token: string, email?: string) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextType>({
  token: null,
  user: null,
  isAuthenticated: false,
  login: () => {},
  logout: () => {},
});

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);

  useEffect(() => {
    const stored = localStorage.getItem("pricehound_token");
    const storedEmail = localStorage.getItem("pricehound_user_email");
    if (stored) {
      setToken(stored);
      if (storedEmail) {
        setUser({ email: storedEmail });
      }
    }
  }, []);

  const login = (newToken: string, email?: string) => {
    localStorage.setItem("pricehound_token", newToken);
    setToken(newToken);
    if (email) {
      localStorage.setItem("pricehound_user_email", email);
      setUser({ email });
    }
  };

  const logout = () => {
    localStorage.removeItem("pricehound_token");
    localStorage.removeItem("pricehound_user_email");
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ token, user, isAuthenticated: !!token, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
