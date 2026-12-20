"""Antarmuka Streamlit untuk Chatbot Konsultasi Rakit PC Wini Knight Komputer."""

from __future__ import annotations

import logging
import sys
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.agent import ConfigurationError, PCBuilderAgent, validate_llm_config
from app.config import VALID_CATEGORIES, get_config, setup_logging
from app.db import count_parts, get_all_parts, get_price_history, update_part_price
from app.excel_sync import (
    export_db_to_excel,
    list_excel_files,
    save_uploaded_excel_and_sync,
    sync_latest_excel_if_needed,
)
from app.pdf_export import generate_recommendation_pdf
from app.vector import count_kb_documents, ensure_kb_populated

setup_logging()
logger = logging.getLogger("streamlit_app")


def _format_idr(amount: int) -> str:
    return f"Rp {amount:,.0f}".replace(",", ".")


@st.cache_resource(show_spinner=False)
def _get_cached_agent(
    llm_provider: str,
    ollama_base_url: str,
    ollama_model: str,
    gemini_model: str,
    db_path_str: str,
    vector_path_str: str,
) -> PCBuilderAgent:
    """Menyimpan instance PCBuilderAgent di cache agar tidak dibuat ulang di setiap pesan."""
    _ = (llm_provider, ollama_base_url, ollama_model, gemini_model, db_path_str, vector_path_str)
    return PCBuilderAgent(cfg=get_config())


@st.cache_data(ttl=60, show_spinner=False)
def _get_cached_all_parts(db_path_str: str) -> list[dict[str, Any]]:
    return get_all_parts(db_path_str)


@st.cache_data(ttl=120, show_spinner=False)
def _get_cached_kb_count(vector_path_str: str) -> int:
    return count_kb_documents(vector_path_str)


@st.cache_data(ttl=120, show_spinner=False)
def _get_cached_excel_bytes(db_path_str: str) -> bytes:
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = Path(tmpdir) / "katalog_wini_knight.xlsx"
        export_db_to_excel(out_path, db_path=db_path_str)
        return out_path.read_bytes()


def filter_admin_parts(
    parts: list[dict[str, Any]],
    query: str = "",
    kategori: str = "Semua",
) -> list[dict[str, Any]]:
    """Memfilter daftar komponen untuk pencarian responsif di Panel Admin."""
    filtered = parts
    if kategori and kategori.lower() != "semua":
        kat_norm = kategori.strip().lower()
        filtered = [p for p in filtered if p["kategori"].lower() == kat_norm]

    tokens = [tok for tok in query.strip().lower().split() if tok]
    if not tokens:
        return filtered

    results: list[dict[str, Any]] = []
    for p in filtered:
        searchable = " ".join(
            [
                str(p.get("part_id", "")),
                str(p.get("nama", "")),
                str(p.get("brand", "")),
                str(p.get("kategori", "")),
                " ".join(str(t) for t in p.get("tags", [])),
            ]
        ).lower()
        if all(tok in searchable for tok in tokens):
            results.append(p)
    return results


