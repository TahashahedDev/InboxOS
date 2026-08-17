"use client";

import { useCallback, useEffect, useState } from "react";
import { APIError, auth } from "@/lib/api";
import type { MeResponse } from "@/types";

interface AuthState {
  data: MeResponse | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  // true when backend is reachable but user is not signed in (definitive 401)
  // false when we're loading or backend is unreachable
  isDefinitelyUnauthenticated: boolean;
  error: string | null;
}

export function useAuth() {
  const [state, setState] = useState<AuthState>({
    data: null,
    isLoading: true,
    isAuthenticated: false,
    isDefinitelyUnauthenticated: false,
    error: null,
  });

  const fetchMe = useCallback(async () => {
    setState((s) => ({ ...s, isLoading: true, error: null }));
    try {
      const data = await auth.me();
      setState({
        data,
        isLoading: false,
        isAuthenticated: true,
        isDefinitelyUnauthenticated: false,
        error: null,
      });
    } catch (err: unknown) {
      // Only treat 401 as a definitive "not authenticated" signal.
      // Network errors and 5xx mean the backend is temporarily unavailable —
      // keep the user on the current page rather than redirecting them.
      const isAuthError =
        err instanceof APIError && (err.status === 401 || err.status === 403);
      setState({
        data: null,
        isLoading: false,
        isAuthenticated: false,
        isDefinitelyUnauthenticated: isAuthError,
        error: isAuthError ? null : "Unable to reach server",
      });
    }
  }, []);

  useEffect(() => {
    fetchMe();
  }, [fetchMe]);

  useEffect(() => {
    const handleFocus = () => fetchMe();
    const handleVisibility = () => {
      if (document.visibilityState === "visible") fetchMe();
    };
    window.addEventListener("focus", handleFocus);
    document.addEventListener("visibilitychange", handleVisibility);
    return () => {
      window.removeEventListener("focus", handleFocus);
      document.removeEventListener("visibilitychange", handleVisibility);
    };
  }, [fetchMe]);

  const logout = useCallback(async () => {
    await auth.logout();
    setState({
      data: null,
      isLoading: false,
      isAuthenticated: false,
      isDefinitelyUnauthenticated: true,
      error: null,
    });
    window.location.href = "/";
  }, []);

  return {
    user: state.data?.user ?? null,
    gmailAccount: state.data?.gmail_account ?? null,
    outlookAccount: state.data?.outlook_account ?? null,
    accounts: state.data?.accounts ?? [],
    isLoading: state.isLoading,
    isAuthenticated: state.isAuthenticated,
    // Use this to guard redirects — only redirect when we KNOW they're not signed in
    isDefinitelyUnauthenticated: state.isDefinitelyUnauthenticated,
    error: state.error,
    refetch: fetchMe,
    logout,
  };
}
