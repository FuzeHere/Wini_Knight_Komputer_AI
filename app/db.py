"""Layer akses database SQLite untuk katalog komponen dan riwayat harga."""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import get_config

logger = logging.getLogger(__name__)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _resolve_db_path(db_path: Path | str | None = None) -> Path:
    if db_path is not None:
        return Path(db_path)
    return get_config().db_path


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Membuka koneksi SQLite dengan row_factory=sqlite3.Row."""
    resolved = _resolve_db_path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path | str | None = None) -> None:
    """Membuat tabel parts, price_history, dan indeks jika belum ada."""
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS parts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                part_id TEXT UNIQUE NOT NULL,
                nama TEXT NOT NULL,
                brand TEXT NOT NULL,
                kategori TEXT NOT NULL,
                harga INTEGER NOT NULL,
                stok INTEGER NOT NULL,
                garansi_bulan INTEGER NOT NULL,
                spesifikasi_json TEXT NOT NULL,
                tags_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS price_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                part_id TEXT NOT NULL,
                harga INTEGER NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sync_metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_parts_kategori ON parts(kategori);
            CREATE INDEX IF NOT EXISTS idx_parts_part_id ON parts(part_id);
            CREATE INDEX IF NOT EXISTS idx_price_history_part_id ON price_history(part_id);
            """
        )
        conn.commit()
    logger.info("Inisialisasi schema SQLite selesai: %s", _resolve_db_path(db_path))


def _row_to_part_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "part_id": row["part_id"],
        "nama": row["nama"],
        "brand": row["brand"],
        "kategori": row["kategori"],
        "harga": int(row["harga"]),
        "stok": int(row["stok"]),
        "garansi_bulan": int(row["garansi_bulan"]),
        "spesifikasi": json.loads(row["spesifikasi_json"]),
        "tags": json.loads(row["tags_json"]),
        "updated_at": row["updated_at"],
    }


def upsert_parts(parts: list[dict[str, Any]], db_path: Path | str | None = None) -> int:
    """Insert or replace daftar part secara idempotent."""
    now = _utc_now_iso()
    count = 0
    with get_connection(db_path) as conn:
        for item in parts:
            existing_part = conn.execute(
                "SELECT harga FROM parts WHERE part_id = ?",
                (item["part_id"],),
            ).fetchone()
            new_harga = int(item["harga"])

            conn.execute(
                """
                INSERT OR REPLACE INTO parts (
                    part_id, nama, brand, kategori, harga, stok,
                    garansi_bulan, spesifikasi_json, tags_json, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["part_id"],
                    item["nama"],
                    item["brand"],
                    item["kategori"].lower(),
                    new_harga,
                    int(item["stok"]),
                    int(item["garansi_bulan"]),
                    json.dumps(item["spesifikasi"], ensure_ascii=False),
                    json.dumps(item.get("tags", []), ensure_ascii=False),
                    item.get("updated_at", now),
                ),
            )
            # Catat histori awal bila belum ada riwayat, atau bila harga berubah
            existing_hist = conn.execute(
                "SELECT 1 FROM price_history WHERE part_id = ? LIMIT 1",
                (item["part_id"],),
            ).fetchone()
            price_changed = existing_part is not None and int(existing_part["harga"]) != new_harga
            if existing_hist is None or price_changed:
                conn.execute(
                    "INSERT INTO price_history (part_id, harga, updated_at) VALUES (?, ?, ?)",
                    (item["part_id"], new_harga, now),
                )
            count += 1
        conn.commit()
    return count


def get_part_by_id(part_id: str, db_path: Path | str | None = None) -> dict[str, Any] | None:
    """Mengambil satu part berdasarkan part_id (case-insensitive)."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM parts WHERE UPPER(part_id) = UPPER(?)",
            (part_id.strip(),),
        ).fetchone()
    return _row_to_part_dict(row) if row else None


def get_parts_by_ids(part_ids: list[str], db_path: Path | str | None = None) -> list[dict[str, Any]]:
    """Mengambil beberapa part sekaligus berdasarkan list part_id."""
    if not part_ids:
        return []
    cleaned = [pid.strip().upper() for pid in part_ids if pid and pid.strip()]
    if not cleaned:
        return []
    placeholders = ",".join("?" for _ in cleaned)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM parts WHERE UPPER(part_id) IN ({placeholders})",
            cleaned,
        ).fetchall()
    by_id = {row["part_id"].upper(): _row_to_part_dict(row) for row in rows}
    return [by_id[pid] for pid in cleaned if pid in by_id]


