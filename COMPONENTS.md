# COMPONENTS.md

Shared components in `frontend/src/components`.

| Component | Behaviour and variants |
|---|---|
| `ui/Button` | `variant`: `secondary` (default), `primary` (one per card), `ghost`, `danger` (discard, destructive). `size`: `md`, `sm`. |
| `ui/Badge` | `tone`: `ok`, `warn`, `bad`, `neutral`; ok/warn/bad show an icon so colour is never the only cue. |
| `ui/Card`, `CardTitle` | Surface and section heading. |
| `ui/Callout` | `tone`: `warn`, `danger`, `info`, `ok`. Icon, heading, body. `danger` uses `role="alert"`, others `role="status"`. Use for "needs your review". |
| `ui/PageHeader` | `h1`, optional description and actions. The tab title comes from each route's `metadata` (route `layout.tsx`, template `%s - Sponsorship Jobs`). |
| `ui/Field` | Label + control wrapper, optional hint; `inputClass` for inputs, selects and textareas. |
| `SortHeader` | Table header button, cycles ascending, descending; sets `aria-sort`. |
| `SponsorBadge`, `StageBadge` | Map backend strings to label and tone; your override replaces the register label. |
| `PostingLink` | http(s) link to the saved posting URL. |
