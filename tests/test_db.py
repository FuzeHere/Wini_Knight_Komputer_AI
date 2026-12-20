"""Unit tests untuk layer database SQLite dan validasi konfigurasi LLM."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.agent import ConfigurationError, validate_llm_config
from app.config import AppConfig
from app.db import (
    count_parts,
    get_part_by_id,
    get_price_history,
    init_db,
    search_parts_db,
    update_part_price,
    upsert_parts,
)


def _sample_items():
    return [
        {
            "part_id": "CPU-0001",
            "nama": "AMD Ryzen 5 5600",
            "brand": "AMD",
            "kategori": "cpu",
            "harga": 1_500_000,
            "stok": 10,
            "garansi_bulan": 36,
            "spesifikasi": {"socket": "AM4", "tdp_watt": 65, "igpu": False},
            "tags": ["gaming", "budget", "am4"],
        },
        {
            "part_id": "MB-0001",
            "nama": "MSI B550M Pro",
            "brand": "MSI",
            "kategori": "motherboard",
            "harga": 1_400_000,
            "stok": 5,
            "garansi_bulan": 36,
            "spesifikasi": {"socket": "AM4", "ddr_type": "DDR4", "form_factor": "mATX"},
            "tags": ["midrange", "am4", "ddr4"],
        },
    ]


def test_init_and_idempotent_upsert(tmp_path: Path):
    db_file = tmp_path / "test_toko.db"
    init_db(db_file)
    upsert_parts(_sample_items(), db_path=db_file)
    assert count_parts(db_file) == 2

    # Jalankan upsert ulang untuk memastikan idempotent
    upsert_parts(_sample_items(), db_path=db_file)
    assert count_parts(db_file) == 2


def test_get_and_search_parts(tmp_path: Path):
    db_file = tmp_path / "test_toko.db"
    init_db(db_file)
    upsert_parts(_sample_items(), db_path=db_file)

    cpu = get_part_by_id("cpu-0001", db_path=db_file)
    assert cpu is not None
    assert cpu["nama"] == "AMD Ryzen 5 5600"
    assert cpu["spesifikasi"]["socket"] == "AM4"

    res = search_parts_db(kategori="cpu", max_harga=2_000_000, tag="am4", db_path=db_file)
    assert len(res) == 1
    assert res[0]["part_id"] == "CPU-0001"

    res_empty = search_parts_db(kategori="cpu", max_harga=500_000, db_path=db_file)
    assert res_empty == []


def test_update_price_records_history(tmp_path: Path):
    db_file = tmp_path / "test_toko.db"
    init_db(db_file)
    upsert_parts(_sample_items(), db_path=db_file)

    updated = update_part_price("CPU-0001", 1_750_000, db_path=db_file)
    assert updated["harga_lama"] == 1_500_000
    assert updated["harga_baru"] == 1_750_000

    part = get_part_by_id("CPU-0001", db_path=db_file)
    assert part is not None
    assert part["harga"] == 1_750_000

    history = get_price_history("CPU-0001", db_path=db_file)
    assert len(history) >= 2
    assert history[0]["harga"] == 1_750_000


def test_llm_config_validation(tmp_path: Path):
    # Ollama tanpa GEMINI_API_KEY harus valid
    cfg_ollama = AppConfig(
        llm_provider="ollama",
        ollama_base_url="http://localhost:11434",
        ollama_model="gemma4:e4b",
        gemini_api_key="",
        gemini_model="gemini-1.5-flash",
        shop_name="Wini Knight Komputer",
        db_path=tmp_path / "toko.db",
        vector_path=tmp_path / "vec",
    )
    validate_llm_config(cfg_ollama)

    # Gemini dengan GEMINI_API_KEY kosong harus raise ConfigurationError
    cfg_gemini_empty = AppConfig(
        llm_provider="gemini",
        ollama_base_url="http://localhost:11434",
        ollama_model="gemma4:e4b",
        gemini_api_key="",
        gemini_model="gemini-1.5-flash",
        shop_name="Wini Knight Komputer",
        db_path=tmp_path / "toko.db",
        vector_path=tmp_path / "vec",
    )
    with pytest.raises(ConfigurationError):
        validate_llm_config(cfg_gemini_empty)
