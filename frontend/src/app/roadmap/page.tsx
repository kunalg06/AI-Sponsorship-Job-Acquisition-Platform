"use client";
import { useState } from "react";
import { Card, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState } from "@/components/ui/state";

export default function Roadmap() {
  const { data, error, reload } = useApi(api.roadmap);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  async function set(id: number, status: string) {
    setSaveError(null);
    setSaved(null);
    try {
      await api.setMilestone(id, status);
      await reload();
      setSaved("Milestone status saved.");
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : "Failed");
    }
  }

  const done = data?.milestones.filter((m) => m.status === "done").length ?? 0;
  return (
    <>
      <PageHeader title="Roadmap" description="Preparation milestones toward your goal." />
      {error && <ErrorState title="The roadmap could not be loaded" message={error} />}
      {saveError && <ErrorState title="That change could not be saved" message={saveError} />}
      <p role="status" className={saved ? "mb-3 text-sm text-success" : "sr-only"}>{saved}</p>
      {data && (
        <Card>
          <CardTitle>{data.goal ? `${data.goal.description} (target ${data.goal.target_date})` : "No goal set"}</CardTitle>
          {data.milestones.length === 0 && <EmptyState>No milestones yet.</EmptyState>}
          {data.milestones.length > 0 && <p className="mb-3 text-sm">{done} of {data.milestones.length} milestones done</p>}
          <ul className="space-y-2">
            {data.milestones.map((m) => (
              <li key={m.id} className="flex items-center justify-between gap-3 text-sm">
                <span><span className="text-muted-foreground">{m.month_label}</span> - {m.title}</span>
                <select
                  aria-label={`Status for ${m.title}`}
                  className="min-h-9 rounded-lg border border-border-strong bg-background px-2 py-1 text-sm pointer-coarse:min-h-11"
                  value={m.status}
                  onChange={(e) => set(m.id, e.target.value)}
                >
                  <option value="pending">Pending</option>
                  <option value="in_progress">In progress</option>
                  <option value="done">Done</option>
                </select>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}
