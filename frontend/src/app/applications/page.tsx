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
        <RecentlyApplied />
        <Card>
          <CardTitle>Follow-ups due (day 3, 7, 14)</CardTitle>
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          {due.error && <p role="alert" className="text-sm text-danger">{due.error}</p>}
          {due.data && due.data.length === 0 && <p className="text-sm text-muted-foreground">Nothing due. Reminders appear here only; nothing is ever sent for you.</p>}
          <ul className="space-y-2">
            {due.data?.map((r) => (
              <li key={r.job_id} className="flex items-center justify-between gap-3 text-sm">
                <span>
                  <Badge tone="warn">Day {r.milestone} follow-up</Badge>{" "}
                  <Link className="inline-flex min-h-9 items-center text-primary underline pointer-coarse:min-h-11" href={`/jobs/${r.job_id}`}>{r.job_title}</Link> at {r.company_name ?? "unknown employer"}
                </span>
                <Button size="sm" variant="primary" onClick={() => done(r.job_id, r.milestone)}>Mark follow-up done</Button>
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <CardTitle>Applied</CardTitle>
          {apps.data && apps.data.length === 0 && <p className="text-sm text-muted-foreground">No applications recorded yet. Use "I applied" on a job.</p>}
          <ul className="space-y-1.5 text-sm">
            {apps.data?.map((a) => (
              <li key={a.id}>
                <Link className="inline-flex min-h-9 items-center text-primary underline pointer-coarse:min-h-11" href={`/jobs/${a.id}`}>{a.job_title}</Link> at {a.company_name ?? "unknown employer"} - applied {new Date(a.applied_at).toLocaleDateString("en-GB")}
                {a.due_milestone ? <> <Badge tone="warn">follow-up due</Badge></> : null}
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}
