import { useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useMemo, type ReactNode } from "react";

import { api, ApiError } from "@/lib/api";
import type { User } from "@/lib/types";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (email: string, password: string, fullName: string) => Promise<User>;
  logout: () => Promise<void>;
  refresh: () => Promise<unknown>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/**
 * Drop every cached query from the previous session but keep the ["me"] query itself:
 * clearing it would detach the AuthProvider's observer, which would then keep showing the old user.
 */
function resetSession(queryClient: QueryClient, user: User | null) {
  queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== "me" });
  queryClient.setQueryData(["me"], user);
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const me = useQuery<User | null>({
    queryKey: ["me"],
    queryFn: async () => {
      try {
        return await api<User>("/auth/me/");
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }
    },
    staleTime: 60_000,
  });

  const login = useCallback(
    async (email: string, password: string) => {
      const user = await api<User>("/auth/login/", { method: "POST", body: { email, password } });
      resetSession(queryClient, user);
      return user;
    },
    [queryClient],
  );

  const register = useCallback(
    async (email: string, password: string, fullName: string) => {
      const user = await api<User>("/auth/register/", { method: "POST", body: { email, password, full_name: fullName } });
      resetSession(queryClient, user);
      return user;
    },
    [queryClient],
  );

  const logout = useCallback(async () => {
    try {
      await api("/auth/logout/", { method: "POST" });
    } finally {
      resetSession(queryClient, null);
      localStorage.removeItem("guidai.activeBusiness");
      sessionStorage.removeItem("guidai.autoOpened");
    }
  }, [queryClient]);

  const value = useMemo<AuthContextValue>(
    () => ({ user: me.data ?? null, loading: me.isLoading, login, register, logout, refresh: me.refetch }),
    [me.data, me.isLoading, login, register, logout, me.refetch],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
