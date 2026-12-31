import { createContext, useContext, useEffect, useState, useCallback, type ReactNode } from "react";
import { apiRequest, clearTokens, getAccessToken, getRefreshToken, setTokens } from "../api/client";
import type { AdminUser, LoginResponse } from "../types";

interface AuthContextValue {
  user: AdminUser | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AdminUser | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async () => {
    const token = getAccessToken();
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const me = await apiRequest<AdminUser>("/api/v1/auth/me/");
      setUser(me);
    } catch {
      clearTokens();
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
    const handleUnauthorized = () => {
      clearTokens();
      setUser(null);
    };
    window.addEventListener("dawa:unauthorized", handleUnauthorized);
    return () => window.removeEventListener("dawa:unauthorized", handleUnauthorized);
  }, [refreshUser]);

  const login = useCallback(async (email: string, password: string) => {
    const res = await apiRequest<LoginResponse>(
      "/api/v1/auth/login/",
      {
        method: "POST",
        body: JSON.stringify({ email, password }),
      },
      false
    );
    setTokens(res.access, res.refresh);
    setUser(res.user);
  }, []);

  const logout = useCallback(async () => {
    const refresh = getRefreshToken();
    try {
      if (refresh) {
        await apiRequest("/api/v1/auth/logout/", {
          method: "POST",
          body: JSON.stringify({ refresh }),
        });
      }
    } catch {
      // Clear local session even if token was already expired
    } finally {
      clearTokens();
      setUser(null);
    }
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
