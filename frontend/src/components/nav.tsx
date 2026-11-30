"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect } from "react";
import { Briefcase, FileUser, LayoutDashboard, ListChecks, Map, Settings } from "lucide-react";
import { api } from "@/lib/api";
import { needsReview } from "@/lib/job-rules";
import { useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

const items = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/jobs", label: "Jobs", icon: Briefcase },
  { href: "/profile", label: "Profile", icon: FileUser },
  { href: "/applications", label: "Applications", icon: ListChecks },
  { href: "/roadmap", label: "Roadmap", icon: Map },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function Nav() {
  const path = usePathname();
  const jobs = useApi(api.jobs);
  const reminders = useApi(api.reminders);
  // Counts follow the user around: refresh them whenever they move to another page. Failures stay quiet; the pages say what is wrong.
  const { reload: reloadJobs } = jobs;
  const { reload: reloadReminders } = reminders;
  useEffect(() => {
    void reloadJobs();
    void reloadReminders();
  }, [path, reloadJobs, reloadReminders]);

  const counts: Record<string, { n: number; what: string }> = {
    "/jobs": { n: (jobs.data ?? []).filter(needsReview).length, what: "needing review" },
    "/applications": { n: reminders.data?.length ?? 0, what: "follow-ups due" },
  };

  return (
    <nav aria-label="Main" className="flex flex-row flex-wrap gap-1 md:flex-col">
      {items.map(({ href, label, icon: Icon }) => {
        const active = href === "/" ? path === "/" : path.startsWith(href);
        const count = counts[href];
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex min-h-9 items-center gap-3 rounded-lg px-3 py-2 text-sm pointer-coarse:min-h-11",
              active ? "bg-muted font-medium text-foreground" : "text-muted-foreground hover:bg-muted/60 hover:text-foreground",
            )}
          >
            <Icon size={16} aria-hidden /> {label}
            {count && count.n > 0 && (
              <span className="ml-auto rounded-full bg-warning/15 px-2 text-xs font-medium tabular-nums text-warning">
                {count.n}
                <span className="sr-only"> {count.what}</span>
              </span>
            )}
          </Link>
        );
      })}
    </nav>
  );
}
