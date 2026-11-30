import Link from "next/link";

/** A plain problem or not-found state: what went wrong, in words, and one way out. Used instead of a bare red line. */
export function ErrorState({ title, message, href, linkLabel }: { title: string; message?: string | null; href?: string; linkLabel?: string }) {
  return (
    <div role="alert" className="rounded-lg border border-border bg-card p-5">
      <h2 className="text-base font-semibold">{title}</h2>
      {message && <p className="mt-1 text-sm text-danger">{message}</p>}
      {href && (
        <Link href={href} className="mt-3 inline-flex min-h-9 items-center text-sm text-primary underline pointer-coarse:min-h-11">
          {linkLabel ?? "Go back"}
        </Link>
      )}
    </div>
  );
}

/** Nothing here yet: one plain sentence and, when there is one, the next step. */
export function EmptyState({ children, href, linkLabel }: { children: React.ReactNode; href?: string; linkLabel?: string }) {
  return (
    <div className="text-sm text-muted-foreground">
      <p>{children}</p>
      {href && (
        <Link href={href} className="mt-1 inline-flex min-h-9 items-center text-primary underline pointer-coarse:min-h-11">
          {linkLabel ?? "Continue"}
        </Link>
      )}
    </div>
  );
}
