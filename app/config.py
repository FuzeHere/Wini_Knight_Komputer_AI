"""Konfigurasi aplikasi berbasis environment variables (.env)."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

EMBEDDING_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
VECTOR_COLLECTION_NAME = "toko_kb"
VALID_CATEGORIES = (
    "cpu",
    "motherboard",
    "ram",
    "gpu",
    "storage",
    "psu",
    "casing",
    "cooler",
)


def setup_logging(level: int = logging.INFO) -> None:
    """Konfigurasi logging standar aplikasi."""
    if not logging.getLogger().handlers:
        logging.basicConfig(
            level=level,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        )


def _resolve_path(raw_path: str) -> Path:
    path = Path(raw_path)
    if path.is_absolute():
        return path
    return BASE_DIR / path


@dataclass(frozen=True)
class AppConfig:
    llm_provider: str
    ollama_base_url: str
    ollama_model: str
    gemini_api_key: str
    gemini_model: str
    shop_name: str
    db_path: Path
    vector_path: Path
    excel_dir: Path = BASE_DIR / "data" / "excel"

    @property
    def active_model_label(self) -> str:
        if self.llm_provider == "gemini":
            if "gemma" in self.gemini_model.lower():
                return f"Google AI Studio ({self.gemini_model})"
            return f"Gemini ({self.gemini_model})"
        if self.ollama_model == "gemma4:e4b":
            return "Ollama (Gemma 4 E4B-it / gemma4:e4b)"
        return f"Ollama ({self.ollama_model})"


def _get_setting(key: str, default: str = "") -> str:
    """Membaca konfigurasi dari environment/.env lalu fallback ke Streamlit Secrets."""
    val = os.getenv(key)
    if val is not None and str(val).strip() != "":
        return str(val).strip()
    try:
        import streamlit as st

        if key in st.secrets:
            secret_val = st.secrets[key]
            if secret_val is not None and str(secret_val).strip() != "":
                return str(secret_val).strip()
    except Exception:
        pass
    return default


def get_config() -> AppConfig:
    """Membaca konfigurasi terbaru dari environment / .env / Streamlit Secrets."""
    load_dotenv(BASE_DIR / ".env", override=False)
    return AppConfig(
        llm_provider=_get_setting("LLM_PROVIDER", "ollama").lower(),
        ollama_base_url=_get_setting("OLLAMA_BASE_URL", "http://localhost:11434"),
        ollama_model=_get_setting("OLLAMA_MODEL", "gemma4:e4b"),
        gemini_api_key=_get_setting("GEMINI_API_KEY", ""),
        gemini_model=_get_setting("GEMINI_MODEL", "gemma-4-26b-a4b-it"),
        shop_name=_get_setting("SHOP_NAME", "Wini Knight Komputer"),
        db_path=_resolve_path(_get_setting("DB_PATH", "data/db/toko.db")),
        vector_path=_resolve_path(_get_setting("VECTOR_PATH", "data/vectorstore")),
        excel_dir=_resolve_path(_get_setting("EXCEL_DIR", "data/excel")),
    )