def _render_recommendation_summary(
    payload: dict[str, Any],
    shop_name: str = "Wini Knight Komputer",
    key_prefix: str = "rec",
) -> None:
    """Menampilkan tabel rekomendasi part, total harga, tombol unduh PDF, dan status kompatibilitas."""
    parts = payload.get("recommended_parts") or []
    total_info = payload.get("total_info")
    compat = payload.get("compatibility")

    if parts:
        st.markdown("#### Ringkasan Komponen dari Katalog")
        rows = [
            {
                "Part ID": p["part_id"],
                "Kategori": p["kategori"].upper(),
                "Nama Komponen": p["nama"],
                "Brand": p["brand"],
                "Harga": _format_idr(p["harga"]),
                "Stok": p["stok"],
                "Garansi (Bln)": p["garansi_bulan"],
            }
            for p in parts
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        pdf_bytes = payload.get("_pdf_bytes")
        if pdf_bytes is None:
            pdf_bytes = generate_recommendation_pdf(
                parts=parts,
                total_info=total_info,
                compatibility=compat,
                shop_name=shop_name,
            )
            payload["_pdf_bytes"] = pdf_bytes
        st.download_button(
            label="📄 Unduh Tabel Rekomendasi (PDF)",
            data=pdf_bytes,
            file_name="rekomendasi_rakitan_pc.pdf",
            mime="application/pdf",
            key=f"download_pdf_{key_prefix}",
        )

    if total_info and total_info.get("total_harga", 0) > 0:
        st.metric(
            label="Total Estimasi Harga Rakitan",
            value=_format_idr(int(total_info["total_harga"])),
        )

    if compat and compat.get("checks"):
        if compat.get("compatible"):
            st.success("Status Kompatibilitas: KOMPATIBEL (Semua aturan terpenuhi)")
        else:
            st.error("Status Kompatibilitas: DITEMUKAN KETIDAKCOCOKAN")
            for err in compat.get("errors", []):
                st.warning(f"- {err}")
        with st.expander("Detail Pengecekan Kompatibilitas"):
            for chk in compat["checks"]:
                icon = "✅" if chk["ok"] else "❌"
                st.write(f"{icon} **{chk['aturan']}**: {chk['pesan']}")

    tool_calls = payload.get("tool_calls") or []
    kb_docs = payload.get("kb_docs") or []
    if tool_calls or kb_docs:
        with st.expander("Transparansi RAG & Tool Calling"):
            if kb_docs:
                st.markdown("**Dokumen Knowledge Base Terkait:**")
                for doc in kb_docs:
                    st.caption(f"- [{doc['kategori']}] {doc['judul']} (`{doc['id']}`)")
            if tool_calls:
                st.markdown("**Tool yang Dipanggil:**")
                for tc in tool_calls:
                    st.caption(f"- `{tc['tool']}({tc['args']})`")


def _render_sidebar(cfg, sync_info: dict[str, Any]) -> bool:
    """Merender sidebar info toko, status model, status Excel, dan Panel Admin Update Harga."""
    st.sidebar.title(f"🖥️ {cfg.shop_name}")
    st.sidebar.caption("Chatbot Konsultasi Rakit PC (RAG + Tool Calling)")

    st.sidebar.divider()
    st.sidebar.subheader("Status Sistem")
    st.sidebar.write(f"**Provider LLM:** `{cfg.llm_provider}`")
    st.sidebar.write(f"**Model Aktif:** `{cfg.active_model_label}`")

    all_parts = _get_cached_all_parts(str(cfg.db_path))
    total_parts = len(all_parts)
    total_kb = _get_cached_kb_count(str(cfg.vector_path))
    st.sidebar.write(f"**Katalog SQLite:** `{total_parts}` komponen")
    st.sidebar.write(f"**Knowledge Base:** `{total_kb}` dokumen")

    excel_files = list_excel_files(cfg.excel_dir)
    excel_file = sync_info.get("file") or (excel_files[0].name if excel_files else None)
    if excel_file:
        st.sidebar.write(f"**Excel Terbaru:** `{excel_file}` ({len(excel_files)}/4 file)")
    else:
        st.sidebar.caption(f"Folder Excel (`{cfg.excel_dir.name}/`) belum berisi file `.xlsx`.")

    if sync_info.get("synced"):
        st.sidebar.success(
            f"Auto-sync Excel terbaru `{excel_file}` ({sync_info.get('count', 0)} komponen)."
        )

    upload_notice = st.session_state.pop("excel_upload_notice", None)
    if upload_notice:
        st.sidebar.success(upload_notice)

    if st.sidebar.button("🔄 Cek & Muat Excel Terbaru", use_container_width=True):
        _get_cached_all_parts.clear()
        _get_cached_excel_bytes.clear()
        st.rerun()

    if total_parts > 0:
        st.sidebar.download_button(
            label="📥 Unduh Katalog Excel (.xlsx)",
            data=_get_cached_excel_bytes(str(cfg.db_path)),
            file_name="katalog_wini_knight.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            key="sidebar_download_excel",
        )

    with st.sidebar.expander("📤 Upload Katalog Excel Baru", expanded=False):
        st.caption(
            "Unggah file `.xlsx` katalog terbaru untuk memperbarui database. "
            "Maksimal 4 file disimpan (file tertua otomatis dihapus)."
        )
        uploaded_excel = st.file_uploader(
            "Pilih file Excel (.xlsx / .xls)",
            type=["xlsx", "xls"],
            key="sidebar_excel_uploader",
        )
        if uploaded_excel is not None:
            if st.button("Simpan & Sinkronkan Excel", use_container_width=True, key="sidebar_apply_excel"):
                try:
                    up_res = save_uploaded_excel_and_sync(
                        file_bytes=uploaded_excel.getvalue(),
                        filename=uploaded_excel.name,
                        db_path=cfg.db_path,
                        excel_dir=cfg.excel_dir,
                        max_files=4,
                    )
                    _get_cached_all_parts.clear()
                    _get_cached_excel_bytes.clear()
                    msg = f"Excel `{up_res['file']}` berhasil disinkronkan ({up_res['count']} komponen)."
                    if up_res.get("deleted_old_files"):
                        msg += f" File lama dihapus otomatis: {', '.join(up_res['deleted_old_files'])}."
                    st.session_state["excel_upload_notice"] = msg
                    st.rerun()
                except Exception as exc:
                    st.error(f"Gagal memproses Excel: {exc}")

    db_ready = total_parts > 0
    if not db_ready:
        st.sidebar.error(
            "Database katalog belum di-seed. Jalankan `python scripts/generate_dummy_data.py` "
            "dan `python scripts/seed_db.py`, atau letakkan file `.xlsx` di folder `data/excel/`."
        )

    st.sidebar.divider()
    st.sidebar.subheader("🛠️ Panel Admin: Update Harga")
    if db_ready:
        search_query = st.sidebar.text_input(
            "🔍 Cari Barang",
            placeholder="Ketik nama, ID, brand, atau kategori...",
            key="admin_search_query",
        )
        kategori_options = ["Semua"] + [cat.upper() for cat in VALID_CATEGORIES]
        selected_kategori = st.sidebar.selectbox(
            "Filter Kategori",
            options=kategori_options,
            key="admin_category_filter",
        )

        filtered_parts = filter_admin_parts(
            all_parts,
            query=search_query,
            kategori=selected_kategori,
        )
        st.sidebar.caption(
            f"Menampilkan **{len(filtered_parts)}** dari {len(all_parts)} komponen"
        )

        if not filtered_parts:
            st.sidebar.info("Tidak ada barang yang cocok dengan kata kunci pencarian.")
        else:
            options = {
                f"{p['part_id']} — {p['nama']} ({_format_idr(p['harga'])})": p
                for p in filtered_parts
            }
            selected_label = st.sidebar.selectbox(
                "Pilih Komponen (part_id)",
                options=list(options.keys()),
                key="admin_part_select",
            )
            selected_part = options[selected_label]

            with st.sidebar.form(f"admin_update_price_form_{selected_part['part_id']}"):
                st.caption(
                    f"Brand: **{selected_part['brand']}** | Stok: **{selected_part['stok']}**"
                )
                st.caption(f"Harga saat ini: **{_format_idr(selected_part['harga'])}**")
                new_price = st.number_input(
                    "Harga Baru (IDR)",
                    min_value=10_000,
                    step=10_000,
                    value=int(selected_part["harga"]),
                    key=f"admin_new_price_{selected_part['part_id']}",
                )
                submitted = st.form_submit_button("Simpan Harga Baru", use_container_width=True)

            if submitted:
                try:
                    res = update_part_price(
                        selected_part["part_id"], int(new_price), db_path=cfg.db_path
                    )
                    _get_cached_all_parts.clear()
                    _get_cached_excel_bytes.clear()
                    st.sidebar.success(
                        f"Harga `{res['part_id']}` diperbarui: "
                        f"{_format_idr(res['harga_lama'])} → **{_format_idr(res['harga_baru'])}**"
                    )
                    st.rerun()
                except Exception as exc:
                    st.sidebar.error(f"Gagal memperbarui harga: {exc}")

            history = get_price_history(selected_part["part_id"], db_path=cfg.db_path)
            if history:
                with st.sidebar.expander(f"Riwayat Harga {selected_part['part_id']}"):
                    for row in history[:5]:
                        st.caption(f"{row['updated_at']} — {_format_idr(int(row['harga']))}")
    else:
        st.sidebar.info("Panel Admin aktif setelah database di-seed.")

    st.sidebar.divider()
    if st.sidebar.button("Bersihkan Riwayat Chat", use_container_width=True):
        st.session_state["messages"] = []
        st.rerun()

    return db_ready


def main() -> None:
    cfg = get_config()
    st.set_page_config(
        page_title=f"{cfg.shop_name} — Konsultasi Rakit PC",
        page_icon="🖥️",
        layout="wide",
    )

    sync_info = sync_latest_excel_if_needed(db_path=cfg.db_path, excel_dir=cfg.excel_dir)
    if sync_info.get("synced"):
        _get_cached_all_parts.clear()
    if _get_cached_kb_count(str(cfg.vector_path)) == 0:
        if ensure_kb_populated(vector_path=cfg.vector_path) > 0:
            _get_cached_kb_count.clear()
    db_ready = _render_sidebar(cfg, sync_info)

    st.title(f"Konsultasi Rakit PC — {cfg.shop_name}")
    st.caption(
        "Tanyakan rekomendasi rakitan PC, cek harga & stok komponen, "
        "cek kompatibilitas part, atau tips perakitan."
    )

    # Validasi konfigurasi LLM secara ramah tanpa stack trace
    config_error_msg: str | None = None
    try:
        validate_llm_config(cfg)
    except ConfigurationError as exc:
        config_error_msg = str(exc)

    if config_error_msg:
        st.error(f"Konfigurasi LLM belum siap: {config_error_msg}")
    if not db_ready:
        st.warning(
            "Database katalog belum tersedia. Jalankan perintah berikut di terminal:\n\n"
            "```bash\n"
            "python scripts/generate_dummy_data.py\n"
            "python scripts/seed_db.py\n"
            "python scripts/build_vector_db.py\n"
            "```"
        )

    if "messages" not in st.session_state:
        st.session_state["messages"] = []

    # Render riwayat percakapan
    for idx, msg in enumerate(st.session_state["messages"]):
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg["role"] == "assistant" and msg.get("meta"):
                _render_recommendation_summary(
                    msg["meta"],
                    shop_name=cfg.shop_name,
                    key_prefix=f"hist_{idx}",
                )

    # Input chat pengguna
    prompt = st.chat_input(
        "Contoh: Buatkan rakitan PC gaming 1080p budget 12 juta atau cek harga CPU-0001...",
        disabled=bool(config_error_msg or not db_ready),
    )

    if prompt:
        st.session_state["messages"].append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            with st.spinner("Sedang mengecek katalog dan menyusun rekomendasi..."):
                try:
                    agent = _get_cached_agent(
                        cfg.llm_provider,
                        cfg.ollama_base_url,
                        cfg.ollama_model,
                        cfg.gemini_model,
                        str(cfg.db_path),
                        str(cfg.vector_path),
                    )
                    history_for_agent = [
                        {"role": m["role"], "content": m["content"]}
                        for m in st.session_state["messages"][:-1]
                    ]
                    result = agent.ask(prompt, chat_history=history_for_agent)
                    answer = result.get("answer") or "Maaf, saya tidak menerima respons dari model."
                    st.markdown(answer)
                    _render_recommendation_summary(
                        result,
                        shop_name=cfg.shop_name,
                        key_prefix=f"new_{len(st.session_state['messages'])}",
                    )
                    st.session_state["messages"].append(
                        {"role": "assistant", "content": answer, "meta": result}
                    )
                except ConfigurationError as exc:
                    friendly = f"Konfigurasi belum lengkap: {exc}"
                    st.error(friendly)
                    st.session_state["messages"].append({"role": "assistant", "content": friendly})
                except Exception as exc:
                    logger.exception("Terjadi kesalahan saat memproses pertanyaan")
                    friendly = (
                        "Maaf, layanan LLM sedang tidak dapat dihubungi. "
                        "Jika menggunakan Ollama lokal, pastikan aplikasi Ollama sudah berjalan "
                        f"di `{cfg.ollama_base_url}` dan model `{cfg.ollama_model}` sudah diunduh "
                        f"(`ollama pull {cfg.ollama_model}`).\n\n"
                        f"Detail ringkas: `{type(exc).__name__}: {exc}`"
                    )
                    st.error(friendly)
                    st.session_state["messages"].append({"role": "assistant", "content": friendly})


if __name__ == "__main__":
    main()
