import { Badge } from "@/components/ui/badge";

// Presentation only: maps backend status strings to a label plus tone.
// Status is always shown as text, never by colour alone.
type Tone = "ok" | "warn" | "bad" | "neutral";

const SPONSOR: Record<string, [string, Tone]> = {
  confirmed: ["Register match", "ok"],
  user_confirmed: ["You confirmed", "ok"],
  fuzzy_match: ["Approximate match - review", "warn"],
  cannot_verify: ["Cannot verify", "warn"],
  not_found: ["Not on register", "bad"],
  user_flagged: ["You flagged", "bad"],
  skipped: ["Skipped", "neutral"],
};

function pick(map: Record<string, [string, Tone]>, value: string | null) {
  if (!value) return <Badge>Not checked</Badge>;
  const [label, tone] = map[value.toLowerCase()] ?? [value, "neutral" as Tone];
  return <Badge tone={tone}>{label}</Badge>;
}

const OVERRIDE: Record<string, string> = { confirmed: "You confirmed sponsorship", not_applicable: "UK register not applicable (you set)" };

// Your own decision, when you made one, is shown instead of the register result (which stays visible on the job page).
export const SponsorBadge = ({ status, override }: { status: string | null; override?: string | null }) =>
  override ? <Badge tone="ok">{OVERRIDE[override] ?? override}</Badge> : pick(SPONSOR, status);

export function StageBadge({ stage }: { stage: string | null }) {
  if (!stage) return <Badge>Legacy</Badge>;
  const review = stage === "REVIEW_REQUIRED";
  return <Badge tone={review ? "warn" : stage === "READY_FOR_USER_REVIEW" ? "ok" : "neutral"}>{stage.replaceAll("_", " ").toLowerCase()}</Badge>;
}
