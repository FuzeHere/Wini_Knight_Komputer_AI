"""Agent Orchestrator: RAG (ChromaDB) + Tool Calling (SQLite) dengan multi-provider LLM."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage

from app.config import AppConfig, get_config
from app.db import count_parts, get_parts_by_ids
from app.excel_sync import sync_latest_excel_if_needed
from app.prompts import build_system_prompt
from app.tools import calculate_total, check_compatibility, get_langchain_tools
from app.vector import retrieve_kb

logger = logging.getLogger(__name__)

PART_ID_PATTERN = re.compile(r"\b(?:CPU|MB|RAM|GPU|STO|PSU|CAS|COL)-\d{4}\b", re.IGNORECASE)
PREMATURE_WAIT_PATTERN = re.compile(
    r"(?:mohon\s+tunggu|tunggu\s+sebentar|akan\s+mencari\s+(?:komponen|motherboard|ram|ssd|psu|casing))",
    re.IGNORECASE,
)


class ConfigurationError(Exception):
    """Error ramah untuk konfigurasi LLM/DB yang belum lengkap."""


def validate_llm_config(cfg: AppConfig) -> None:
    """Memvalidasi konfigurasi LLM dari .env sebelum menginisialisasi model."""
    if cfg.llm_provider == "ollama":
        if not cfg.ollama_model:
            raise ConfigurationError(
                "Konfigurasi `OLLAMA_MODEL` di file `.env` masih kosong. "
                "Silakan isi `OLLAMA_MODEL=gemma4:e4b` (Gemma 4 E4B-it)."
            )
        return

    if cfg.llm_provider == "gemini":
        if not cfg.gemini_api_key:
            raise ConfigurationError(
                "Provider LLM diatur ke `gemini`, tetapi `GEMINI_API_KEY` masih kosong di file `.env`. "
                "Silakan isi `GEMINI_API_KEY` atau ubah `LLM_PROVIDER=ollama` untuk berjalan secara lokal."
            )
        return

    raise ConfigurationError(
        f"Provider LLM '{cfg.llm_provider}' tidak dikenali. Gunakan `ollama` atau `gemini` di `.env`."
    )


def create_llm(cfg: AppConfig | None = None):
    """Menginisialisasi ChatOllama atau ChatGoogleGenerativeAI sesuai .env."""
    config = cfg or get_config()
    validate_llm_config(config)

    if config.llm_provider == "ollama":
        from langchain_ollama import ChatOllama

        logger.info(
            "Menginisialisasi ChatOllama (model=%s, base_url=%s)",
            config.ollama_model,
            config.ollama_base_url,
        )
        return ChatOllama(
            model=config.ollama_model,
            base_url=config.ollama_base_url,
            temperature=0.2,
            num_ctx=4096,
        )

    from langchain_google_genai import ChatGoogleGenerativeAI

    logger.info("Menginisialisasi ChatGoogleGenerativeAI (model=%s)", config.gemini_model)
    return ChatGoogleGenerativeAI(
        model=config.gemini_model,
        google_api_key=config.gemini_api_key,
        temperature=0.2,
    )


def _format_kb_context(docs: list[dict[str, Any]]) -> str:
    if not docs:
        return ""
    blocks = []
    for d in docs:
        blocks.append(f"[{d['kategori']}] {d['judul']}: {d['isi']}")
    return "\n".join(blocks)


def _extract_part_ids(text: str) -> list[str]:
    found = PART_ID_PATTERN.findall(text or "")
    seen: set[str] = set()
    ordered: list[str] = []
    for pid in found:
        upper = pid.upper()
        if upper not in seen:
            seen.add(upper)
            ordered.append(upper)
    return ordered


def _extract_text_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
        return "\n".join(parts)
    return str(content)


def _format_idr(amount: int) -> str:
    return f"Rp {int(amount):,.0f}".replace(",", ".")


def _compact_tool_result_for_llm(tool_name: str, result: Any) -> Any:
    """Memadatkan output tool yang dikirim ke LLM untuk menghemat token dan KV-cache VRAM."""
    if tool_name == "recommend_build" and isinstance(result, dict) and result.get("found"):
        compat = result.get("compatibility") or {}
        return {
            "found": True,
            "within_budget": result.get("within_budget"),
            "budget": result.get("budget"),
            "use_case": result.get("use_case"),
            "total_harga": result.get("total_harga"),
            "sisa_budget": result.get("sisa_budget"),
            "compatible": compat.get("compatible", True),
            "errors": compat.get("errors", []),
            "parts": [
                {
                    "part_id": p["part_id"],
                    "kategori": p["kategori"],
                    "nama": p["nama"],
                    "harga": p["harga"],
                    "stok": p["stok"],
                }
                for p in result.get("parts", [])
            ],
        }
    return result


def _build_fallback_answer(
    parts: list[dict[str, Any]],
    total_info: dict[str, Any] | None,
    compat_info: dict[str, Any] | None,
) -> str:
    """Menyusun ringkasan jawaban deterministik jika LLM mengembalikan teks kosong setelah tool call."""
    lines = ["Berikut rekomendasi rakitan PC lengkap dari katalog Wini Knight Komputer:", ""]
    for p in parts:
        lines.append(
            f"- **{p['kategori'].upper()}**: {p['nama']} (`{p['part_id']}`) — {_format_idr(p['harga'])}"
        )
    if total_info and total_info.get("total_harga"):
        lines.append("")
        lines.append(f"**Total Estimasi Harga:** {_format_idr(total_info['total_harga'])}")
    if compat_info:
        status = "Kompatibel (semua aturan terpenuhi)" if compat_info.get("compatible") else "Perlu penyesuaian kompatibilitas"
        lines.append(f"**Status Kompatibilitas:** {status}")
    return "\n".join(lines)


class PCBuilderAgent:
    """Orchestrator chatbot konsultasi rakit PC Wini Knight Komputer."""

    def __init__(self, cfg: AppConfig | None = None, max_tool_rounds: int = 12) -> None:
        self.cfg = cfg or get_config()
        self.max_tool_rounds = max_tool_rounds
        self.tools = get_langchain_tools(db_path=self.cfg.db_path)
        self.tool_map = {t.name: t for t in self.tools}
        self.llm = create_llm(self.cfg)
        self.llm_with_tools = self.llm.bind_tools(self.tools)

    def ask(
        self,
        user_query: str,
        chat_history: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        """Menjalankan alur: auto-sync Excel terbaru -> retrieve KB -> loop tool calling -> susun jawaban terstruktur."""
        sync_latest_excel_if_needed(db_path=self.cfg.db_path, excel_dir=self.cfg.excel_dir)
        if count_parts(self.cfg.db_path) == 0:
            raise ConfigurationError(
                "Database katalog masih kosong atau belum di-seed. "
                "Jalankan `python scripts/generate_dummy_data.py` lalu `python scripts/seed_db.py`."
            )

        kb_docs = retrieve_kb(user_query, top_k=4, vector_path=self.cfg.vector_path)
        kb_context = _format_kb_context(kb_docs)
        system_prompt = build_system_prompt(self.cfg.shop_name, kb_context=kb_context)

        messages: list[BaseMessage] = [SystemMessage(content=system_prompt)]
        if chat_history:
            for msg in chat_history[-6:]:
                role = msg.get("role")
                content = msg.get("content", "")
                if role == "user":
                    messages.append(HumanMessage(content=content))
                elif role == "assistant":
                    messages.append(AIMessage(content=content))
        messages.append(HumanMessage(content=user_query))

        tool_calls_log: list[dict[str, Any]] = []
        last_compat_result: dict[str, Any] | None = None
        last_total_result: dict[str, Any] | None = None
        last_build_result: dict[str, Any] | None = None
        nudged_once = False
        final_answer = ""

        for round_idx in range(self.max_tool_rounds):
            logger.info("Agent round %d/%d", round_idx + 1, self.max_tool_rounds)
            response = self.llm_with_tools.invoke(messages)
            messages.append(response)

            tool_calls = getattr(response, "tool_calls", None) or []
            if not tool_calls:
                candidate_answer = _extract_text_content(response.content)
                if (
                    not nudged_once
                    and round_idx + 1 < self.max_tool_rounds
                    and PREMATURE_WAIT_PATTERN.search(candidate_answer)
                ):
                    nudged_once = True
                    logger.info("Deteksi jawaban setengah jadi; mendorong agent melanjutkan pemanggilan tool.")
                    messages.append(
                        HumanMessage(
                            content=(
                                "Jangan berhenti di tengah jalan atau meminta menunggu. "
                                "Langsung panggil tool `recommend_build` (atau tool lain yang diperlukan) "
                                "sekarang juga lalu berikan rekomendasi rakitan PC 1 sistem lengkap "
                                "beserta part_id, harga, dan total biaya."
                            )
                        )
                    )
                    continue
                final_answer = candidate_answer
                break

            for tc in tool_calls:
                tool_name = tc.get("name", "")
                tool_args = tc.get("args", {}) or {}
                tool_call_id = tc.get("id", f"call_{round_idx}_{tool_name}")

                tool_fn = self.tool_map.get(tool_name)
                if tool_fn is None:
                    result: Any = {"error": f"Tool '{tool_name}' tidak tersedia."}
                else:
                    try:
                        logger.info("Memanggil tool %s dengan argumen %s", tool_name, tool_args)
                        result = tool_fn.invoke(tool_args)
                    except Exception as exc:
                        logger.exception("Error saat mengeksekusi tool %s", tool_name)
                        result = {"error": f"Gagal menjalankan tool {tool_name}: {exc}"}

                if tool_name == "check_compatibility" and isinstance(result, dict):
                    last_compat_result = result
                elif tool_name == "calculate_total" and isinstance(result, dict):
                    last_total_result = result
                elif tool_name == "recommend_build" and isinstance(result, dict):
                    last_build_result = result
                    if result.get("compatibility"):
                        last_compat_result = result["compatibility"]

                tool_calls_log.append(
                    {"tool": tool_name, "args": tool_args, "result": result}
                )
                llm_payload = _compact_tool_result_for_llm(tool_name, result)
                messages.append(
                    ToolMessage(
                        content=json.dumps(llm_payload, ensure_ascii=False),
                        tool_call_id=tool_call_id,
                    )
                )
        else:
            final_answer = _extract_text_content(messages[-1].content)

        # Jika LLM mengembalikan teks kosong setelah memanggil tool (sering terjadi pada model thinking lokal),
        # lakukan 1 panggilan ringkasan tanpa tool binding agar model dipaksa menulis jawaban teks.
        if not final_answer.strip() and tool_calls_log:
            try:
                logger.info("Jawaban LLM kosong setelah tool call; meminta ringkasan teks tanpa tool binding.")
                summary_prompt = HumanMessage(
                    content=(
                        "Berdasarkan hasil tool di atas, tuliskan ringkasan rekomendasi rakitan PC "
                        "dalam Bahasa Indonesia yang ramah dan jelas beserta part_id, harga Rupiah, "
                        "dan total estimasi biaya."
                    )
                )
                summary_resp = self.llm.invoke(messages + [summary_prompt])
                final_answer = _extract_text_content(summary_resp.content).strip()
            except Exception:
                logger.exception("Gagal meminta ringkasan teks fallback ke LLM.")

        # Ekstrak part_id yang disebut pada jawaban akhir untuk ditampilkan di tabel UI
        mentioned_ids = _extract_part_ids(final_answer)
        if not mentioned_ids and last_build_result and last_build_result.get("part_ids"):
            mentioned_ids = list(last_build_result["part_ids"])
        elif not mentioned_ids and last_total_result and last_total_result.get("items"):
            mentioned_ids = [item["part_id"] for item in last_total_result["items"]]

        recommended_parts = get_parts_by_ids(mentioned_ids, db_path=self.cfg.db_path) if mentioned_ids else []

        # Hitung total & cek kompatibilitas secara deterministik dari DB terbaru jika ada part disebut
        total_info = (
            calculate_total([p["part_id"] for p in recommended_parts], db_path=self.cfg.db_path)
            if recommended_parts
            else last_total_result
        )
        compat_info = last_compat_result
        if compat_info is None and len(recommended_parts) >= 2:
            compat_info = check_compatibility(
                [p["part_id"] for p in recommended_parts], db_path=self.cfg.db_path
            )

        if not final_answer.strip() and recommended_parts:
            final_answer = _build_fallback_answer(recommended_parts, total_info, compat_info)

        return {
            "answer": final_answer,
            "kb_docs": kb_docs,
            "tool_calls": tool_calls_log,
            "recommended_parts": recommended_parts,
            "total_info": total_info,
            "compatibility": compat_info,
        }
