import { cn } from "@/lib/utils";

const variants = {
  secondary: "border-border-strong bg-muted text-foreground hover:bg-border",
  primary: "border-transparent bg-primary text-primary-foreground font-medium hover:opacity-90",
  ghost: "border-transparent bg-transparent text-muted-foreground hover:bg-muted hover:text-foreground",
  danger: "border-danger/40 bg-transparent text-danger hover:bg-danger/10",
} as const;
const sizes = { md: "min-h-9 px-3.5 py-1.5 pointer-coarse:min-h-11", sm: "min-h-8 px-2.5 py-1 text-[13px] pointer-coarse:min-h-11" } as const;

export function Button({
  className,
  variant = "secondary",
  size = "md",
  type = "button",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof variants; size?: keyof typeof sizes }) {
  return (
    <button
      type={type}
      className={cn("inline-flex items-center justify-center gap-2 rounded-lg border text-sm disabled:cursor-not-allowed disabled:opacity-50", variants[variant], sizes[size], className)}
      {...props}
    />
  );
}
