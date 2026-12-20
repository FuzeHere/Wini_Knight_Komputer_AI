"""Sinkronisasi otomatis katalog komponen dari folder Excel (.xlsx) terbaru."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.config import VALID_CATEGORIES, get_config
from app.db import (
    get_all_parts,
    get_part_by_id,
    get_sync_meta,
    init_db,
    set_sync_meta,
    upsert_parts,
)

logger = logging.getLogger(__name__)

EXCEL_EXTENSIONS = (".xlsx", ".xls")
META_KEY_SIGNATURE = "latest_excel_signature"
META_KEY_FILENAME = "latest_excel_filename"


def list_excel_files(excel_dir: Path | str | None = None) -> list[Path]:
    """Mengembalikan daftar file Excel di folder, diurutkan dari yang paling baru ke paling lama."""
    folder = Path(excel_dir) if excel_dir is not None else get_config().excel_dir
    if not folder.exists() or not folder.is_dir():
        return []

    candidates = [
        p
        for p in folder.iterdir()
        if p.is_file()
        and p.suffix.lower() in EXCEL_EXTENSIONS
        and not p.name.startswith("~$")
    ]
    candidates.sort(key=lambda p: (p.stat().st_mtime_ns, p.name.lower()), reverse=True)
    return candidates


def get_latest_excel_file(excel_dir: Path | str | None = None) -> Path | None:
    """Mengembalikan file Excel terbaru di folder berdasarkan waktu modifikasi (mtime)."""
    files = list_excel_files(excel_dir)
    return files[0] if files else None


def prune_old_excel_files(
    excel_dir: Path | str | None = None,
    max_files: int = 4,
) -> list[str]:
    """Menghapus file Excel tertua secara otomatis jika jumlah file melebihi max_files (default 4)."""
    if max_files < 1:
        raise ValueError("max_files harus minimal 1.")
    files = list_excel_files(excel_dir)
    if len(files) <= max_files:
        return []

    deleted: list[str] = []
    for old_file in files[max_files:]:
        try:
            old_file.unlink()
            deleted.append(old_file.name)
            logger.info("Menghapus file Excel lama otomatis (batas %d): %s", max_files, old_file.name)
        except OSError as exc:
            logger.warning("Gagal menghapus file Excel lama %s: %s", old_file.name, exc)
    return deleted


def _sanitize_excel_filename(filename: str) -> str:
    raw = Path(filename or "katalog_upload.xlsx").name
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(raw).stem).strip("._-") or "katalog_upload"
    suffix = Path(raw).suffix.lower()
    if suffix not in EXCEL_EXTENSIONS:
        raise ValueError("Format file harus .xlsx atau .xls.")
    return f"{stem}{suffix}"


def save_uploaded_excel_and_sync(
    file_bytes: bytes,
    filename: str,
    db_path: Path | str | None = None,
    excel_dir: Path | str | None = None,
    max_files: int = 4,
) -> dict[str, Any]:
    """Menyimpan file Excel hasil upload ke excel_dir, menyinkronkan ke SQLite, dan menjaga maksimal max_files."""
    if not file_bytes:
        raise ValueError("File Excel kosong.")

    cfg = get_config()
    target_db = Path(db_path) if db_path is not None else cfg.db_path
    folder = Path(excel_dir) if excel_dir is not None else cfg.excel_dir
    folder.mkdir(parents=True, exist_ok=True)

    safe_name = _sanitize_excel_filename(filename)
    target_path = folder / safe_name
    if target_path.exists():
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        target_path = folder / f"{target_path.stem}_{ts}{target_path.suffix}"

    target_path.write_bytes(file_bytes)
    try:
        parsed = read_parts_from_excel(target_path, db_path=target_db)
        if not parsed:
            raise ValueError(
                "File Excel tidak memiliki baris komponen yang valid (pastikan ada kolom 'part_id' dan 'harga')."
            )
        sync_res = sync_latest_excel_if_needed(db_path=target_db, excel_dir=folder, force=True)
    except Exception:
        if target_path.exists():
            target_path.unlink(missing_ok=True)
        raise

    deleted = prune_old_excel_files(excel_dir=folder, max_files=max_files)
    return {
        "synced": bool(sync_res.get("synced")),
        "file": target_path.name,
        "count": int(sync_res.get("count", len(parsed))),
        "deleted_old_files": deleted,
    }


def _parse_json_field(raw: Any, default: Any) -> Any:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return default
    if isinstance(raw, (dict, list)):
        return raw
    text = str(raw).strip()
    if not text:
        return default
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        if isinstance(default, list):
            return [t.strip() for t in text.split(",") if t.strip()]
        return default


def _parse_int(raw: Any, default: int) -> int:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return default
    if isinstance(raw, (int, float)):
        return int(round(raw))
    cleaned = str(raw).replace("Rp", "").replace("rp", "").replace(".", "").replace(",", "").strip()
    if not cleaned:
        return default
    return int(float(cleaned))


def read_parts_from_excel(
    excel_path: Path | str,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Membaca daftar komponen dari file Excel (.xlsx).

    Jika terdapat sheet master 'Katalog' dengan kolom 'part_id', sheet tersebut
    diprioritaskan agar sheet tampilan per kategori tidak dibaca ganda.
    """
    path = Path(excel_path)
    sheets = pd.read_excel(path, sheet_name=None, engine="openpyxl")
    parts: list[dict[str, Any]] = []

    # Prioritaskan sheet master 'Katalog' bila tersedia dan memiliki kolom part_id
    sheet_items = list(sheets.items())
    for s_name, s_df in sheet_items:
        if (
            s_name.strip().lower() == "katalog"
            and s_df is not None
            and not s_df.empty
            and "part_id" in [str(c).strip().lower() for c in s_df.columns]
        ):
            sheet_items = [(s_name, s_df)]
            break

    # Muat seluruh part yang sudah ada sekali saja dalam 1 query (hindari N+1 query SQLite)
    existing_by_id: dict[str, dict[str, Any]] = {}
    try:
        existing_by_id = {
            p["part_id"].upper(): p for p in get_all_parts(db_path=db_path)
        }
    except Exception:
        existing_by_id = {}

    for sheet_name, df in sheet_items:
        if df is None or df.empty:
            continue
        df = df.copy()
        df.columns = [str(c).strip().lower() for c in df.columns]
        if "part_id" not in df.columns:
            logger.debug("Melewati sheet '%s' karena tidak memiliki kolom 'part_id'.", sheet_name)
            continue

        for _, row in df.iterrows():
            raw_pid = row.get("part_id")
            if raw_pid is None or (isinstance(raw_pid, float) and pd.isna(raw_pid)):
                continue
            part_id = str(raw_pid).strip().upper()
            if not part_id:
                continue

            existing = existing_by_id.get(part_id)

            def _str_col(col: str, fallback: str = "") -> str:
                val = row.get(col)
                if val is None or (isinstance(val, float) and pd.isna(val)):
                    return fallback
                s = str(val).strip()
                return s if s else fallback

            nama = _str_col("nama", existing["nama"] if existing else part_id)
            brand = _str_col("brand", existing["brand"] if existing else "Unknown")
            kategori = _str_col(
                "kategori",
                existing["kategori"] if existing else sheet_name.strip().lower(),
            ).lower()

            harga_default = existing["harga"] if existing else 0
            harga = _parse_int(row.get("harga"), harga_default)
            if harga <= 0:
                logger.warning("Melewati %s di %s karena harga tidak valid.", part_id, path.name)
                continue

            stok = _parse_int(row.get("stok"), existing["stok"] if existing else 0)
            garansi_bulan = _parse_int(
                row.get("garansi_bulan"),
                existing["garansi_bulan"] if existing else 12,
            )

            raw_spec = row.get("spesifikasi_json") if "spesifikasi_json" in df.columns else row.get("spesifikasi")
            spesifikasi = _parse_json_field(
                raw_spec,
                existing["spesifikasi"] if existing else {},
            )
            if not isinstance(spesifikasi, dict):
                spesifikasi = existing["spesifikasi"] if existing else {}

            raw_tags = row.get("tags_json") if "tags_json" in df.columns else row.get("tags")
            tags = _parse_json_field(
                raw_tags,
                existing["tags"] if existing else [],
            )
            if not isinstance(tags, list):
                tags = existing["tags"] if existing else []

            parts.append(
                {
                    "part_id": part_id,
                    "nama": nama,
                    "brand": brand,
                    "kategori": kategori,
                    "harga": harga,
                    "stok": stok,
                    "garansi_bulan": garansi_bulan,
                    "spesifikasi": spesifikasi,
                    "tags": tags,
                }
            )

    return parts