def search_parts_db(
    kategori: str,
    max_harga: int | None = None,
    tag: str | None = None,
    limit: int = 15,
    only_in_stock: bool = False,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Mencari part berdasarkan kategori, batas harga, dan tag opsional."""
    query = "SELECT * FROM parts WHERE LOWER(kategori) = LOWER(?)"
    params: list[Any] = [kategori.strip()]

    if max_harga is not None:
        query += " AND harga <= ?"
        params.append(int(max_harga))

    if only_in_stock:
        query += " AND stok > 0"

    query += " ORDER BY harga ASC"

    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()

    results = [_row_to_part_dict(r) for r in rows]
    if tag:
        tag_norm = tag.strip().lower()
        results = [
            p
            for p in results
            if tag_norm in [t.lower() for t in p["tags"]]
            or tag_norm in p["nama"].lower()
            or tag_norm in json.dumps(p["spesifikasi"]).lower()
        ]
    return results[:limit]


def update_part_price(
    part_id: str,
    new_price: int,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Mengubah harga part di SQLite, update updated_at, dan mencatat ke price_history."""
    if new_price <= 0:
        raise ValueError("Harga baru harus lebih besar dari 0.")

    now = _utc_now_iso()
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT part_id, nama, harga FROM parts WHERE UPPER(part_id) = UPPER(?)",
            (part_id.strip(),),
        ).fetchone()
        if row is None:
            raise KeyError(f"Part dengan part_id '{part_id}' tidak ditemukan.")

        canonical_id = row["part_id"]
        old_price = int(row["harga"])

        conn.execute(
            "UPDATE parts SET harga = ?, updated_at = ? WHERE part_id = ?",
            (int(new_price), now, canonical_id),
        )
        conn.execute(
            "INSERT INTO price_history (part_id, harga, updated_at) VALUES (?, ?, ?)",
            (canonical_id, int(new_price), now),
        )
        conn.commit()

    logger.info(
        "Harga %s (%s) diperbarui: Rp%s -> Rp%s",
        canonical_id,
        row["nama"],
        f"{old_price:,}",
        f"{int(new_price):,}",
    )
    return {
        "part_id": canonical_id,
        "nama": row["nama"],
        "harga_lama": old_price,
        "harga_baru": int(new_price),
        "updated_at": now,
    }


def get_price_history(part_id: str, db_path: Path | str | None = None) -> list[dict[str, Any]]:
    """Mengambil riwayat perubahan harga untuk satu part_id."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, part_id, harga, updated_at
            FROM price_history
            WHERE UPPER(part_id) = UPPER(?)
            ORDER BY id DESC
            """,
            (part_id.strip(),),
        ).fetchall()
    return [dict(r) for r in rows]


def get_all_parts(db_path: Path | str | None = None) -> list[dict[str, Any]]:
    """Mengambil seluruh part dari database."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM parts ORDER BY kategori, part_id").fetchall()
    return [_row_to_part_dict(r) for r in rows]


def count_parts(db_path: Path | str | None = None) -> int:
    """Menghitung total part di tabel parts."""
    resolved = _resolve_db_path(db_path)
    if not resolved.exists():
        return 0
    try:
        with get_connection(resolved) as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM parts").fetchone()
            return int(row["cnt"]) if row else 0
    except sqlite3.OperationalError:
        return 0


def get_sync_meta(key: str, db_path: Path | str | None = None) -> str | None:
    """Membaca metadata sinkronisasi dari tabel sync_metadata."""
    resolved = _resolve_db_path(db_path)
    if not resolved.exists():
        return None
    try:
        with get_connection(resolved) as conn:
            row = conn.execute(
                "SELECT value FROM sync_metadata WHERE key = ?",
                (key,),
            ).fetchone()
            return str(row["value"]) if row else None
    except sqlite3.OperationalError:
        return None


def set_sync_meta(key: str, value: str, db_path: Path | str | None = None) -> None:
    """Menyimpan metadata sinkronisasi ke tabel sync_metadata."""
    now = _utc_now_iso()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO sync_metadata (key, value, updated_at)
            VALUES (?, ?, ?)
            """,
            (key, value, now),
        )
        conn.commit()
