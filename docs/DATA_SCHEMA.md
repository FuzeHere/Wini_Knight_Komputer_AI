# Skema Data — Wini Knight Komputer

Dokumen ini menjelaskan struktur data katalog JSON, tabel SQLite, serta dokumen Knowledge Base di ChromaDB.

## 1. Skema Tabel SQLite (`data/db/toko.db`)

### Tabel `parts`
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | `INTEGER PRIMARY KEY AUTOINCREMENT` | Primary key internal |
| `part_id` | `TEXT UNIQUE NOT NULL` | Kode unik part (`CPU-0001`, `MB-0001`, dst.) |
| `nama` | `TEXT NOT NULL` | Nama lengkap produk |
| `brand` | `TEXT NOT NULL` | Merek komponen |
| `kategori` | `TEXT NOT NULL` | Salah satu dari 8 kategori valid |
| `harga` | `INTEGER NOT NULL` | Harga dalam Rupiah (IDR), wajib `> 0` |
| `stok` | `INTEGER NOT NULL` | Jumlah stok tersedia, wajib `>= 0` |
| `garansi_bulan` | `INTEGER NOT NULL` | Lama garansi resmi dalam bulan |
| `spesifikasi_json` | `TEXT NOT NULL` | JSON spesifikasi teknis per kategori |
| `tags_json` | `TEXT NOT NULL` | JSON array tag penggunaan & platform |
| `updated_at` | `TEXT NOT NULL` | Timestamp ISO-8601 UTC pembaruan terakhir |

### Tabel `price_history`
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | `INTEGER PRIMARY KEY AUTOINCREMENT` | Primary key internal |
| `part_id` | `TEXT NOT NULL` | Kode part terkait |
| `harga` | `INTEGER NOT NULL` | Harga tercatat pada waktu tersebut (IDR) |
| `updated_at` | `TEXT NOT NULL` | Timestamp ISO-8601 UTC pencatatan |

### Indeks
- `idx_parts_kategori` pada `parts(kategori)`
- `idx_parts_part_id` pada `parts(part_id)`
- `idx_price_history_part_id` pada `price_history(part_id)`

---

## 2. Skema JSON Katalog Dummy (`data/dummy/*.json`)

Setiap file JSON (`cpu.json`, `motherboard.json`, `ram.json`, `gpu.json`, `storage.json`, `psu.json`, `casing.json`, `cooler.json`) berisi array objek dengan format:

```json
{
  "part_id": "CPU-0001",
  "nama": "AMD Ryzen 5 5600 (Box)",
  "brand": "AMD",
  "kategori": "cpu",
  "harga": 1450000,
  "stok": 12,
  "garansi_bulan": 36,
  "spesifikasi": {},
  "tags": ["gaming", "budget", "am4"]
}
```

### Field `spesifikasi` per Kategori
- **CPU (`CPU-`)**: `socket` (`AM4`/`AM5`/`LGA1700`/`LGA1200`), `cores`, `threads`, `base_clock_ghz`, `boost_clock_ghz`, `tdp_watt`, `igpu` (`bool`).
- **Motherboard (`MB-`)**: `socket`, `chipset`, `form_factor` (`ATX`/`mATX`/`ITX`), `ddr_type` (`DDR4`/`DDR5`), `max_ram_slots`, `max_ram_gb`, `wifi` (`bool`), `m2_slots`.
- **RAM (`RAM-`)**: `ddr_type`, `capacity_gb`, `kit`, `speed_mhz`, `rgb` (`bool`), `timing`.
- **GPU (`GPU-`)**: `chipset`, `vram_gb`, `tdp_watt`, `length_mm`, `recommended_psu_watt`.
- **Storage (`STO-`)**: `type` (`NVMe`/`SATA_SSD`/`HDD`), `capacity_gb`, `interface`, `read_mbps`, `write_mbps`.
- **PSU (`PSU-`)**: `watt`, `efficiency` (`80+ White`/`Bronze`/`Gold`), `modular` (`full`/`semi`/`non`), `form_factor`.
- **Casing (`CAS-`)**: `form_factor_support` (`list[str]`), `max_gpu_length_mm`, `max_cooler_height_mm`, `fans_included`, `psu_shroud` (`bool`).
- **Cooler (`COL-`)**: `type` (`air`/`AIO`), `socket_support` (`list[str]`), `tdp_support_watt`, `height_mm` (`int` atau `null` untuk AIO), `radiator_mm` (`null` untuk air).

---

## 3. Skema Knowledge Base & ChromaDB (`data/dummy/knowledge_base.jsonl`)

Format setiap baris JSONL:
```json
{"id": "kb-001", "kategori": "kompatibilitas", "judul": "Kesesuaian Socket CPU dan Motherboard", "isi": "...", "sumber": "internal"}
```

- **Collection ChromaDB:** `toko_kb` (disimpan persisten di `data/vectorstore/`).
- **Metadata ChromaDB:** `kategori`, `judul`, `sumber`.
- **Kategori KB:** `kompatibilitas` (18), `tier_rakitan` (12), `faq` (13), `tips_perakitan` (13) — total 56 dokumen berbahasa Indonesia tanpa harga spesifik.
