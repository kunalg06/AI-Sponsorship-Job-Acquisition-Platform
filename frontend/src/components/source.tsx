import { ExternalLink } from "lucide-react";

/** Where a job came from. Nothing is scraped: a job is either pasted by you or imported from a digest file. */
export function sourceLabel(source: string | null): string {
  return source === "digest" ? "Digest import" : "Pasted by you";
}

/** Only http(s) links are ever rendered as links. */
export function safeHttpUrl(url: string | null): string | null {
  if (!url) return null;
  try {
    const u = new URL(url.trim());
    return u.protocol === "http:" || u.protocol === "https:" ? u.href : null;
  } catch {
    return null;
  }
}

export function PostingLink({ url, label = "Open original posting" }: { url: string | null; label?: string }) {
  const href = safeHttpUrl(url);
  if (!href) return <span className="text-xs text-muted-foreground">No link saved</span>;
  return (
    <a className="inline-flex min-h-9 items-center gap-1 text-primary underline pointer-coarse:min-h-11" href={href} target="_blank" rel="noopener noreferrer" title={href}>
      {label} <ExternalLink aria-hidden className="size-3" />
    </a>
  );
}
