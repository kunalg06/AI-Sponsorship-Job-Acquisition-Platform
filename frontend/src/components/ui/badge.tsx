import { CircleAlert, CircleCheck, CircleX } from "lucide-react";
import { cn } from "@/lib/utils";

const tones = {
  ok: "bg-success/15 text-success",
  warn: "bg-warning/15 text-warning",
  bad: "bg-danger/15 text-danger",
  neutral: "bg-muted text-muted-foreground",
  quiet: "bg-muted text-muted-foreground",
} as const;

// Colour is never the only cue: ok / warn / bad carry an icon as well as the text.
const icons = { ok: CircleCheck, warn: CircleAlert, bad: CircleX, neutral: null, quiet: CircleX } as const;

export function Badge({
  tone = "neutral",
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & { tone?: keyof typeof tones }) {
  const Icon = icons[tone];
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium", tones[tone], className)} {...props}>
      {Icon && <Icon size={12} aria-hidden />}
      {children}
    </span>
  );
}
