"use client";

import { useCallback, useEffect, useState } from "react";

import { emails as emailsApi } from "@/lib/api";
import { subscribeToInvalidation } from "@/lib/syncEvents";
import type { EmailStats } from "@/types";

interface UseDashboardStatsReturn {
  stats: EmailStats | null;
  isLoading: boolean;
  error: string | null;
  refetch: () => void;
}

export function useDashboardStats(enabled = true, account_id?: string): UseDashboardStatsReturn {
  const [stats, setStats] = useState<EmailStats | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  const refetch = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => subscribeToInvalidation(refetch), [refetch]);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;

    setIsLoading(true);
    emailsApi
      .stats(account_id)
      .then((res) => {
        if (!cancelled) setStats(res);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message ?? "Failed to load stats");
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [enabled, account_id, tick]);

  return { stats, isLoading, error, refetch };
}
