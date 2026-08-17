import { cn } from "@/lib/utils";

interface SkeletonProps {
  className?: string;
}

export function Skeleton({ className }: SkeletonProps) {
  return <div className={cn("skeleton rounded-lg", className)} />;
}

export function EmailRowSkeleton() {
  return (
    <tr className="border-b border-zinc-800/60">
      <td className="w-10 py-3 pl-4">
        <Skeleton className="h-4 w-4 rounded" />
      </td>
      <td className="w-8 py-3">
        <Skeleton className="h-4 w-4 rounded-full" />
      </td>
      <td className="w-36 py-3 pr-3">
        <div className="flex items-center gap-2">
          <Skeleton className="h-7 w-7 shrink-0 rounded-full" />
          <Skeleton className="h-3.5 w-24" />
        </div>
      </td>
      <td className="py-3 pr-4">
        <div className="flex items-center gap-3">
          <Skeleton className="h-3.5 w-48" />
          <Skeleton className="hidden h-3 w-32 md:block" />
        </div>
      </td>
      <td className="hidden w-40 py-3 lg:table-cell">
        <div className="flex gap-1">
          <Skeleton className="h-4 w-14 rounded-md" />
        </div>
      </td>
      <td className="w-24 py-3 pr-4 text-right">
        <Skeleton className="ml-auto h-3 w-12" />
      </td>
      <td className="w-20" />
    </tr>
  );
}
