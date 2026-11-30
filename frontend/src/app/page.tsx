import type { Metadata } from "next";
import { DashboardSummary } from "@/components/dashboard-summary";
import { SystemStrip } from "@/components/status";
import { RecentlyApplied } from "@/components/recent-applied";
import { PageHeader } from "@/components/ui/page-header";

// The root layout's title template only applies to child segments, so spell the dashboard title out.
export const metadata: Metadata = { title: { absolute: "Dashboard - Sponsorship Jobs" } };

export default function Dashboard() {
  return (
    <>
      <PageHeader title="Dashboard" description="What needs your attention, what you have applied to, and whether the local app is healthy." />
      <div className="space-y-6">
        <DashboardSummary />
        <RecentlyApplied compact />
        <SystemStrip />
      </div>
    </>
  );
}
