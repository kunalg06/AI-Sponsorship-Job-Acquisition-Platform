"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/callout";
import { Disclosure } from "@/components/ui/disclosure";
import { Card, CardTitle } from "@/components/ui/card";
import { DeleteJobControl } from "@/components/delete-job";
import { ApplicationActions, DocumentsCard, OutreachCard, SponsorOverrideCard, showsOverride } from "@/components/job-actions";
import { ErrorState } from "@/components/ui/state";
import { PostingLink, sourceLabel } from "@/components/source";
import { AdvertBadge, SponsorBadge, StageBadge } from "@/components/verdicts";
import { api, type JobDetail } from "@/lib/api";
import { useApi } from "@/lib/use-api";

const SPONSOR_SENTENCE: Record<string, string> = {
  confirmed: "The employer is on the sponsor register (a licence exists, not a promise for this role)",
  fuzzy_match: "The employer's name only approximately matches the register",
  cannot_verify: "The employer could not be verified",
  not_found: "The employer is not on the sponsor register",
  skipped: "The sponsor register was not checked for this posting",
};

const ADVERT_NOTICE = {
  refused: { tone: "danger", title: "This advert says it will not sponsor", sentence: "the advert says it will not sponsor", note: "Read the wording below and check whether it covers this role before spending time on it." },
  right_to_work: { tone: "warn", title: "This advert asks for an existing right to work", sentence: "the advert asks for an existing right to work", note: "No offer of sponsorship was recognised in it. If you would need sponsorship, ask the employer before applying." },
} as const;

/** One plain sentence from facts already on the page. It states what is known and unknown; it never rates the job or claims eligibility. */
function verdictSentence(j: JobDetail, waiting: boolean) {
  const sponsor = j.sponsor_override
    ? j.sponsor_override.kind === "confirmed" ? "You confirmed that the employer sponsors" : "You set the UK register as not applicable"
    : j.sponsor.status ? SPONSOR_SENTENCE[j.sponsor.status] ?? "The sponsor result is recorded below" : "The sponsor check has not run yet";
  const match = j.match.score === null
    ? waiting ? "the match is being scored" : "there is no match score"
    : `the match is ${j.match.score}%, ${j.match.score >= j.match.threshold ? "at or above" : "below"} the ${j.match.threshold}% advisory line`;
  const salary = j.salary.text ? `salary as stated: ${j.salary.text}` : "the posting states no salary";
  const advert = j.sponsorship_statement ? `; ${ADVERT_NOTICE[j.sponsorship_statement.level].sentence}` : "";
  return `${sponsor}${advert}; ${match}; ${salary}.`;
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-4 py-1 text-sm">
      <dt className="text-muted-foreground">{k}</dt>
      <dd className="text-right">{v ?? "-"}</dd>
    </div>
  );
}

