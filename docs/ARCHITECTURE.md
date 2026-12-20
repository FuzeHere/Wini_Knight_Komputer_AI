# Arsitektur Sistem — Chatbot Konsultasi Rakit PC "Wini Knight Komputer"

Sistem ini dirancang dengan pendekatan **Hybrid RAG + Deterministic Tool Calling** yang berjalan **100% lokal** (dengan opsi cloud Gemini melalui `.env`).

## Diagram Arsitektur

```mermaid
flowchart TD
  U[User] --> S[Streamlit UI]
  S --> A[Agent Orchestrator]
  A --> R[ChromaDB Retriever]
  A --> T[Tools: get_price / search_parts / check_compatibility / calculate_total]
  T --> DB[(SQLite toko.db)]
  A --> L[Ollama / Gemini LLM]
  L --> A
```

## Penjelasan Komponen

1. **Streamlit UI (`app/streamlit_app.py`)**
   - Menyediakan antarmuka chat konsultasi rakit PC, tabel ringkasan komponen, estimasi total harga, dan indikator status kompatibilitas.
   - Menyediakan **Panel Admin "Update Harga"** di sidebar yang langsung memperbarui harga di SQLite serta mencatatnya ke tabel `price_history`.

2. **Agent Orchestrator (`app/agent.py` & `app/prompts.py`)**
   - Melakukan retrieval konteks pengetahuan dari ChromaDB (`toko_kb`) untuk menjawab panduan tier rakitan, kompatibilitas umum, FAQ, dan tips perakitan.
   - Mengikat 5 tool deterministik ke LLM (`ChatOllama` default atau `ChatGoogleGenerativeAI` opsional).
   - Menerapkan *negative constraint* pada system prompt agar chatbot tidak mengarang part, harga, atau stok di luar hasil tool.

3. **Vector Database (`app/vector.py` & `data/vectorstore/`)**
   - Menggunakan **ChromaDB PersistentClient** pada collection `toko_kb`.
   - Menggunakan model embedding lokal `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` tanpa memanggil API eksternal.

4. **Deterministic Tools & Compatibility Engine (`app/tools.py` & `app/compat_rules.py`)**
   - `get_price(part_id)` — membaca harga dan detail terbaru dari SQLite.
   - `search_parts(kategori, max_harga, tag)` — menyaring komponen di katalog.
   - `check_compatibility(part_ids)` — menjalankan aturan murni Python (socket, DDR, daya PSU, form factor casing, panjang GPU, tinggi cooler vs AIO, dan kebutuhan iGPU/GPU).
   - `calculate_total(part_ids)` — menjumlahkan harga aktual dari SQLite.
   - `get_stock(part_id)` — mengecek ketersediaan stok.

5. **Structured Database (`app/db.py` & `data/db/toko.db`)**
   - SQLite menyimpan tabel `parts` dan `price_history` sehingga setiap pembaruan harga (termasuk dari Panel Admin) langsung terbaca oleh tool chatbot secara real-time tanpa perlu rebuild vector store.
