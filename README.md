# Wini_Knight_Komputer_AI

Chatbot konsultasi rakit PC berbasis **Hybrid RAG (ChromaDB)** + **Deterministic Tool Calling (SQLite)** untuk toko komputer **Wini Knight Komputer**, dibangun dengan **Streamlit**, **LangChain**, dan **Gemma 4** (mendukung mode **Online via Google AI Studio** maupun **100% Lokal via Ollama**).

![Preview UI Utama — Wini Knight Komputer](docs/preview_ui.png)

---

## Tentang Proyek Ini

**Wini_Knight_Komputer_AI** membantu pelanggan merakit PC sesuai anggaran dan kebutuhan (*office*, *gaming*, *editing*, *live streaming*) secara akurat tanpa halusinasi harga maupun spesifikasi:
- Seluruh harga, stok, dan pemilihan komponen diambil secara deterministik dari database katalog **SQLite** (394 komponen di 8 kategori).
- Seluruh aturan kompatibilitas (socket CPU–Motherboard, tipe DDR, daya PSU, form factor casing, panjang GPU, tinggi air cooler, dan kebutuhan iGPU/GPU diskrit) diverifikasi oleh modul Python deterministik sebelum direkomendasikan.
- Panduan perakitan, FAQ toko, dan tips tier rakitan diambil dari **Knowledge Base RAG (ChromaDB, 56 dokumen)** menggunakan embedding lokal `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (berjalan di CPU agar hemat VRAM).

---

## Fitur Utama

- **Rekomendasi 1 Sistem PC Lengkap (`recommend_build`):** Otomatis menyusun CPU, Motherboard, RAM, GPU (jika dibutuhkan), PSU, Casing, Cooler, serta **2 Storage** (memprioritaskan **SSD** sebagai storage utama + opsi **HDD/SSD ke-2** jika ada spare budget) yang 100% kompatibel dan sesuai anggaran.
- **Unduh Tabel Rekomendasi (PDF Clean):** Hasil rakitan dapat langsung diunduh sebagai file PDF tabel yang rapi dan siap cetak dari antarmuka chat.
- **Katalog Excel Ramah Manusia & Kompatibel LLM:** Ekspor workbook `.xlsx` multi-sheet (`Ringkasan`, `Katalog` master, dan sheet per kategori) yang nyaman dibaca manusia sekaligus 100% kompatibel dibaca ulang ke SQLite.
- **Upload & Unduh Excel Langsung di Sidebar (Auto-Prune Maksimal 4 File):** Admin dapat mengunduh katalog Excel saat ini, mengeditnya, lalu mengunggah ulang langsung dari sidebar Streamlit. Jika jumlah file Excel di `data/excel/` melebihi **4 file**, file tertua otomatis dihapus.
- **Panel Admin Update Harga + Pencarian Responsif:** Cari komponen berdasarkan nama/ID/brand/kategori dan ubah harga secara instan (tercatat di `price_history`).
- **Siap Streamlit Community Cloud & Lokal:** Otomatis membaca konfigurasi dari `st.secrets` maupun `.env`, auto-sync Excel terbaru ke SQLite, serta auto-build Knowledge Base ChromaDB saat pertama kali dijalankan.

---

## Cara Deploy ke Streamlit Community Cloud (Full Online)

1. Push repositori ini ke GitHub.
2. Buka [share.streamlit.io](https://share.streamlit.io) → klik **New app** → pilih repositori `Wini_Knight_Komputer_AI`, branch `main`, dan **Main file path**:
   ```text
   app/streamlit_app.py
   ```
3. Masuk ke **App Settings → Secrets**, lalu tambahkan konfigurasi API **Gemma 4 via Google AI Studio**:
   ```toml
   LLM_PROVIDER = "gemini"
   GEMINI_API_KEY = "ISI_API_KEY_GOOGLE_AI_STUDIO_KAMU"
   GEMINI_MODEL = "gemma-4-26b-a4b-it"
   ```
   *(Pilihan model Gemma 4 di Google AI Studio: `gemma-4-26b-a4b-it` untuk respons cepat, atau `gemma-4-31b-it` untuk akurasi tertinggi.)*
4. Klik **Save** — aplikasi akan otomatis melakukan sinkronisasi katalog dari `data/excel/` dan membangun Knowledge Base ChromaDB pada startup pertama.

---

## Cara Menjalankan di Komputer Lokal

### Prasyarat
- **Python 3.10+**
- Salah satu penyedia LLM:
  - **Google AI Studio API Key** (online, ringan tanpa GPU), atau
  - **Ollama** (100% lokal) — unduh di [ollama.com](https://ollama.com).

### 1. Clone Repositori & Buat Virtual Environment

**Windows (PowerShell):**
```powershell
git clone https://github.com/FuzeHere/Wini_Knight_Komputer_AI.git
cd Wini_Knight_Komputer_AI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Linux / macOS:**
```bash
git clone https://github.com/FuzeHere/Wini_Knight_Komputer_AI.git
cd Wini_Knight_Komputer_AI
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Konfigurasi `.env`

Salin `.env.example` menjadi `.env`:
```powershell
Copy-Item .env.example .env
```
*(Linux/macOS: `cp .env.example .env`)*

Pilih salah satu mode di `.env`:
- **Mode Lokal (Ollama):** pastikan `LLM_PROVIDER=ollama`, `OLLAMA_MODEL=gemma4:e4b`, lalu unduh model:
  ```bash
  ollama pull gemma4:e4b
  ```
- **Mode Online (Google AI Studio):** aktifkan `LLM_PROVIDER=gemini`, isi `GEMINI_API_KEY`, dan set `GEMINI_MODEL=gemma-4-26b-a4b-it`.

### 3. Jalankan Aplikasi Streamlit
```bash
streamlit run app/streamlit_app.py
```
Saat pertama kali dibuka, database katalog SQLite dan Knowledge Base ChromaDB akan otomatis disiapkan dari `data/excel/` dan `data/dummy/knowledge_base.jsonl`.

### 4. Perintah Tambahan (Pengembangan & Testing)
```bash
# Jalankan seluruh unit test (24 tests)
python -m pytest tests/

