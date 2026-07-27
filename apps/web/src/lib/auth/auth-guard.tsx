"use client";

import type { ReactNode } from "react";
import { useAuth } from "./auth-context";

interface AuthGuardProps {
  children: ReactNode;
  mode?: "protected" | "public";
  fallback?: ReactNode;
}

export function AuthGuard({
  children,
  mode = "protected",
  fallback,
}: AuthGuardProps) {
  const { isAuthenticated, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div className="flex h-screen items-center justify-center bg-background">
        <div className="flex flex-col items-center gap-2">
          <div className="size-8 animate-spin rounded-full border-2 border-border border-t-foreground" />
          <span className="text-sm text-muted-foreground">Loading...</span>
        </div>
      </div>
    );
  }

  if (mode === "protected" && !isAuthenticated) {
    return (
      fallback ?? (
        <div className="flex h-screen items-center justify-center bg-background">
          <div className="flex flex-col items-center gap-2">
            <span className="text-sm text-muted-foreground">
              Authentication required.
            </span>
          </div>
        </div>
      )
    );
  }

  if (mode === "public" && isAuthenticated) {
    return (
      fallback ?? (
        <div className="flex h-screen items-center justify-center bg-background">
          <div className="flex flex-col items-center gap-2">
            <span className="text-sm text-muted-foreground">
              Already authenticated.
            </span>
          </div>
        </div>
      )
    );
  }

  return <>{children}</>;
}
