"use client";

import { useUIStore } from "@/store";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { MenuIcon, XIcon } from "lucide-react";

export function Sidebar() {
  const { sidebarCollapsed, mobileSidebarOpen, toggleSidebar, setMobileSidebarOpen } =
    useUIStore();

  return (
    <>
      {/* Desktop sidebar */}
      <aside
        className={`hidden lg:flex lg:flex-col lg:border-r lg:border-border lg:bg-card lg:transition-all lg:duration-200 ${
          sidebarCollapsed ? "lg:w-16" : "lg:w-60"
        }`}
      >
        <div className="flex h-14 items-center gap-2 px-4">
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={toggleSidebar}
            aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            <MenuIcon className="size-4" />
          </Button>
          {!sidebarCollapsed && (
            <span className="text-sm font-semibold text-foreground">MB Nexus</span>
          )}
        </div>
        <Separator />
        <ScrollArea className="flex-1 px-2 py-2">
          <nav className="flex flex-col gap-1">
            <span className="px-2 py-1 text-xs font-medium text-muted-foreground">
              {sidebarCollapsed ? "" : "Navigation"}
            </span>
          </nav>
        </ScrollArea>
        <Separator />
        <div className="flex items-center px-4 py-3">
          {!sidebarCollapsed && (
            <span className="text-xs text-muted-foreground">v0.1.0</span>
          )}
        </div>
      </aside>

      {/* Mobile sidebar */}
      <Sheet open={mobileSidebarOpen} onOpenChange={setMobileSidebarOpen}>
        <SheetContent side="left" showCloseButton={false} className="w-60 p-0">
          <SheetHeader className="flex flex-row items-center justify-between border-b border-border px-4 py-3">
            <SheetTitle className="text-sm font-semibold">MB Nexus</SheetTitle>
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={() => setMobileSidebarOpen(false)}
            >
              <XIcon className="size-4" />
            </Button>
          </SheetHeader>
          <ScrollArea className="flex-1 px-2 py-2">
            <nav className="flex flex-col gap-1">
              <span className="px-2 py-1 text-xs font-medium text-muted-foreground">
                Navigation
              </span>
            </nav>
          </ScrollArea>
        </SheetContent>
      </Sheet>
    </>
  );
}
