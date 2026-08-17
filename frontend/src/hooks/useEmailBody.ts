"use client";

import { useCallback, useEffect, useState } from "react";
import { emails as emailsApi } from "@/lib/api";
import type { EmailBodyResponse } from "@/types";

interface UseEmailBodyReturn {
  body: EmailBodyResponse | null;
  isLoading: boolean;
  error: string | null;
  refetch: () => void;
}

export function useEmailBody(emailId: string | null): UseEmailBodyReturn {
  const [body, setBody] = useState<EmailBodyResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  const refetch = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    if (!emailId) {
      setBody(null);
      setError(null);
      return;
    }

    let cancelled = false;
    setIsLoading(true);
    setError(null);

    emailsApi
      .getBody(emailId)
      .then((data) => {
        if (!cancelled) setBody(data);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load email");
        }
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [emailId, tick]);

  return { body, isLoading, error, refetch };
}
