"""Backup and restore the four SQLite databases, your base resume and generated documents.

    uv run python scripts/backup_restore.py backup [--dest backups]
    uv run python scripts/backup_restore.py restore backups/<timestamp> --yes

Databases are copied with SQLite's backup API, which gives a consistent copy even
while the database is in WAL mode (a plain file copy can miss recent writes).
Restore refuses to run while the API is up, and first saves what it is about to
replace into a `pre-restore-*` folder, so a restore is itself undoable."""

from __future__ import annotations

import argparse
import json
import shutil
import socket
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from services.settings import Settings  # noqa: E402

DB_NAMES = ("sponsors", "jobs", "profile", "roadmap")
MANIFEST = "manifest.json"


def _db_paths(settings: Settings) -> dict[str, Path]:
    return {"sponsors": settings.sponsors_db, "jobs": settings.jobs_db, "profile": settings.profile_db, "roadmap": settings.roadmap_db}


def _copy_db(src: Path, dst: Path) -> str:
    """Consistent copy via the backup API; returns the integrity_check result of the copy."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        target = sqlite3.connect(dst)
        try:
            source.backup(target)
            return target.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            target.close()
    finally:
        source.close()


def backup(settings: Settings, dest_root: Path, label: str = "backup") -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = dest_root / f"{label}-{stamp}"
    out.mkdir(parents=True, exist_ok=False)
    manifest: dict = {"created_at": stamp, "databases": {}, "folders": []}
    for name, path in _db_paths(settings).items():
        if not path.exists():
            manifest["databases"][name] = "missing (not backed up)"
            continue
        result = _copy_db(path, out / f"{name}.db")
        manifest["databases"][name] = result
        if result != "ok":
            raise RuntimeError(f"Integrity check failed for the {name} copy: {result}")
    for folder_name, folder in (("my-resume", settings.resume_dir), ("generated", settings.generated_dir)):
        if folder.is_dir():
            shutil.copytree(folder, out / folder_name)
            manifest["folders"].append(folder_name)
    (out / MANIFEST).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return out


def _api_is_running(port: int = 8000) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def restore(settings: Settings, source: Path, dest_root: Path, *, api_port: int = 8000) -> Path:
    if not (source / MANIFEST).is_file():
        raise SystemExit(f"{source} is not a backup folder (no {MANIFEST}).")
    if _api_is_running(api_port):
        raise SystemExit("The API is running on port 8000. Stop the app first, then restore.")
    manifest = json.loads((source / MANIFEST).read_text(encoding="utf-8"))
    for name in DB_NAMES:
        if (source / f"{name}.db").exists():
            check = sqlite3.connect(source / f"{name}.db")
            try:
                ok = check.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            except sqlite3.DatabaseError:
                ok = False
            finally:
                check.close()
            if not ok:
                raise SystemExit(f"The {name} database in this backup is damaged; nothing was changed.")
    safety = backup(settings, dest_root, label="pre-restore")
    for name, path in _db_paths(settings).items():
        src = source / f"{name}.db"
        if not src.exists():
            continue
        for sidecar in (path, Path(f"{path}-wal"), Path(f"{path}-shm")):
            sidecar.unlink(missing_ok=True)
        _copy_db(src, path)
    for folder_name, folder in (("my-resume", settings.resume_dir), ("generated", settings.generated_dir)):
        if folder_name in manifest.get("folders", []):
            if folder.exists():
                shutil.rmtree(folder)
            shutil.copytree(source / folder_name, folder)
    return safety


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("backup")
    b.add_argument("--dest", default="backups", type=Path)
    r = sub.add_parser("restore")
    r.add_argument("source", type=Path)
    r.add_argument("--dest", default="backups", type=Path, help="where the pre-restore safety copy goes")
    r.add_argument("--yes", action="store_true", help="confirm that current data may be replaced")
    args = parser.parse_args(argv)
    settings = Settings.from_env()
    if args.command == "backup":
        print(f"Backup written to {backup(settings, args.dest)}")
        return 0
    if not args.yes:
        print("Restore replaces your current databases, resume folder and generated documents.\nRe-run with --yes to confirm (a safety copy is made first).")
        return 1
    safety = restore(settings, args.source, args.dest)
    print(f"Restored from {args.source}. Previous data saved in {safety}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
