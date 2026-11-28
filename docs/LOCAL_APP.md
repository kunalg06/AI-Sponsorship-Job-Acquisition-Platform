# Running the local app

A Next.js interface (`http://127.0.0.1:3000`) over a FastAPI backend (`127.0.0.1:8000`), using local
Ollama for the model. Everything stays on this machine; both servers bind to 127.0.0.1 only.
Nothing is ever sent, submitted or messaged for you.

## Start

Prerequisites: `uv`, Node.js 20+, and (for extraction, matching and documents) Ollama with the
model named in `.env` (`OLLAMA_MODEL`, default `qwen-job-agent:latest`).

```
.\start.ps1          # or double-click start.bat
```

First run installs the frontend packages and builds the UI; later runs rebuild only when the UI
source changed. The browser opens automatically (set `NO_BROWSER=1` to skip). Press Ctrl+C in the
window to stop both servers. Ollama does not have to be running to start the app; screens that need
it show a clear message and can be retried once it is up.

Copy `.env.example` to `.env` to change settings (model, timeouts, folders, optional job expiry).

## Daily flow

0. **Profile → upload your CV** (.docx recommended). It stays until you upload a different one; the local
   model reads it on this machine. Your previous Word file is kept under `cv/my-resume/previous/`.
1. **Jobs → paste a posting** (optionally its URL, kept only as a reference). Extraction, duplicate
   review, sponsor check and match score run; the salary is copied from the posting (blank if absent).
   Anything uncertain is listed under "Needs your review".
2. Or **import a digest** (`.csv`, or `.xlsx` after `uv sync --extra xlsx`). Source values are kept
   as received and shown separately from the app's own results.
3. Open a job: if the register cannot confirm the employer (or the role is outside the UK) use
   **Sponsorship override**; it only labels the job and never blocks applying. Then **Generate resume and
   cover letter** (reused from cache if nothing changed), draft **outreach**, then **I applied** or **Discard**.
   Files are saved in `data/tailored cv/<company>-<role>-job<id>/` with `company_details.md` and the posting text.
4. **Recently applied** (Dashboard and Applications) lists what you applied to with the tailored resume and
   cover letter you used. **Applications** also shows day 3, 7 and 14 follow-ups; **Roadmap** tracks preparation milestones.

## Backup and restore

```
uv run python scripts/backup_restore.py backup                      # writes backups/backup-<time>/
uv run python scripts/backup_restore.py restore backups/<folder> --yes
```

Backup copies the four databases with SQLite's backup API (consistent even with the app running),
your base resume folder and the generated documents, and integrity-checks each copy. Restore needs
the app **stopped**, validates the backup first, and saves what it replaces under
`backups/pre-restore-<time>/`, so a restore can itself be undone. `backups/` is git-ignored: the
database files are not in git, so this is your only copy of your job data. Copy it somewhere off this
machine from time to time.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| "Ollama is not running" | Start Ollama. Your pasted text is still in the box; retry. |
| Model timeout | The first call after idle loads the model. Retry, or raise `OLLAMA_TIMEOUT_S` (short calls) / `OLLAMA_DOCS_TIMEOUT_S` (documents). |
| Documents slow | See Speed below: set `OLLAMA_DOCS_MODEL` to a model that fits in GPU memory (`ollama ps` should show 100% GPU). |
| "A database is busy" | Another process holds a write lock. Close it and retry; nothing was lost. |
| Port 3000 or 8000 in use | Another copy is running. Close it. |
| Import: `.xlsx` needs openpyxl | `uv sync --extra xlsx`, or save the sheet as CSV. |

## Speed

Resume plus cover letter went from about 12 minutes to about 15 seconds on a 6 GB GTX 1660 Ti, measured
with the same job and CV:

- **Less to generate.** Before, one call wrote a whole plain-text resume plus cover letter plus notes, and a
  second returned an edit for every paragraph. Now one call writes a ~170 word cover letter and one returns
  only the few resume paragraphs worth rewording (chosen by structure: the summary and experience/project
  bullets, never skills, headings, contact lines or URLs). The plain-text resume is read back from the
  finished Word file. A rewrite that is longer than the original is sent back once, then dropped.
- **Smaller prompts.** Posting text is capped (2,500 characters) and the cover letter sees a compact profile,
  not the whole CV. Both calls start with the same posting text, so Ollama reuses the processed prefix.
- **Bounded output.** Every call has a token cap (`num_predict`), so a looping answer cannot run for minutes.
- **A model that fits the GPU.** `qwen-job-agent` (9B, 6.3 GB) runs about 40% on the CPU at 8 tokens/s on this
  card; `qwen2:7b` runs about 87% on the GPU at about 30 tokens/s. `OLLAMA_DOCS_MODEL` selects the model for
  the two writing calls only. Measured whole-job times: `qwen2:7b` about 15 s, `qwen3:8b` about 44 s.
  Quality differs by model; read the drafts.
- **Tried, no gain here:** flash attention and a quantized KV cache (`OLLAMA_FLASH_ATTENTION`,
  `OLLAMA_KV_CACHE_TYPE=q8_0`) gave the same tokens/s on this card, so they are not set.
- `OLLAMA_NUM_CTX` (default 4096) and `OLLAMA_KEEP_ALIVE` (default 30m) are tunable. The first call after
  Ollama has unloaded the model adds a 9 to 15 s load.

## Known limitations

- A register match shows a licence exists, not that the employer will sponsor this role. None of the
  checks are legal advice or a visa outcome. The salary shown is only what the posting says.
- The sponsor register is the UK Home Office list. For roles in other countries use the override
  (UK register not applicable); nothing else in the app is UK-specific beyond that check.
- Speed depends on the model fitting your GPU; a small model writes less polished text. Always read and
  edit the drafts. A cover letter can still contain a claim you need to verify against your CV.
- Tailoring uses your CV text only; GitHub project evidence is not fetched. Only up to eight paragraphs
  (summary and experience/project bullets) are offered for rewording.
- CV upload accepts `.docx` and `.txt` (a PDF must be saved as .docx first). The model reads the first
  9,000 characters.
- Re-uploading a CV does not re-score existing jobs; use Re-run checks on a job.
- Follow-up reminders do not include a drafted message.
- URLs are stored as references only; nothing is fetched or crawled. No job-board scraping.
- Single user, no login; do not expose the ports beyond this machine.
- The old Streamlit app was removed (it remains in git history). The CLI modules still work
  (`uv run python -m jobs.cli --help`); the old CLI tailoring command still uses the Gemini path.
- Jobs are kept indefinitely unless you set `JOBS_TTL_DAYS`.
