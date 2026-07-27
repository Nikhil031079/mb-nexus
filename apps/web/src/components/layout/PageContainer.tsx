import type { ReactNode } from "react";
import { Breadcrumbs, type BreadcrumbItem } from "@/components/navigation/Breadcrumbs";

interface PageContainerProps {
  children: ReactNode;
  title?: string;
  breadcrumbs?: BreadcrumbItem[];
  actions?: ReactNode;
}

export function PageContainer({ children, title, breadcrumbs, actions }: PageContainerProps) {
  return (
    <div className="flex flex-1 flex-col">
      {(breadcrumbs || title || actions) && (
        <div className="flex flex-col gap-2 border-b border-border px-6 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-col gap-1">
            {breadcrumbs && breadcrumbs.length > 0 && <Breadcrumbs items={breadcrumbs} />}
            {title && <h1 className="text-lg font-semibold text-foreground">{title}</h1>}
          </div>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className="flex-1 p-6">{children}</div>
    </div>
  );
}
