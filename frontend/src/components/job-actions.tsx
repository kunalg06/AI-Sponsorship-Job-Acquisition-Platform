"use client";
import { useCallback, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Field, inputClass } from "@/components/ui/field";
import { api, ApiError, type GenResult } from "@/lib/api";
import { useApi } from "@/lib/use-api";

const field = inputClass;
const KIND: Record<string, string> = {
  resume_pdf: "Tailored resume (PDF, ATS-ready)",
  resume_docx: "Tailored resume (.docx, editable)",
  cover_letter_pdf: "Cover letter (PDF)",
  cover_letter_docx: "Cover letter (.docx, editable)",
  resume_ats_txt: "Resume, plain text (PDF unavailable)",
};

function errText(e: unknown) {
  return e instanceof ApiError ? `${e.message}${e.retryable ? " You can retry." : ""}` : "Unexpected error";
}

export function DocumentsCard({ jobId, decided = false, onChange }: { jobId: number; decided?: boolean; onChange: () => void }) {
  const history = useApi(useCallback(() => api.docHistory(jobId), [jobId]));
  const [result, setResult] = useState<GenResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function generate(force: boolean) {
    setBusy(true);
    setError(null);
    try {
      setResult(await api.generateDocs(jobId, force));
      await history.reload();
      onChange();
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardTitle>Documents</CardTitle>
      <div className="flex flex-wrap gap-3">
        <Button variant={decided ? "secondary" : "primary"} onClick={() => generate(false)} disabled={busy}>{busy ? "Generating... (usually under a minute)" : "Generate resume and cover letter"}</Button>
        {result && <Button onClick={() => generate(true)} disabled={busy}>Regenerate (new version)</Button>}
      </div>
      {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
      {result && (
        <div className="mt-3 space-y-2 text-sm" role="status">
          <p><Badge tone={result.cached ? "neutral" : "ok"}>{result.cached ? "Unchanged inputs - reused saved version" : `Newly generated${result.seconds ? ` in ${result.seconds}s` : ""}`}</Badge></p>
          <p className="text-muted-foreground">{result.notice}</p>
          {result.warnings.map((w) => <p key={w} className="text-warning">{w}</p>)}
          {result.portfolio_gaps.length > 0 && <p><strong>Skills the posting asks for that your resume does not show (nothing was invented):</strong> {result.portfolio_gaps.join(", ")}</p>}
          {result.evidence_notes.length > 0 && <p><strong>Evidence notes:</strong> {result.evidence_notes.join("; ")}</p>}
        </div>
      )}
      {history.data && history.data.length > 0 && (
        <table className="mt-4 w-full text-left text-sm">
          <caption className="sr-only">Generated files for this job</caption>
          <thead className="text-[13px] text-muted-foreground"><tr><th scope="col" className="py-1 font-medium">File</th><th scope="col" className="font-medium">Created</th><th scope="col" className="font-medium">Model</th><th scope="col"><span className="sr-only">Download</span></th></tr></thead>
          <tbody>
            {history.data.map((d) => (
              <tr key={d.id} className="border-t border-border">
                <td className="py-1.5">{KIND[d.kind] ?? d.kind}</td>
                <td>{new Date(d.created_at).toLocaleString("en-GB")}</td>
                <td className="text-muted-foreground">{d.model}</td>
                <td><a className="inline-flex min-h-9 items-center text-primary underline pointer-coarse:min-h-11" href={`/api/documents/${d.id}/download`} aria-label={`Download ${KIND[d.kind] ?? d.kind}`}>Download</a></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {history.data && history.data.length === 0 && !result && <p className="mt-3 text-sm text-muted-foreground">No documents yet.</p>}
    </Card>
  );
}

export function OutreachCard({ jobId, bare = false }: { jobId: number; bare?: boolean }) {
  const list = useApi(useCallback(() => api.outreach(jobId), [jobId]));
  const [channel, setChannel] = useState("linkedin_note");
  const [name, setName] = useState("");
  const [title, setTitle] = useState("");
  const [purpose, setPurpose] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function draft() {
    setBusy(true);
    setError(null);
    try {
      await api.draftOutreach(jobId, { channel, contact_name: name, contact_title: title || null, purpose: purpose || null });
      await list.reload();
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusy(false);
    }
  }

  const Wrap = bare ? "div" : Card;
  return (
    <Wrap>
      {!bare && <CardTitle>Outreach drafts (never sent automatically)</CardTitle>}
      <p className="mb-3 text-xs text-muted-foreground">Enter the contact yourself. Nothing is looked up, scraped or sent; copy a draft and send it yourself.</p>
      <div className="grid gap-3 md:grid-cols-2">
        <Field id="o-name" label="Contact name"><input id="o-name" className={field} value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field id="o-title" label="Contact title (optional)"><input id="o-title" className={field} value={title} onChange={(e) => setTitle(e.target.value)} /></Field>
        <Field id="o-channel" label="Channel">
          <select id="o-channel" className={field} value={channel} onChange={(e) => setChannel(e.target.value)}>
            <option value="linkedin_note">LinkedIn connection note (300 characters max)</option>
            <option value="email">Email</option>
          </select>
        </Field>
        <Field id="o-purpose" label="Purpose (optional)"><input id="o-purpose" className={field} value={purpose} onChange={(e) => setPurpose(e.target.value)} /></Field>
      </div>
      <div className="mt-3"><Button variant="primary" onClick={draft} disabled={busy || !name.trim()}>{busy ? "Drafting..." : "Draft message"}</Button></div>
      {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
      <ul className="mt-4 space-y-3">
        {list.data?.map((m) => (
          <li key={m.id} className="rounded-lg border border-border p-3 text-sm">
            <p className="mb-1 text-xs text-muted-foreground">{m.channel.replace("_", " ")} to {m.contact_name} - {m.char_count} characters - draft</p>
            {m.message ? <p className="whitespace-pre-wrap">{m.message}</p> : <p className="text-warning">{m.write_failed ? "The draft file could not be saved." : "Draft file is missing."}</p>}
          </li>
        ))}
      </ul>
    </Wrap>
  );
}

export function ApplicationActions({ jobId, status, reviewPending = false, onChange }: { jobId: number; status: string | null; reviewPending?: boolean; onChange: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<"applied" | "discarded" | null>(null);
  const [done, setDone] = useState<string | null>(null);
  async function act(action: "applied" | "discarded" | "undo") {
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      await api.setApplication(jobId, action);
      setConfirm(null);
      setDone(
        action === "applied" ? "Recorded as applied. Day 3, 7 and 14 follow-up reminders have started."
          : action === "discarded" ? "Marked as discarded. You can undo this."
          : "Undone. The job is back to undecided and its follow-up reminders are removed.",
      );
      onChange();
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card>
      <CardTitle>Application</CardTitle>
      <p className="mb-3 text-sm">Status: <Badge tone={status === "applied" ? "ok" : "neutral"}>{status === "applied" ? "Applied" : status === "discarded" ? "Discarded" : "Not applied yet"}</Badge></p>
      <p className="mb-3 text-sm text-muted-foreground">Marking applied only records it here and starts day 3, 7 and 14 follow-up reminders. Nothing is submitted for you, so mark it only once you have applied yourself. You can undo it afterwards.</p>
      {confirm ? (
        <div role="group" aria-label={confirm === "applied" ? "Confirm applied" : "Confirm discard"} className="flex flex-wrap items-center gap-3">
          <span className="text-sm">
            {confirm === "applied"
              ? "Mark this job as applied? This starts follow-up reminders. You can undo it afterwards."
              : "Discard this job? It is marked discarded. You can undo it afterwards."}
          </span>
          <Button variant={confirm === "applied" ? "primary" : "danger"} onClick={() => act(confirm)} disabled={busy}>
            {confirm === "applied" ? "Yes, I applied" : "Yes, discard"}
          </Button>
          <Button variant="ghost" onClick={() => setConfirm(null)} disabled={busy}>Not yet</Button>
        </div>
      ) : (
        <div className="flex flex-wrap gap-3">
          {/* While the sponsor result is unresolved, Generate stays the one primary action on the page. */}
          <Button variant={reviewPending ? "secondary" : "primary"} onClick={() => setConfirm("applied")} disabled={busy || status === "applied"}>I applied</Button>
          <Button variant="danger" onClick={() => setConfirm("discarded")} disabled={busy || status === "discarded"}>Discard</Button>
          {(status === "applied" || status === "discarded") && (
            <Button variant="ghost" onClick={() => act("undo")} disabled={busy}>Undo {status === "applied" ? "applied" : "discard"}</Button>
          )}
        </div>
      )}
      {done && <p role="status" className="mt-3 text-sm text-success">{done}</p>}
      {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
    </Card>
  );
}

const NEEDS_OVERRIDE = new Set([null, "not_found", "cannot_verify", "fuzzy_match", "skipped"]);

/** The override card shows when you already set one, or when the register could not confirm the employer. */
export const showsOverride = (current: unknown, registerStatus: string | null) => !!current || NEEDS_OVERRIDE.has(registerStatus);

export function SponsorOverrideCard({
  jobId,
  current,
  registerStatus,
  onChange,
  inline = false,
}: {
  jobId: number;
  current: { kind: string; note: string | null } | null;
  registerStatus: string | null;
  onChange: () => void;
  /** Rendered inside the "Needs your review" callout instead of as its own card. */
  inline?: boolean;
}) {
  const [note, setNote] = useState(current?.note ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!current && !NEEDS_OVERRIDE.has(registerStatus)) return null; // exact register match: nothing to override

  async function apply(kind: "confirmed" | "not_applicable" | "clear") {
    setBusy(true);
    setError(null);
    try {
      await api.sponsorOverride(jobId, kind, note);
      if (kind === "clear") setNote("");
      onChange();
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusy(false);
    }
  }

  const body = (
    <>
      <p className={inline ? "mb-3 text-sm" : "mb-3 text-sm text-muted-foreground"}>
        {inline
          ? "If you have checked this employer yourself, or the role is outside the UK, record it here."
          : "The register could not confirm this employer. If you have checked it yourself, or the role is outside the UK, record that here."}{" "}
        "UK register not applicable" is for a role in another country or one that needs no sponsorship. This only changes how the job is labelled; it never stops you generating documents or applying.
      </p>
      <Field id="override-note" label={'Note (optional, e.g. "confirmed by HR email" or "role is in Germany")'}>
        <input id="override-note" className={inputClass} value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} />
      </Field>
      <div className="mt-3 flex flex-wrap gap-3">
        <Button onClick={() => apply("confirmed")} disabled={busy}>I confirmed this employer sponsors</Button>
        <Button onClick={() => apply("not_applicable")} disabled={busy}>UK register not applicable</Button>
        {current && <Button variant="ghost" onClick={() => apply("clear")} disabled={busy}>Clear my override</Button>}
      </div>
      {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
    </>
  );

  if (inline) return <div id="sponsor-override" className="mt-3 scroll-mt-4 border-t border-border pt-3">{body}</div>;
  return (
    <Card id="sponsor-override" className="scroll-mt-4">
      <CardTitle>Sponsorship override</CardTitle>
      {body}
    </Card>
  );
}
