"""Script seeding SQLite database dari 8 file JSON di data/dummy/ (idempotent)."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.config import VALID_CATEGORIES, get_config, setup_logging
from app.db import count_parts, init_db, upsert_parts

setup_logging()
logger = logging.getLogger("seed_db")


def seed_database(db_path: Path | None = None, dummy_dir: Path | None = None) -> int:
    cfg = get_config()
    target_db = db_path or cfg.db_path
    source_dir = dummy_dir or (BASE_DIR / "data" / "dummy")

    init_db(target_db)

    total_upserted = 0
    for cat in VALID_CATEGORIES:
        json_file = source_dir / f"{cat}.json"
        if not json_file.exists():
            raise FileNotFoundError(
                f"File dummy tidak ditemukan: {json_file}. Jalankan scripts/generate_dummy_data.py terlebih dahulu."
            )
        with json_file.open("r", encoding="utf-8") as f:
            items = json.load(f)
        inserted = upsert_parts(items, db_path=target_db)
        total_upserted += inserted
        logger.info("Seeded %-12s : %d item", cat, inserted)

    final_count = count_parts(target_db)
    logger.info(
        "Seeding selesai ke %s (diproses: %d, total di DB: %d).",
        target_db,
        total_upserted,
        final_count,
    )
    return final_count


if __name__ == "__main__":
    seed_database()
