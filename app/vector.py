"""Modul ChromaDB persistent dan embedding lokal (sentence-transformers)."""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

import chromadb
from chromadb.api.models.Collection import Collection

from app.config import BASE_DIR, EMBEDDING_MODEL_NAME, VECTOR_COLLECTION_NAME, get_config

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_embedding_model():
    """Memuat model embedding lokal di CPU (lazy import) sekali saja agar tidak berebut VRAM dengan Ollama."""
    from sentence_transformers import SentenceTransformer

    logger.info("Memuat model embedding lokal (CPU): %s", EMBEDDING_MODEL_NAME)
    return SentenceTransformer(EMBEDDING_MODEL_NAME, device="cpu")


@lru_cache(maxsize=4)
def _cached_chroma_client(resolved_path: str) -> chromadb.PersistentClient:
    return chromadb.PersistentClient(path=resolved_path)


def get_chroma_client(vector_path: Path | str | None = None) -> chromadb.PersistentClient:
    """Membuka ChromaDB PersistentClient (di-cache per path) pada direktori vectorstore."""
    resolved = Path(vector_path) if vector_path is not None else get_config().vector_path
    resolved.mkdir(parents=True, exist_ok=True)
    return _cached_chroma_client(str(resolved.resolve()))


def get_kb_collection(vector_path: Path | str | None = None) -> Collection:
    """Mengambil atau membuat collection toko_kb di ChromaDB."""
    client = get_chroma_client(vector_path)
    return client.get_or_create_collection(
        name=VECTOR_COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def retrieve_kb(
    query: str,
    top_k: int = 4,
    kategori: str | None = None,
    vector_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Mencari dokumen relevan dari knowledge base lokal menggunakan semantic search."""
    if not query or not query.strip():
        return []

    collection = get_kb_collection(vector_path)
    total_docs = collection.count()
    if total_docs == 0:
        logger.warning("Collection '%s' masih kosong. Jalankan scripts/build_vector_db.py.", VECTOR_COLLECTION_NAME)
        return []

    model = get_embedding_model()
    query_embedding = model.encode([query.strip()], normalize_embeddings=True).tolist()

    where_filter = {"kategori": kategori} if kategori else None
    result = collection.query(
        query_embeddings=query_embedding,
        n_results=min(top_k, total_docs),
        where=where_filter,
        include=["documents", "metadatas", "distances"],
    )

    docs = result.get("documents", [[]])[0]
    metas = result.get("metadatas", [[]])[0]
    dists = result.get("distances", [[]])[0]
    ids = result.get("ids", [[]])[0]

    items: list[dict[str, Any]] = []
    for doc_id, doc_text, meta, dist in zip(ids, docs, metas, dists):
        items.append(
            {
                "id": doc_id,
                "judul": (meta or {}).get("judul", ""),
                "kategori": (meta or {}).get("kategori", ""),
                "sumber": (meta or {}).get("sumber", "internal"),
                "isi": doc_text,
                "distance": float(dist),
            }
        )
    return items


def count_kb_documents(vector_path: Path | str | None = None) -> int:
    """Menghitung jumlah dokumen yang tersimpan di collection toko_kb."""
    resolved = Path(vector_path) if vector_path is not None else get_config().vector_path
    if not resolved.exists():
        return 0
    try:
        collection = get_kb_collection(resolved)
        return int(collection.count())
    except Exception as exc:
        logger.warning("Gagal membaca jumlah dokumen vectorstore: %s", exc)
        return 0


def ensure_kb_populated(
    vector_path: Path | str | None = None,
    kb_path: Path | str | None = None,
) -> int:
    """Memastikan ChromaDB sudah terisi; otomatis membangun dari knowledge_base.jsonl jika kosong."""
    target_vector = Path(vector_path) if vector_path is not None else get_config().vector_path
    current_count = count_kb_documents(target_vector)
    if current_count > 0:
        return current_count

    source_file = Path(kb_path) if kb_path is not None else (BASE_DIR / "data" / "dummy" / "knowledge_base.jsonl")
    if not source_file.exists():
        logger.warning("File knowledge_base.jsonl tidak ditemukan di %s", source_file)
        return 0

    records: list[dict[str, Any]] = []
    with source_file.open("r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if line:
                records.append(json.loads(line))
    if not records:
        return 0

    logger.info("Knowledge base kosong — membangun ChromaDB otomatis (%d dokumen)...", len(records))
    model = get_embedding_model()
    texts = [f"{r['judul']}\n{r['isi']}" for r in records]
    embeddings = model.encode(texts, normalize_embeddings=True, show_progress_bar=False).tolist()

    collection = get_kb_collection(target_vector)
    collection.upsert(
        ids=[r["id"] for r in records],
        documents=[r["isi"] for r in records],
        embeddings=embeddings,
        metadatas=[
            {
                "kategori": r["kategori"],
                "judul": r["judul"],
                "sumber": r.get("sumber", "internal"),
            }
            for r in records
        ],
    )
    return int(collection.count())
