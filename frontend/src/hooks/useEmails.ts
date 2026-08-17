"use client";

import { useCallback, useEffect, useState } from "react";

import { emails as emailsApi } from "@/lib/api";
import { subscribeToInvalidation } from "@/lib/syncEvents";
import type { Email, EmailListResponse } from "@/types";

interface UseEmailsOptions {
  page?: number;
  per_page?: number;
  search?: string;
  unread?: boolean;
  starred?: boolean;
  inbox?: boolean;
  important?: boolean;
  label_id?: string;
  category?: "jobs" | "finance" | "travel" | "newsletters";
  sort?: "newest" | "oldest";
  account_id?: string;
  enabled?: boolean;
}

interface UseEmailsReturn {
  emails: Email[];
  total: number;
  pages: number;
  page: number;
  isLoading: boolean;
  error: string | null;
  refetch: () => void;
}

export function useEmails({
  page = 1,
  per_page = 50,
  search,
  unread,
  starred,
  inbox,
  important,
  label_id,
  category,
  sort,
  account_id,
  enabled = true,
}: UseEmailsOptions = {}): UseEmailsReturn {
  const [data, setData] = useState<EmailListResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  const refetch = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => subscribeToInvalidation(refetch), [refetch]);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;

    setIsLoading(true);
    setError(null);

    emailsApi
      .list({ page, per_page, search, unread, starred, inbox, important, label_id, category, sort, account_id })
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message ?? "Failed to load emails");
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [enabled, page, per_page, search, unread, starred, inbox, important, label_id, category, sort, account_id, tick]);

  return {
    emails: data?.emails ?? [],
    total: data?.total ?? 0,
    pages: data?.pages ?? 1,
    page: data?.page ?? 1,
    isLoading,
    error,
    refetch,
  };
}
