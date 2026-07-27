"use client";

import Link from "next/link";
import { ChevronRightIcon, HomeIcon } from "lucide-react";

export interface BreadcrumbItem {
  label: string;
  href?: string;
}

interface BreadcrumbsProps {
  items: BreadcrumbItem[];
}

export function Breadcrumbs({ items }: BreadcrumbsProps) {
  return (
    <nav aria-label="Breadcrumb" className="flex items-center gap-1 text-sm">
      <Link
        href="/"
        className="flex items-center text-muted-foreground transition-colors hover:text-foreground"
      >
        <HomeIcon className="size-3.5" />
      </Link>
      {items.map((item, index) => (
        <span key={item.label} className="flex items-center gap-1">
          <ChevronRightIcon className="size-3.5 text-muted-foreground" />
          {item.href ? (
            <Link
              href={item.href}
              className="text-muted-foreground transition-colors hover:text-foreground"
            >
              {item.label}
            </Link>
          ) : (
            <span
              className={
                index === items.length - 1
                  ? "font-medium text-foreground"
                  : "text-muted-foreground"
              }
            >
              {item.label}
            </span>
          )}
        </span>
      ))}
    </nav>
  );
}
