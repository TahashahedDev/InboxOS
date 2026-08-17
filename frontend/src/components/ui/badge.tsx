import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset transition-colors",
  {
    variants: {
      variant: {
        default:
          "bg-indigo-500/10 text-indigo-400 ring-indigo-500/20",
        secondary:
          "bg-zinc-800 text-zinc-400 ring-zinc-700",
        success:
          "bg-emerald-500/10 text-emerald-400 ring-emerald-500/20",
        warning:
          "bg-amber-500/10 text-amber-400 ring-amber-500/20",
        destructive:
          "bg-red-500/10 text-red-400 ring-red-500/20",
        purple:
          "bg-violet-500/10 text-violet-400 ring-violet-500/20",
        blue:
          "bg-blue-500/10 text-blue-400 ring-blue-500/20",
        pink:
          "bg-pink-500/10 text-pink-400 ring-pink-500/20",
        outline:
          "border border-zinc-700 text-zinc-400 ring-0",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  },
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return <div className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export { Badge, badgeVariants };
