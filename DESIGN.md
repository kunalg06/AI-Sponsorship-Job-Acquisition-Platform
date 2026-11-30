---
name: Sponsorship Jobs
description: A calm dark ledger for a UK visa-sponsorship job search, where known and unknown look different.
colors:
  signal-blue: "#6ea8ff"
  on-signal-blue: "#0b0d12"
  ink-night: "#0b0d12"
  ledger-slate: "#12151c"
  raised-slate: "#1a1e28"
  hairline: "#252b38"
  rule: "#343b4d"
  paper-white: "#e6e8ee"
  pencil-grey: "#98a0b3"
  confirmed-green: "#4ade80"
  caution-amber: "#fbbf24"
  flag-red: "#f87171"
typography:
  page-title:
    fontFamily: "ui-sans-serif, system-ui, 'Segoe UI', sans-serif"
    fontSize: "1.5rem"
    fontWeight: 600
    lineHeight: "2rem"
    letterSpacing: "-0.025em"
  stat-numeral:
    fontFamily: "ui-sans-serif, system-ui, 'Segoe UI', sans-serif"
    fontSize: "1.875rem"
    fontWeight: 600
    lineHeight: "2.25rem"
    fontFeature: "'tnum'"
  section-title:
    fontFamily: "ui-sans-serif, system-ui, 'Segoe UI', sans-serif"
    fontSize: "0.875rem"
    fontWeight: 600
    lineHeight: "1.25rem"
  body:
    fontFamily: "ui-sans-serif, system-ui, 'Segoe UI', sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: "1.25rem"
  label:
    fontFamily: "ui-sans-serif, system-ui, 'Segoe UI', sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 500
    lineHeight: "1.125rem"
  helper:
    fontFamily: "ui-sans-serif, system-ui, 'Segoe UI', sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 400
    lineHeight: "1.125rem"
rounded:
  control: "10px"
  pill: "9999px"
  chip-small: "4px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "20px"
  section: "24px"
components:
  button-primary:
    backgroundColor: "{colors.signal-blue}"
    textColor: "{colors.on-signal-blue}"
    rounded: "{rounded.control}"
    padding: "6px 14px"
    height: "36px"
  button-secondary:
    backgroundColor: "{colors.raised-slate}"
    textColor: "{colors.paper-white}"
    rounded: "{rounded.control}"
    padding: "6px 14px"
    height: "36px"
  button-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.pencil-grey}"
    rounded: "{rounded.control}"
    padding: "6px 14px"
    height: "36px"
  button-danger:
    backgroundColor: "transparent"
    textColor: "{colors.flag-red}"
    rounded: "{rounded.control}"
    padding: "6px 14px"
    height: "36px"
  card:
    backgroundColor: "{colors.ledger-slate}"
    textColor: "{colors.paper-white}"
    rounded: "{rounded.control}"
    padding: "20px"
  input:
    backgroundColor: "{colors.ink-night}"
    textColor: "{colors.paper-white}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
    height: "36px"
  badge:
    backgroundColor: "{colors.raised-slate}"
    textColor: "{colors.pencil-grey}"
    rounded: "{rounded.pill}"
    padding: "2px 10px"
  nav-link-active:
    backgroundColor: "{colors.raised-slate}"
    textColor: "{colors.paper-white}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
    height: "36px"
---

# Design System: Sponsorship Jobs

## Overview

**Creative North Star: "The Honest Ledger"**

A calm, exact record in which what the app knows and what it does not know are visibly different. It is a dark-first work surface for one person on one machine: content leads and chrome recedes. Nothing decorates; hierarchy comes from size, weight and spacing, and borders and fills stay quiet. The single blue accent marks only what you can act on, and colour is spent on what needs a decision rather than on ordinary results.

The feel is soft and approachable rather than technical: generous 10 px corners, hairline borders, comfortable 20 px card padding, plain-language labels that say what happens ("Generate resume and cover letter", never "Submit"). Density is balanced: job lists are compact and sortable with expandable detail, while forms and reading text breathe.

**Key Characteristics:**
- Dark-first, flat: depth comes from tonal layers and 1 px borders, never shadows.
- One accent (Signal Blue) for interactive and primary things only.
- Uncertainty has its own visual language: a dashed outline and amber for "we do not know", grey for settled negatives.
- Status is always text plus icon; colour never carries meaning alone.
- Accessible by default: 4.5:1 text contrast (muted text measures about 7:1 on cards), visible focus, 36 px targets (44 px on touch), reduced motion respected.

