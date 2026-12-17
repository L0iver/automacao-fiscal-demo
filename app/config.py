from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "demo.sqlite"


def get_db_path() -> Path:
    return Path(os.getenv("DEMO_DB_PATH", str(DEFAULT_DB_PATH)))