# Verifikasi data SQLite & ChromaDB secara manual
python scripts/verify_data.py

# Ekspor ulang katalog SQLite ke file Excel terbaru (maksimal 4 file disimpan)
python scripts/export_to_excel.py
```

---

## Struktur Proyek

```text
├── app/
│   ├── streamlit_app.py   # Antarmuka utama Streamlit, chat, panel admin, upload/download Excel & PDF
│   ├── agent.py           # Orchestrator RAG + Tool Calling (Ollama & Google AI Studio)
│   ├── tools.py           # Tool deterministik (recommend_build, search_parts, check_compatibility, dll.)
│   ├── compat_rules.py    # Mesin aturan kompatibilitas komponen PC
│   ├── db.py              # Layer akses SQLite & riwayat harga
│   ├── vector.py          # ChromaDB persistent & embedding CPU lokal
│   ├── excel_sync.py      # Auto-sync Excel, ekspor multi-sheet, & auto-prune (>4 file)
│   ├── pdf_export.py      # Generator PDF tabel hasil rekomendasi
│   ├── prompts.py         # System prompt & negative constraint
│   └── config.py          # Loader konfigurasi (.env & Streamlit Secrets)
├── data/
│   ├── dummy/             # Dataset awal JSON & knowledge_base.jsonl (56 dokumen)
│   └── excel/             # Katalog Excel terbaru (otomatis disinkronkan ke SQLite)
├── docs/                  # Dokumentasi arsitektur, skema data, asumsi, & preview UI
├── scripts/               # Utilitas seeding, build vector DB, ekspor Excel, & verifikasi
├── tests/                 # Unit tests (pytest)
├── .env.example           # Template konfigurasi environment (aman tanpa API key)
└── requirements.txt       # Daftar dependensi Python
```

## Dokumentasi Tambahan
- [Arsitektur Sistem](docs/ARCHITECTURE.md)
- [Skema Data](docs/DATA_SCHEMA.md)
- [Asumsi Proyek](docs/ASSUMPTIONS.md)
