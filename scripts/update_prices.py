"""Simulasi fluktuasi harga acak 10-20% pada sebagian katalog di SQLite."""

from __future__ import annotations

import logging
import random
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.config import get_config, setup_logging
from app.db import get_all_parts, update_part_price

setup_logging()
logger = logging.getLogger("update_prices")


def simulate_price_updates(
    db_path: Path | None = None,
    fraction: float = 0.15,
    seed: int | None = None,
) -> list[dict]:
    """Mengubah harga secara acak sebesar 10-20% pada subset part dan mencatat price_history."""
    cfg = get_config()
    target_db = db_path or cfg.db_path
    rng = random.Random(seed)

    parts = get_all_parts(target_db)
    if not parts:
        logger.warning("Database kosong. Jalankan scripts/seed_db.py terlebih dahulu.")
        return []

    sample_size = max(1, int(round(len(parts) * fraction)))
    selected = rng.sample(parts, k=min(sample_size, len(parts)))

    updated_records = []
    for part in selected:
        pct = rng.uniform(0.10, 0.20)
        direction = rng.choice([-1, 1])
        raw_new = part["harga"] * (1 + direction * pct)
        new_price = max(50_000, int(round(raw_new / 10_000) * 10_000))
        if new_price == part["harga"]:
            new_price += 10_000
        res = update_part_price(part["part_id"], new_price, db_path=target_db)
        updated_records.append(res)

    logger.info("Berhasil memperbarui harga %d dari %d part.", len(updated_records), len(parts))
    return updated_records


if __name__ == "__main__":
    simulate_price_updates()