export default function JobPage() {
  const id = Number(useParams<{ id: string }>().id);
  const router = useRouter();
  const { data, error, loading, reload } = useApi(useCallback(() => api.job(id), [id]));
  const [rerunning, setRerunning] = useState(false);
  const [rerunError, setRerunError] = useState<string | null>(null);

  async function rerun() {
    setRerunning(true);
    setRerunError(null);
    try {
      await api.rerun(id);
      await reload();
    } catch (e) {
      setRerunError(e instanceof Error ? e.message : "Re-run failed");
    } finally {
      setRerunning(false);
    }
  }

  // A job at SALARY_CHECKED with no recorded error is still being scored by the local model (the
  // pipeline writes each stage as it goes). Refresh until it moves on; give up after 5 minutes.
  const scoring = data?.workflow_stage === "SALARY_CHECKED" && !data.stage_error;
  const [gaveUp, setGaveUp] = useState(false);
  useEffect(() => {
    if (!scoring) return;
    setGaveUp(false);
    const started = Date.now();
    const timer = setInterval(() => {
      if (Date.now() - started > 5 * 60 * 1000) {
        clearInterval(timer);
        setGaveUp(true);
      } else {
        void reload();
      }
    }, 3000);
    return () => clearInterval(timer);
  }, [scoring, reload]);

  const heading = data ? `${data.extracted.job_title}${data.extracted.company_name ? ` - ${data.extracted.company_name}` : ""}` : null;
  useEffect(() => {
    if (heading) document.title = `${heading} - Sponsorship Jobs`;
  }, [heading]);

  if (loading && !data) return <p className="text-sm text-muted-foreground">Loading...</p>;
  if (error || !data) {
    return (
      <>
        <title>Job not found - Sponsorship Jobs</title>
        <ErrorState title="This job could not be opened" message={error ?? "Not found"} href="/jobs" linkLabel="Back to jobs" />
      </>
    );
  }
  const j: JobDetail = data;
  const x = j.extracted;
  const advert = j.sponsorship_statement;
  const waiting = scoring && !gaveUp;
  // While the callout is up, the override lives inside it, next to its reason; otherwise it is its own card.
  const reviewOpen = !waiting && j.unresolved.length > 0;
  const decided = j.applied_status === "applied" || j.applied_status === "discarded";
  // Guidance only, derived from what is already on the page; it never claims eligibility.
  const nextStep = waiting
    ? null
    : j.applied_status === "applied"
      ? "You marked this as applied. Follow-ups are listed under Applications."
      : j.applied_status === "discarded"
        ? "You discarded this job."
        : advert?.level === "refused"
          ? "Next: read the sponsorship wording quoted below before spending time on this job."
          : j.unresolved.length > 0
            ? "Next: resolve the review items below, then decide whether this job is worth applying to."
            : "Next: read the sponsor and match results below, then generate documents if it is worth your time.";

  return (
    <>
      <Link href="/jobs" className="inline-flex min-h-9 items-center text-sm text-primary underline pointer-coarse:min-h-11">Back to jobs</Link>
      <header className="mb-5 mt-2">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h1 className="text-3xl font-semibold leading-9 tracking-tight">{x.job_title}</h1>
            <p className="text-sm text-muted-foreground">{x.company_name ?? "Employer not identified"}{x.location ? ` - ${x.location}` : ""}</p>
          </div>
          <Button onClick={rerun} disabled={rerunning}>{rerunning ? "Re-running..." : "Re-run checks"}</Button>
        </div>
        <ul className="mt-3 flex flex-wrap items-center gap-2" aria-label="Summary">
          <li><StageBadge stage={j.workflow_stage} /></li>
          <li><SponsorBadge status={j.sponsor.status} override={j.sponsor_override?.kind} /></li>
          {advert && <li><AdvertBadge flag={advert.level} /></li>}
          <li>{j.match.score === null ? <Badge>{waiting ? "Scoring..." : "Not scored"}</Badge> : <Badge tone={j.match.score >= j.match.threshold ? "ok" : "warn"}>{j.match.score}% match</Badge>}</li>
          <li><Badge>{j.salary.text ? j.salary.text : "Salary not stated"}</Badge></li>
        </ul>
        <p className="mt-3 max-w-prose text-base leading-6">{verdictSentence(j, waiting)}</p>
        {nextStep && <p className="mt-2 text-sm font-medium">{nextStep}</p>}
      </header>
      {rerunError && <p role="alert" className="mb-3 text-sm text-danger">{rerunError}</p>}

      {j.stage_error && (
        <Callout tone="danger" title={`Stage failed (${j.stage_error.stage})`} className="mb-4">
          {j.stage_error.message} {j.stage_error.retryable ? "This can be retried with Re-run checks." : ""}
        </Callout>
      )}

      {waiting && (
        <Callout tone="info" title="Scoring this job against your profile" className="mb-4">
          The local model is working. This page refreshes by itself; it can take a minute.
        </Callout>
      )}

      {advert && (
        <Callout tone={ADVERT_NOTICE[advert.level].tone} title={ADVERT_NOTICE[advert.level].title} className="mb-4">
          {advert.sentences.map((s) => <blockquote key={s} className="my-1 border-l-2 border-border pl-3 text-foreground">{s}</blockquote>)}
          <p className="mt-1">{ADVERT_NOTICE[advert.level].note}</p>
          {j.imported.row && <p className="mt-1">This job came from an imported sheet, so the quoted words may be the sheet's notes rather than the employer's advert.</p>}
        </Callout>
      )}

      {!waiting && j.unresolved.length > 0 && (
        <Callout tone="warn" title="Needs your review" className="mb-4">
          <ul className="list-disc space-y-1 pl-5">{j.unresolved.map((u) => <li key={u}>{u}</li>)}</ul>
          {showsOverride(j.sponsor_override, j.sponsor.status) && (
            <SponsorOverrideCard inline jobId={j.id} current={j.sponsor_override} registerStatus={j.sponsor.status} onChange={reload} />
          )}
        </Callout>
      )}

      <div className="grid gap-4">
        <div className="grid items-start gap-4 md:grid-cols-2">
          <Card>
            <CardTitle>Sponsor register</CardTitle>
            <SponsorBadge status={j.sponsor.status} override={j.sponsor_override?.kind} />
            {j.sponsor_override && <p className="mt-1 text-xs text-muted-foreground">Register check said: {j.sponsor.status ?? "not checked"}.{j.sponsor_override.note ? ` Your note: ${j.sponsor_override.note}` : ""}</p>}
            <p className="mt-2 text-sm">{j.sponsor.reason}</p>
            {j.sponsor.matched_name && (
              <dl className="mt-2">
                <Row k="Matched register entry" v={j.sponsor.matched_name} />
                <Row k="Register location" v={[j.sponsor.town_city, j.sponsor.county].filter(Boolean).join(", ")} />
                <Row k="Licence rating / route" v={`${j.sponsor.rating ?? "-"} / ${j.sponsor.route ?? "-"}`} />
              </dl>
            )}
            {j.imported.sponsor_status && <p className="mt-2 text-xs text-muted-foreground">Imported sheet said "{j.imported.sponsor_status}" (an external assertion, not used as the result).</p>}
          </Card>

          <Card>
            <CardTitle>Match against your profile</CardTitle>
            {j.match.score === null ? <Badge>{waiting ? "Scoring..." : "Not scored"}</Badge> : <Badge tone={j.match.score >= j.match.threshold ? "ok" : "warn"}>{j.match.score}% (advisory line {j.match.threshold}%)</Badge>}
            {j.match.reasoning && <p className="mt-2 text-sm">{j.match.reasoning}</p>}
            {j.match.matched_skills.length > 0 && <p className="mt-2 text-sm"><strong>Matched:</strong> {j.match.matched_skills.join(", ")}</p>}
            {j.match.missing_skills.length > 0 && <p className="mt-1 text-sm"><strong>Missing or weak:</strong> {j.match.missing_skills.join(", ")}</p>}
            {j.imported.match_score !== null && <p className="mt-2 text-xs text-muted-foreground">Imported sheet score: {j.imported.match_score}% (kept separate).</p>}
            <p className="mt-2 text-xs text-muted-foreground">Scoring method: {j.match.method}</p>
          </Card>
        </div>

        {/* Keyed, so swapping the order moves the cards instead of remounting them (the Undo message survives). */}
        {(() => {
          const application = <ApplicationActions key="application" jobId={j.id} status={j.applied_status} reviewPending={reviewOpen} onChange={reload} />;
          const documents = <DocumentsCard key="documents" jobId={j.id} decided={decided} onChange={reload} />;
          return decided ? [application, documents] : [documents, application];
        })()}

        {!(reviewOpen && showsOverride(j.sponsor_override, j.sponsor.status)) && (
          <SponsorOverrideCard jobId={j.id} current={j.sponsor_override} registerStatus={j.sponsor.status} onChange={reload} />
        )}

        <Card>
          <CardTitle>Extracted from the posting</CardTitle>
          <dl>
            <Row k="Salary (as written in the posting)" v={j.salary.text ?? "Not stated"} />
            <Row k="Employer" v={x.company_name} />
            <Row k="Original posting" v={<PostingLink url={j.apply_url} />} />
          </dl>
          <details className="group mt-1">
            <summary className="flex min-h-9 cursor-pointer list-none items-center gap-1 text-sm text-primary [&::-webkit-details-marker]:hidden pointer-coarse:min-h-11">
              <span className="group-open:hidden">Show all extracted details</span>
              <span className="hidden group-open:inline">Hide extracted details</span>
            </summary>
            <dl>
              <Row k="Employer used for sponsor check" v={x.employer_name_for_sponsor_check ?? "Not identified"} />
              <Row k="Agency posting" v={x.is_agency_posting ? `Yes (${x.agency_name ?? "unnamed"})` : "No"} />
              <Row k="Client" v={x.client_name} />
              <Row k="Location" v={x.location ?? "Not stated"} />
              <Row k="Recruiter" v={x.recruiter_name} />
              <Row k="Contact" v={x.recruiter_contact} />
              <Row k="Source" v={sourceLabel(j.source)} />
            </dl>
          </details>
          <p className="mt-2 text-sm text-muted-foreground">Salary is copied from the posting as written and left blank when the posting gives none.</p>
        </Card>

        <Disclosure title="Outreach drafts" summary="never sent automatically">
          <OutreachCard jobId={j.id} bare />
        </Disclosure>
        {j.imported.row && (
          <Disclosure title="Imported source row" summary="preserved as received">
            <dl>{Object.entries(j.imported.row).map(([k, v]) => <Row key={k} k={k} v={v || "-"} />)}</dl>
          </Disclosure>
        )}
        <Disclosure title="Original posting text">
          <pre className="max-h-96 overflow-auto whitespace-pre-wrap text-xs text-muted-foreground">{j.raw_text}</pre>
        </Disclosure>

        <Card>
          <CardTitle>Delete this job</CardTitle>
          <p className="mb-3 text-sm text-muted-foreground">Permanently removes this job, its generated documents, outreach drafts and reminders from this computer. It cannot be undone.</p>
          <DeleteJobControl
            job={{ id: j.id, job_title: x.job_title, company_name: x.company_name, applied_status: j.applied_status }}
            onDeleted={() => router.push("/jobs")}
          />
        </Card>
      </div>
      <p className="mt-4 max-w-prose text-sm text-muted-foreground">{j.disclaimer}</p>
    </>
  );
}
