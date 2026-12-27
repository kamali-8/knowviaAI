"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import {
  ApiError,
  getAuthToken,
  getCurrentProfile,
  loginProfile,
  logoutProfile,
  registerProfile,
  setAuthToken,
} from "@/lib/api";
import type { UserProfile } from "@/lib/types";

interface AuthContextValue {
  user: UserProfile | null;
  loading: boolean;
  notice: string | null;
  clearNotice: () => void;
  signIn: (name: string, password: string) => Promise<void>;
  signUp: (name: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      const token = getAuthToken();
      if (!token) {
        setLoading(false);
        return;
      }
      try {
        const profile = await getCurrentProfile();
        setUser(profile);
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          setAuthToken(null);
        }
        setUser(null);
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const signIn = useCallback(async (name: string, password: string) => {
    const res = await loginProfile(name, password);
    setAuthToken(res.token);
    setUser(res.user);
    setNotice(res.notice);
  }, []);

  const signUp = useCallback(async (name: string, password: string) => {
    const res = await registerProfile(name, password);
    setAuthToken(res.token);
    setUser(res.user);
    setNotice(res.notice);
  }, []);

  const signOut = useCallback(async () => {
    try {
      await logoutProfile();
    } catch {
      // Clear local session even if server is unreachable
    }
    setAuthToken(null);
    setUser(null);
    setNotice(null);
  }, []);

  const clearNotice = useCallback(() => {
    setNotice(null);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        notice,
        clearNotice,
        signIn,
        signUp,
        signOut,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider.");
  }
  return ctx;
}
