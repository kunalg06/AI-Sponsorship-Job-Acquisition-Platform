"use client";
import Link from "next/link";
import { useCallback, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { PostingLink, sourceLabel } from "@/components/source";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { SponsorBadge, StageBadge } from "@/components/verdicts";
import { api, ApiError, type DuplicateRef, type Extraction, type ImportReport } from "@/lib/api";
import { useApi } from "@/lib/use-api";

const field = "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm";

export default function Jobs() {
  const list = useApi(api.jobs);
  const [text, setText] = useState("");
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [dupes, setDupes] = useState<{ duplicates: DuplicateRef[]; extraction: Extraction } | null>(null);
  const [report, setReport] = useState<ImportReport | null>(null);

  const submit = useCallback(
    async (confirm?: { extraction: Extraction }) => {
      setBusy(true);
      setError(null);
      try {
        const res = await api.intake({ raw_text: text, apply_url: url.trim() || null, ...(confirm ? { extraction: confirm.extraction, confirm_new: true } : {}) });
        if (res.outcome === "duplicate_review") {
          setDupes(res);
        } else {
          setDupes(null);
          setText("");
          setUrl("");
        }
        await list.reload();
      } catch (e) {
        setError(e instanceof ApiError ? e : new ApiError("Unexpected error"));
      } finally {
        setBusy(false);
      }
    },
    [text, url, list],
  );

  async function onFile(file: File) {
    setBusy(true);
    setError(null);
    setReport(null);
    try {
      const bytes = new Uint8Array(await file.arrayBuffer());
      let bin = "";
      bytes.forEach((b) => (bin += String.fromCharCode(b)));
      setReport(await api.importDigest(file.name, btoa(bin)));
      await list.reload();
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError("Unexpected error"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <h1 className="mb-6 text-xl font-semibold">Jobs</h1>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
        <Card>
          <CardTitle>Add a job (paste the posting text)</CardTitle>
          <label className="mb-1 block text-xs text-muted-foreground" htmlFor="posting">Posting text</label>
          <textarea id="posting" className={`${field} h-44`} value={text} onChange={(e) => setText(e.target.value)} placeholder="Paste the full job posting here" />
          <label className="mb-1 mt-3 block text-xs text-muted-foreground" htmlFor="url">Application URL (optional, kept as a reference only; never fetched)</label>
          <input id="url" className={field} value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://" />
          <div className="mt-3 flex items-center gap-3">
            <Button onClick={() => submit()} disabled={busy || !text.trim()}>{busy ? "Working... (local model can take a minute)" : "Extract and check"}</Button>
          </div>
          {error && (
            <p role="alert" className="mt-3 text-sm text-danger">
              {error.message} {error.retryable && "You can retry; your text is still here."}
            </p>
          )}
        </Card>

        {dupes && (
          <Card className="border-warning">
            <CardTitle>Possible duplicate - nothing has been saved</CardTitle>
            <ul className="mb-3 space-y-1 text-sm">
              {dupes.duplicates.map((d) => (
                <li key={d.id}>
                  <Link className="text-primary underline" href={`/jobs/${d.id}`}>#{d.id} {d.job_title}</Link> at {d.company_name ?? "unknown employer"} ({d.reason})
                </li>
              ))}
            </ul>
            <div className="flex gap-3">
              <Button onClick={() => submit({ extraction: dupes.extraction })} disabled={busy}>Add as a separate job anyway</Button>
              <Button onClick={() => setDupes(null)}>Cancel</Button>
            </div>
          </Card>
        )}

        <Card>
          <CardTitle>Import a job digest (.csv or .xlsx)</CardTitle>
          <input type="file" accept=".csv,.xlsx" aria-label="Digest file" disabled={busy} onChange={(e) => e.target.files?.[0] && onFile(e.target.files[0])} className="text-sm" />
          {report && (
            <div className="mt-3 space-y-1 text-sm" role="status">
              <p>{report.imported.length} imported, {report.duplicates.length} duplicates skipped, {report.skipped.length} rows skipped, of {report.rows_read} read.</p>
              {report.skipped.map((s) => <p key={s.row} className="text-warning">Row {s.row}: {s.reason}</p>)}
              {report.missing_columns.length > 0 && <p className="text-muted-foreground">Columns not found: {report.missing_columns.join(", ")}.</p>}
            </div>
          )}
        </Card>

        <Card>
          <CardTitle>All jobs</CardTitle>
          <p className="mb-3 text-xs text-muted-foreground">Jobs here come only from postings you paste and digest files you import. Nothing is scraped or fetched from job boards; the link is the one you saved with the posting.</p>
          {list.error && <p role="alert" className="text-sm text-danger">{list.error}</p>}
          {list.data && list.data.length === 0 && <p className="text-sm text-muted-foreground">No jobs yet. Paste a posting or import a digest above.</p>}
          {list.data && list.data.length > 0 && (
            <div className="overflow-x-auto"><table className="w-full min-w-[48rem] text-left text-sm">
              <thead className="text-xs text-muted-foreground"><tr><th className="py-2">Role</th><th>Sponsor</th><th>Salary</th><th>Match</th><th>Stage</th><th>Source</th></tr></thead>
              <tbody>
                {list.data.map((j) => (
                  <tr key={j.id} className="border-t border-border">
                    <td className="py-2 pr-3">
                      <Link className="text-primary underline" href={`/jobs/${j.id}`}>{j.job_title}</Link>
                      <div className="text-xs text-muted-foreground">{j.company_name ?? "Employer not identified"}{j.location ? ` - ${j.location}` : ""}</div>
                    </td>
                    <td><SponsorBadge status={j.sponsor_status} override={j.sponsor_override} /></td>
                    <td className="pr-3 text-sm">{j.salary_raw ?? ""}</td>
                    <td>
                      {j.match_score !== null ? <Badge>{j.match_score}%</Badge> : <Badge>Not scored</Badge>}
                      {j.imported_match_score !== null && <div className="text-xs text-muted-foreground">imported: {j.imported_match_score}%</div>}
                    </td>
                    <td><StageBadge stage={j.workflow_stage} /></td>
                    <td className="py-2 text-xs"><div className="text-muted-foreground">{sourceLabel(j.source)}</div><PostingLink url={j.apply_url} label="Open posting" /></td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          )}
        </Card>
      </div>
    </>
  );
}