def _format_spec_summary(spec: dict[str, Any]) -> str:
    """Mengubah dict spesifikasi menjadi ringkasan singkat yang mudah dibaca manusia."""
    if not spec:
        return "-"
    chunks: list[str] = []
    for k, v in spec.items():
        label = str(k).replace("_", " ").title()
        if isinstance(v, bool):
            val_str = "Ya" if v else "Tidak"
        elif isinstance(v, list):
            val_str = ", ".join(str(x) for x in v)
        elif v is None:
            continue
        else:
            val_str = str(v)
        chunks.append(f"{label}: {val_str}")
    return " | ".join(chunks)


def _style_worksheet(
    ws,
    currency_cols: set[str] | None = None,
    center_cols: set[str] | None = None,
    wrap_cols: set[str] | None = None,
) -> None:
    """Memberikan styling tabel yang rapi, profesional, dan mudah dibaca manusia."""
    currency_cols = currency_cols or set()
    center_cols = center_cols or set()
    wrap_cols = wrap_cols or set()

    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10, color="1F2937")
    zebra_fill = PatternFill(start_color="F4F7FA", end_color="F4F7FA", fill_type="solid")
    thin_side = Side(border_style="thin", color="D1D5DB")
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    max_row = ws.max_row
    max_col = ws.max_column
    if max_row < 1 or max_col < 1:
        return

    headers = [str(ws.cell(row=1, column=c).value or "").strip().lower() for c in range(1, max_col + 1)]

    # Header row styling
    ws.row_dimensions[1].height = 24
    for col_idx in range(1, max_col + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = cell_border

    # Body rows styling
    for row_idx in range(2, max_row + 1):
        is_zebra = row_idx % 2 == 1
        for col_idx in range(1, max_col + 1):
            col_name = headers[col_idx - 1]
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = body_font
            cell.border = cell_border
            if is_zebra:
                cell.fill = zebra_fill

            if col_name in currency_cols:
                cell.number_format = '"Rp "#,##0'
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif col_name in center_cols:
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif col_name in wrap_cols:
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    # Auto-fit column widths dengan batas aman agar rapi di layar
    for col_idx in range(1, max_col + 1):
        col_name = headers[col_idx - 1]
        col_letter = get_column_letter(col_idx)
        max_len = len(str(ws.cell(row=1, column=col_idx).value or ""))
        for row_idx in range(2, min(max_row + 1, 500)):
            val = ws.cell(row=row_idx, column=col_idx).value
            if val is not None:
                max_len = max(max_len, len(str(val)))
        if col_name in {"spesifikasi_json", "tags_json"}:
            width = min(max(max_len + 2, 24), 44)
        elif col_name == "ringkasan_spesifikasi":
            width = min(max(max_len + 2, 32), 56)
        elif col_name in currency_cols:
            width = max(max_len + 6, 16)
        else:
            width = min(max(max_len + 4, 12), 38)
        ws.column_dimensions[col_letter].width = width

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(max_col)}{max_row}"


