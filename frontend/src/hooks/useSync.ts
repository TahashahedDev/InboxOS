"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { sync as syncApi, outlookSync } from "@/lib/api";
import type { SyncJob } from "@/types";

const INCREMENTAL_INTERVAL_MS = 600_000; // 10 minutes

interface UseSyncOptions {
  hasHistoryId?: boolean;
  provider?: "gmail" | "outlook";
  enabled?: boolean;
  onComplete?: (job: SyncJob) => void;
}

interface UseSyncReturn {
  job: SyncJob | null;
  isRunning: boolean;
  startSync: (forceFullSync?: boolean) => Promise<void>;
  error: string | null;
}

export function useSync({ hasHistoryId = false, provider = "gmail", enabled = true, onComplete }: UseSyncOptions = {}): UseSyncReturn {
  const [job, setJob] = useState<SyncJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const incrementalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const prevStatusRef = useRef<string | null>(null);
  const onCompleteRef = useRef(onComplete);
  const mountedRef = useRef(true);
  const apiRef = useRef(provider === "outlook" ? outlookSync : syncApi);
  onCompleteRef.current = onComplete;
  apiRef.current = provider === "outlook" ? outlookSync : syncApi;

  // Track mount state so async callbacks don't update unmounted components
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const stopPoll = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  const poll = useCallback(async () => {
    try {
      const res = await apiRef.current.status();
      if (!mountedRef.current) return;

      const newJob = res.job;
      const prevStatus = prevStatusRef.current;

      setJob(newJob);

      if (newJob && (newJob.status === "completed" || newJob.status === "failed")) {
        stopPoll();
        if (prevStatus === "running" || prevStatus === "pending") {
          onCompleteRef.current?.(newJob);
        }
      }

      prevStatusRef.current = newJob?.status ?? null;
    } catch {
      // Non-fatal — keep polling
    }
  }, [stopPoll]);

  const startSync = useCallback(
    async (forceFullSync = false) => {
      if (!mountedRef.current) return;
      setError(null);
      try {
        await apiRef.current.start(forceFullSync);
        if (!mountedRef.current) return;
        // Reset so that even a sub-second sync triggers onComplete on the first poll
        prevStatusRef.current = "pending";
        await poll();
        if (!mountedRef.current) return;
        stopPoll();
        // Only start polling interval if the job is still in-progress.
        // If poll() already saw completion, there is nothing left to wait for.
        if (prevStatusRef.current === "pending" || prevStatusRef.current === "running") {
          pollRef.current = setInterval(poll, 1000);
        }
      } catch (err: unknown) {
        if (!mountedRef.current) return;
        const msg = err instanceof Error ? err.message : "Failed to start sync";
        setError(msg);
      }
    },
    [poll, stopPoll],
  );

  // On mount, fetch current status (only when enabled)
  useEffect(() => {
    if (!enabled) return;
    poll();
    return stopPoll;
  }, [enabled, poll, stopPoll]);

  // Resume polling if a job is running when we mount
  useEffect(() => {
    if (job && (job.status === "pending" || job.status === "running")) {
      if (!pollRef.current) {
        pollRef.current = setInterval(poll, 1000);
      }
    }
  }, [job, poll]);

  // Auto-trigger incremental sync every INCREMENTAL_INTERVAL_MS (10 minutes)
  useEffect(() => {
    if (!enabled || !hasHistoryId) return;

    const triggerIncremental = async () => {
      if (!mountedRef.current) return;
      const res = await apiRef.current.status().catch(() => null);
      if (!mountedRef.current) return;
      if (res?.job && (res.job.status === "pending" || res.job.status === "running")) return;
      try {
        await apiRef.current.incremental();
        if (!mountedRef.current) return;
        // Reset before polling — ensures onComplete fires even if incremental
        // finishes before the first poll roundtrip completes (<1s is typical).
        prevStatusRef.current = "pending";
        await poll();
        if (!mountedRef.current) return;
        stopPoll();
        // Only start interval if job is still running after the first poll.
        if (prevStatusRef.current === "pending" || prevStatusRef.current === "running") {
          pollRef.current = setInterval(poll, 1000);
        }
      } catch {
        // Background — silently ignore
      }
    };

    incrementalRef.current = setInterval(triggerIncremental, INCREMENTAL_INTERVAL_MS);
    return () => {
      if (incrementalRef.current) {
        clearInterval(incrementalRef.current);
        incrementalRef.current = null;
      }
    };
  }, [enabled, hasHistoryId, poll, stopPoll]);

  const isRunning = job?.status === "pending" || job?.status === "running";

  return { job, isRunning, startSync, error };
}
