import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import { loadCurrentUser, onSessionExpired } from "@/lib/session";
import { api } from "@/services";
import type { User } from "@/services";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  refresh: () => Promise<void>;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (name: string, email: string, password: string) => Promise<void>;
  signInWithGoogle: () => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      setUser(await loadCurrentUser(api.getCurrentUser));
    } finally {
      // Always leave the loading state - otherwise one failed request
      // (backend down, network blip) leaves the app on its loading
      // screen forever.
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  // The server stopped accepting our token mid-session: drop the user so
  // the app shell redirects to sign-in (see session.ts).
  useEffect(() => onSessionExpired(() => setUser(null)), []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      loading,
      refresh,
      signIn: async (email, password) => setUser(await api.login({ email, password })),
      signUp: async (name, email, password) =>
        setUser(await api.register({ name, email, password })),
      signInWithGoogle: async () => setUser(await api.loginWithGoogle()),
      signOut: async () => {
        try {
          await api.logout();
        } finally {
          setUser(null);
        }
      },
    }),
    [user, loading, refresh],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
