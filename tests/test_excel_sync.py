"""Unit tests untuk auto-sync folder Excel terbaru dan pencarian responsif Panel Admin."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pandas as pd

from app.config import AppConfig
from app.db import get_part_by_id, get_price_history, init_db
from app.excel_sync import (
    export_db_to_excel,
    get_latest_excel_file,
    list_excel_files,
    prune_old_excel_files,
    read_parts_from_excel,
    save_uploaded_excel_and_sync,
    sync_latest_excel_if_needed,
)
from app.streamlit_app import filter_admin_parts


def _write_excel(path: Path, rows: list[dict]) -> None:
    df = pd.DataFrame(rows)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="Katalog", index=False)


def test_get_latest_excel_ignores_temp_files(tmp_path: Path):
    excel_dir = tmp_path / "excel"
    excel_dir.mkdir()

    old_file = excel_dir / "katalog_v1.xlsx"
    new_file = excel_dir / "katalog_v2.xlsx"
    temp_file = excel_dir / "~$katalog_v2.xlsx"

    _write_excel(old_file, [{"part_id": "CPU-0001", "nama": "Old", "harga": 1_000_000}])
    os.utime(old_file, (1_700_000_000, 1_700_000_000))

    _write_excel(new_file, [{"part_id": "CPU-0001", "nama": "New", "harga": 1_200_000}])
    os.utime(new_file, (1_700_000_500, 1_700_000_500))

    temp_file.write_text("lock", encoding="utf-8")
    os.utime(temp_file, (1_700_001_000, 1_700_001_000))

    latest = get_latest_excel_file(excel_dir)
    assert latest is not None
    assert latest.name == "katalog_v2.xlsx"


def test_auto_sync_reads_newer_excel_automatically(tmp_path: Path):
    db_file = tmp_path / "toko.db"
    excel_dir = tmp_path / "excel"
    excel_dir.mkdir()
    init_db(db_file)

    v1 = excel_dir / "katalog_20260101.xlsx"
    _write_excel(
        v1,
        [
            {
                "part_id": "CPU-0001",
                "nama": "AMD Ryzen 5 5600",
                "brand": "AMD",
                "kategori": "cpu",
                "harga": 1_500_000,
                "stok": 10,
                "garansi_bulan": 36,
                "spesifikasi_json": '{"socket": "AM4", "tdp_watt": 65, "igpu": false}',
                "tags_json": '["gaming", "am4"]',
            }
        ],
    )
    os.utime(v1, (1_700_000_000, 1_700_000_000))

    res1 = sync_latest_excel_if_needed(db_path=db_file, excel_dir=excel_dir)
    assert res1["synced"] is True
    assert res1["file"] == "katalog_20260101.xlsx"
    part = get_part_by_id("CPU-0001", db_path=db_file)
    assert part is not None
    assert part["harga"] == 1_500_000

    # Panggilan kedua tanpa file baru tidak melakukan sync ulang
    res2 = sync_latest_excel_if_needed(db_path=db_file, excel_dir=excel_dir)
    assert res2["synced"] is False
    assert res2["reason"] == "up_to_date"

    # Tambahkan file Excel lebih baru dengan harga baru
    v2 = excel_dir / "katalog_20260201.xlsx"
    _write_excel(
        v2,
        [
            {
                "part_id": "CPU-0001",
                "nama": "AMD Ryzen 5 5600",
                "brand": "AMD",
                "kategori": "cpu",
                "harga": 1_650_000,
                "stok": 8,
                "garansi_bulan": 36,
            }
        ],
    )
    now_ts = time.time() + 10
    os.utime(v2, (now_ts, now_ts))

    res3 = sync_latest_excel_if_needed(db_path=db_file, excel_dir=excel_dir)
    assert res3["synced"] is True
    assert res3["file"] == "katalog_20260201.xlsx"

    updated = get_part_by_id("CPU-0001", db_path=db_file)
    assert updated is not None
    assert updated["harga"] == 1_650_000
    assert updated["stok"] == 8
    # Spesifikasi lama tetap terjaga walau kolom spesifikasi_json tidak disertakan di v2
    assert updated["spesifikasi"]["socket"] == "AM4"

    hist = get_price_history("CPU-0001", db_path=db_file)
    assert len(hist) >= 2
    assert hist[0]["harga"] == 1_650_000

    # Uji ekspor ulang ke Excel (ramah manusia + tetap kompatibel dibaca ulang)
    exported = export_db_to_excel(tmp_path / "export.xlsx", db_path=db_file)
    assert exported.exists()

    import openpyxl

    wb = openpyxl.load_workbook(exported)
    assert "Ringkasan" in wb.sheetnames
    assert "Katalog" in wb.sheetnames
    assert "CPU" in wb.sheetnames

    roundtrip = read_parts_from_excel(exported, db_path=db_file)
    assert len(roundtrip) == 1
    assert roundtrip[0]["part_id"] == "CPU-0001"
    assert roundtrip[0]["harga"] == 1_650_000
    assert roundtrip[0]["spesifikasi"]["socket"] == "AM4"


def test_filter_admin_parts_responsive_search():
    sample = [
        {
            "part_id": "CPU-0001",
            "nama": "AMD Ryzen 5 5600",
            "brand": "AMD",
            "kategori": "cpu",
            "tags": ["gaming", "am4"],
        },
        {
            "part_id": "GPU-0001",
            "nama": "ASUS Dual GeForce RTX 4060 8GB",
            "brand": "ASUS",
            "kategori": "gpu",
            "tags": ["gaming", "1080p"],
        },
        {
            "part_id": "RAM-0001",
            "nama": "Corsair Vengeance LPX 16GB DDR4",
            "brand": "Corsair",
            "kategori": "ram",
            "tags": ["ddr4"],
        },
    ]

    assert len(filter_admin_parts(sample, query="", kategori="Semua")) == 3
    assert [p["part_id"] for p in filter_admin_parts(sample, query="rtx 4060")] == ["GPU-0001"]
    assert [p["part_id"] for p in filter_admin_parts(sample, query="cpu-0001")] == ["CPU-0001"]
    assert [p["part_id"] for p in filter_admin_parts(sample, query="corsair", kategori="RAM")] == ["RAM-0001"]
    assert filter_admin_parts(sample, query="corsair", kategori="CPU") == []


def test_gemma4_model_label(tmp_path: Path):
    cfg = AppConfig(
        llm_provider="ollama",
        ollama_base_url="http://localhost:11434",
        ollama_model="gemma4:e4b",
        gemini_api_key="",
        gemini_model="gemini-1.5-flash",
        shop_name="Wini Knight Komputer",
        db_path=tmp_path / "toko.db",
        vector_path=tmp_path / "vec",
        excel_dir=tmp_path / "excel",
    )
    assert "Gemma 4 E4B-it" in cfg.active_model_label


def test_upload_excel_prunes_oldest_when_more_than_four(tmp_path: Path):
    db_file = tmp_path / "toko.db"
    excel_dir = tmp_path / "excel"
    excel_dir.mkdir()
    init_db(db_file)

    # Buat 4 file Excel awal dengan timestamp bertahap
    for idx in range(1, 5):
        f = excel_dir / f"katalog_v{idx}.xlsx"
        _write_excel(
            f,
            [
                {
                    "part_id": "CPU-0001",
                    "nama": f"CPU Versi {idx}",
                    "brand": "AMD",
                    "kategori": "cpu",
                    "harga": 1_000_000 + idx * 100_000,
                    "stok": 5,
                    "garansi_bulan": 36,
                }
            ],
        )
        ts = 1_700_000_000 + idx * 100
        os.utime(f, (ts, ts))

    assert len(list_excel_files(excel_dir)) == 4

    # Upload file ke-5 -> harus sinkron ke harga baru & otomatis menghapus katalog_v1.xlsx (tertua)
    src_v5 = tmp_path / "upload_v5.xlsx"
    _write_excel(
        src_v5,
        [
            {
                "part_id": "CPU-0001",
                "nama": "CPU Versi 5",
                "brand": "AMD",
                "kategori": "cpu",
                "harga": 1_900_000,
                "stok": 12,
                "garansi_bulan": 36,
            }
        ],
    )
    res = save_uploaded_excel_and_sync(
        file_bytes=src_v5.read_bytes(),
        filename="katalog_v5.xlsx",
        db_path=db_file,
        excel_dir=excel_dir,
        max_files=4,
    )
    assert res["synced"] is True
    assert res["deleted_old_files"] == ["katalog_v1.xlsx"]

    remaining_names = [p.name for p in list_excel_files(excel_dir)]
    assert len(remaining_names) == 4
    assert "katalog_v1.xlsx" not in remaining_names
    assert "katalog_v5.xlsx" in remaining_names

    part = get_part_by_id("CPU-0001", db_path=db_file)
    assert part is not None
    assert part["harga"] == 1_900_000
    assert part["stok"] == 12
