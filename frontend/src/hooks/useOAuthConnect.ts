"use client";

import { useCallback, useState } from "react";
import { APIError, auth } from "@/lib/api";

interface OAuthConnectState {
  isLoading: boolean;
  error: string | null;
}

export function useOAuthConnect() {
  const [state, setState] = useState<OAuthConnectState>({
    isLoading: false,
    error: null,
  });

  const connect = useCallback(async () => {
    setState({ isLoading: true, error: null });
    try {
      const { url } = await auth.getAuthUrl();
      window.location.href = url;
      // Don't reset loading — we're navigating away
    } catch (err) {
      let message = "Failed to start Google sign-in. Please try again.";
      if (err instanceof APIError) {
        if (err.status === 503) {
          message =
            "OAuth credentials are not configured on the server. " +
            "Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to backend/.env.";
        }
      }
      setState({ isLoading: false, error: message });
    }
  }, []);

  const clearError = useCallback(() => {
    setState((s) => ({ ...s, error: null }));
  }, []);

  return { connect, isLoading: state.isLoading, error: state.error, clearError };
}
