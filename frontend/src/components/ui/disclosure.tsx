import { ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";

/** A collapsed-by-default section for things the user needs sometimes, not every visit. Native <details>: keyboard and screen-reader ready. */
export function Disclosure({
  title,
  summary,
  defaultOpen,
  className,
  children,
}: {
  title: string;
  summary?: string;
  defaultOpen?: boolean;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <details open={defaultOpen} className={cn("group rounded-lg border border-border bg-card text-card-foreground", className)}>
      <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 rounded-lg px-5 py-3 text-sm font-semibold [&::-webkit-details-marker]:hidden">
        <ChevronRight size={16} aria-hidden className="text-muted-foreground group-open:rotate-90" />
        {title}
        {summary && <span className="font-normal text-muted-foreground">{summary}</span>}
      </summary>
      <div className="px-5 pb-5">{children}</div>
    </details>
  );
}
