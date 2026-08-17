"use client";

import { useCallback, useEffect, useState } from "react";
import { rules as rulesApi } from "@/lib/api";
import type { Rule, RuleCreate, RuleRunResponse, RuleUpdate } from "@/types";

export function useRules() {
  const [data, setData] = useState<Rule[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetch = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await rulesApi.list();
      setData(res);
    } catch {
      setError("Failed to load rules.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetch();
  }, [fetch]);

  const create = useCallback(
    async (body: RuleCreate): Promise<Rule> => {
      const rule = await rulesApi.create(body);
      setData((prev) => [rule, ...prev]);
      return rule;
    },
    [],
  );

  const update = useCallback(async (id: string, body: RuleUpdate): Promise<Rule> => {
    const rule = await rulesApi.update(id, body);
    setData((prev) => prev.map((r) => (r.id === id ? rule : r)));
    return rule;
  }, []);

  const toggle = useCallback(async (id: string, enabled: boolean): Promise<void> => {
    const rule = await rulesApi.toggle(id, enabled);
    setData((prev) => prev.map((r) => (r.id === id ? rule : r)));
  }, []);

  const remove = useCallback(async (id: string): Promise<void> => {
    await rulesApi.delete(id);
    setData((prev) => prev.filter((r) => r.id !== id));
  }, []);

  const run = useCallback(
    async (id: string, dryRun = false): Promise<RuleRunResponse> => {
      const result = await rulesApi.run(id, dryRun);
      if (!dryRun) {
        // Refresh to pick up updated run_count and last_run_at
        await fetch();
      }
      return result;
    },
    [fetch],
  );

  return { rules: data, isLoading, error, refetch: fetch, create, update, toggle, remove, run };
}
