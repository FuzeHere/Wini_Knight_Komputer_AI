# Asumsi Proyek — Wini Knight Komputer

Dokumen ini mencatat seluruh asumsi konservatif dan keputusan teknis yang digunakan dalam pengembangan Chatbot Konsultasi Rakit PC **Wini Knight Komputer**.

## 1. Model LLM & Hardware Target
- **Target hardware demo:** Laptop 24 GB RAM (Axioo Hype 5 X3 atau setara), berjalan 100% secara lokal.
- **Model lokal default:** **Gemma 4 E4B-it** (`gemma4:e4b`) — ringan, cepat, mendukung native system prompt & function calling, dan nyaman berjalan di laptop 24 GB RAM.
- **Provider cloud opsional:** `gemini` (`gemini-1.5-flash`) menggunakan `GEMINI_API_KEY` dari `.env`. Jika `LLM_PROVIDER=ollama`, aplikasi tidak pernah meminta atau membutuhkan `GEMINI_API_KEY`.
- **Embedding lokal:** `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` untuk mendukung bahasa Indonesia tanpa memanggil API eksternal.

## 2. Data Dummy & Seed
- **Seed deterministik:** `SEED = 42` digunakan pada `random`, `numpy.random`, dan `Faker` agar data yang dihasilkan selalu konsisten.
- **Jumlah item:** Total ≥ 390 komponen di 8 kategori:
  - CPU: 60 item (`CPU-0001` .. `CPU-0060`)
  - Motherboard: 60 item (`MB-0001` .. `MB-0060`)
  - RAM: 60 item (`RAM-0001` .. `RAM-0060`)
  - GPU: 40 item (`GPU-0001` .. `GPU-0040`)
  - Storage: 60 item (`STO-0001` .. `STO-0060`)
  - PSU: 40 item (`PSU-0001` .. `PSU-0040`)
  - Casing: 40 item (`CAS-0001` .. `CAS-0040`)
  - Cooler: 30 item (`COL-0001` .. `COL-0030`)
  - Total: 390+ item (target 400 item untuk memberi ruang aman di atas minimal 390).
- **Sifat data:** Seluruh katalog adalah data dummy fiktif yang realistis untuk toko tunggal `Wini Knight Komputer`, bukan hasil scraping toko nyata.
- **Harga:** Dalam satuan Rupiah (IDR), dibulatkan ke kelipatan Rp 5.000 / Rp 10.000 agar realistis.

## 3. Aturan Kompatibilitas
- Evaluasi kompatibilitas dilakukan sepenuhnya secara deterministik di `app/compat_rules.py` tanpa melibatkan LLM.
- **Rumus PSU minimum:** `ceil((tdp_cpu + tdp_gpu + 100) * 1.3)` Watt. Jika GPU tidak dipasang (mengandalkan iGPU), `tdp_gpu = 0`.
- **Cooler tinggi vs Casing:** Jika cooler bertipe `air`, maka `cooler.height_mm <= casing.max_cooler_height_mm` wajib terpenuhi. Jika cooler bertipe `AIO`, pengecekan `height_mm` diabaikan.
- **Display output (iGPU vs GPU):** Jika CPU memiliki `igpu == False` dan tidak ada komponen GPU di daftar rakitan, sistem mengembalikan error kompatibilitas.
- **Komponen opsional saat pengecekan parsial:** Fungsi `check_compatibility` mengecek semua aturan yang komponennya tersedia di daftar `part_ids`, sehingga bisa mengecek rakitan penuh maupun parsial (misal hanya CPU + Motherboard).

## 4. Knowledge Base & RAG
- `data/dummy/knowledge_base.jsonl` berisi ≥ 50 dokumen berbahasa Indonesia (tanpa harga spesifik) yang dibagi menjadi 4 kategori: `kompatibilitas` (≥ 15), `tier_rakitan` (≥ 10), `faq` (≥ 10), dan `tips_perakitan` (≥ 10).
- ChromaDB disimpan secara persisten di `data/vectorstore/` pada collection `toko_kb`.

## 5. Logging & Error Handling
- Aplikasi menggunakan modul `logging` standar Python (bukan `print` debug acak).
- Error konfigurasi (seperti `GEMINI_API_KEY` kosong saat `LLM_PROVIDER=gemini`, atau database belum di-seed) ditangani secara ramah di antarmuka Streamlit tanpa menampilkan stack trace mentah ke pengguna.
