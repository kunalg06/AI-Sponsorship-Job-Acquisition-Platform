import { Badge } from "@/components/ui/badge";
import type { SponsorshipLevel } from "@/lib/api";

// Presentation only: maps backend status strings to a label plus tone.
// Status is always shown as text, never by colour alone.
type Tone = "ok" | "warn" | "bad" | "neutral" | "quiet";

const SPONSOR: Record<string, [string, Tone]> = {
  confirmed: ["Register match", "ok"],
  user_confirmed: ["You confirmed", "ok"],
  fuzzy_match: ["Approximate match - review", "warn"],
  cannot_verify: ["Cannot verify", "warn"],
  not_found: ["Not on register", "quiet"],
  user_flagged: ["You flagged", "bad"],
  skipped: ["Skipped", "neutral"],
};

// Statuses where the app does not know the answer. These get a dashed outline so "unknown" looks different from a
// settled result (confirmed, not on register, your own decision) even at a glance, not only through the label.
const UNCERTAIN = new Set(["fuzzy_match", "cannot_verify", "skipped"]);
const DASHED = "border border-dashed border-current";
// Sponsor certainty is the product's main signal, so its badge is a step larger and bolder than anything beside it.
const HEAVY = "px-3 py-1 text-[13px] font-semibold";

function pick(map: Record<string, [string, Tone]>, value: string | null) {
  if (!value) return <Badge className={`${HEAVY} ${DASHED}`}>Not checked</Badge>;
  const key = value.toLowerCase();
  const [label, tone] = map[key] ?? [value, "neutral" as Tone];
  return <Badge tone={tone} className={UNCERTAIN.has(key) ? `${HEAVY} ${DASHED}` : HEAVY}>{label}</Badge>;
}

const OVERRIDE: Record<string, string> = { confirmed: "You confirmed sponsorship", not_applicable: "UK register not applicable (you set)" };

// Your own decision, when you made one, is shown instead of the register result (which stays visible on the job page).
export const SponsorBadge = ({ status, override }: { status: string | null; override?: string | null }) =>
  override ? <Badge tone="ok" className={HEAVY}>{OVERRIDE[override] ?? override}</Badge> : pick(SPONSOR, status);

const ADVERT: Record<SponsorshipLevel, [string, Tone]> = {
  refused: ["Advert: no sponsorship", "bad"],
  right_to_work: ["Advert: needs right to work", "warn"],
};

// What the advert says, shown beside the register result and never merged with it. Nothing is shown when the
// advert says nothing: silence is not an offer to sponsor.
export const AdvertBadge = ({ flag }: { flag: SponsorshipLevel | null | undefined }) =>
  flag ? <Badge tone={ADVERT[flag][1]} className={HEAVY}>{ADVERT[flag][0]}</Badge> : null;

// Plain-language names for the workflow stages (SPEC section 8). Unknown stages fall back to the raw name, lowercased.
const STAGE: Record<string, string> = {
  RECEIVED: "Received",
  EXTRACTED: "Details extracted",
  DEDUPLICATION_REVIEW: "Possible duplicate",
  SPONSOR_CHECKED: "Sponsor checked",
  SALARY_CHECKED: "Scoring against your profile",
  MATCH_SCORED: "Scored",
  READY_FOR_USER_REVIEW: "Ready for you to review",
  REVIEW_REQUIRED: "Needs your review",
  SHORTLISTED: "Shortlisted",
  DOCUMENTS_GENERATED: "Documents drafted",
  APPLIED: "Applied",
  DISCARDED: "Discarded",
};

export function StageBadge({ stage }: { stage: string | null }) {
  if (!stage) return <span className="text-[13px] text-muted-foreground">Legacy</span>;
  const label = STAGE[stage] ?? stage.replaceAll("_", " ").toLowerCase();
  // Only a stage that needs the user is a badge; the rest is plain text so it does not compete with the sponsor result.
  if (stage === "REVIEW_REQUIRED") return <Badge tone="warn">{label}</Badge>;
  return <span className="text-[13px] text-muted-foreground">{label}</span>;
}

/** What each sponsor label means, in one place. Mirrors the backend's statuses; a register match is never a promise. */
export const SPONSOR_LEGEND: [string, string][] = [
  ["Register match", "The employer is on the UK sponsor register, so a licence exists. It does not mean this role will be sponsored."],
  ["Approximate match - review", "A register entry has a similar name. Check it is the same employer before relying on it."],
  ["Cannot verify", "The employer could not be identified, for example an agency posting that hides its client."],
  ["Not on register", "No register entry was found for this employer."],
  ["Skipped", "The posting says it is remote from anywhere with no UK work authorisation required, so the register was not checked."],
  ["You confirmed / You flagged", "Your own decision, recorded on the job. The register result stays visible on the job page."],
  ["Not checked", "No sponsor check has run for this job yet."],
  ["Advert: no sponsorship", "The posting text says sponsorship is not offered. Open the job to read the sentence."],
  ["Advert: needs right to work", "The posting asks for an existing right to work and no offer of sponsorship was recognised. No advert badge does not mean the employer will sponsor."],
];
