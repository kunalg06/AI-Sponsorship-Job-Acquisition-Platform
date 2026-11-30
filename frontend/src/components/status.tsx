"use client";
import { RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

export function HealthCard() {
  const { data, error, loading, reload } = useApi(api.health);
  return (
    <Card>
      <div className="flex items-center justify-between">
        <CardTitle>Backend &amp; databases</CardTitle>
        <Button onClick={reload} aria-label="Refresh health">
          <RefreshCw size={14} aria-hidden /> Refresh
        </Button>
      </div>
      {loading && !data && <p className="text-sm text-muted-foreground">Checking...</p>}
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {data && (
        <>
          <Badge tone={data.status === "ok" ? "ok" : "warn"}>{data.status}</Badge>
          <ul className="mt-3 space-y-1.5 text-sm">
            {Object.entries(data.databases).map(([name, d]) => (
              <li key={name} className="flex justify-between">
                <span>{name}.db</span>
                <span className={d.readable ? "text-muted-foreground" : "text-danger"}>
                  {d.readable ? `${d.rows} rows` : d.exists ? "unreadable" : "missing"}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </Card>
  );
}

// Dashboard version: one quiet card, since healthy infrastructure is not the headline. Same data as the two full cards.
export function SystemStrip() {
  const health = useApi(api.health);
  const llm = useApi(api.llmStatus);
  const ready = llm.data?.reachable && llm.data?.model_installed;
  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <CardTitle className="mb-0">System</CardTitle>
        <Button size="sm" variant="ghost" onClick={() => { health.reload(); llm.reload(); }} aria-label="Refresh health">
          <RefreshCw size={14} aria-hidden /> Refresh
        </Button>
      </div>
      {(health.error || llm.error) && (
        <p role="alert" className="mt-2 text-sm text-danger">{health.error ?? llm.error}</p>
      )}
      <dl className="mt-3 grid gap-x-8 gap-y-2 text-sm sm:grid-cols-2">
        <div className="flex items-center justify-between gap-3">
          <dt className="text-muted-foreground">Backend</dt>
          <dd>{health.data ? <Badge tone={health.data.status === "ok" ? "ok" : "warn"}>{health.data.status}</Badge> : <span className="text-muted-foreground">Checking...</span>}</dd>
        </div>
        <div className="flex items-center justify-between gap-3">
          <dt className="text-muted-foreground">Local model (Ollama)</dt>
          <dd>
            {llm.data ? <Badge tone={ready ? "ok" : "warn"}>{ready ? "ready" : llm.data.reachable ? "model missing" : "offline"}</Badge> : <span className="text-muted-foreground">Checking...</span>}
          </dd>
        </div>
        {health.data &&
          Object.entries(health.data.databases).map(([name, d]) => (
            <div key={name} className="flex items-center justify-between gap-3">
              <dt>{name}.db</dt>
              <dd className={cn("tabular-nums", d.readable ? "text-muted-foreground" : "text-danger")}>
                {d.readable ? `${d.rows} ${d.rows === 1 ? "row" : "rows"}` : d.exists ? "unreadable" : "missing"}
              </dd>
            </div>
          ))}
      </dl>
      {health.data?.status === "degraded" && <p className="mt-3 text-sm text-muted-foreground">Backend is running but a database above is missing or unreadable, so pages that use it may be empty.</p>}
      {llm.data?.hint && <p className="mt-3 text-sm text-muted-foreground">{llm.data.hint}</p>}
    </Card>
  );
}

export function LlmCard() {
  const { data, error, loading } = useApi(api.llmStatus);
  const ready = data?.reachable && data?.model_installed;
  return (
    <Card>
      <CardTitle>Local model (Ollama)</CardTitle>
      {loading && !data && <p className="text-sm text-muted-foreground">Checking...</p>}
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {data && (
        <>
          <Badge tone={ready ? "ok" : "warn"}>{ready ? "ready" : data.reachable ? "model missing" : "offline"}</Badge>
          {data.hint && <p className="mt-3 text-sm text-muted-foreground">{data.hint}</p>}
        </>
      )}
    </Card>
  );
}
