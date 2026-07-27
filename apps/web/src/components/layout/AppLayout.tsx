"use client";

import type { ReactNode } from "react";
import { Sidebar } from "@/components/navigation/Sidebar";
import { TopNavigation } from "@/components/navigation/TopNavigation";

interface AppLayoutProps {
  children: ReactNode;
}

export function AppLayout({ children }: AppLayoutProps) {
  return (
    <div className="flex h-screen overflow-hidden bg-background">
      <Sidebar />
      <div className="flex flex-1 flex-col overflow-hidden">
        <TopNavigation />
        <main className="flex-1 overflow-auto">{children}</main>
      </div>
    </div>
  );
}
