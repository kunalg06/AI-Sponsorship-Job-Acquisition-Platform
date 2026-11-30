"use client";
import Link from "next/link";
import { CircleAlert } from "lucide-react";
import { api, type JobRow } from "@/lib/api";
import { SponsorBadge } from "@/components/verdicts";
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
      className="flex flex-col gap-1 bg-card px-5 py-4 hover:bg-muted"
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
      href: "/jobs?review=1",
      hint: "Sponsor result waiting for your decision",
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

  const queue = (list ?? []).filter(needsReview).slice(0, 3);
  const queueTotal = (list ?? []).filter(needsReview).length;
  const error = jobs.error ?? reminders.error;
  return (
    <section aria-label="Summary">
      <div className="grid gap-px overflow-hidden rounded-lg border border-border bg-border md:grid-cols-4">
        {stats.map((s) => (
          <StatCell key={s.label} stat={s} />
        ))}
      </div>
      {queue.length > 0 && (
        <div className="mt-3 rounded-lg border border-border bg-card px-5 py-4">
          <h2 className="mb-2 text-sm font-semibold">Waiting for your decision</h2>
          <ul className="space-y-1 text-sm">
            {queue.map((j) => (
              <li key={j.id} className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <Link className="inline-flex min-h-9 items-center font-medium text-primary underline pointer-coarse:min-h-11" href={`/jobs/${j.id}`}>{j.job_title}</Link>
                <span className="text-muted-foreground">{j.company_name ?? "Employer not identified"}</span>
                <SponsorBadge status={j.sponsor_status} override={j.sponsor_override} />
              </li>
            ))}
          </ul>
          {queueTotal > queue.length && <Link className="mt-1 inline-flex min-h-9 items-center text-sm text-primary underline" href="/jobs?review=1">See all {queueTotal}</Link>}
        </div>
      )}
      {error && (
        <p role="alert" className="mt-2 text-sm text-danger">
          Some numbers could not load. Check the System card below; the backend may not be running.
        </p>
      )}
    </section>
  );
}