def export_db_to_excel(
    output_path: Path | str,
    db_path: Path | str | None = None,
) -> Path:
    """Mengekspor seluruh katalog SQLite ke file Excel (.xlsx) yang ramah manusia & kompatibel LLM.

    Struktur workbook:
    1. Sheet `Ringkasan`: Rekap jumlah produk, stok, dan rentang harga per kategori (khusus manusia).
    2. Sheet `Katalog`: Tabel lengkap seluruh komponen dengan kolom `ringkasan_spesifikasi` yang
       mudah dibaca manusia sekaligus kolom `spesifikasi_json` & `tags_json` untuk sinkronisasi LLM/DB.
    3. Sheet per kategori (`CPU`, `Motherboard`, `RAM`, `GPU`, `Storage`, `PSU`, `Casing`, `Cooler`):
       Setiap atribut spesifikasi dipecah ke kolom tersendiri agar mudah dibandingkan manusia.
    """
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    parts = get_all_parts(db_path=db_path)

    # 1. Data Sheet Ringkasan
    summary_rows: list[dict[str, Any]] = []
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for p in parts:
        by_cat.setdefault(p["kategori"].lower(), []).append(p)

    ordered_cats = [c for c in VALID_CATEGORIES if c in by_cat] + [
        c for c in sorted(by_cat.keys()) if c not in VALID_CATEGORIES
    ]
    for cat in ordered_cats:
        items = by_cat[cat]
        prices = [int(i["harga"]) for i in items]
        summary_rows.append(
            {
                "Kategori": cat.upper(),
                "Jumlah Produk": len(items),
                "Total Stok": sum(int(i["stok"]) for i in items),
                "Produk Tersedia (Stok > 0)": sum(1 for i in items if int(i["stok"]) > 0),
                "Harga Termurah": min(prices) if prices else 0,
                "Harga Rata-Rata": int(round(sum(prices) / len(prices))) if prices else 0,
                "Harga Termahal": max(prices) if prices else 0,
            }
        )
    if parts:
        all_prices = [int(p["harga"]) for p in parts]
        summary_rows.append(
            {
                "Kategori": "TOTAL KESELURUHAN",
                "Jumlah Produk": len(parts),
                "Total Stok": sum(int(p["stok"]) for p in parts),
                "Produk Tersedia (Stok > 0)": sum(1 for p in parts if int(p["stok"]) > 0),
                "Harga Termurah": min(all_prices),
                "Harga Rata-Rata": int(round(sum(all_prices) / len(all_prices))),
                "Harga Termahal": max(all_prices),
            }
        )

    # 2. Data Sheet Katalog (Master — ramah manusia & 100% kompatibel dengan read_parts_from_excel)
    master_rows = [
        {
            "part_id": p["part_id"],
            "kategori": p["kategori"].upper(),
            "brand": p["brand"],
            "nama": p["nama"],
            "harga": int(p["harga"]),
            "stok": int(p["stok"]),
            "garansi_bulan": int(p["garansi_bulan"]),
            "ringkasan_spesifikasi": _format_spec_summary(p["spesifikasi"]),
            "tags": ", ".join(str(t) for t in p["tags"]),
            "spesifikasi_json": json.dumps(p["spesifikasi"], ensure_ascii=False),
            "tags_json": json.dumps(p["tags"], ensure_ascii=False),
        }
        for p in parts
    ]

    cat_sheet_labels = {
        "cpu": "CPU",
        "motherboard": "Motherboard",
        "ram": "RAM",
        "gpu": "GPU",
        "storage": "Storage",
        "psu": "PSU",
        "casing": "Casing",
        "cooler": "Cooler",
    }

    with pd.ExcelWriter(target, engine="openpyxl") as writer:
        # Sheet 1: Ringkasan
        df_summary = pd.DataFrame(summary_rows)
        df_summary.to_excel(writer, sheet_name="Ringkasan", index=False)
        ws_summary = writer.sheets["Ringkasan"]
        _style_worksheet(
            ws_summary,
            currency_cols={"harga termurah", "harga rata-rata", "harga termahal"},
            center_cols={"kategori", "jumlah produk", "total stok", "produk tersedia (stok > 0)"},
        )
        # Tebalkan baris TOTAL KESELURUHAN di Ringkasan
        if summary_rows and summary_rows[-1]["Kategori"] == "TOTAL KESELURUHAN":
            total_row = ws_summary.max_row
            total_fill = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
            total_font = Font(name="Calibri", size=10, bold=True, color="0F172A")
            for c_idx in range(1, ws_summary.max_column + 1):
                cell = ws_summary.cell(row=total_row, column=c_idx)
                cell.fill = total_fill
                cell.font = total_font

        # Sheet 2: Katalog Master
        df_master = pd.DataFrame(master_rows)
        df_master.to_excel(writer, sheet_name="Katalog", index=False)
        _style_worksheet(
            writer.sheets["Katalog"],
            currency_cols={"harga"},
            center_cols={"part_id", "kategori", "stok", "garansi_bulan"},
            wrap_cols={"ringkasan_spesifikasi", "spesifikasi_json", "tags_json"},
        )

        # Sheet 3+: Per Kategori dengan kolom spesifikasi terpecah rapi
        for cat in ordered_cats:
            items = by_cat[cat]
            spec_keys: list[str] = []
            for item in items:
                for k in item.get("spesifikasi", {}).keys():
                    if k not in spec_keys:
                        spec_keys.append(k)

            cat_rows: list[dict[str, Any]] = []
            for item in items:
                row: dict[str, Any] = {
                    "part_id": item["part_id"],
                    "brand": item["brand"],
                    "nama": item["nama"],
                    "harga": int(item["harga"]),
                    "stok": int(item["stok"]),
                    "garansi_bulan": int(item["garansi_bulan"]),
                }
                specs = item.get("spesifikasi", {}) or {}
                for k in spec_keys:
                    val = specs.get(k)
                    if isinstance(val, bool):
                        row[k] = "Ya" if val else "Tidak"
                    elif isinstance(val, list):
                        row[k] = ", ".join(str(x) for x in val)
                    else:
                        row[k] = val
                row["tags"] = ", ".join(str(t) for t in item.get("tags", []))
                cat_rows.append(row)

            sheet_title = cat_sheet_labels.get(cat, cat.upper())[:31]
            pd.DataFrame(cat_rows).to_excel(writer, sheet_name=sheet_title, index=False)
            _style_worksheet(
                writer.sheets[sheet_title],
                currency_cols={"harga"},
                center_cols={"part_id", "stok", "garansi_bulan", "igpu", "wifi", "rgb", "psu_shroud"},
            )

    logger.info("Ekspor %d komponen ke Excel selesai: %s", len(master_rows), target)
    return target


