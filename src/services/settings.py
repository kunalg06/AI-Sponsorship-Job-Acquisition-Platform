"""Resolved local paths for the four independent SQLite stores.

Anchored to the project root (not the process CWD) - same reason as
`mcp_server.tools`: a server started from another directory must not silently
create empty databases in the wrong place."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    sponsors_db: Path
    jobs_db: Path
    profile_db: Path
    roadmap_db: Path
    generated_dir: Path
    resume_dir: Path

    @classmethod
    def from_env(cls) -> "Settings":
        # APP_DATA_DIR points every store at another folder (used by the browser tests so they never
        # touch your real data); unset means the project's own `data/`.
        data = Path(os.environ["APP_DATA_DIR"]) if os.environ.get("APP_DATA_DIR") else _PROJECT_ROOT / "data"
        generated = os.environ.get("GENERATED_CV_DIR")
        return cls(
            sponsors_db=data / "sponsors.db",
            jobs_db=data / "jobs.db",
            profile_db=data / "profile.db",
            roadmap_db=data / "roadmap.db",
            generated_dir=Path(generated) if generated else data / "tailored cv",
            resume_dir=Path(os.environ.get("RESUME_DIR") or (data / "my-resume" if os.environ.get("APP_DATA_DIR") else _PROJECT_ROOT / "cv" / "my-resume")),
        )

    @classmethod
    def for_directory(cls, root: Path) -> "Settings":
        """All stores under one directory - used by tests with `tmp_path`."""
        return cls(
            sponsors_db=root / "sponsors.db",
            jobs_db=root / "jobs.db",
            profile_db=root / "profile.db",
            roadmap_db=root / "roadmap.db",
            generated_dir=root / "generated",
            resume_dir=root / "my-resume",
        )
