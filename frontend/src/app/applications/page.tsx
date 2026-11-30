"use client";
import Link from "next/link";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { RecentlyApplied } from "@/components/recent-applied";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState } from "@/components/ui/state";

export default function Applications() {
  const apps = useApi(api.applications);
  const due = useApi(api.reminders);
  const [error, setError] = useState<string | null>(null);

  async function done(jobId: number, milestone: number) {
    setError(null);
    try {
      await api.completeReminder(jobId, milestone);
      await Promise.all([due.reload(), apps.reload()]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed");
    }
  }

  return (
    <>
      <PageHeader title="Applications" description="What you applied to, with the files you used, and follow-ups that are due." />
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
        <RecentlyApplied title="Applied" followUpDue={new Set((apps.data ?? []).filter((a) => a.due_milestone).map((a) => a.id))} />
        {apps.data && apps.data.length > 30 && <p className="text-sm text-muted-foreground">Showing the 30 most recent of {apps.data.length} applications.</p>}
        <Card>
          <CardTitle>Follow-ups due (day 3, 7, 14)</CardTitle>
          {error && <ErrorState title="That follow-up could not be saved" message={error} />}
          {due.error && <ErrorState title="Follow-ups could not be loaded" message={due.error} />}
          {due.data && due.data.length === 0 && <EmptyState>Nothing due. Reminders appear here only; nothing is ever sent for you.</EmptyState>}
          <ul className="space-y-2">
            {due.data?.map((r) => (
              <li key={r.job_id} className="flex items-center justify-between gap-3 text-sm">
                <span>
                  <Badge tone="warn">Day {r.milestone} follow-up</Badge>{" "}
                  <Link className="inline-flex min-h-9 items-center text-primary underline pointer-coarse:min-h-11" href={`/jobs/${r.job_id}`}>{r.job_title}</Link> at {r.company_name ?? "unknown employer"}
                </span>
                <Button variant="primary" onClick={() => done(r.job_id, r.milestone)}>Mark follow-up done</Button>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}
