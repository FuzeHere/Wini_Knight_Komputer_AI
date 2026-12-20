"""Unit tests untuk seluruh tool deterministik di app/tools.py."""

from __future__ import annotations

from pathlib import Path

from app.db import init_db, update_part_price, upsert_parts
from app.pdf_export import generate_recommendation_pdf
from app.tools import (
    calculate_total,
    check_compatibility,
    get_price,
    get_stock,
    recommend_build,
    search_parts,
)


def _seed_test_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "tools_test.db"
    init_db(db_file)
    items = [
        {
            "part_id": "CPU-0001",
            "nama": "AMD Ryzen 5 5600",
            "brand": "AMD",
            "kategori": "cpu",
            "harga": 1_500_000,
            "stok": 8,
            "garansi_bulan": 36,
            "spesifikasi": {"socket": "AM4", "tdp_watt": 65, "igpu": False},
            "tags": ["gaming", "budget", "am4"],
        },
        {
            "part_id": "MB-0001",
            "nama": "ASUS Prime B550M",
            "brand": "ASUS",
            "kategori": "motherboard",
            "harga": 1_450_000,
            "stok": 4,
            "garansi_bulan": 36,
            "spesifikasi": {"socket": "AM4", "form_factor": "mATX", "ddr_type": "DDR4"},
            "tags": ["midrange", "am4", "ddr4"],
        },
        {
            "part_id": "RAM-0001",
            "nama": "Kingston Fury 16GB DDR4",
            "brand": "Kingston",
            "kategori": "ram",
            "harga": 650_000,
            "stok": 15,
            "garansi_bulan": 60,
            "spesifikasi": {"ddr_type": "DDR4", "capacity_gb": 16},
            "tags": ["budget", "ddr4"],
        },
        {
            "part_id": "GPU-0001",
            "nama": "MSI RTX 4060 Ventus 2X 8GB",
            "brand": "MSI",
            "kategori": "gpu",
            "harga": 4_900_000,
            "stok": 3,
            "garansi_bulan": 36,
            "spesifikasi": {"tdp_watt": 115, "length_mm": 199},
            "tags": ["gaming", "midrange"],
        },
        {
            "part_id": "PSU-0001",
            "nama": "Seasonic Focus 650W",
            "brand": "Seasonic",
            "kategori": "psu",
            "harga": 1_200_000,
            "stok": 0,
            "garansi_bulan": 60,
            "spesifikasi": {"watt": 650},
            "tags": ["midrange"],
        },
    ]
    upsert_parts(items, db_path=db_file)
    return db_file


def test_get_price_and_admin_update_reflection(tmp_path: Path):
    db_file = _seed_test_db(tmp_path)
    p1 = get_price("CPU-0001", db_path=db_file)
    assert p1["found"] is True
    assert p1["harga"] == 1_500_000

    # Simulasi Panel Admin Update Harga
    update_part_price("CPU-0001", 1_990_000, db_path=db_file)
    p2 = get_price("CPU-0001", db_path=db_file)
    assert p2["harga"] == 1_990_000

    missing = get_price("CPU-9999", db_path=db_file)
    assert missing["found"] is False


def test_search_parts(tmp_path: Path):
    db_file = _seed_test_db(tmp_path)
    res = search_parts(kategori="cpu", max_harga=2_000_000, tag="gaming", db_path=db_file)
    assert len(res) == 1
    assert res[0]["part_id"] == "CPU-0001"


def test_check_compatibility_tool(tmp_path: Path):
    db_file = _seed_test_db(tmp_path)
    res_ok = check_compatibility(
        ["CPU-0001", "MB-0001", "RAM-0001", "GPU-0001", "PSU-0001"], db_path=db_file
    )
    assert res_ok["compatible"] is True
    assert res_ok["missing_part_ids"] == []

    # Tanpa GPU untuk CPU tanpa iGPU -> harus tidak kompatibel
    res_no_gpu = check_compatibility(["CPU-0001", "MB-0001"], db_path=db_file)
    assert res_no_gpu["compatible"] is False


def test_calculate_total(tmp_path: Path):
    db_file = _seed_test_db(tmp_path)
    tot = calculate_total(["CPU-0001", "MB-0001", "RAM-0001"], db_path=db_file)
    assert tot["total_harga"] == 1_500_000 + 1_450_000 + 650_000
    assert tot["jumlah_item"] == 3


def test_get_stock(tmp_path: Path):
    db_file = _seed_test_db(tmp_path)
    assert get_stock("CPU-0001", db_path=db_file) == 8
    assert get_stock("PSU-0001", db_path=db_file) == 0
    assert get_stock("NON-EXISTENT", db_path=db_file) == 0


def test_recommend_build_office_and_gaming():
    """Menguji recommend_build terhadap katalog utama data/db/toko.db termasuk 2 storage & PDF."""
    office = recommend_build(budget=5_000_000, use_case="office")
    assert office["found"] is True
    assert office["within_budget"] is True
    assert office["total_harga"] <= 5_000_000
    assert office["compatibility"]["compatible"] is True
    cats_office = {p["kategori"] for p in office["parts"]}
    assert {"cpu", "motherboard", "ram", "storage", "psu", "casing", "cooler"}.issubset(cats_office)
    storages_office = [p for p in office["parts"] if p["kategori"] == "storage"]
    assert len(storages_office) == 2
    assert any(
        "ssd" in str(s["spesifikasi"].get("type", "")).lower()
        or "nvme" in str(s["spesifikasi"].get("type", "")).lower()
        for s in storages_office
    )

    gaming = recommend_build(budget=10_000_000, use_case="gaming")
    assert gaming["found"] is True
    assert gaming["within_budget"] is True
    assert gaming["total_harga"] <= 10_000_000
    assert gaming["compatibility"]["compatible"] is True
    cats_gaming = {p["kategori"] for p in gaming["parts"]}
    assert {"cpu", "motherboard", "ram", "gpu", "storage", "psu", "casing", "cooler"}.issubset(cats_gaming)
    storages_gaming = [p for p in gaming["parts"] if p["kategori"] == "storage"]
    assert len(storages_gaming) == 2

    # Uji generator PDF rekomendasi
    pdf_bytes = generate_recommendation_pdf(
        parts=office["parts"],
        total_info={"total_harga": office["total_harga"]},
        compatibility=office["compatibility"],
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1000
