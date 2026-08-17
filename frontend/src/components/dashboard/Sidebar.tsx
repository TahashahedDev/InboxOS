"use client";

import { useCallback, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { cn } from "@/lib/utils";
import {
  Activity,
  ChevronLeft,
  FolderOpen,
  HelpCircle,
  Inbox,
  LayoutDashboard,
  Settings,
  Sparkles,
  Tag,
  Trash2,
  X,
  Zap,
} from "lucide-react";
import { useSidebar } from "@/components/ui/SidebarContext";
import { useAuth } from "@/hooks/useAuth";

type NavItem = { icon: React.ElementType; label: string; href: string; badge?: string };

const BASE_NAV_ITEMS: NavItem[] = [
  { icon: LayoutDashboard, label: "Dashboard", href: "/dashboard" },
  { icon: Inbox, label: "Inbox", href: "/dashboard/inbox" },
  { icon: Trash2, label: "Trash", href: "/dashboard/trash" },
];

function SidebarContent({
  collapsed,
  onToggle,
  isMobile = false,
}: {
  collapsed: boolean;
  onToggle: () => void;
  isMobile?: boolean;
}) {
  const pathname = usePathname();
  const { gmailAccount, outlookAccount } = useAuth();
  const isOutlookOnly = !!outlookAccount && !gmailAccount;

  const navItems: NavItem[] = [
    ...BASE_NAV_ITEMS,
    isOutlookOnly
      ? { icon: FolderOpen, label: "Folders", href: "/dashboard/labels" }
      : { icon: Tag, label: "Labels", href: "/dashboard/labels" },
    { icon: Zap, label: "Rules", href: "/dashboard/rules" },
    { icon: Sparkles, label: "AI Assistant", href: "/dashboard/ai", badge: "Live" },
    { icon: Settings, label: "Settings", href: "/dashboard/settings" },
  ];

  return (
    <>
      {/* Logo */}
      <div className="flex h-14 items-center border-b border-zinc-800/80 px-4">
        <Link href="/dashboard" className="flex items-center gap-2.5 overflow-hidden">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 shadow-sm shadow-indigo-500/30">
            <Inbox className="h-3.5 w-3.5 text-white" />
          </div>
          <AnimatePresence>
            {(!collapsed || isMobile) && (
              <motion.span
                initial={{ opacity: 0, width: 0 }}
                animate={{ opacity: 1, width: "auto" }}
                exit={{ opacity: 0, width: 0 }}
                transition={{ duration: 0.2 }}
                className="overflow-hidden whitespace-nowrap text-[14px] font-bold tracking-tight text-white"
              >
                Inbox<span className="text-indigo-400">OS</span>
              </motion.span>
            )}
          </AnimatePresence>
        </Link>
        {isMobile && (
          <button
            onClick={onToggle}
            className="ml-auto rounded-lg p-1.5 text-zinc-500 transition-colors hover:bg-zinc-800 hover:text-zinc-300"
            aria-label="Close menu"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Nav */}
      <nav className="flex-1 overflow-y-auto px-2 py-3" aria-label="Dashboard navigation">
        <div className="space-y-0.5">
          {navItems.map((item) => {
            const isActive =
              pathname === item.href ||
              (item.href !== "/dashboard" && pathname.startsWith(item.href + "/"));
            return (
              <Link
                key={item.label}
                href={item.href}
                onClick={isMobile ? onToggle : undefined}
                title={collapsed && !isMobile ? item.label : undefined}
                className={cn(
                  "group relative flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2.5 text-sm transition-all duration-150",
                  isActive
                    ? "bg-indigo-500/10 text-indigo-400"
                    : "text-zinc-400 hover:bg-indigo-500/[0.06] hover:text-zinc-200",
                )}
              >
                {isActive && (
                  <span className="absolute left-0 h-5 w-[3px] rounded-r-full bg-indigo-500" />
                )}
                <item.icon
                  className={cn("h-4 w-4 shrink-0", isActive ? "text-indigo-400" : "")}
                />
                <AnimatePresence>
                  {(!collapsed || isMobile) && (
                    <motion.div
                      initial={{ opacity: 0, width: 0 }}
                      animate={{ opacity: 1, width: "auto" }}
                      exit={{ opacity: 0, width: 0 }}
                      transition={{ duration: 0.2 }}
                      className="flex flex-1 items-center justify-between overflow-hidden"
                    >
                      <span className="whitespace-nowrap font-medium">{item.label}</span>
                      {item.badge && (
                        <span
                          className={`rounded-md px-1.5 py-0.5 text-[10px] font-semibold ${
                            item.badge === "Live"
                              ? "bg-emerald-500/15 text-emerald-400"
                              : "bg-zinc-800/80 text-zinc-500"
                          }`}
                        >
                          {item.badge}
                        </span>
                      )}
                    </motion.div>
                  )}
                </AnimatePresence>
              </Link>
            );
          })}
        </div>
      </nav>

      {/* Footer */}
      <div className="space-y-0.5 border-t border-zinc-800/80 px-2 py-3">
        {process.env.NODE_ENV === "development" && (
          <Link
            href="/dashboard/dev"
            onClick={isMobile ? onToggle : undefined}
            title={collapsed && !isMobile ? "Dev Diagnostics" : undefined}
            className={cn(
              "flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-all",
              pathname === "/dashboard/dev"
                ? "bg-indigo-500/10 text-indigo-400"
                : "text-zinc-600 hover:bg-zinc-800/60 hover:text-zinc-400",
            )}
          >
            <Activity className="h-4 w-4 shrink-0" />
            <AnimatePresence>
              {(!collapsed || isMobile) && (
                <motion.span
                  initial={{ opacity: 0, width: 0 }}
                  animate={{ opacity: 1, width: "auto" }}
                  exit={{ opacity: 0, width: 0 }}
                  transition={{ duration: 0.2 }}
                  className="overflow-hidden whitespace-nowrap font-medium"
                >
                  Diagnostics
                </motion.span>
              )}
            </AnimatePresence>
          </Link>
        )}
        <a
          href="https://github.com/tahashahed/InboxOS"
          target="_blank"
          rel="noopener noreferrer"
          title={collapsed && !isMobile ? "Help & Docs" : undefined}
          className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-zinc-500 transition-all hover:bg-zinc-800/60 hover:text-zinc-300"
        >
          <HelpCircle className="h-4 w-4 shrink-0" />
          <AnimatePresence>
            {(!collapsed || isMobile) && (
              <motion.span
                initial={{ opacity: 0, width: 0 }}
                animate={{ opacity: 1, width: "auto" }}
                exit={{ opacity: 0, width: 0 }}
                transition={{ duration: 0.2 }}
                className="overflow-hidden whitespace-nowrap font-medium"
              >
                Help & Docs
              </motion.span>
            )}
          </AnimatePresence>
        </a>
      </div>

      {/* Desktop collapse toggle */}
      {!isMobile && (
        <button
          onClick={onToggle}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="absolute -right-3 top-16 flex h-6 w-6 items-center justify-center rounded-full border border-zinc-700 bg-zinc-900 text-zinc-400 shadow-md transition-colors hover:bg-zinc-800 hover:text-zinc-200"
        >
          <motion.div
            animate={{ rotate: collapsed ? 180 : 0 }}
            transition={{ duration: 0.2 }}
          >
            <ChevronLeft className="h-3.5 w-3.5" />
          </motion.div>
        </button>
      )}
    </>
  );
}

export function Sidebar() {
  const [collapsed, setCollapsed] = useState(false);
  const { mobileOpen, closeMobile } = useSidebar();
  const toggle = useCallback(() => setCollapsed((v) => !v), []);

  return (
    <>
      {/* Mobile: backdrop + slide-in overlay */}
      <AnimatePresence>
        {mobileOpen && (
          <>
            <motion.div
              key="backdrop"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.2 }}
              className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm md:hidden"
              onClick={closeMobile}
            />
            <motion.aside
              key="mobile-sidebar"
              initial={{ x: -240 }}
              animate={{ x: 0 }}
              exit={{ x: -240 }}
              transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
              className="fixed inset-y-0 left-0 z-50 flex w-[240px] flex-col border-r border-zinc-800/80 bg-zinc-950 shadow-2xl md:hidden"
            >
              <SidebarContent collapsed={false} onToggle={closeMobile} isMobile />
            </motion.aside>
          </>
        )}
      </AnimatePresence>

      {/* Desktop: animated-width sidebar */}
      <motion.aside
        animate={{ width: collapsed ? 64 : 220 }}
        transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
        className="relative hidden h-full flex-col border-r border-zinc-800/80 bg-zinc-950 md:flex"
      >
        <SidebarContent collapsed={collapsed} onToggle={toggle} />
      </motion.aside>
    </>
  );
}
