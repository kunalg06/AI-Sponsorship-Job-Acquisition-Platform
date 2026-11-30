import { CircleAlert, CircleCheck, Info, TriangleAlert } from "lucide-react";
import { cn } from "@/lib/utils";

const tones = {
  warn: { box: "border-warning/50 bg-warning/10", icon: TriangleAlert, color: "text-warning", role: "status" },
  danger: { box: "border-danger/50 bg-danger/10", icon: CircleAlert, color: "text-danger", role: "alert" },
  info: { box: "border-primary/40 bg-primary/10", icon: Info, color: "text-primary", role: "status" },
  ok: { box: "border-success/40 bg-success/10", icon: CircleCheck, color: "text-success", role: "status" },
} as const;

/** A message the user must not miss, e.g. "Needs your review". Icon + heading + text; never colour alone. */
export function Callout({
  tone = "info",
  title,
  children,
  className,
}: {
  tone?: keyof typeof tones;
  title: string;
  children?: React.ReactNode;
  className?: string;
}) {
  const t = tones[tone];
  const Icon = t.icon;
  return (
    <div role={t.role} className={cn("flex gap-3 rounded-lg border p-4", t.box, className)}>
      <Icon size={18} aria-hidden className={cn("mt-0.5 shrink-0", t.color)} />
      <div className="min-w-0 text-sm">
        <p className="font-semibold">{title}</p>
        {children && <div className="mt-1 text-muted-foreground">{children}</div>}
      </div>
    </div>
  );
}
