# UI_STANDARDS.md

Implementation and accessibility rules.

- Semantic HTML first: one `h1` per page (via `PageHeader`), landmarks (`nav`, `main`), real `button`/`a`.
- Every control has a visible label or `aria-label`. Inputs use `Field` (label tied by `htmlFor`).
- Status is text plus an icon; colour is reinforcement only.
- Keyboard: all actions reachable; focus ring `2px --primary` offset 2px; skip link present.
- Tables: `scope="col"`, sortable headers are buttons with `aria-sort`; expandable rows use `aria-expanded` and `aria-controls`.
- Async: show a loading state; errors use `role="alert"`; progress and success use `role="status"`.
- External links: http(s) only, `target="_blank"` with `rel="noopener noreferrer"`.
- Touch/pointer: minimum 36 px high controls, 44 px on `pointer: coarse`.
- Responsive: single column below 768 px; tables scroll horizontally inside their card, never the page.
- No logic in components that belongs to the API; the UI never touches the DB or the model.
