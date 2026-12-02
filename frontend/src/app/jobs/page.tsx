"use client";
import Link from "next/link";
import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChevronRight, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { PostingLink, sourceLabel } from "@/components/source";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Callout } from "@/components/ui/callout";
import { DeleteConfirm } from "@/components/delete-job";
import { Disclosure } from "@/components/ui/disclosure";
import { Field, inputClass } from "@/components/ui/field";
import { SortHeader, type SortDir } from "@/components/sort-header";
import { AdvertBadge, SPONSOR_LEGEND, SponsorBadge, StageBadge } from "@/components/verdicts";
import { api, ApiError, type DuplicateRef, type Extraction, type ImportReport, type JobRow } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { needsReview } from "@/lib/job-rules";
import { useApi } from "@/lib/use-api";

type SortKey = "role" | "sponsor" | "match" | "stage" | "added";
const SORT_PRESETS: [SortKey, SortDir, string][] = [
  ["added", "desc", "Newest first"],
  ["match", "desc", "Match, highest first"],
  ["role", "asc", "Role, A to Z"],
  ["sponsor", "asc", "Sponsor, most certain first"],
  ["stage", "asc", "Stage"],
];
const SPONSOR_RANK: Record<string, number> = { confirmed: 0, user_confirmed: 0, fuzzy_match: 1, cannot_verify: 2, skipped: 3, not_found: 4 };
// Mirrors the backend's MATCH_THRESHOLD; the job page shows the value the backend reports.
const MATCH_ADVISORY_LINE = 70;

