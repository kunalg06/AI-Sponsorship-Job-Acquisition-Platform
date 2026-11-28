import { cn } from "@/lib/utils";

export function Button({ className, ...props }: React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      className={cn("inline-flex items-center gap-2 rounded-lg border border-border bg-muted px-3 py-1.5 text-sm hover:bg-border disabled:opacity-50", className)}
      {...props}
    />
  );
}
