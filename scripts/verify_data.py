"""Script verifikasi integritas data katalog SQLite dan Vector DB."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.config import VALID_CATEGORIES, get_config, setup_logging
from app.db import get_all_parts
from app.vector import count_kb_documents

setup_logging()
logger = logging.getLogger("verify_data")


def verify_all() -> bool:
    cfg = get_config()
    parts = get_all_parts(cfg.db_path)

    errors: list[str] = []

    if len(parts) < 390:
        errors.append(f"Total part kurang dari 390 (saat ini: {len(parts)}).")

    seen_ids: set[str] = set()
    duplicates = 0
    categories_found: set[str] = set()
    valid_cat_set = set(VALID_CATEGORIES)

    for p in parts:
        pid = p["part_id"]
        if pid in seen_ids:
            duplicates += 1
        seen_ids.add(pid)

        cat = p["kategori"]
        categories_found.add(cat)
        if cat not in valid_cat_set:
            errors.append(f"Kategori tidak valid pada {pid}: {cat}")

        if p["harga"] <= 0:
            errors.append(f"Harga tidak valid (<= 0) pada {pid}: {p['harga']}")

        if p["stok"] < 0:
            errors.append(f"Stok negatif pada {pid}: {p['stok']}")

    if duplicates > 0:
        errors.append(f"Ditemukan {duplicates} part_id duplikat.")

    missing_cats = valid_cat_set - categories_found
    if missing_cats:
        errors.append(f"Kategori belum terisi: {sorted(missing_cats)}")

    kb_count = count_kb_documents(cfg.vector_path)
    if kb_count < 50:
        errors.append(f"Jumlah dokumen Knowledge Base ChromaDB kurang dari 50 (saat ini: {kb_count}).")

    if errors:
        for err in errors:
            logger.error("[FAIL] %s", err)
        return False

    summary = f"[OK] {len(parts)} parts, {len(categories_found)} categories, {duplicates} duplicates"
    print(summary)
    logger.info("Verifikasi Knowledge Base ChromaDB: %d dokumen.", kb_count)
    return True


if __name__ == "__main__":
    ok = verify_all()
    sys.exit(0 if ok else 1)
