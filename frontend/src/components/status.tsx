"use client";
import { RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";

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
