import { HealthCard, LlmCard } from "@/components/status";
import { RecentlyApplied } from "@/components/recent-applied";

export default function Dashboard() {
  return (
    <>
      <h1 className="mb-6 text-xl font-semibold">Dashboard</h1>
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
