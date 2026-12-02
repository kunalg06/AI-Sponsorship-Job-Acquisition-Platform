"use client";
import { useEffect, useRef, useState } from "react";
import { Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Field, inputClass } from "@/components/ui/field";
import { api, ApiError, type DeletedJob } from "@/lib/api";

export type DeleteTarget = { id: number; job_title: string; company_name: string | null; applied_status: string | null };

const collapse = (text: string) => text.split(/\s+/).filter(Boolean).join(" ");

/** What an applied job's delete is confirmed by typing: the company, else the job title, else `job <id>`. Same rule as the API. */
export const confirmationText = (job: DeleteTarget) => collapse(job.company_name ?? "") || collapse(job.job_title) || `job ${job.id}`;

/** Spacing, letter case and accent form do not matter, as in the API. */
const same = (typed: string, expected: string) => collapse(typed.normalize("NFC")).toLowerCase() === collapse(expected.normalize("NFC")).toLowerCase();

/**
 * The confirm step for a permanent delete. Nothing is removed until "Yes, delete permanently". An applied job also
 * asks for its company name to be typed, because deleting it erases the application record and its follow-up
 * reminders. The API enforces the same rule and has the last word: if it says typing is needed (the job was marked
 * applied somewhere else since this page loaded) the field appears here. The disabled button is only a convenience.
 */
export function DeleteConfirm({ job, onDeleted, onCancel }: { job: DeleteTarget; onDeleted: (result: DeletedJob) => void; onCancel: () => void }) {
  const [needsTyping, setNeedsTyping] = useState(job.applied_status === "applied");
  const expected = confirmationText(job);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const panelRef = useRef<HTMLDivElement | null>(null);
  const inputId = `delete-confirm-${job.id}`;
  const matches = !needsTyping || same(typed, expected);

  // Focus lands on the safe choice: the typed-confirmation field when there is one, else "Keep this job".
  useEffect(() => {
    (inputRef.current ?? panelRef.current?.querySelector<HTMLButtonElement>("[data-keep]"))?.focus();
  }, [needsTyping]);

  async function remove() {
    setBusy(true);
    setError(null);
    let result: DeletedJob | null = null;
    try {
      result = await api.deleteJob(job.id, needsTyping ? typed : undefined);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) {
        // Already deleted (another tab, or a second click): it is gone, which is what was asked for.
        result = { deleted: true, job_id: job.id, company_name: job.company_name, job_title: job.job_title, files_removed: 0 };
      } else {
        if (e instanceof ApiError && e.category === "confirmation_required") setNeedsTyping(true);
        setError(e instanceof ApiError ? `${e.message}${e.retryable ? " You can try again." : ""}` : "Unexpected error");
        setBusy(false);
        return;
      }
    }
    onDeleted(result); // outside the try: a problem in the page's own follow-up must not look like a failed delete
  }

  return (
    <div
      ref={panelRef}
      id={`delete-panel-${job.id}`}
      role="group"
      aria-label={`Confirm deleting ${job.job_title}`}
      onKeyDown={(e) => { if (e.key === "Escape" && !busy) onCancel(); }}
      className="space-y-3 rounded-lg border border-danger/40 bg-danger/5 p-3 text-sm"
    >
      <p>
        <strong>Delete {job.job_title}{job.company_name ? ` at ${job.company_name}` : ""} for good?</strong> This removes the job, its generated resume and cover
        letter files, its outreach drafts and its follow-up reminders from this computer. It cannot be undone. A one-line record of the delete (company, title
        and date) is kept in the audit log.
      </p>
      {needsTyping && (
        <>
          <p className="text-muted-foreground">This job is marked applied. Deleting it also erases that application record and its day 3, 7 and 14 follow-ups.</p>
          <Field id={inputId} label={`Type ${expected} to confirm`} className="max-w-sm">
            <input id={inputId} ref={inputRef} className={inputClass} value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" disabled={busy} />
          </Field>
        </>
      )}
      <div className="flex flex-wrap gap-3">
        <Button variant="danger" onClick={remove} disabled={busy || !matches} aria-describedby={error ? `${inputId}-error` : undefined}>
          {busy ? "Deleting..." : "Yes, delete permanently"}
        </Button>
        <Button variant="ghost" onClick={onCancel} disabled={busy} data-keep>Keep this job</Button>
      </div>
      {error && <p id={`${inputId}-error`} role="alert" className="text-danger">{error}</p>}
    </div>
  );
}

/** A Delete button that opens its own confirm step: for the job detail page. */
export function DeleteJobControl({ job, onDeleted }: { job: DeleteTarget; onDeleted: (result: DeletedJob) => void }) {
  const [open, setOpen] = useState(false);
  const buttonId = `delete-job-${job.id}`;
  const close = () => {
    setOpen(false);
    requestAnimationFrame(() => document.getElementById(buttonId)?.focus()); // back to where the user was
  };
  return open ? (
    <DeleteConfirm job={job} onDeleted={onDeleted} onCancel={close} />
  ) : (
    <Button id={buttonId} variant="danger" onClick={() => setOpen(true)} aria-expanded={false} aria-controls={`delete-panel-${job.id}`}>
      <Trash2 size={16} aria-hidden /> Delete this job
    </Button>
  );
}
