"use client";
import { useEffect, useRef, useState } from "react";
import { Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Field, inputClass } from "@/components/ui/field";
import { api, ApiError, type DeletedJob } from "@/lib/api";

export type DeleteTarget = { id: number; job_title: string; company_name: string | null; applied_status: string | null };

/** What an applied job's delete is confirmed by typing: the company, or the job title when there is none. */
export const confirmationText = (job: DeleteTarget) => (job.company_name ?? "").trim() || job.job_title.trim();

/**
 * The confirm step for a permanent delete. Nothing is removed until "Yes, delete permanently". An applied job also
 * asks for its company name to be typed, because deleting it erases the application record and its follow-up
 * reminders. The API enforces the same rule; the disabled button here is only a convenience.
 */
export function DeleteConfirm({ job, onDeleted, onCancel }: { job: DeleteTarget; onDeleted: (result: DeletedJob) => void; onCancel: () => void }) {
  const applied = job.applied_status === "applied";
  const expected = confirmationText(job);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const panelRef = useRef<HTMLDivElement | null>(null);
  const inputId = `delete-confirm-${job.id}`;
  const matches = !applied || typed.trim().toLowerCase() === expected.toLowerCase();

  // Focus lands on the safe choice: the typed-confirmation field for an applied job, else "Keep this job".
  useEffect(() => (inputRef.current ?? panelRef.current?.querySelector<HTMLButtonElement>("[data-keep]"))?.focus(), []);

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      onDeleted(await api.deleteJob(job.id, applied ? typed : undefined));
    } catch (e) {
      setError(e instanceof ApiError ? `${e.message}${e.retryable ? " You can try again." : ""}` : "Unexpected error");
      setBusy(false);
    }
  }

  return (
    <div
      ref={panelRef}
      role="group"
      aria-label={`Confirm deleting ${job.job_title}`}
      onKeyDown={(e) => { if (e.key === "Escape" && !busy) onCancel(); }}
      className="space-y-3 rounded-lg border border-danger/40 bg-danger/5 p-3 text-sm"
    >
      <p>
        <strong>Delete {job.job_title}{job.company_name ? ` at ${job.company_name}` : ""} for good?</strong> This removes the job, its generated resume and cover
        letter files, its outreach drafts and its follow-up reminders from this computer. It cannot be undone.
      </p>
      {applied && (
        <>
          <p className="text-muted-foreground">This job is marked applied. Deleting it also erases that application record and its day 3, 7 and 14 follow-ups.</p>
          <Field id={inputId} label={`Type ${expected} to confirm`} className="max-w-sm">
            <input
              id={inputId}
              ref={inputRef}
              className={inputClass}
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              autoComplete="off"
              disabled={busy}
            />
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
  return open ? (
    <DeleteConfirm job={job} onDeleted={onDeleted} onCancel={() => setOpen(false)} />
  ) : (
    <Button variant="danger" onClick={() => setOpen(true)}>
      <Trash2 size={16} aria-hidden /> Delete this job
    </Button>
  );
}
