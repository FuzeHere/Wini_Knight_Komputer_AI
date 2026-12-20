"""Script ekspor katalog SQLite ke file Excel (.xlsx) di folder data/excel/."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.config import get_config, setup_logging
from app.excel_sync import export_db_to_excel, prune_old_excel_files

setup_logging()


def main() -> None:
    cfg = get_config()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = cfg.excel_dir / f"katalog_wini_knight_{timestamp}.xlsx"
    export_db_to_excel(output_file, db_path=cfg.db_path)
    deleted = prune_old_excel_files(cfg.excel_dir, max_files=4)
    print(f"[OK] Katalog berhasil diekspor ke: {output_file}")
    if deleted:
        print(f"[INFO] File Excel lama dihapus otomatis (maks 4): {', '.join(deleted)}")


if __name__ == "__main__":
    main()
