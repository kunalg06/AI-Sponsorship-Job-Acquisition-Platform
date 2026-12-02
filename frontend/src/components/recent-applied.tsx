"use client";
import Link from "next/link";
import { Badge } from "@/components/ui/badge";
import { Card, CardTitle } from "@/components/ui/card";
import { AdvertBadge, SponsorBadge } from "@/components/verdicts";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";

const KIND: Record<string, string> = {
  resume_pdf: "Tailored resume (PDF)",
  resume_docx: "Tailored resume (.docx)",
  cover_letter_pdf: "Cover letter (PDF)",
  cover_letter_docx: "Cover letter (.docx)",
  resume_ats_txt: "Resume, plain text",
};
const ORDER = ["resume_pdf", "resume_docx", "cover_letter_pdf", "cover_letter_docx", "resume_ats_txt"];

// `compact` (dashboard): the latest few, without the saved-folder path; the full list lives on Applications.
const COMPACT_LIMIT = 5;

export function RecentlyApplied({ compact = false, title = "Recently applied", followUpDue }: { compact?: boolean; title?: string; followUpDue?: Set<number> }) {
  const { data: all, error } = useApi(api.recentApplications);
  const data = compact && all ? all.slice(0, COMPACT_LIMIT) : all;
  return (
    <Card>
      <div className="flex items-baseline justify-between gap-3">
        <CardTitle>{title}</CardTitle>
        {compact && all && all.length > COMPACT_LIMIT && (
          <Link className="mb-3 text-sm text-primary underline" href="/applications">View all {all.length}</Link>
        )}
      </div>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      {data && data.length === 0 && (
        <p className="text-sm text-muted-foreground">
          Nothing yet. After you apply yourself, press "I applied" on the job and it appears here with the resume and cover letter you used.
        </p>
      )}
      <ul className="space-y-4">
        {data?.map((a) => (
          <li key={a.id} className="border-t border-border pt-3 first:border-t-0 first:pt-0">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <Link className="inline-flex min-h-9 items-center font-medium text-primary underline pointer-coarse:min-h-11" href={`/jobs/${a.id}`}>{a.job_title}</Link>
              <span>at {a.company_name ?? "employer not identified"}</span>
              <span className="text-muted-foreground">applied {new Date(a.applied_at).toLocaleDateString("en-GB")}</span>
              <SponsorBadge status={a.sponsor_status} override={a.sponsor_override} />
              <AdvertBadge flag={a.sponsorship_flag} />
              {a.match_score !== null && <Badge>{a.match_score}% match</Badge>}
              {followUpDue?.has(a.id) && <Badge tone="warn">follow-up due</Badge>}
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              {[a.location, a.salary_raw].filter(Boolean).join(" - ")}
            </p>
            {a.documents.length === 0 ? (
              <p className="mt-2 text-sm text-muted-foreground">No tailored documents were generated for this job.</p>
            ) : (
              <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm">
                {[...a.documents]
                  .sort((x, y) => ORDER.indexOf(x.kind) - ORDER.indexOf(y.kind))
                  .map((d) =>
                    d.exists ? (
                      <li key={d.id}>
                        <a className="inline-flex min-h-9 items-center text-primary underline pointer-coarse:min-h-11" href={`/api/documents/${d.id}/download`}>{KIND[d.kind] ?? d.kind}</a>
                      </li>
                    ) : (
                      <li key={d.id} className="text-muted-foreground">{KIND[d.kind] ?? d.kind} (file missing)</li>
                    ),
                  )}
              </ul>
            )}
            {!compact && a.folder && <p className="mt-1 break-all text-xs text-muted-foreground">Saved in: {a.folder}</p>}
          </li>
        ))}
      </ul>
    </Card>
  );
}