def sync_latest_excel_if_needed(
    db_path: Path | str | None = None,
    excel_dir: Path | str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Mendeteksi file Excel terbaru di folder excel_dir dan otomatis menyinkronkannya ke SQLite."""
    cfg = get_config()
    target_db = Path(db_path) if db_path is not None else cfg.db_path
    folder = Path(excel_dir) if excel_dir is not None else cfg.excel_dir
    folder.mkdir(parents=True, exist_ok=True)

    latest = get_latest_excel_file(folder)
    if latest is None:
        return {
            "synced": False,
            "reason": "no_excel_file",
            "file": None,
            "path": None,
            "count": 0,
        }

    stat = latest.stat()
    signature = f"{latest.name}|{stat.st_mtime_ns}|{stat.st_size}"

    init_db(target_db)
    last_signature = get_sync_meta(META_KEY_SIGNATURE, db_path=target_db)

    if not force and last_signature == signature:
        return {
            "synced": False,
            "reason": "up_to_date",
            "file": latest.name,
            "path": str(latest),
            "count": 0,
        }

    parts = read_parts_from_excel(latest, db_path=target_db)
    if not parts:
        logger.warning("File Excel %s tidak memiliki baris komponen yang valid.", latest.name)
        return {
            "synced": False,
            "reason": "empty_excel",
            "file": latest.name,
            "path": str(latest),
            "count": 0,
        }

    count = upsert_parts(parts, db_path=target_db)
    set_sync_meta(META_KEY_SIGNATURE, signature, db_path=target_db)
    set_sync_meta(META_KEY_FILENAME, latest.name, db_path=target_db)
    logger.info("Auto-sync Excel terbaru '%s' selesai (%d komponen).", latest.name, count)
    return {
        "synced": True,
        "reason": "synced",
        "file": latest.name,
        "path": str(latest),
        "count": count,
    }
