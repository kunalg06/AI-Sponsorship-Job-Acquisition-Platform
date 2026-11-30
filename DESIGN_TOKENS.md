# DESIGN_TOKENS.md

Defined in `frontend/src/app/globals.css`. Components use token names only, never raw hex.

## Colour (dark)
| Token | Value | Use |
|---|---|---|
| `--background` | #0b0d12 | page |
| `--card` | #12151c | cards |
| `--muted` | #1a1e28 | controls, hover, table header |
| `--border` | #252b38 | hairlines |
| `--border-strong` | #343b4d | inputs, emphasised dividers |
| `--foreground` | #e6e8ee | text |
| `--muted-foreground` | #98a0b3 | secondary text (>= 4.5:1 on card) |
| `--primary` | #6ea8ff | links, primary button, focus ring |
| `--success` / `--warning` / `--danger` | #4ade80 / #fbbf24 / #f87171 | status, always with text and icon |

## Type
System UI stack. Scale: page title 24/32 semibold; section title 14/20 semibold; body 14/20; label 13/18 medium; caption and helper text 13/18.
Numbers in tables use tabular figures.

## Space, radius, borders
4 px base (Tailwind scale). Radius: controls and cards 10 px (`--radius-lg`), pills full, small icon buttons 4 px. Borders 1 px `--border`.

## Motion
Only colour and opacity transitions up to 150 ms. Disabled under `prefers-reduced-motion`.
