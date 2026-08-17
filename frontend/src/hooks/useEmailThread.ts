"use client";

import { useEffect, useState } from "react";
import { emails as emailsApi } from "@/lib/api";
import type { ThreadResponse } from "@/types";

interface UseEmailThreadReturn {
  thread: ThreadResponse | null;
  isLoading: boolean;
  error: string | null;
}

export function useEmailThread(emailId: string | null): UseEmailThreadReturn {
  const [thread, setThread] = useState<ThreadResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!emailId) {
      setThread(null);
      return;
    }

    let cancelled = false;
    setIsLoading(true);
    setError(null);
    setThread(null);

    emailsApi
      .getThread(emailId)
      .then((data) => {
        if (!cancelled) setThread(data);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load thread");
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => { cancelled = true; };
  }, [emailId]);

  return { thread, isLoading, error };
}
