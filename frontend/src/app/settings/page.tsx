"use client";
import { Badge } from "@/components/ui/badge";
import { Card, CardTitle } from "@/components/ui/card";
import { LlmCard } from "@/components/status";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { PageHeader } from "@/components/ui/page-header";
import { ErrorState } from "@/components/ui/state";

export default function Settings() {
  const { data, error } = useApi(api.config);
  return (
    <>
      <PageHeader title="Settings" description="Read-only view of how the app is configured." />
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
        <LlmCard />
        <Card>
          <CardTitle>Configuration (read-only)</CardTitle>
          {error && <ErrorState title="The configuration could not be loaded" message={error} />}
          {data && (
            <dl className="space-y-2 text-sm">
              {Object.entries(data.databases).map(([k, v]) => (
                <div key={k} className="flex min-w-0 justify-between gap-4">
                  <dt>{k}.db</dt>
                  <dd className="min-w-0 truncate text-muted-foreground" title={v}>{v}</dd>
                </div>
              ))}
              <div className="flex min-w-0 justify-between gap-4">
                <dt>Generated documents</dt>
                <dd className="min-w-0 truncate text-muted-foreground" title={data.generated_dir}>{data.generated_dir}</dd>
              </div>
              <div className="flex min-w-0 justify-between gap-4">
                <dt>Legacy Gemini key</dt>
                <dd>
                  <Badge tone={data.gemini_api_key_set ? "warn" : "neutral"}>{data.gemini_api_key_set ? "set" : "not set"}</Badge>
                </dd>
              </div>
            </dl>
          )}
          {data && <p className="mt-3 text-sm text-muted-foreground">The Gemini key is used only by the old command-line tailoring command. This app does not use it.</p>}
          <p className="mt-4 text-xs text-muted-foreground">Change values in .env (see .env.example) and restart the backend.</p>
        </Card>
      </div>
    </>
  );
}
