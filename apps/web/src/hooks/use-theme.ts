"use client";

import { useTheme as useNextTheme } from "next-themes";
import { useCallback, useState } from "react";

type Theme = "light" | "dark" | "system";

export function useTheme() {
  const { theme, setTheme, resolvedTheme } = useNextTheme();
  const [mounted] = useState(() => typeof window !== "undefined");

  const set = useCallback(
    (newTheme: Theme) => {
      setTheme(newTheme);
    },
    [setTheme],
  );

  return {
    theme: (theme as Theme) ?? "system",
    resolvedTheme: (resolvedTheme as "light" | "dark") ?? "light",
    setTheme: set,
    mounted,
    isDark: resolvedTheme === "dark",
    isLight: resolvedTheme === "light",
  };
}
