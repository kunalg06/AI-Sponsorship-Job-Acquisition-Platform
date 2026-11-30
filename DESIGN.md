# DESIGN.md

Visual identity and principles for the local app. Sources (SPEC section 9.4): Apple Human Interface Guidelines for clarity,
deference and accessibility principles; UI UX Pro Max as a pattern reference for dashboards and data tables; Impeccable as the
critique/audit workflow. No sample repository's look is copied.

## Identity
Dark-first, minimal and professional, balanced density. The interface is a calm work surface: content leads, chrome recedes.
One accent colour (blue) marks interactive and primary things. Colour never carries meaning alone.

## Principles
1. **Clarity.** One primary action per card or screen. Labels say what happens ("Generate resume and cover letter", not "Submit").
2. **Hierarchy before decoration.** Size, weight and spacing do the work; borders and fills are quiet.
3. **Status is unmistakable.** Needs-review items use a Callout with an icon and a heading, never a thin border alone.
4. **Honest states.** Every screen has loading, empty, success and error states, in plain language, with the next step.
5. **Accessible by default.** Visible focus, keyboard reachable, 4.5:1 text contrast, status as text plus icon, targets of
   at least 36 px (44 px on touch), `prefers-reduced-motion` respected.
6. **Density where it helps.** Job lists are compact and sortable with expandable detail; forms and reading text breathe.

## Impeccable-style audit (round 1, from code review; not yet a visual audit in a browser)
| Finding | Fix |
|---|---|
| Every button looked the same; no primary action; Discard looked like Generate | Button variants: primary, secondary, ghost, danger |
| Needs-review was a plain bordered card | `Callout` with icon, heading and role |
| Badges relied on colour | Tone icon (check, triangle, cross) beside the text |
| Job table: no sorting, empty header cell, no scope | Sortable headers with `aria-sort`, visually hidden "Details" header, `scope="col"` |
| 12 px labels everywhere, weak type scale | Type scale in DESIGN_TOKENS.md; labels 13 px, body 14 px |
| Small click targets | Min height 36 px, 44 px on coarse pointers |
| Same tab title on every page | Route `metadata` with a title template (`%s - Sponsorship Jobs`); verified by a browser test |
| Repeated input/label classes | `Field`, `inputClass` shared |
