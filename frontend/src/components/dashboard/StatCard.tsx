"use client";

import { memo } from "react";
import { motion } from "framer-motion";
import { cn } from "@/lib/utils";
import { formatNumber } from "@/lib/utils";
import type { LucideIcon } from "lucide-react";

interface StatCardProps {
  title: string;
  value: number;
  icon: LucideIcon;
  gradient: string;
  iconBg: string;
  trend?: string;
  trendUp?: boolean;
  delay?: number;
  onClick?: () => void;
}

export const StatCard = memo(function StatCard({
  title,
  value,
  icon: Icon,
  gradient,
  iconBg,
  trend,
  trendUp,
  delay = 0,
  onClick,
}: StatCardProps) {
  const Tag = onClick ? "button" : "div";
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, delay, ease: [0.22, 1, 0.36, 1] }}
    >
    <Tag
      onClick={onClick}
      className={cn(
        "group relative w-full min-h-[88px] overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900 p-4 text-left transition-all duration-200 hover:-translate-y-0.5 hover:border-zinc-700 hover:shadow-md active:scale-[0.99]",
        onClick ? "cursor-pointer" : "cursor-default",
      )}
    >
      <div
        className={`absolute inset-0 bg-gradient-to-br ${gradient} opacity-0 transition-opacity duration-300 group-hover:opacity-[0.06]`}
      />

      <div className="relative flex items-start justify-between">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-zinc-500">
            {title}
          </p>
          <p className="mt-2 text-2xl font-bold tabular-nums text-white">
            {formatNumber(value)}
          </p>
          {trend && (
            <p
              className={cn(
                "mt-1.5 text-xs font-medium",
                trendUp ? "text-emerald-400" : "text-zinc-500",
              )}
            >
              {trend}
            </p>
          )}
        </div>
        <div
          className={cn(
            "flex h-10 w-10 shrink-0 items-center justify-center rounded-xl",
            iconBg,
          )}
        >
          <Icon className="h-5 w-5 text-white" />
        </div>
      </div>
    </Tag>
    </motion.div>
  );
});
