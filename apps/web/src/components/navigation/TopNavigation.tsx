"use client";

import { useUIStore } from "@/store";
import { useTheme } from "@/hooks/use-theme";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { MenuIcon, SearchIcon, SunIcon, MoonIcon, UserIcon } from "lucide-react";

export function TopNavigation() {
  const { toggleMobileSidebar, toggleCommandPalette } = useUIStore();
  const { isDark, setTheme } = useTheme();

  return (
    <header className="flex h-14 items-center gap-2 border-b border-border bg-card px-4">
      <Button
        variant="ghost"
        size="icon-sm"
        className="lg:hidden"
        onClick={toggleMobileSidebar}
        aria-label="Open sidebar"
      >
        <MenuIcon className="size-4" />
      </Button>

      <div className="flex flex-1 items-center">
        <Button
          variant="outline"
          size="sm"
          className="hidden gap-2 text-muted-foreground sm:inline-flex"
          onClick={toggleCommandPalette}
        >
          <SearchIcon className="size-3.5" />
          <span>Search...</span>
          <kbd className="pointer-events-none ml-2 rounded border border-border bg-muted px-1 py-0.5 text-[10px] font-medium">
            ⌘K
          </kbd>
        </Button>
        <Button
          variant="ghost"
          size="icon-sm"
          className="sm:hidden"
          onClick={toggleCommandPalette}
          aria-label="Search"
        >
          <SearchIcon className="size-4" />
        </Button>
      </div>

      <Separator orientation="vertical" className="h-6" />

      <div className="flex items-center gap-1">
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={() => setTheme(isDark ? "light" : "dark")}
          aria-label={isDark ? "Switch to light mode" : "Switch to dark mode"}
        >
          {isDark ? <SunIcon className="size-4" /> : <MoonIcon className="size-4" />}
        </Button>

        <Button variant="ghost" size="icon-sm" aria-label="User menu">
          <UserIcon className="size-4" />
        </Button>
      </div>
    </header>
  );
}