export default function Jobs() {
  const list = useApi(api.jobs);
  const [text, setText] = useState("");
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [dupes, setDupes] = useState<{ duplicates: DuplicateRef[]; extraction: Extraction } | null>(null);
  const [report, setReport] = useState<ImportReport | null>(null);
  const [sort, setSort] = useState<{ key: SortKey; dir: SortDir }>({ key: "added", dir: "desc" });
  const [query, setQuery] = useState("");
  const [reviewOnly, setReviewOnly] = useState(false);
  const [open, setOpen] = useState<Set<number>>(new Set());
  const [deleting, setDeleting] = useState<number | null>(null);
  const [deletedNote, setDeletedNote] = useState<string | null>(null);
  const noteRef = useRef<HTMLParagraphElement | null>(null);

  // The dashboard links here with ?review=1 so "Need your review" lands on exactly those jobs.
  useEffect(() => {
    if (new URLSearchParams(window.location.search).get("review") === "1") setReviewOnly(true);
  }, []);

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    const filtered = (list.data ?? []).filter(
      (j) => (!reviewOnly || needsReview(j)) && (!q || `${j.job_title} ${j.company_name ?? ""} ${j.location ?? ""}`.toLowerCase().includes(q)),
    );
    const val = (j: JobRow): string | number => {
      switch (sort.key) {
        case "role": return j.job_title.toLowerCase();
        case "sponsor": return j.sponsor_override ? -1 : SPONSOR_RANK[j.sponsor_status ?? ""] ?? 9;
        case "match": return j.match_score ?? -1;
        case "stage": return j.workflow_stage ?? "";
        default: return j.created_at;
      }
    };
    const dir = sort.dir === "asc" ? 1 : -1;
    // Under the default order (newest first) the jobs that need a decision lead; any column the user picks sorts plainly.
    const reviewFirst = sort.key === "added" && sort.dir === "desc";
    return [...filtered].sort((a, b) => {
      if (reviewFirst && needsReview(a) !== needsReview(b)) return needsReview(a) ? -1 : 1;
      return (val(a) < val(b) ? -1 : val(a) > val(b) ? 1 : 0) * dir;
    });
  }, [list.data, sort, query, reviewOnly]);
  const sortOptions = SORT_PRESETS.some(([k, d]) => k === sort.key && d === sort.dir)
    ? SORT_PRESETS
    : [...SORT_PRESETS, [sort.key, sort.dir, `Custom: ${sort.key}, ${sort.dir === "asc" ? "ascending" : "descending"}`] as [SortKey, SortDir, string]];
  const hasJobs = (list.data?.length ?? 0) > 0;
  const reviewCount = (list.data ?? []).filter(needsReview).length;
  const toggleSort = (key: SortKey) => setSort((s) => (s.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: key === "match" || key === "added" ? "desc" : "asc" }));
  const toggleOpen = (id: number) => setOpen((o) => { const n = new Set(o); if (n.has(id)) n.delete(id); else n.add(id); return n; });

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

  const listBlock = (
    <Fragment key="list">
        <section aria-labelledby="all-jobs">
          <h2 id="all-jobs" className="mb-2 text-sm font-semibold">All jobs</h2>
          <p className="mb-3 text-sm text-muted-foreground">Jobs here come only from postings you paste and digests you import; nothing is scraped or fetched.</p>
          {reviewCount > 0 && (
            <Callout tone="warn" title={`${reviewCount} ${reviewCount === 1 ? "job needs" : "jobs need"} your review`} className="mb-3">
              The sponsor check is approximate or could not be verified, or a check needs your decision. Open the job to resolve it. Under the default order these are listed first.
            </Callout>
          )}
          {/* Always present, so a screen reader announces the text when it appears. */}
          <p role="status" ref={noteRef} tabIndex={-1} className={deletedNote ? "mb-3 text-sm text-success" : "sr-only"}>{deletedNote}</p>
          {list.error && <p role="alert" className="text-sm text-danger">{list.error}</p>}
          {list.data && list.data.length === 0 && <p className="text-sm text-muted-foreground">No jobs yet. Paste a posting or import a digest above.</p>}
          {list.data && list.data.length > 0 && (
            <>
              <div className="mb-3 flex flex-wrap items-end gap-4">
                <Field id="job-filter" label="Filter" className="w-full max-w-xs">
                  <input id="job-filter" type="search" className={inputClass} value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Role, company or location" />
                </Field>
                <label className="flex min-h-9 items-center gap-2 text-[13px]">
                  <input type="checkbox" checked={reviewOnly} onChange={(e) => setReviewOnly(e.target.checked)} className="size-5 accent-[var(--primary)]" />
                  Needs review only
                </label>
                <p className="ml-auto text-xs text-muted-foreground" role="status">{rows.length} of {list.data.length} shown</p>
              </div>
              <Disclosure title="What the sponsor labels mean" className="mb-3">
                <dl className="space-y-2 text-sm">
                  {SPONSOR_LEGEND.map(([label, meaning]) => (
                    <div key={label} className="grid gap-x-4 sm:grid-cols-[14rem_1fr]">
                      <dt className="font-medium">{label}</dt>
                      <dd className="text-muted-foreground">{meaning}</dd>
                    </div>
                  ))}
                </dl>
              </Disclosure>
              {rows.length === 0 && <p className="text-sm text-muted-foreground">No jobs match this filter.</p>}
              {rows.length > 0 && (
                // The table adapts to the room it is given, not the window: with the sidebar showing, a 900px window leaves the
                // list about 600px, so below 56rem of container width each job stacks into one row instead of scrolling sideways.
                <div className="@container">
                  <div className="mb-3 @4xl:hidden">
                    <Field id="job-sort" label="Sort by" className="max-w-xs">
                      <select id="job-sort" className={inputClass} value={`${sort.key}:${sort.dir}`} onChange={(e) => { const [key, dir] = e.target.value.split(":"); setSort({ key: key as SortKey, dir: dir as SortDir }); }}>
                        {sortOptions.map(([key, dir, label]) => <option key={`${key}:${dir}`} value={`${key}:${dir}`}>{label}</option>)}
                      </select>
                    </Field>
                  </div>
                  <div className="overflow-x-auto">
                  <table role="table" className="w-full text-left text-sm @max-4xl:block">
                    <caption className="sr-only">
                      <span className="@max-4xl:hidden">Jobs, sortable by column. Use the Details button on a row for more.</span>
                      <span className="@4xl:hidden">Jobs. Use the Sort by control to change the order, and the Details button on a row for more.</span>
                    </caption>
                    <thead role="rowgroup" className="@max-4xl:hidden">
                      <tr role="row" className="border-b border-border">
                        <th scope="col" className="w-8"><span className="sr-only">Details</span></th>
                        <SortHeader label="Role" active={sort.key === "role"} dir={sort.dir} onSort={() => toggleSort("role")} />
                        <SortHeader label="Sponsor" active={sort.key === "sponsor"} dir={sort.dir} onSort={() => toggleSort("sponsor")} />
                        <SortHeader label="Match" active={sort.key === "match"} dir={sort.dir} onSort={() => toggleSort("match")} />
                        <SortHeader label="Stage" active={sort.key === "stage"} dir={sort.dir} onSort={() => toggleSort("stage")} />
                        <SortHeader label="Added" active={sort.key === "added"} dir={sort.dir} onSort={() => toggleSort("added")} />
                        <th scope="col" className="w-16"><span className="sr-only">Open the job</span></th>
                      </tr>
                    </thead>
                    <tbody role="rowgroup" className="@max-4xl:block">
                      {rows.map((j) => {
                        const isOpen = open.has(j.id);
                        return (
                          <Fragment key={j.id}>
                            <tr role="row" className="border-t border-border align-top @max-4xl:flex @max-4xl:flex-wrap @max-4xl:items-center @max-4xl:gap-x-2 @max-4xl:gap-y-1 @max-4xl:py-2">
                              <td role="cell" className="py-2 @max-4xl:w-9 @max-4xl:py-0">
                                <button type="button" onClick={() => toggleOpen(j.id)} aria-expanded={isOpen} aria-controls={`job-detail-${j.id}`} className="grid size-9 place-items-center rounded pointer-coarse:size-11 text-muted-foreground hover:bg-muted hover:text-foreground">
                                  <ChevronRight size={16} aria-hidden className={isOpen ? "rotate-90" : ""} />
                                  <span className="sr-only">{isOpen ? "Hide" : "Show"} details for {j.job_title}</span>
                                </button>
                              </td>
                              <td role="cell" className="py-2 pr-3 @max-4xl:min-w-0 @max-4xl:basis-[calc(100%-2.75rem)] @max-4xl:py-0 @max-4xl:pr-0">
                                <Link className="inline-flex min-h-9 items-center font-medium text-primary underline-offset-2 hover:underline pointer-coarse:min-h-11" href={`/jobs/${j.id}`}>{j.job_title}</Link>
                                <div className="text-xs text-muted-foreground">{j.company_name ?? "Employer not identified"}{j.location ? ` - ${j.location}` : ""}</div>
                              </td>
                              <td role="cell" className="py-2 pr-3 @max-4xl:ml-11 @max-4xl:py-0 @max-4xl:pr-0"><span className="sr-only @4xl:hidden">Sponsor: </span><span className="inline-flex flex-wrap items-center gap-1"><SponsorBadge status={j.sponsor_status} override={j.sponsor_override} /><AdvertBadge flag={j.sponsorship_flag} /></span></td>
                              <td role="cell" className="py-2 pr-3 @max-4xl:py-0 @max-4xl:pr-0">
                                <span className="sr-only @4xl:hidden">Match: </span>
                                {j.match_score !== null ? <Badge tone={j.match_score >= MATCH_ADVISORY_LINE ? "ok" : "warn"}>{j.match_score}% match</Badge> : <Badge>{j.workflow_stage === "SALARY_CHECKED" ? "Scoring..." : "Not scored"}</Badge>}
                              </td>
                              <td role="cell" className="py-2 pr-3 @max-4xl:py-0 @max-4xl:pr-0"><span className="sr-only @4xl:hidden">Stage: </span><StageBadge stage={j.workflow_stage} /></td>
                              <td role="cell" className="py-2 text-xs text-muted-foreground @max-4xl:py-0"><span className="sr-only @4xl:hidden">Added: </span>{new Date(j.created_at).toLocaleDateString("en-GB")}</td>
                              <td role="cell" className="whitespace-nowrap py-2 text-right @max-4xl:ml-auto @max-4xl:py-0">
                                <Link className="inline-flex min-h-9 items-center px-2 text-sm text-primary underline pointer-coarse:min-h-11" href={`/jobs/${j.id}`} aria-label={`Open ${j.job_title}`}>Open</Link>
                                <button type="button" id={`delete-job-${j.id}`} onClick={() => { setDeletedNote(null); setDeleting(j.id); }} aria-label={`Delete ${j.job_title}${j.company_name ? ` at ${j.company_name}` : ""}`} aria-expanded={deleting === j.id} aria-controls={`delete-panel-${j.id}`} className="inline-grid size-9 place-items-center rounded text-muted-foreground hover:bg-muted hover:text-danger pointer-coarse:size-11">
                                  <Trash2 size={16} aria-hidden />
                                </button>
                              </td>
                            </tr>
                            {isOpen && (
                              <tr role="row" id={`job-detail-${j.id}`} className="bg-muted/40 @max-4xl:block">
                                <td role="cell" className="@max-4xl:hidden" />
                                <td role="cell" colSpan={6} className="pb-3 pr-3 pt-2 @max-4xl:block @max-4xl:pl-11">
                                  <dl className="grid gap-x-6 gap-y-1 text-xs sm:grid-cols-2">
                                    <div className="flex gap-2"><dt className="text-muted-foreground">Salary:</dt><dd>{j.salary_raw ?? "Not stated in the posting"}</dd></div>
                                    <div className="flex gap-2"><dt className="text-muted-foreground">Source:</dt><dd>{sourceLabel(j.source)}</dd></div>
                                    <div className="flex gap-2"><dt className="text-muted-foreground">Posting:</dt><dd><PostingLink url={j.apply_url} label="Open posting" /></dd></div>
                                    {j.imported_match_score !== null && <div className="flex gap-2"><dt className="text-muted-foreground">Imported score:</dt><dd>{j.imported_match_score}% (kept separate)</dd></div>}
                                  </dl>
                                  <Link className="mt-1 inline-flex min-h-9 items-center text-xs text-primary underline pointer-coarse:min-h-11" href={`/jobs/${j.id}`}>Open the full job page</Link>
                                </td>
                              </tr>
                            )}
                            {deleting === j.id && (
                              <tr role="row" className="@max-4xl:block">
                                <td role="cell" className="@max-4xl:hidden" />
                                <td role="cell" colSpan={6} className="pb-3 pr-3 pt-2 @max-4xl:block">
                                  <DeleteConfirm
                                    job={j}
                                    onCancel={() => {
                                      setDeleting(null);
                                      requestAnimationFrame(() => document.getElementById(`delete-job-${j.id}`)?.focus()); // back to the row's Delete button
                                    }}
                                    onDeleted={(result) => {
                                      setDeleting(null);
                                      setOpen((o) => { const n = new Set(o); n.delete(j.id); return n; }); // ids are reused: a new job must not open pre-expanded
                                      setDeletedNote(`Deleted ${result.job_title}${result.company_name ? ` at ${result.company_name}` : ""}.`);
                                      void list.reload();
                                      requestAnimationFrame(() => noteRef.current?.focus()); // the row is gone: say so where focus can land
                                    }}
                                  />
                                </td>
                              </tr>
                            )}
                          </Fragment>
                        );
                      })}
                    </tbody>
                  </table>
                  </div>
                </div>
              )}
            </>
          )}
        </section>
    </Fragment>
  );
  const intakeBlock = (
    <Fragment key="intake">
        <Card id="add-job">
          <CardTitle>Add a job (paste the posting text)</CardTitle>
          <Field id="posting" label="Posting text">
            <textarea id="posting" className={`${inputClass} h-44`} value={text} onChange={(e) => setText(e.target.value)} placeholder="Paste the full job posting here" />
          </Field>
          <Field id="url" label="Application URL (optional)" hint="Kept as a reference only; never fetched." className="mt-3">
            <input id="url" className={inputClass} value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://" />
          </Field>
          <div className="mt-4 flex items-center gap-3">
            <Button variant="primary" onClick={() => submit()} disabled={busy || !text.trim()}>{busy ? "Working... (local model can take a minute)" : "Extract and check"}</Button>
          </div>
          {error && (
            <p role="alert" className="mt-3 text-sm text-danger">
              {error.message} {error.retryable && "You can retry; your text is still here."}
            </p>
          )}
        </Card>

        {dupes && (
          <Callout tone="warn" title="Possible duplicate - nothing has been saved">
            <ul className="mb-3 space-y-1 text-sm">
              {dupes.duplicates.map((d) => (
                <li key={d.id}>
                  <Link className="text-primary underline" href={`/jobs/${d.id}`}>#{d.id} {d.job_title}</Link> at {d.company_name ?? "unknown employer"} ({d.reason})
                </li>
              ))}
            </ul>
            <div className="flex gap-3">
              <Button onClick={() => submit({ extraction: dupes.extraction })} disabled={busy}>Add as a separate job anyway</Button>
              <Button variant="ghost" onClick={() => setDupes(null)}>Cancel</Button>
            </div>
          </Callout>
        )}

        <Card>
          <CardTitle>Import a job digest (.csv or .xlsx)</CardTitle>
          <input type="file" accept=".csv,.xlsx" aria-label="Digest file" disabled={busy} onChange={(e) => e.target.files?.[0] && onFile(e.target.files[0])} className="min-h-9 w-full max-w-md cursor-pointer rounded-lg border border-border-strong bg-background text-sm text-muted-foreground file:mr-3 file:min-h-9 file:cursor-pointer file:border-0 file:border-r file:border-border-strong file:bg-muted file:px-3.5 file:text-sm file:font-medium file:text-foreground hover:file:bg-border disabled:opacity-60" />
          {report && (
            <div className="mt-3 space-y-1 text-sm" role="status">
              <p>{report.imported.length} imported, {report.duplicates.length} duplicates skipped, {report.skipped.length} rows skipped, of {report.rows_read} read.</p>
              {report.skipped.map((s) => <p key={s.row} className="text-warning">Row {s.row}: {s.reason}</p>)}
              {report.missing_columns.length > 0 && <p className="text-muted-foreground">Columns not found: {report.missing_columns.join(", ")}.</p>}
            </div>
          )}
        </Card>

    </Fragment>
  );

  return (
    <>
      <PageHeader
        title="Jobs"
        description="Paste a posting or import a digest. Each job gets a sponsor check, the salary as stated, and a match score."
        actions={hasJobs ? <a href="#add-job" className="inline-flex min-h-9 items-center rounded-lg border border-border-strong bg-muted px-3.5 text-sm hover:bg-border pointer-coarse:min-h-11">Add a job</a> : undefined}
      />
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
        {/* The daily task is scanning the list, so it leads; with no jobs yet, adding one leads instead. */}
        {hasJobs ? [listBlock, intakeBlock] : [intakeBlock, listBlock]}
      </div>
    </>
  );
}
