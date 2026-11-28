from jobs.cli import main
from jobs.digest_sponsor import NEW_COLUMN, annotate_csv, annotate_digest
from register.db import SponsorRecord, connect as connect_register, replace_all
from register.normalize import make_match_key

DIGEST = """# UK digest

Intro line that must survive.

| Date Found | Company | Role Title | Match % |
| --- | --- | --- | --- |
| 1 Oct 2026 | Acme AI Ltd | Senior AI Engineer | 90% |
| 1 Oct 2026 | Deerfoot Recruitment Solutions Ltd | AI Consultant | 86% |
| 1 Oct 2026 | Unknown Startup | AI Engineer | 73% |
| 1 Oct 2026 | Employer undisclosed (posted via Opus Recruitment Solutions Ltd) | AI Engineer | 83% |
| 1 Oct 2026 | Acme AI (Acme Holdings Inc. / Acme AI Ltd) | Data Scientist | 75% |

Trailing prose.
"""


def _register(tmp_path):
    conn = connect_register(tmp_path / "sponsors.db")
    replace_all(
        conn,
        [
            SponsorRecord(
                organisation_name="Acme AI Limited",
                trading_name=None,
                match_key=make_match_key("Acme AI Limited"),
                town_city="London",
                county="",
                rating="Worker (A rating)",
                route="Skilled Worker",
                source_updated="2026-09-30",
            )
        ],
    )
    return conn


def test_annotate_adds_column_per_row_and_keeps_other_lines(tmp_path):
    conn = _register(tmp_path)
    try:
        text, results = annotate_digest(DIGEST, conn)
    finally:
        conn.close()

    assert "Intro line that must survive." in text
    assert "Trailing prose." in text
    lines = [line for line in text.splitlines() if line.startswith("|")]
    assert lines[0].endswith(f"{NEW_COLUMN} |")
    assert lines[1].endswith("--- |")
    assert "LICENSED: Acme AI Limited, London" in lines[2]
    assert "NOT ON REGISTER" in lines[4]
    assert [r.company for r in results][:3] == ["Acme AI Ltd", "Deerfoot Recruitment Solutions Ltd", "Unknown Startup"]


def test_recruiter_names_are_flagged_as_agency(tmp_path):
    conn = _register(tmp_path)
    try:
        text, _ = annotate_digest(DIGEST, conn)
    finally:
        conn.close()
    deerfoot = next(line for line in text.splitlines() if "Deerfoot" in line)
    assert "AGENCY?" in deerfoot
    assert "AGENCY?" not in next(line for line in text.splitlines() if "Acme" in line)


def test_undisclosed_employer_is_not_looked_up(tmp_path):
    conn = _register(tmp_path)
    try:
        text, results = annotate_digest(DIGEST, conn)
    finally:
        conn.close()
    row = next(line for line in text.splitlines() if "undisclosed" in line)
    assert "CANNOT VERIFY" in row and "AGENCY?" in row
    assert results[3].status == "cannot_verify"


def test_parenthetical_alternative_names_are_tried(tmp_path):
    conn = _register(tmp_path)
    try:
        text, _ = annotate_digest(DIGEST, conn)
    finally:
        conn.close()
    row = next(line for line in text.splitlines() if "Acme Holdings" in line)
    assert "LICENSED: Acme AI Limited" in row


def test_unrelated_fuzzy_hits_are_reported_as_not_on_register(tmp_path):
    conn = connect_register(tmp_path / "sponsors.db")
    replace_all(
        conn,
        [
            SponsorRecord(
                organisation_name="Canterbury Cathedral Trust Limited",
                trading_name=None,
                match_key=make_match_key("Canterbury Cathedral Trust Limited"),
                town_city="Canterbury",
                county="",
                rating="Worker (A rating)",
                route="Skilled Worker",
                source_updated="2026-09-30",
            )
        ],
    )
    try:
        text, results = annotate_digest("| Company |\n| --- |\n| Cathedral Robotics |\n| Edra |\n", conn)
    finally:
        conn.close()
    assert all(r.status == "not_found" for r in results)
    assert "Canterbury" not in text


def test_digest_without_company_column_is_unchanged(tmp_path):
    conn = _register(tmp_path)
    try:
        text, results = annotate_digest("| A | B |\n| --- | --- |\n| 1 | 2 |\n", conn)
    finally:
        conn.close()
    assert results == []
    assert NEW_COLUMN not in text


def test_cli_writes_checked_copy_next_to_input(tmp_path, capsys):
    conn = _register(tmp_path)
    conn.close()
    digest = tmp_path / "UK_Job_Digest_2026-10-01.md"
    digest.write_text(DIGEST, encoding="utf-8")

    main(["check-digest", str(digest), "--sponsor-db", str(tmp_path / "sponsors.db")])

    checked = tmp_path / "UK_Job_Digest_2026-10-01.checked.md"
    assert checked.is_file()
    assert "LICENSED: Acme AI Limited" in checked.read_text(encoding="utf-8")
    assert digest.read_text(encoding="utf-8") == DIGEST  # input never modified
    assert "Checked 5 row(s)" in capsys.readouterr().out


def test_csv_export_gets_the_same_column(tmp_path):
    conn = _register(tmp_path)
    csv_text = (
        '"Match %","Company","Apply","Job URL"\n'
        '"90%","Acme AI Ltd","Apply","https://example.com/a?x=1,2"\n'
        '"86%","Employer undisclosed (posted via Opus Recruitment Ltd)","Apply","https://example.com/b"\n'
    )
    try:
        text, results = annotate_csv(csv_text, conn)
    finally:
        conn.close()
    import csv as csv_mod
    import io

    rows = list(csv_mod.reader(io.StringIO(text)))
    assert rows[0][-1] == NEW_COLUMN
    assert rows[1][-1].startswith("LICENSED: Acme AI Limited")
    assert rows[1][3] == "https://example.com/a?x=1,2"  # commas inside fields survive
    assert "CANNOT VERIFY" in rows[2][-1]
    assert [r.status for r in results] == ["confirmed", "cannot_verify"]


def test_cli_accepts_csv_input(tmp_path, capsys):
    _register(tmp_path).close()
    source = tmp_path / "UK_Job_Digest_2026-10-01.csv"
    source.write_text('"Company","Job URL"\n"Acme AI Ltd","https://example.com/a"\n', encoding="utf-8-sig")

    main(["check-digest", str(source), "--sponsor-db", str(tmp_path / "sponsors.db")])

    checked = tmp_path / "UK_Job_Digest_2026-10-01.checked.csv"
    assert "LICENSED: Acme AI Limited" in checked.read_text(encoding="utf-8")
    assert "Checked 1 row(s)" in capsys.readouterr().out
