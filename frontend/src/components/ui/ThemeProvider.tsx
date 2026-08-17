"use client";

import { ThemeProvider as NextThemesProvider, useTheme as useNextTheme } from "next-themes";

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  return (
    <NextThemesProvider
      attribute="class"
      defaultTheme="dark"
      storageKey="inboxos-theme"
      themes={["dark", "light", "system"]}
      value={{ dark: "dark", light: "light" }}
      enableSystem
    >
      {children}
    </NextThemesProvider>
  );
}

export function useTheme() {
  const { theme, setTheme, resolvedTheme, systemTheme } = useNextTheme();
  return {
    theme: (theme ?? "dark") as "dark" | "light" | "system",
    setTheme: (t: "dark" | "light" | "system") => setTheme(t),
    resolvedTheme: (resolvedTheme ?? systemTheme ?? "dark") as "dark" | "light",
  };
}
