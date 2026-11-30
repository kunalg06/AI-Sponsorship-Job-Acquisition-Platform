import type { Metadata } from "next";
import { HealthCard, LlmCard } from "@/components/status";
import { RecentlyApplied } from "@/components/recent-applied";
import { PageHeader } from "@/components/ui/page-header";

// The root layout's title template only applies to child segments, so spell the dashboard title out.
export const metadata: Metadata = { title: { absolute: "Dashboard - Sponsorship Jobs" } };

export default function Dashboard() {
  return (
    <>
      <PageHeader title="Dashboard" description="Health of the local app and what you have applied to." />
      <div className="grid gap-4 md:grid-cols-2">
        <HealthCard />
        <LlmCard />
      </div>
      <div className="mt-4">
        <RecentlyApplied />
      </div>
    </>
  );
}