## Colors

A near-black navy canvas with one cool blue accent and three status hues used sparingly. All values are tokens in `frontend/src/app/globals.css`; components use token names only, never raw hex.

### Primary
- **Signal Blue** (#6ea8ff): links, the primary button, the focus ring, text selection tint and informational callouts. It is the only accent.
- **On Signal Blue** (#0b0d12): text on the primary button.

### Neutral
- **Ink Night** (#0b0d12): the page background and the inside of inputs.
- **Ledger Slate** (#12151c): cards, disclosures and the dashboard band cells.
- **Raised Slate** (#1a1e28): controls, hover fills, the active nav item and neutral badges.
- **Hairline** (#252b38): 1 px borders and dividers.
- **Rule** (#343b4d): input borders and emphasised dividers.
- **Paper White** (#e6e8ee): primary text.
- **Pencil Grey** (#98a0b3): secondary and helper text; 6.97:1 on Ledger Slate, 7.42:1 on Ink Night.

### Status
- **Confirmed Green** (#4ade80): a register match, your own confirmation, a ready or good result.
- **Caution Amber** (#fbbf24): approximate or unverifiable results, anything waiting on your decision.
- **Flag Red** (#f87171): errors and your own "flagged" decision only.

### Named Rules
**The One Blue Rule.** Signal Blue appears only on things you can act on or that are focused. It is never decoration.

**The Quiet Negative Rule.** "Not on register" is a common, settled result, so it is a grey badge with an icon. Red is reserved for errors and for jobs you flagged yourself, so it still means something.

**The Dashed Doubt Rule.** A result the app cannot settle (approximate match, cannot verify, skipped, not checked) is drawn with a dashed outline as well as its tone and label. Known and unknown must differ in shape, not only in colour.

**The Text Plus Icon Rule.** Every status carries text and, except neutral, an icon. Never colour alone.

## Typography

**Display, body and label font:** the system UI stack (`ui-sans-serif, system-ui, "Segoe UI", sans-serif`). One family throughout; no web fonts are loaded.

**Character:** plain and neutral so that the data and the honesty copy carry the voice. Weight and size steps do the hierarchy work.

### Hierarchy
- **Page title** (600, 24/32, tracking -0.025em): the single `h1` per page.
- **Job title** (600, 30/36, tracking -0.025em): the `h1` on a single job page only, with a 16/24 one-sentence verdict beneath it that states what is known and unknown and never rates the job.
- **Stat numeral** (600, 30/36, tabular figures): the four dashboard numbers; amber when above zero on an attention stat.
- **Section title** (600, 14/20): card and section headings.
- **Body** (400, 14/20): reading and control text. Paragraphs are capped at 64 characters and wrap with balanced line breaks.
- **Label** (500, 13/18): field labels, table headers, filter controls.
- **Helper** (400, 13/18): hints, captions and metadata. 13 px is the floor for any text.

### Named Rules
**The 13px Floor Rule.** Nothing is set below 13 px. The honesty copy ("a register match shows a licence, not that this role will be sponsored") is body text, not fine print.

**The Tabular Numbers Rule.** Tables and stat figures use tabular numerals so columns line up.

## Layout

An app shell: a sticky 208 px sidebar of six labelled destinations on the left, and a content column (max width 80rem, padded 16 px on phones and 24 px from the md breakpoint) on the right. Below md the sidebar becomes a wrapping row above the content. The only breakpoint in use is md (768 px).

Spacing follows a 4 px base. Siblings use `gap` (12 to 16 px between cards, 8 px inside clusters), cards pad 20 px, and page sections separate by 24 px. The reading order follows the task: the dashboard leads with the four key numbers, the Jobs page leads with the list (the intake form leads only when there are no jobs yet), and the job page runs verdict, evidence, then actions.

The Jobs list adapts to the room it has, not to the window: with the sidebar showing, the list is far narrower than the viewport, so below 56 rem of list width (a window under about 1200 px) each job stacks into one row (title and employer, then sponsor, match and stage badges, then date and Open) and a "Sort by" select replaces the column headers. At 56 rem and above it is a full table. The page never scrolls sideways at any width.

## Elevation & Depth

Flat by design. There are no shadows anywhere. Depth is conveyed by tonal layering (Ink Night page, Ledger Slate cards, Raised Slate controls) and 1 px Hairline borders. Disclosures and callouts are borders and tints, not lifted surfaces.

### Named Rules
**The Flat Rule.** No box-shadows, glows or gradients. A surface is distinguished by its tone and border.

## Shapes

One corner radius does most of the work: 10 px (`--radius-lg`) on cards, buttons, inputs, callouts, disclosures and nav links. Pills (badges, counts) are fully rounded. Small icon buttons use a 4 px radius. Borders are always 1 px; there are no side-stripe accents.

## Components

Soft and approachable: hairline borders, generous corners, plain verbs.

### Buttons
- **Shape:** 10 px corners, 36 px minimum height (44 px on touch pointers), 6 px by 14 px padding.
- **Primary:** Signal Blue fill with Ink Night text; one per card or screen ("I applied", "Generate resume and cover letter").
- **Secondary:** Raised Slate fill, Rule border; for everything else.
- **Ghost:** transparent, Pencil Grey text, fills on hover; for low-priority actions like Refresh and Cancel.
- **Danger:** transparent with a Flag Red outline and text; Discard.
- **Hover / Focus:** colour, border and opacity transitions up to 150 ms; focus shows a 2 px Signal Blue outline offset by 2 px.
- **Guarded actions:** "I applied" and "Discard" ask for an inline confirmation before acting, and either can be undone afterwards with a ghost "Undo" button. While a job's sponsor result is unresolved, "I applied" drops to secondary so "Generate" stays the one primary action; once a job is applied or discarded, "Generate" drops to secondary and the Application card leads. The sponsorship override sits inside the "Needs your review" callout while it is open, next to its reason.

### Cards / Containers
- **Corner style:** 10 px. **Background:** Ledger Slate. **Border:** 1 px Hairline. **Padding:** 20 px; 16 px for the compact System card.
- Cards are never nested. A section inside a card uses spacing or a plain disclosure, not another bordered box.

### Badges
- **Style:** pill, 13 px type at 500 weight, tinted fill of the status hue at 15% with the hue as text, plus an icon.
- **Sponsor badges** are one step heavier than every other badge (600 weight, 12 px by 4 px padding against 10 px by 2 px) because sponsor certainty is the main signal; uncertain results add a dashed outline.
- **Stage** is plain Pencil Grey text, except "Needs your review", which is an amber badge.
- **Quiet** (neutral fill, grey text, with an icon) is used for settled negatives such as "Not on register".

### Callouts
- A message the user must not miss: tinted fill and border of the status hue, a leading icon, a bold heading and muted body text. Roles are `status` or `alert`.

### Inputs / Fields
- **Style:** Ink Night fill, 1 px Rule border, 10 px corners, 36 px minimum height; placeholders use Pencil Grey so they meet 4.5:1.
- **Labels** sit above the control at 13 px, 500 weight, tied by `htmlFor`; hints sit below at 13 px.
- **File inputs** are themed to match: a Raised Slate "Choose File" segment inside the same bordered control.
- **Focus:** the global 2 px Signal Blue outline.

### Navigation
- A vertical list of icon-plus-label links, 36 px tall, Pencil Grey by default and Raised Slate with Paper White text when current (`aria-current="page"`). Jobs and Applications carry an amber count pill when something needs the user, with the meaning spoken to screen readers.

### Dashboard band
- Four cells in one bordered strip (1 px gaps over a Hairline backdrop, never side borders), each a link: a 13 px label, a 30 px numeral, a helper line. Attention stats turn amber with an icon when above zero.

## Do's and Don'ts

### Do:
- **Do** let size, weight and spacing carry hierarchy; keep borders and fills quiet.
- **Do** give every card or screen one primary action, with a label that says what happens.
- **Do** show uncertainty plainly: missing salary stays blank, an unverified sponsor stays unverified (dashed outline and amber), no profile means no score.
- **Do** pair every status with text and an icon.
- **Do** keep targets at least 36 px (44 px on coarse pointers) and text at least 13 px.
- **Do** give every screen honest loading, empty, success and error states in plain language with a next step.
- **Do** use only token names in components; add a token before adding a colour.

### Don't:
- **Don't** use Signal Blue as decoration or add a second accent.
- **Don't** colour a common, settled result red; red is for errors and your own flag.
- **Don't** add shadows, glows, gradients or hard offset shadows; the system is flat.
- **Don't** nest cards, or use a side-stripe border on a rounded box.
- **Don't** put text below 13 px or squeeze the honesty copy into fine print.
- **Don't** let any output look sent: everything the app produces is a draft, and nothing is submitted or messaged automatically.
- **Don't** open a modal for something that does not need interruption; guard risky actions inline.
