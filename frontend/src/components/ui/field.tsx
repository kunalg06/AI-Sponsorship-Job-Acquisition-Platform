import { cn } from "@/lib/utils";

export const inputClass =
  "w-full min-h-9 rounded-lg border border-border-strong bg-background px-3 py-2 text-sm placeholder:text-muted-foreground/70 disabled:opacity-60";

/** Label + control, tied together by htmlFor. */
export function Field({ id, label, hint, children, className }: { id: string; label: string; hint?: string; children: React.ReactNode; className?: string }) {
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1 block text-[13px] font-medium">{label}</label>
      {children}
      {hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
    </div>
  );
}
