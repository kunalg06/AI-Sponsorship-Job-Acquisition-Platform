"use client";
import Link from "next/link";
import { CircleAlert } from "lucide-react";
import { api, type JobRow } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

// Same rule as the Jobs page: a stage that needs review, or a sponsor result the user has not yet settled.
const needsReview = (j: JobRow) =>
  j.workflow_stage === "REVIEW_REQUIRED" ||
  (j.sponsor_status !== null && ["fuzzy_match", "cannot_verify"].includes(j.sponsor_status) && !j.sponsor_override);

type Stat = { label: string; value: number | null; href: string; hint: string; attention?: boolean };

function StatCell({ stat }: { stat: Stat }) {
  const urgent = stat.attention && (stat.value ?? 0) > 0;
  return (
    <Link
      href={stat.href}
      className="group flex flex-col gap-1 px-5 py-4 hover:bg-muted/60 first:rounded-l-lg last:rounded-r-lg max-md:first:rounded-t-lg max-md:last:rounded-b-lg"
    >
      <span className="text-[13px] font-medium leading-[18px] text-muted-foreground">{stat.label}</span>
      <span className={cn("flex items-center gap-2 text-3xl font-semibold leading-9 tabular-nums", urgent ? "text-warning" : "text-foreground")}>
        {stat.value ?? "-"}
        {urgent && <CircleAlert size={18} aria-hidden />}
      </span>
      <span className="text-xs leading-4 text-muted-foreground">{stat.hint}</span>
    </Link>
  );
}

export function DashboardSummary() {
  const jobs = useApi(api.jobs);
  const reminders = useApi(api.reminders);

  const list = jobs.data;
  const stats: Stat[] = [
    {
      label: "Need your review",
      value: list ? list.filter(needsReview).length : null,
      href: "/jobs",
      hint: "Unsettled sponsor result or stage",
      attention: true,
    },
    {
      label: "Follow-ups due",
      value: reminders.data ? reminders.data.length : null,
      href: "/applications",
      hint: "Applications past a follow-up date",
      attention: true,
    },
    {
      label: "Applied",
      value: list ? list.filter((j) => j.applied_status === "applied").length : null,
      href: "/applications",
      hint: "Marked by you",
    },
    {
      label: "Jobs tracked",
      value: list ? list.length : null,
      href: "/jobs",
      hint: "All pasted or imported",
    },
  ];

  const error = jobs.error ?? reminders.error;
  return (
    <section aria-label="Summary">
      <div className="grid divide-border rounded-lg border border-border bg-card max-md:divide-y md:grid-cols-4 md:divide-x">
        {stats.map((s) => (
          <StatCell key={s.label} stat={s} />
        ))}
      </div>
      {error && (
        <p role="alert" className="mt-2 text-sm text-danger">
          Some numbers could not load: {error}
        </p>
      )}
    </section>
  );
}
